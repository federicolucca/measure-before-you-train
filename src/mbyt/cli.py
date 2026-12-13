"""Command line: mbyt <command>  (or python -m mbyt <command>)"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__, tools
from .adapters.command import add_convert_parser
from .core import (
    SheetError,
    breakdown,
    compare_results,
    draw_sample,
    load_expectations,
    load_sheet,
    lock_expectations,
    measure,
    read_csv,
    write_csv,
)
from .report import add_parser as add_report_parser
from .report import ci, pct, result_page, threshold_curve
from .stats import margin_at

__all__ = ["ci", "main", "pct", "print_result", "result_page"]


def cmd_margin(args: argparse.Namespace) -> int:
    print("How far the true value can be from what you measure (95%, Wilson interval).")
    print(f"{'cases':>6}  {'measured 50%':>13}  {'measured 80%':>13}  {'measured 95%':>13}")
    for n in args.n:
        print(
            f"{n:>6}  {'±' + format(100 * margin_at(n, 0.5), '.1f'):>13}  "
            f"{'±' + format(100 * margin_at(n, 0.8), '.1f'):>13}  {'±' + format(100 * margin_at(n, 0.95), '.1f'):>13}"
        )
    print("Points, not per cent of the value. Two systems closer than this are not shown to differ.")
    return 0


def cmd_sample(args: argparse.Namespace) -> int:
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


def cmd_lock(args: argparse.Namespace) -> int:
    lock = lock_expectations(args.expectations)
    print(f"Locked {lock['file']} at {lock['locked_at_utc']} (sha256 {lock['sha256'][:12]}...).")
    print("Commit both files now, before you open the results. The commit is your proof of the date.")
    return 0


def print_result(result: dict[str, Any]) -> None:
    s = result["sample"]
    print(
        f"Sample: {s['cases']} cases in {s['groups']} groups, fingerprint {s['fingerprint']}"
        + (" (weighted)" if s["weighted"] else "")
    )
    shown = list(s["classes"].items())
    line = ", ".join(f"{k} {100 * v:.0f}%" for k, v in shown[:8])
    print("Classes: " + line + (f", and {len(shown) - 8} more (most common first)" if len(shown) > 8 else ""))
    print()
    b = result["baseline"]
    print(
        f"{'system':<22} {'accuracy':>8}  {'95% interval':<15} {'vs dumb':>8}  {'95% interval':<15} "
        f"{'missed that matter':<20} {'false alarms'}"
    )
    dumb_name = f"dumb: {b['system']}" if b.get("system") else f"dumb: always {b['always_answers']}"
    print(f"{dumb_name:<22} {pct(b['accuracy']):>8}  {ci(b['ci95']):<15}")
    for name, e in result["systems"].items():
        costly = ""
        if e["costly"]:
            c = e["costly"]
            costly = f"{str(c['missed']) + ' of ' + str(c['cases_that_matter']):<20} "
            if c["false_alarms"] is not None:
                costly += f"{c['false_alarms']} of {c['cases_that_do_not_matter']}"
        print(
            f"{name:<22} {pct(e['accuracy']):>8}  {ci(e['ci95']):<15} "
            f"{100 * e['diff_vs_baseline']:+7.1f}  {ci(e['diff_ci95']):<15} {costly}"
        )
    if "expectations" in result:
        print()
        p = result["preregistration"]
        print(
            f"Expectations for '{result['judged_system']}': "
            + (f"locked at {p['locked_at_utc']}, {p['note']}." if p["locked"] else f"NOT PRE-REGISTERED ({p['note']}).")
        )
        for x in result["expectations"]:
            print(f"  {x['id'] or '-':<4} {x['expected']:<32} observed {x['observed']}: {x['verdict']}")
        print()
        print(f"DECISION: {result['decision']['outcome']}")
        print(f"  {result['decision']['reason']}")


def print_breakdown(column: str, rows: list[dict[str, Any]], vs: str | None = None) -> None:
    print()
    print(f"By {column}: accuracy of each system inside each value, 95% intervals (groups resampled).")
    print(
        f"{column:<18} {'cases':>5}  {'system':<22} {'accuracy':>8}  {'95% interval':<15} {'vs dumb':>8}  {'95% interval':<15}"
    )
    for g in rows:
        b = g["baseline"]
        print(f"{g['group']:<18} {g['cases']:>5}  {b['name']:<22} {pct(b['accuracy']):>8}  {ci(b['ci95']):<15}")
        for name, e in g["systems"].items():
            if name == vs:
                continue
            print(
                f"{'':<18} {'':>5}  {name:<22} {pct(e['accuracy']):>8}  {ci(e['ci95']):<15} "
                f"{100 * e['diff_vs_baseline']:+7.1f}  {ci(e['diff_ci95']):<15}"
            )


def results_json(result: dict[str, Any]) -> str:
    """The text written by measure -o (and printed by --format json)."""
    return json.dumps(result, indent=2) + "\n"


def cmd_measure(args: argparse.Namespace) -> int:
    sheet = load_sheet(args.sheet)
    expectations = prereg = None
    if args.expect:
        expectations, prereg = load_expectations(args.expect)
    result = measure(sheet, expectations, prereg, n_boot=args.resamples, seed=args.seed, vs=args.vs)
    text = args.format == "text"
    if text:
        print_result(result)
    if args.by:
        rows = breakdown(sheet, args.by, n_boot=args.resamples, seed=args.seed, vs=args.vs)
        result["by_" + args.by] = rows
        if text:
            print_breakdown(args.by, rows, args.vs)
    if args.format == "json":
        sys.stdout.write(results_json(result))
    elif args.format == "markdown":
        sys.stdout.write(result_page(result))
    # With --format json or markdown, stdout carries only the document: notes go to stderr.
    notes = sys.stdout if text else sys.stderr
    if args.out:
        Path(args.out).write_text(results_json(result), encoding="utf-8")
        print(f"\nResults written to {args.out}" if text else f"Results written to {args.out}", file=notes)
    if args.page:
        Path(args.page).write_text(result_page(result), encoding="utf-8")
        print(f"One-page result written to {args.page}", file=notes)
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    old = json.loads(Path(args.old).read_text(encoding="utf-8"))
    new = json.loads(Path(args.new).read_text(encoding="utf-8"))
    c = compare_results(old, new)
    if not c["same_sample"]:
        print(
            "WARNING: the two results were measured on different labelled samples "
            f"({c['fingerprint_before']} vs {c['fingerprint_after']})."
        )
        print(
            "A change in the numbers can come from the sample, not from the system. Measure both on the same sheet.\n"
        )
    print(f"{'system':<22} {'accuracy before':>16} {'after':>8} {'missed before':>14} {'after':>6}")
    for name, s in c["systems"].items():
        oc, nc = s["missed_before"], s["missed_after"]
        print(
            f"{name:<22} {pct(s['accuracy_before']):>16} {pct(s['accuracy_after']):>8} "
            f"{'n/a' if oc is None else oc:>14} {'n/a' if nc is None else nc:>6}"
        )
    if c["decision_before"] is not None:
        print(f"\nDecision before: {c['decision_before']}\nDecision after:  {c['decision_after']}")
    return 0 if c["same_sample"] else 2


def cmd_agree(args: argparse.Namespace) -> int:
    files = [args.first, args.second, *args.more]
    raters: dict[str, dict[str, str]] = {}
    for path in files:
        _, rows = read_csv(path)
        name = Path(path).stem
        if name in raters:
            name = str(path)
        raters[name] = {r["id"]: (r.get(args.column) or "").strip() for r in rows}
    result = tools.agree(raters, seed=args.seed)
    print(f"{result['cases_labelled_by_all']} cases labelled by all {len(raters)} annotators (column '{args.column}').")
    for p in result["pairs"]:
        print(
            f"  {p['a']} vs {p['b']}: same label on {p['same_label']} ({100 * p['same_label_rate']:.1f}%). "
            f"Cohen's kappa: {p['kappa']:.2f} [{p['ci95'][0]:.2f}, {p['ci95'][1]:.2f}]"
        )
    if "fleiss_kappa" in result:
        f = result["fleiss_ci95"]
        print(f"  All together, Fleiss' kappa: {result['fleiss_kappa']:.2f} [{f[0]:.2f}, {f[1]:.2f}]")
    print(f"  Cases with at least one disagreement: {len(result['disagreements'])}")
    if args.disagreements and result["disagreements"]:
        write_csv(args.disagreements, ["id", *raters], result["disagreements"])
        print(f"  Written to {args.disagreements}: read them together and fix the rules, not the labels one by one.")
    return 0


def cmd_dumb(args: argparse.Namespace) -> int:
    fields, rows = read_csv(args.sheet)
    added = tools.add_dumb(fields, rows, key=args.key, seed=args.seed)
    write_csv(args.out, fields, rows)
    print(f"Added to {args.out}: " + ", ".join(f"pred.{n}" for n in added))
    if not args.key:
        print(
            "Tip: --key <column> adds a competitor that repeats the last right answer for the same sender, customer or source."
        )
    print(f"Now run: python -m mbyt measure {args.out}")
    return 0


def cmd_baseline(args: argparse.Namespace) -> int:
    from . import learn

    fields, rows = read_csv(args.sheet)
    info = learn.add_baseline(fields, rows, text_col=args.text, name=args.name, seed=args.seed)
    write_csv(args.out, fields, rows)
    print(f"Added to {args.out}: " + ", ".join(info["columns"]))
    print(f"Each answer comes from a model trained on the other {info['folds'] - 1} folds; groups are never split.")
    print(f"Now run: python -m mbyt measure {args.out}")
    return 0


def cmd_curve(args: argparse.Namespace) -> int:
    from . import learn

    fields, rows = read_csv(args.sheet)
    result = learn.curve(
        fields, rows, text_col=args.text, sizes=args.sizes or None, repeats=args.repeats, seed=args.seed
    )
    print(
        f"TF-IDF + logistic regression, {result['repeats']} random splits by group, "
        f"{100 * result['test_share']:.0f}% of the groups held out each time."
    )
    print(f"{'labels':>7} {'accuracy':>9} {'lowest':>8} {'highest':>8} {'floor':>7}")
    for p in result["points"]:
        print(
            f"{p['labels']:>7} {pct(p['accuracy']):>9} {pct(p['lowest']):>8} {pct(p['highest']):>8} {pct(p['floor']):>7}"
        )
    print(
        "Floor: always the most common label of the training cases. When the curve stops rising, more labels of the same kind buy little."
    )
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


def cmd_threshold(args: argparse.Namespace) -> int:
    fields, rows = read_csv(args.sheet)
    r = tools.threshold(
        fields, rows, args.system, cost_miss=args.cost_miss, cost_alarm=args.cost_alarm, k=args.folds, seed=args.seed
    )
    print(f"System '{r['system']}', {r['cases']} cases, {r['cases_that_matter']} that matter. Cost: {r['cost_rule']}.")
    print(f"{'':<28} {'missed':>7} {'false alarms':>13} {'cost':>7}")
    for label, key in (("acts at score >= 0.5", "at_0.5"), ("threshold chosen for the cost", "cost_chosen")):
        v = r[key]
        print(f"{label:<28} {v['missed']:>7} {v['false_alarms']:>13} {v['cost']:>7g}")
    print(
        f"Thresholds chosen in the {r['folds']} folds: {', '.join(str(t) for t in r['thresholds_per_fold'])}. "
        f"On all cases: {r['threshold_on_all_cases']}."
    )
    print(
        "Each case is judged by a threshold chosen without it. If the folds disagree a lot, you have too few cases that matter."
    )
    if args.json:
        out = {k: v for k, v in r.items() if k != "acted"}
        out["curve"] = threshold_curve(fields, rows, args.system, args.cost_miss, args.cost_alarm)
        _write_json(args.json, out)
    if args.out:
        col = f"acted.{args.system}_t"
        for row, acted in zip(rows, r["acted"]):
            row[col] = acted
            row[f"pred.{args.system}_t"] = row.get(f"pred.{args.system}", "")
        for extra in (f"pred.{args.system}_t", col):
            if extra not in fields:
                fields.append(extra)
        write_csv(args.out, fields, rows)
        print(f"Written {args.out} with system '{args.system}_t' (same answers, cost-chosen actions).")
    return 0


def cmd_calibration(args: argparse.Namespace) -> int:
    fields, rows = read_csv(args.sheet)
    r = tools.calibration(fields, rows, args.system, bins=args.bins)
    print(
        f"System '{r['system']}', {r['cases']} cases. Accuracy {pct(r['accuracy']).strip()}, mean confidence {pct(r['mean_confidence']).strip()}."
    )
    print(f"{'confidence':<14} {'cases':>6} {'says':>7} {'is right':>9}")
    for b in r["bins"]:
        print(
            f"{b['from']:.1f} to {b['to']:.1f}     {b['cases']:>6} {pct(b['mean_confidence']):>7} {pct(b['accuracy']):>9}"
        )
    print(f"Expected calibration error: {100 * r['ece']:.1f} points.")
    print(
        f"Mean confidence when right: {pct(r['mean_confidence_when_right']).strip()}; when wrong: {pct(r['mean_confidence_when_wrong']).strip()}."
    )
    print("If the two are close, the confidence cannot be used to decide when to hand a case to a person.")
    _write_json(args.json, r)
    return 0


def cmd_stability(args: argparse.Namespace) -> int:
    fields, rows = read_csv(args.sheet)
    if args.runs:
        r = tools.stability_runs(fields, rows, args.runs)
        print(f"{len(r['runs'])} runs of the same system on {r['cases']} cases.")
        for name, a in zip(r["runs"], r["accuracy_per_run"]):
            print(f"  {name:<22} accuracy {pct(a)}")
        print(
            f"Accuracy: mean {pct(r['accuracy_mean']).strip()}, lowest {pct(r['accuracy_lowest']).strip()}, "
            f"highest {pct(r['accuracy_highest']).strip()}."
        )
        print(
            f"Same answer in every run on {r['same_answer_in_every_run']} cases "
            f"({pct(r['same_answer_rate']).strip()}) {ci(r['ci95'])}."
        )
        print(f"Right in every run: {r['right_every_time']} cases; right in at least one: {r['right_at_least_once']}.")
        print("Report every run, not the best one. The spread between runs is the noise a version change must beat.")
        _write_json(args.json, r)
        return 0
    if not args.system:
        raise SheetError("give --system (answers in pred.<system> and repeat.<system>) or --runs")
    r = tools.stability(fields, rows, args.system)
    print(
        f"System '{r['system']}', {r['cases_asked_twice']} cases asked twice. Same answer on {r['same_answer']} "
        f"({pct(r['same_answer_rate']).strip()}) {ci(r['ci95'])}."
    )
    print(
        f"Accuracy of the first answers {pct(r['accuracy_first']).strip()}, of the second {pct(r['accuracy_second']).strip()}."
    )
    print(f"Changed: {', '.join(r['changed_ids'][:20]) or 'none'}" + (" ..." if len(r["changed_ids"]) > 20 else ""))
    print(
        "A difference between two versions smaller than the share of answers that change by themselves is not a difference."
    )
    _write_json(args.json, r)
    return 0


def cmd_passall(args: argparse.Namespace) -> int:
    sheet = load_sheet(args.sheet)
    blocking = [x.strip() for x in args.blocking.split(",") if x.strip()] if args.blocking else None
    r = tools.passall(sheet, vs=args.vs, field=args.field, blocking=blocking, n_boot=args.resamples, seed=args.seed)
    scope = f", only the checks {', '.join(r['blocking'])}" if r["blocking"] else ""
    print(
        f"Pass-all rate: a group passes only if every one of its rows is right. "
        f"{r['groups']} groups, {r['rows']} rows{scope}."
    )
    print(
        f"{'system':<22} {'passing':>8} {'pass-all':>9}  {'95% interval':<15} {'vs ' + r['competitor']:>14}  {'95% interval':<15}"
    )
    for name, e in r["systems"].items():
        diff = (
            "" if "diff_vs_competitor" not in e else f"{100 * e['diff_vs_competitor']:+14.1f}  {ci(e['diff_ci95']):<15}"
        )
        print(f"{name:<22} {e['groups_passing']:>8} {pct(e['pass_all_rate']):>9}  {ci(e['ci95']):<15} {diff}")
    for name, e in r["systems"].items():
        if e.get("groups_failing_on"):
            parts = [f"{k} {v['groups']} ({v['only_this_check']} only this)" for k, v in e["groups_failing_on"].items()]
            print(f"  {name} fails on: " + ", ".join(parts))
    print(
        "Drill down with: python -m mbyt measure <sheet> --by field. Groups failing 'only this' are the ones a fix there would turn."
    )
    if args.out:
        Path(args.out).write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8")
        print(f"Written to {args.out}")
    return 0


def cmd_judge(args: argparse.Namespace) -> int:
    fields, rows = read_csv(args.sheet)
    apply_rows = read_csv(args.apply)[1] if args.apply else None
    r = tools.judge(
        fields,
        rows,
        args.system,
        fail=args.fail,
        test_share=args.test_share,
        seed=args.seed,
        n_boot=args.resamples,
        apply_rows=apply_rows,
    )
    print(f"Judge '{r['judge']}', failure = '{r['failure_value']}'. Split: {r['split']}.")
    print(
        f"{'part':<6} {'cases':>6} {'failures':>9} {'caught':>7} {'TPR':>7}  {'95% interval':<15} "
        f"{'good':>5} {'false alarms':>13} {'TNR':>7}  {'95% interval':<15}"
    )
    for part in ("dev", "test"):
        t = r[part]
        if not t:
            continue
        print(
            f"{part:<6} {t['cases']:>6} {t['failures']:>9} {t['caught']:>7} {pct(t['tpr']):>7}  {ci(t['tpr_ci95']):<15} "
            f"{t['good']:>5} {t['false_alarms']:>13} {pct(t['tnr']):>7}  {ci(t['tnr_ci95']):<15}"
        )
    print(
        "TPR: share of the failures the judge catches. TNR: share of the good cases it lets pass. "
        "Only the test line counts: the dev cases have shaped the judge."
    )
    if "applied" in r:
        a = r["applied"]
        print(
            f"\nOn {a['cases']} cases without human labels the judge reports {a['judged_failures']} failures: "
            f"{pct(a['observed_rate']).strip()} {ci(a['observed_ci95'])}."
        )
        if a["corrected_rate"] is None:
            print("The rate cannot be corrected: TPR + TNR - 1 is not above zero.")
        else:
            print(f"Corrected with the test TPR and TNR: {pct(a['corrected_rate']).strip()} {ci(a['corrected_ci95'])}.")
            print(
                "corrected = (observed + TNR - 1) / (TPR + TNR - 1). The interval resamples the test cases and the judged cases."
            )
    for w in r["warnings"]:
        print("WARNING: " + w)
    if args.out:
        Path(args.out).write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8")
        print(f"Written to {args.out}")
    return 0


def cmd_transitions(args: argparse.Namespace) -> int:
    fields, rows = read_csv(args.sheet)
    states = [s.strip() for s in args.states.split(",") if s.strip()] if args.states else None
    r = tools.transitions(fields, rows, states=states, last_col=args.last, first_col=args.first)
    print(f"{r['cases']} cases: {r['succeeded']} succeeded end to end, {r['failed']} failed.")
    print("Rows: last state that succeeded. Columns: state where the first failure appears.")
    width = max([len(s) for s in r["rows_last_ok"] + r["columns_first_fail"]] + [10]) + 1
    print(f"{'':<{width}}" + "".join(f"{s:>{width}}" for s in r["columns_first_fail"]) + f"{'total':>{width}}")
    for s, line, total in zip(r["rows_last_ok"], r["matrix"], r["row_totals"]):
        print(f"{s:<{width}}" + "".join(f"{(str(v) if v else '.'):>{width}}" for v in line) + f"{total:>{width}}")
    print(f"{'total':<{width}}" + "".join(f"{v:>{width}}" for v in r["column_totals"]) + f"{r['failed']:>{width}}")
    print("Hottest cells, read these cases first:")
    for h in r["hottest"]:
        print(
            f"  {h['last_ok']} -> {h['first_fail']}: {h['cases']} ({', '.join(h['ids'])}{' ...' if h['cases'] > 10 else ''})"
        )
    if args.out:
        out_rows = [
            {"last_ok": s, **{c: v for c, v in zip(r["columns_first_fail"], line)}, "total": t}
            for s, line, t in zip(r["rows_last_ok"], r["matrix"], r["row_totals"])
        ]
        write_csv(args.out, ["last_ok", *r["columns_first_fail"], "total"], out_rows)
        print(f"Matrix written to {args.out}")
    _write_json(args.json, r)
    return 0


def _write_json(path: str | None, data: Any) -> None:
    """--json for the tools that write a CSV or nothing (read by 'mbyt report --with')."""
    if path:
        Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"JSON written to {path}")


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
    p.add_argument(
        "--by",
        metavar="COLUMN",
        help="also print accuracy and interval inside each value of this column (for example field)",
    )
    p.add_argument(
        "--vs", metavar="SYSTEM", help="use this system as the dumb competitor instead of always the most common label"
    )
    p.add_argument("--resamples", type=int, default=2000)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument(
        "--format",
        choices=["text", "markdown", "json"],
        default="text",
        help="what to print: the table (text, default), the one-page result (markdown) or the results JSON (json)",
    )
    p.set_defaults(fn=cmd_measure)

    p = sub.add_parser("compare", help="compare two results measured on the same sample")
    p.add_argument("old")
    p.add_argument("new")
    p.set_defaults(fn=cmd_compare)

    for alias in ("agree", "kappa"):
        p = sub.add_parser(alias, help="agreement between two or more annotators")
        p.add_argument("first")
        p.add_argument("second")
        p.add_argument("more", nargs="*")
        p.add_argument("--column", default="label")
        p.add_argument("--disagreements", help="write the cases with a disagreement to this CSV")
        p.add_argument("--seed", type=int, default=0)
        p.set_defaults(fn=cmd_agree)

    p = sub.add_parser("dumb", help="add competitors that do not read the input")
    p.add_argument("sheet")
    p.add_argument("--key", help="column for the memory competitor (sender, customer, source)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--out", required=True)
    p.set_defaults(fn=cmd_dumb)

    p = sub.add_parser("baseline", help="add a TF-IDF + logistic regression competitor (needs scikit-learn)")
    p.add_argument("sheet")
    p.add_argument("--text", default="text", help="column with what the agent saw")
    p.add_argument("--name", default="tfidf_lr")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--out", required=True)
    p.set_defaults(fn=cmd_baseline)

    p = sub.add_parser("curve", help="how many labels are enough (needs scikit-learn)")
    p.add_argument("sheet")
    p.add_argument("--text", default="text")
    p.add_argument("--sizes", nargs="*", type=int)
    p.add_argument("--repeats", type=int, default=10)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--out", help="write the points as JSON")
    p.set_defaults(fn=cmd_curve)

    p = sub.add_parser("threshold", help="choose when to act for a written cost")
    p.add_argument("sheet")
    p.add_argument("--system", required=True)
    p.add_argument("--cost-miss", type=float, default=10.0, help="price of a missed case that matters")
    p.add_argument("--cost-alarm", type=float, default=1.0, help="price of acting on a case that did not matter")
    p.add_argument("--folds", type=int, default=5)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--out", help="write the sheet with the cost-chosen actions as a new system")
    p.add_argument("--json", metavar="JSON", help="write the result and the curve over all thresholds as JSON")
    p.set_defaults(fn=cmd_threshold)

    p = sub.add_parser("calibration", help="does the confidence say anything")
    p.add_argument("sheet")
    p.add_argument("--system", required=True)
    p.add_argument("--bins", type=int, default=10)
    p.add_argument("-o", "--json", metavar="JSON", help="write the result as JSON")
    p.set_defaults(fn=cmd_calibration)

    p = sub.add_parser("stability", help="same question twice (or k times), same answer")
    p.add_argument("sheet")
    p.add_argument("--system", help="answers in pred.<system> and repeat.<system>")
    p.add_argument("--runs", nargs="+", metavar="RUN", help="k runs of the same system, one pred.<run> column each")
    p.add_argument("-o", "--json", metavar="JSON", help="write the result as JSON")
    p.set_defaults(fn=cmd_stability)

    p = sub.add_parser("passall", help="a group passes only if every row (every check) is right")
    p.add_argument("sheet")
    p.add_argument(
        "--vs", metavar="SYSTEM", help="the competitor (a rule on the sheet); default: always the most common label"
    )
    p.add_argument("--field", metavar="COLUMN", help="column that names the check (default: 'field' if present)")
    p.add_argument(
        "--blocking", metavar="A,B", help="only these checks: the pass-all rate of the ones that block a release"
    )
    p.add_argument("--resamples", type=int, default=2000)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--out", help="write the result as JSON")
    p.set_defaults(fn=cmd_passall)

    p = sub.add_parser("judge", help="check a judge against human labels (TPR, TNR) and correct the rate it reports")
    p.add_argument("sheet", help="labelled cases: label (human verdict) and pred.<judge>")
    p.add_argument("--system", required=True, help="the judge's column, pred.<system>")
    p.add_argument("--fail", default="fail", help="the value that means a failure (default: fail)")
    p.add_argument("--test-share", type=float, default=0.5, help="share of the groups kept for the test (default 0.5)")
    p.add_argument("--apply", metavar="CSV", help="cases judged without human labels: correct their failure rate")
    p.add_argument("--resamples", type=int, default=2000)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--out", help="write the result as JSON")
    p.set_defaults(fn=cmd_judge)

    p = sub.add_parser("transitions", help="where the first failure appears, for an agent that works in steps")
    p.add_argument("sheet")
    p.add_argument("--states", help="the states in order, comma separated (default: order of appearance)")
    p.add_argument("--last", default="last_ok", help="column with the last state that succeeded")
    p.add_argument("--first", default="first_fail", help="column with the state of the first failure (empty = success)")
    p.add_argument("-o", "--out", help="write the matrix as CSV")
    p.add_argument("--json", metavar="JSON", help="write the result as JSON")
    p.set_defaults(fn=cmd_transitions)

    # ---- report (kept in report.py; this one call registers it)
    add_report_parser(sub)
    # convert: adapters for other eval tools (all of it lives in src/mbyt/adapters/)
    add_convert_parser(sub)

    args = parser.parse_args(argv)
    try:
        code: int = args.fn(args)
        return code
    except (SheetError, FileNotFoundError, json.JSONDecodeError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
