"""Command line: python -m mbyt <command>"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import (SheetError, draw_sample, load_expectations, load_sheet, lock_expectations,
                   measure, read_csv, write_csv)
from .stats import cohen_kappa, margin_at


def pct(x) -> str:
    return "  n/a" if x is None else f"{100 * x:5.1f}%"


def ci(pair) -> str:
    return "" if pair is None else f"[{100 * pair[0]:.1f}, {100 * pair[1]:.1f}]"


def cmd_margin(args) -> int:
    print("How far the true value can be from what you measure (95%, Wilson interval).")
    print(f"{'cases':>6}  {'measured 50%':>13}  {'measured 80%':>13}  {'measured 95%':>13}")
    for n in args.n:
        print(f"{n:>6}  {'±' + format(100 * margin_at(n, 0.5), '.1f'):>13}  "
              f"{'±' + format(100 * margin_at(n, 0.8), '.1f'):>13}  {'±' + format(100 * margin_at(n, 0.95), '.1f'):>13}")
    print("Points, not per cent of the value. Two systems closer than this are not shown to differ.")
    return 0


def cmd_sample(args) -> int:
    fields, rows = read_csv(args.log)
    if "id" not in fields:
        raise SheetError(f"{args.log}: missing required column 'id'")
    if args.stratify and args.stratify not in fields:
        raise SheetError(f"{args.log}: no column '{args.stratify}' to stratify by")
    picked = draw_sample(rows, args.n, args.stratify, args.min_per_stratum, args.seed)
    out_fields = list(fields)
    for extra in ("weight", "label", "matters"):
        if extra not in out_fields:
            out_fields.append(extra)
    for r in picked:
        r.setdefault("label", "")
        r.setdefault("matters", "")
    write_csv(args.out, out_fields, picked)
    print(f"{len(picked)} cases out of {len(rows)} written to {args.out} (seed {args.seed}).")
    print("Fill in 'label' and 'matters' by hand. Do not look at the pred.* columns while you do it.")
    return 0


def cmd_lock(args) -> int:
    lock = lock_expectations(args.expectations)
    print(f"Locked {lock['file']} at {lock['locked_at_utc']} (sha256 {lock['sha256'][:12]}...).")
    print("Commit both files now, before you open the results. The commit is your proof of the date.")
    return 0


def print_result(result: dict) -> None:
    s = result["sample"]
    print(f"Sample: {s['cases']} cases in {s['groups']} groups, fingerprint {s['fingerprint']}"
          + (" (weighted)" if s["weighted"] else ""))
    print("Classes: " + ", ".join(f"{k} {100 * v:.0f}%" for k, v in s["classes"].items()))
    print()
    b = result["baseline"]
    print(f"{'system':<22} {'accuracy':>8}  {'95% interval':<15} {'vs dumb':>8}  {'95% interval':<15} "
          f"{'missed that matter':<20} {'false alarms'}")
    print(f"{'dumb: always ' + b['always_answers']:<22} {pct(b['accuracy']):>8}  {ci(b['ci95']):<15}")
    for name, e in result["systems"].items():
        costly = ""
        if e["costly"]:
            c = e["costly"]
            costly = f"{str(c['missed']) + ' of ' + str(c['cases_that_matter']):<20} "
            if c["false_alarms"] is not None:
                costly += f"{c['false_alarms']} of {c['cases_that_do_not_matter']}"
        print(f"{name:<22} {pct(e['accuracy']):>8}  {ci(e['ci95']):<15} "
              f"{100 * e['diff_vs_baseline']:+7.1f}  {ci(e['diff_ci95']):<15} {costly}")
    if "expectations" in result:
        print()
        p = result["preregistration"]
        print(f"Expectations for '{result['judged_system']}': "
              + (f"locked at {p['locked_at_utc']}, {p['note']}." if p["locked"] else f"NOT PRE-REGISTERED ({p['note']})."))
        for x in result["expectations"]:
            print(f"  {x['id'] or '-':<4} {x['expected']:<32} observed {x['observed']}: {x['verdict']}")
        print()
        print(f"DECISION: {result['decision']['outcome']}")
        print(f"  {result['decision']['reason']}")


def cmd_measure(args) -> int:
    sheet = load_sheet(args.sheet)
    expectations = prereg = None
    if args.expect:
        expectations, prereg = load_expectations(args.expect)
    result = measure(sheet, expectations, prereg, n_boot=args.resamples, seed=args.seed)
    print_result(result)
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"\nResults written to {args.out}")
    if args.page:
        Path(args.page).write_text(result_page(result), encoding="utf-8")
        print(f"One-page result written to {args.page}")
    return 0


def result_page(result: dict) -> str:
    s, b = result["sample"], result["baseline"]
    name = result.get("judged_system") or next(iter(result["systems"]))
    e = result["systems"][name]
    lines = [
        "# Agent evaluation: one-page result",
        "",
        "| | |",
        "|---|---|",
        "| Agent and task | [fill in: one sentence] |",
        f"| System judged | `{name}` |",
        f"| Sample | {s['cases']} cases in {s['groups']} groups, labelled by hand (fingerprint `{s['fingerprint']}`) |",
        f"| Measured on | {result['measured_at_utc'][:10]} with kit {result['kit_version']} |",
        "",
        "## 1. Does it beat a competitor that reads nothing?",
        "",
        f"- Dumb competitor (always answers `{b['always_answers']}`): **{100 * b['accuracy']:.1f}%** {ci(b['ci95'])}",
        f"- `{name}`: **{100 * e['accuracy']:.1f}%** {ci(e['ci95'])}",
        f"- Difference: **{100 * e['diff_vs_baseline']:+.1f} points** {ci(e['diff_ci95'])}: "
        + ("the interval is above zero." if e["beats_baseline"] else "the interval includes zero or is below it."),
        "",
        "## 2. The mistakes that cost",
        "",
    ]
    if e["costly"]:
        c = e["costly"]
        lines += [f"- Cases that matter in the sample: **{c['cases_that_matter']}**",
                  f"- Missed by `{name}`: **{c['missed']}** ({c['definition']})",
                  f"- Ids to read one by one: {', '.join(c['missed_ids']) or 'none'}"]
        if c["false_alarms"] is not None:
            lines.append(f"- False alarms (acted on a case that did not matter): **{c['false_alarms']}** "
                         f"of {c['cases_that_do_not_matter']}")
    else:
        lines += ["- Not measured: the sheet has no `matters` column."]
    lines += ["", "## 3. What was expected, written before looking", ""]
    if "expectations" in result:
        p = result["preregistration"]
        lines.append(f"Locked: {'yes, ' + p['locked_at_utc'] if p['locked'] else 'no (' + p['note'] + ')'}")
        lines += ["", "| Expected | Observed | Verdict |", "|---|---|---|"]
        for x in result["expectations"]:
            lines.append(f"| {x['expected']} | {x['observed']} | {x['verdict']} |")
        lines += ["", "## 4. Decision", "", f"**{result['decision']['outcome']}**", "", result["decision"]["reason"]]
    else:
        lines += ["No expectations file was given.", "", "## 4. Decision", "", "[not decided: no expectations were written]"]
    lines += ["", "## 5. Limits of this measurement", "",
              "- [fill in: who labelled, how many annotators, agreement if measured]",
              "- [fill in: period and source of the sample; what was excluded and why]",
              "- [fill in: what would make you measure again]", ""]
    return "\n".join(lines)


def cmd_compare(args) -> int:
    old = json.loads(Path(args.old).read_text(encoding="utf-8"))
    new = json.loads(Path(args.new).read_text(encoding="utf-8"))
    same = old["sample"]["fingerprint"] == new["sample"]["fingerprint"]
    if not same:
        print("WARNING: the two results were measured on different labelled samples "
              f"({old['sample']['fingerprint']} vs {new['sample']['fingerprint']}).")
        print("A change in the numbers can come from the sample, not from the system. Measure both on the same sheet.\n")
    print(f"{'system':<22} {'accuracy before':>16} {'after':>8} {'missed before':>14} {'after':>6}")
    for name in sorted(set(old["systems"]) | set(new["systems"])):
        o, n = old["systems"].get(name), new["systems"].get(name)
        oc = o["costly"]["missed"] if o and o["costly"] else None
        nc = n["costly"]["missed"] if n and n["costly"] else None
        print(f"{name:<22} {pct(o['accuracy'] if o else None):>16} {pct(n['accuracy'] if n else None):>8} "
              f"{'n/a' if oc is None else oc:>14} {'n/a' if nc is None else nc:>6}")
    if "decision" in old and "decision" in new:
        print(f"\nDecision before: {old['decision']['outcome']}\nDecision after:  {new['decision']['outcome']}")
    return 0 if same else 2


def cmd_kappa(args) -> int:
    _, a = read_csv(args.first)
    _, b = read_csv(args.second)
    by_id = {r["id"]: (r.get(args.column) or "").strip() for r in b}
    pairs = [((r.get(args.column) or "").strip(), by_id[r["id"]]) for r in a if r["id"] in by_id]
    pairs = [(x, y) for x, y in pairs if x and y]
    if not pairs:
        raise SheetError("no cases labelled by both annotators")
    k = cohen_kappa([x for x, _ in pairs], [y for _, y in pairs])
    agree = sum(1 for x, y in pairs if x == y)
    print(f"{len(pairs)} cases labelled by both. Same label on {agree} ({100 * agree / len(pairs):.1f}%). Cohen's kappa: {k:.2f}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mbyt", description="Measure an AI agent on your own data.")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("margin", help="how precise a measurement on n cases can be")
    p.add_argument("n", nargs="*", type=int, default=[50, 100, 150, 200, 400])
    p.set_defaults(fn=cmd_margin)

    p = sub.add_parser("sample", help="draw the cases to label from a production log")
    p.add_argument("log")
    p.add_argument("-n", type=int, default=150)
    p.add_argument("--stratify", help="column to guarantee a minimum of cases for (weights are added)")
    p.add_argument("--min-per-stratum", type=int, default=10)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--out", default="to_label.csv")
    p.set_defaults(fn=cmd_sample)

    p = sub.add_parser("lock", help="freeze the expectations before looking at results")
    p.add_argument("expectations")
    p.set_defaults(fn=cmd_lock)

    p = sub.add_parser("measure", help="baseline, accuracy, mistakes that cost, decision")
    p.add_argument("sheet")
    p.add_argument("--expect", help="expectations file (JSON)")
    p.add_argument("-o", "--out", help="write results as JSON")
    p.add_argument("--page", help="write the one-page result (Markdown)")
    p.add_argument("--resamples", type=int, default=2000)
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(fn=cmd_measure)

    p = sub.add_parser("compare", help="compare two results measured on the same sample")
    p.add_argument("old")
    p.add_argument("new")
    p.set_defaults(fn=cmd_compare)

    p = sub.add_parser("kappa", help="agreement between two annotators")
    p.add_argument("first")
    p.add_argument("second")
    p.add_argument("--column", default="label")
    p.set_defaults(fn=cmd_kappa)

    args = parser.parse_args(argv)
    try:
        return args.fn(args)
    except (SheetError, FileNotFoundError, json.JSONDecodeError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
