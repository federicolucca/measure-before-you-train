"""Builds the example data. Everything here is SYNTHETIC.

The tickets are generated from templates, the "agent" is a list of keyword
rules, and the "hand labels" are the generator's own ground truth. The example
exists to show the mechanics of the protocol and to let anyone reproduce the
numbers printed in the field guide. It says nothing about any real system.

Run from the repository root:
    python examples/tickets/build_example.py
"""

from __future__ import annotations

import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from mbyt.core import draw_sample, write_csv  # noqa: E402

HERE = Path(__file__).resolve().parent
SEED = 20261201
N_THREADS = 900

SHARES = [("how_to", 0.52), ("billing", 0.20), ("bug", 0.18), ("other", 0.06), ("outage", 0.04)]

# (text, matters). Some templates are written the way people really write:
# without the obvious keyword, or with a misleading one.
TEMPLATES = {
    "how_to": [
        ("How do I export my contacts to a spreadsheet?", 0),
        ("Where can I change the language of the app?", 0),
        ("Is there a way to add a second user to my account?", 0),
        ("Can you explain how the weekly report is calculated?", 0),
        ("How do I download a copy of my last invoice?", 0),
        ("What is the right way to report a bug in the mobile app?", 0),
        ("I would like to know how to set up reminders.", 0),
        ("How can I move my data to a new workspace?", 0),
        ("Where do I find the payment settings?", 0),
        ("Can I change the time zone for the whole team?", 0),
    ],
    "billing": [
        ("My invoice for this month shows the wrong company name.", 0),
        ("I need a refund for the plan I cancelled last week.", 0),
        ("The payment did not go through, can you check?", 0),
        ("I was charged twice for the same month.", 1),
        ("Two withdrawals from my card for one subscription, please fix this.", 1),
        ("Can I switch from monthly to yearly?", 0),
        ("The amount on my card does not match the price on your site.", 0),
        ("Please send the receipt to our accounting address.", 0),
    ],
    "bug": [
        ("The export button gives an error every time.", 0),
        ("The app crashes when I open the calendar.", 0),
        ("The report page is broken on my tablet.", 0),
        ("After the update my notes from last week are gone.", 1),
        ("I saved the form and everything I typed was lost.", 1),
        ("The search does not find contacts that I can see in the list.", 0),
        ("Reminders arrive one hour late since Monday.", 0),
        ("When I press save nothing happens.", 0),
    ],
    "outage": [
        ("The service is down for our whole office.", 1),
        ("Urgent: nobody can log in since this morning.", 1),
        ("Your site is unreachable from all our computers.", 1),
        ("All users here see a blank page, we cannot work.", 1),
        ("Is there an outage? Nothing loads.", 1),
    ],
    "other": [
        ("Thanks, the new version is much better.", 0),
        ("We are a design agency and would love to partner with you.", 0),
        ("Please remove me from your mailing list.", 0),
        ("Do you have open positions for developers?", 0),
        ("Urgent offer: grow your traffic with our service.", 0),
    ],
}

FOLLOW_UPS = ["Any news on this? ", "Following up on my message: ", "Still waiting. ", "Sorry to insist. "]


def keyword_type(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ("down", "outage", "unreachable")):
        return "outage"
    if any(k in t for k in ("invoice", "charge", "refund", "payment")):
        return "billing"
    if any(k in t for k in ("error", "crash", "bug", "broken")):
        return "bug"
    return "how_to"


def keyword_acted(text: str) -> int:
    return int(keyword_type(text) == "outage" or "urgent" in text.lower())


def cautious_acted(text: str) -> int:
    t = text.lower()
    return int(keyword_acted(text) or any(k in t for k in ("twice", "lost", "nobody can", "all users", "cannot work")))


# Version 2 of the rules, written after reading the round-1 mistakes.
# Because it was fitted to round 1, it has to be judged on fresh cases (round 2).
V2_RULES = [
    ("outage", r"\b(down|outage|unreachable)\b|nobody can log in|nothing loads|blank page"),
    ("other", r"\b(thanks|partner|mailing list|positions|offer)\b"),
    ("bug", r"\b(error|crash|crashes|broken|gone|lost|late)\b|nothing happens|does not find"),
    ("billing", r"\b(invoice|charged|refund|payment|receipt|card|subscription|yearly)\b"),
]


def v2_type(text: str) -> str:
    t = text.lower()
    for name, pattern in V2_RULES:
        if re.search(pattern, t):
            return name
    return "how_to"


