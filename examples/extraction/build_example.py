"""Builds the extraction example. Everything here is SYNTHETIC.

Task: read an invoice and extract five fields: invoice_number, date, total, vat_id, supplier_name.
One row of the sheet is one document x one field. The label is the gold value, written
in the normalised form the labelling rules ask for (ISO date, total with a dot and two decimals).

The documents are generated from three layouts. The "agent" is a made-up extractor with a
different reliability on each field, and when it is wrong it returns a plausible wrong value
(the subtotal, the purchase-order number, the customer's VAT id...). The dumb competitor,
`firstmatch`, is a real rule: a regular expression per field, first match in the document.
The expected picture is mixed: the agent is clearly better on some fields and not shown to be
better on others. It says nothing about any real system.

Run from the repository root:
    python examples/extraction/build_example.py
"""

from __future__ import annotations

import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from mbyt.core import write_csv  # noqa: E402

HERE = Path(__file__).resolve().parent
SEED = 20261204
N_DOCS = 50
FIELDS = ["invoice_number", "date", "total", "vat_id", "supplier_name"]

SUPPLIERS = [  # (name, vat id, weight): a few suppliers send most of the invoices
    ("Alder & Finch Ltd", "GB123456789", 0.26),
    ("Brightwell Office Supplies", "IT04567890123", 0.20),
    ("Cobalt Logistics GmbH", "DE298765432", 0.16),
    ("Delta Print S.r.l.", "IT07654321098", 0.12),
    ("Eastgate Software Ltd", "GB987654321", 0.10),
    ("Fiorella Catering", "IT01928374650", 0.07),
    ("Grau Metallbau GmbH", "DE311223344", 0.05),
    ("Harbour Cleaning Services", "GB555123987", 0.04),
]
CUSTOMER = ("Northwind Trading Ltd", "IT01234567890")
# Probability that the made-up agent gets each field right.
AGENT_RIGHT = {"invoice_number": 0.94, "date": 0.92, "total": 0.96, "vat_id": 0.96, "supplier_name": 0.88}

MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def money(x: float, comma: bool) -> str:
    s = f"{x:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") if comma else s


def make_doc(rng: random.Random, k: int) -> dict:
    r, acc, sup = rng.random(), 0.0, SUPPLIERS[-1]
    for s in SUPPLIERS:
        acc += s[2]
        if r < acc:
            sup = s
            break
    layout = rng.choices(["A", "B", "C"], weights=[0.45, 0.35, 0.20])[0]
    year, month, day = 2026, rng.randint(1, 11), rng.randint(1, 28)
    order_day = max(1, day - rng.randint(2, 20))
    due_month = month + 1
    number = f"INV-2026-{rng.randint(100, 9999):04d}"
    po = f"PO-2026-{rng.randint(1000, 9999)}"
    net = round(rng.choice([rng.uniform(40, 900), rng.uniform(900, 9000)]), 2)
    vat = round(net * 0.22, 2)
    total = round(net + vat, 2)
    comma = layout == "C"
    iso = f"{year}-{month:02d}-{day:02d}"
    gold = {"invoice_number": number, "date": iso, "total": f"{total:.2f}", "vat_id": sup[1], "supplier_name": sup[0]}
    if layout == "A":
        date_s, order_s = iso, f"{year}-{month:02d}-{order_day:02d}"
        lines = [
            sup[0],
            f"VAT {sup[1]}",
            "",
            f"Invoice No: {number}",
            f"Date: {date_s}",
            f"Your order: {po} of {order_s}",
            "",
            f"Bill to: {CUSTOMER[0]}, VAT {CUSTOMER[1]}",
            "",
            f"Subtotal {money(net, comma)}",
            f"VAT 22% {money(vat, comma)}",
            f"Total {money(total, comma)}",
            f"Payment due {year}-{due_month:02d}-{day:02d}",
        ]
    elif layout == "B":
        order_s = f"{order_day:02d}/{month:02d}/{year}"
        date_s = f"{day:02d}/{month:02d}/{year}"
        lines = [
            "INVOICE",
            f"Bill to: {CUSTOMER[0]}",
            f"VAT {CUSTOMER[1]}",
            f"Order {po} dated {order_s}",
            "",
            f"Invoice number {number}",
            f"Invoice date {date_s}",
            "",
            f"Net amount {money(net, comma)}",
            f"VAT {money(vat, comma)}",
            f"Amount due {money(total, comma)}",
            "",
            sup[0],
            f"VAT ID {sup[1]}",
        ]
    else:
        order_s = f"{order_day:02d}.{month:02d}.{year}"
        date_s = f"{day:02d}.{month:02d}.{year}"
        lines = [
            "[logo]",
            sup[0],
            f"USt-IdNr. {sup[1]}",
            f"Bestellung {po} vom {order_s}",
            "",
            f"Rechnung {number}",
            f"Rechnungsdatum {date_s}",
            f"Kunde: {CUSTOMER[0]} ({CUSTOMER[1]})",
            "",
            f"Zwischensumme {money(net, comma)}",
            f"MwSt 22% {money(vat, comma)}",
            f"Gesamtbetrag {money(total, comma)}",
        ]
    decoys = {  # what a careless extractor would return instead
        "invoice_number": [po, number[:-1], number.replace("INV", "INV ")],
        "date": [order_s, date_s],
        "total": [f"{net:.2f}", f"{vat:.2f}", money(total, True)],
        "vat_id": [CUSTOMER[1]],
        "supplier_name": [
            sup[0].split()[0],
            sup[0].replace(" Ltd", "").replace(" GmbH", "").replace(" S.r.l.", ""),
            "INVOICE",
        ],
    }
    return {"doc": f"D{k:03d}", "layout": layout, "text": "\n".join(lines), "gold": gold, "decoys": decoys}


