"""Text shared by the command line and the Python API: number formats and the one-page result."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


def pct(x: float | None) -> str:
    return "  n/a" if x is None else f"{100 * x:5.1f}%"


def ci(pair: Sequence[float] | None) -> str:
    return "" if pair is None else f"[{100 * pair[0]:.1f}, {100 * pair[1]:.1f}]"


def result_page(result: dict[str, Any], system: str | None = None) -> str:
    """The one-page result in Markdown. system: the system to report when no expectations name one."""
    s, b = result["sample"], result["baseline"]
    name = result.get("judged_system") or system or next(iter(result["systems"]))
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
        (
            f"- Dumb competitor (`{b['system']}`): **"
            if b.get("system")
            else f"- Dumb competitor (always answers `{b['always_answers']}`): **"
        )
        + f"{100 * b['accuracy']:.1f}%** {ci(b['ci95'])}",
        f"- `{name}`: **{100 * e['accuracy']:.1f}%** {ci(e['ci95'])}",
        f"- Difference: **{100 * e['diff_vs_baseline']:+.1f} points** {ci(e['diff_ci95'])}: "
        + ("the interval is above zero." if e["beats_baseline"] else "the interval includes zero or is below it."),
        "",
        "## 2. The mistakes that cost",
        "",
    ]
    if e["costly"]:
        c = e["costly"]
        lines += [
            f"- Cases that matter in the sample: **{c['cases_that_matter']}**",
            f"- Missed by `{name}`: **{c['missed']}** ({c['definition']})",
            f"- Ids to read one by one: {', '.join(c['missed_ids']) or 'none'}",
        ]
        if c["false_alarms"] is not None:
            lines.append(
                f"- False alarms (acted on a case that did not matter): **{c['false_alarms']}** "
                f"of {c['cases_that_do_not_matter']}"
            )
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
        lines += [
            "No expectations file was given.",
            "",
            "## 4. Decision",
            "",
            "[not decided: no expectations were written]",
        ]
    lines += [
        "",
        "## 5. Limits of this measurement",
        "",
        "- [fill in: who labelled, how many annotators, agreement if measured]",
        "- [fill in: period and source of the sample; what was excluded and why]",
        "- [fill in: what would make you measure again]",
        "",
    ]
    return "\n".join(lines)