def v2_acted(text: str) -> int:
    return int(v2_type(text) == "outage" or bool(re.search(r"\b(twice|lost|gone)\b", text.lower())))


def main() -> None:
    rng = random.Random(SEED)
    log, truth = [], {}
    counter = 0
    for thread in range(1, N_THREADS + 1):
        r, acc, label = rng.random(), 0.0, SHARES[-1][0]
        for name, share in SHARES:
            acc += share
            if r < acc:
                label = name
                break
        text, matters = rng.choice(TEMPLATES[label])
        messages = [text]
        if rng.random() < 0.30:
            messages.append(rng.choice(FOLLOW_UPS) + text)
            if rng.random() < 0.25:
                messages.append(rng.choice(FOLLOW_UPS) + text)
        for body in messages:
            counter += 1
            row_id = f"T{counter:04d}"
            log.append(
                {
                    "id": row_id,
                    "thread": f"th{thread:04d}",
                    "text": body,
                    "pred.keyword": keyword_type(body),
                    "acted.keyword": keyword_acted(body),
                    "pred.cautious": keyword_type(body),
                    "acted.cautious": cautious_acted(body),
                }
            )
            truth[row_id] = (label, matters)

    fields = ["id", "thread", "text", "pred.keyword", "acted.keyword", "pred.cautious", "acted.cautious"]
    write_csv(HERE / "production_log.csv", fields, log)

    picked = draw_sample([dict(r) for r in log], n=150, stratify="pred.keyword", min_per_stratum=15, seed=7)
    for r in picked:
        r["label"], r["matters"] = truth[r["id"]]
    write_csv(HERE / "labels.csv", fields + ["weight", "label", "matters"], picked)
    # Round 2: fresh cases, from threads never seen in round 1, simple random sample.
    seen = {r["thread"] for r in picked}
    fresh = [dict(r) for r in log if r["thread"] not in seen]
    round2 = draw_sample(fresh, n=150, stratify=None, min_per_stratum=0, seed=11)
    for r in round2:
        r["pred.keyword_v2"] = v2_type(r["text"])
        r["acted.keyword_v2"] = v2_acted(r["text"])
        r["label"], r["matters"] = truth[r["id"]]
    fields2 = [
        "id",
        "thread",
        "text",
        "pred.keyword",
        "acted.keyword",
        "pred.keyword_v2",
        "acted.keyword_v2",
        "weight",
        "label",
        "matters",
    ]
    write_csv(HERE / "labels_round2.csv", fields2, round2)

    # Sheet for the other tools: the round-2 cases plus a made-up "model" that also returns a
    # confidence, a score for acting, and a second answer to the same question. It has its own
    # random stream, so the two sheets above never change.
    extra = random.Random(SEED + 1)
    classes = [name for name, _ in SHARES]
    tools_rows = []
    for r in round2:
        row = {k: r[k] for k in ("id", "thread", "text", "weight", "label", "matters")}
        row["source"] = "form" if extra.random() < 0.6 else "email"
        right = extra.random() < 0.85
        answer = row["label"] if right else extra.choice([c for c in classes if c != row["label"]])
        row["pred.model"] = answer
        row["conf.model"] = f"{min(0.99, max(0.5, extra.gauss(0.92 if right else 0.86, 0.05))):.2f}"
        score = extra.uniform(0.30, 0.97) if row["matters"] else extra.uniform(0.02, 0.62)
        row["score.model"] = f"{score:.2f}"
        row["acted.model"] = int(score >= 0.5)
        row["repeat.model"] = answer if extra.random() < 0.93 else extra.choice(classes)
        tools_rows.append(row)
    fields3 = [
        "id",
        "thread",
        "source",
        "text",
        "weight",
        "label",
        "matters",
        "pred.model",
        "conf.model",
        "score.model",
        "acted.model",
        "repeat.model",
    ]
    write_csv(HERE / "labels_tools.csv", fields3, tools_rows)

    # A second annotator who disagrees now and then, to try the agreement tool.
    second = [
        {"id": r["id"], "label": r["label"] if extra.random() < 0.9 else extra.choice(classes)} for r in round2[:60]
    ]
    write_csv(HERE / "second_annotator.csv", ["id", "label"], second)

    print(f"production_log.csv: {len(log)} tickets in {N_THREADS} threads")
    print(f"labels.csv: {len(picked)} cases")
    print(f"labels_round2.csv: {len(round2)} cases")
    print(f"labels_tools.csv: {len(tools_rows)} cases; second_annotator.csv: {len(second)} cases")


if __name__ == "__main__":
    main()