# The dumb competitor: one regular expression per field, no normalising of what it finds.
# Most fields take the first match; the invoice number needs the INV- prefix; the total takes the last amount in the document (totals come
# last, thousands commas stripped) and the VAT id skips the one id the rule's author knows by heart: their own company's.
RULES = {
    "invoice_number": re.compile(r"\bINV-\d{4}-\d{3,5}\b"),
    "date": re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{2}[./]\d{2}[./]\d{4}\b"),
    "total": re.compile(r"\b\d[\d.,]*[.,]\d{2}\b"),
    "vat_id": re.compile(r"\b(?:IT\d{11}|GB\d{9}|DE\d{9})\b"),
    "supplier_name": re.compile(r"^(.+)$", re.M),
}


def first_match(field: str, text: str) -> str:
    if field == "total":
        found = RULES[field].findall(text)
        if not found:
            return ""
        last = found[-1]
        return (
            last.replace(",", "") if re.fullmatch(r"[\d,]+\.\d{2}", last) else last
        )  # strips 1,234.50 -> 1234.50, not 1.234,50
    if field == "vat_id":
        found = [v for v in RULES[field].findall(text) if v != CUSTOMER[1]]
        return found[0] if found else ""
    m = RULES[field].search(text)
    return (m.group(1) if field == "supplier_name" else m.group(0)) if m else ""


def main() -> None:
    rng = random.Random(SEED)
    agent = random.Random(SEED + 1)
    docs = [make_doc(rng, k) for k in range(1, N_DOCS + 1)]
    rows = []
    n = 0
    for d in docs:
        big = float(d["gold"]["total"]) > 1000
        for field in FIELDS:
            n += 1
            gold = d["gold"][field]
            value = gold if agent.random() < AGENT_RIGHT[field] else agent.choice(d["decoys"][field])
            rows.append(
                {
                    "id": f"X{n:03d}",
                    "thread": d["doc"],
                    "field": field,
                    "layout": d["layout"],
                    "pred.agent": value,
                    "pred.firstmatch": first_match(field, d["text"]),
                    "label": gold,
                    "matters": int(field == "total" and big),
                }
            )
    write_csv(
        HERE / "labels.csv",
        ["id", "thread", "field", "layout", "pred.agent", "pred.firstmatch", "label", "matters"],
        rows,
    )
    write_csv(
        HERE / "documents.csv",
        ["doc", "layout", "text"],
        [{"doc": d["doc"], "layout": d["layout"], "text": d["text"]} for d in docs],
    )
    print(f"documents.csv: {len(docs)} documents; labels.csv: {len(rows)} rows (document x field)")


if __name__ == "__main__":
    main()
