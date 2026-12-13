"""What the kit writes for people: number formats, the one-page result, and `mbyt report`.

The first part (pct, ci, result_page) is shared by the command line and the Python API.

The rest is `mbyt report`: one self-contained page from results.json, for people who will not read the JSON.

    mbyt report results.json [-o report.html] [--pdf [report.pdf]] [--paper a4|letter]
                [--card card.png] [--sheet labels.csv] [--with tool.json ...]
                [--expect expectations.json] [--title "Agent and task"]

The HTML needs nothing beyond the standard library: inline CSS and inline SVG, no script, no embedded
font, no image and no request to any server, so it opens offline and can be mailed as one file. Type uses
system font stacks: serif body, sans headings and labels, DejaVu Sans Mono for code (the brand's
Crimson Text and Gillius ADF No2 are named first and used only where installed).
The PDF needs WeasyPrint and the PNG card needs CairoSVG (Pillow is a plainer fallback):
both come with the optional extra, pip install "measure-before-you-train[report]".
A card ending in .svg needs nothing.

Every number on the page is read from the input files. The only numbers the report computes are
the axis ticks, the confusion counts (from --sheet) and counts of classes; they are recorded in
Report.derived, and the tests check that nothing else appears.

Palette: the brand kit's seven colours and no other (mbyt/_brand.py). WCAG 2.1 contrast ratios,
computed with the relative-luminance formula:
    Ink   #12324A on Cream #F6F1E4  11.78:1   body text, headings, values              AA, AAA
    Grey  #6d6a60 on Cream           4.80:1   captions, small labels, axis ticks       AA
    Blue  #2456C8 on Cream           5.75:1   the judged system, tags, links           AA
    Cream on Ink                    11.78:1   the decision pill (page and card)        AA, AAA
    Ink   on Mint #99D5CC            8.06:1   numbers in shaded confusion cells        AA, AAA
    Teal  #1E9E8A on Cream           2.95:1   marks of the other systems only, always with an Ink
                                              outline and a text label; never text
    Mint  on Cream                   1.46:1   bands, bar tracks and cell shading only, never text
    Rule  #b9b3a3 on Cream           1.85:1   thin dividers and grid lines only
Readable in grayscale (relative luminance: Ink 2.9%, Blue 11.2%, Grey 14.4%, Teal 26.6%, Rule 45.2%,
Mint 58.7%, Cream 88.1%), and nothing is told by colour alone: the decision is a word and a symbol in
an Ink pill, with a border style of its own (solid, dashed, dotted, double, thin); the systems carry a
marker shape (hollow square, diamond, filled circle) and a text label; over-limit bars are hatched and
labelled. The mark is the brand kit's mbyt-mark-light.svg, inlined.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections.abc import Callable, Sequence
from html import escape
from pathlib import Path
from typing import Any

from ._brand import (
    BLUE,
    CARD_LABEL,
    CARD_WORDMARK,
    CREAM,
    GREY,
    INK,
    MARK_LIGHT_SVG,
    MINT,
    MONO,
    RULE,
    SANS,
    SERIF,
    TEAL,
)
from ._brand import mark as brand_mark
from .core import SheetError, _flag, fingerprint, load_sheet

Json = dict[str, Any]


# ------------------------------------------------------------- shared text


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


# ------------------------------------------------------------- mbyt report: constants

PAGE_BG, PAPER, TEXT, MUTED, ACCENT, OTHER, GRID = CREAM, CREAM, INK, GREY, BLUE, TEAL, RULE
MINT_RGB = "153,213,204"  # Mint, for cell shading at an opacity

DECISIONS: dict[str, dict[str, str]] = {
    "ship": {"label": "SHIP", "symbol": "✓", "border": "3px solid"},
    "fix": {"label": "FIX AND RE-MEASURE", "symbol": "!", "border": "3px dashed"},
    "not_shown": {"label": "NOT SHOWN", "symbol": "?", "border": "3px dotted"},
    "worse": {"label": "WORSE", "symbol": "✗", "border": "5px double"},
    "undecided": {"label": "UNDECIDED", "symbol": "–", "border": "1px solid"},
}
NO_DECISION = {"label": "NO DECISION", "symbol": "–", "border": "1px solid"}

# Numbers written in the page's own wording, not read from any file.
FIXED_NUMBERS = {
    "95": "the 95% intervals named in the text",
    "0.5": "the default threshold of the threshold tool (acts at score >= 0.5)",
    "12": "most classes a confusion matrix is drawn for",
    "256": "the name of the hash, sha256",
}

MAX_CLASSES = 12
DOT = "·"
OTHER_ANSWERS = "…other answers"


class ReportError(SheetError):
    """The report cannot be made as asked."""


# ------------------------------------------------------------- what a file is


def kind_of(data: object) -> str | None:
    """Which kit command wrote this JSON. None if not one the report knows."""
    if not isinstance(data, dict):
        return None
    keys = data.keys()
    if {"systems", "sample", "baseline"} <= keys:
        return "results"
    if {"cost_rule", "cost_chosen"} <= keys:
        return "threshold"
    if {"ece", "bins"} <= keys:
        return "calibration"
    if "cases_asked_twice" in keys:
        return "stability"
    if "accuracy_per_run" in keys:
        return "stability_runs"
    if {"points", "test_share"} <= keys:
        return "curve"
    if {"judge", "test", "failure_value"} <= keys:
        return "judge"
    if {"matrix", "columns_first_fail"} <= keys:
        return "transitions"
    if {"competitor", "systems", "groups"} <= keys:
        return "passall"
    return None


def decision_code(decision: Json) -> str:
    """decision.code when present (kit 0.13+), else read from the outcome string."""
    code = str(decision.get("code") or "").strip().lower()
    if code in DECISIONS:
        return code
    outcome = str(decision.get("outcome") or "").strip().lower()
    if outcome.startswith("ship"):
        return "ship"
    if outcome.startswith("fix"):
        return "fix"
    if outcome in ("not shown", "stop"):  # 'STOP' is the name used before kit 0.12
        return "not_shown"
    if outcome == "worse":
        return "worse"
    return "undecided"


# ------------------------------------------------------------- formatting


def _p(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def _iv(pair: Sequence[float] | None) -> str:
    return "" if not pair else f"[{100 * pair[0]:.1f}, {100 * pair[1]:.1f}]".replace("-", "−")


def _signed(x: float, digits: int = 1) -> str:
    return f"{x:+.{digits}f}".replace("-", "−")


def _pts(x: float | None) -> str:
    return "n/a" if x is None else f"{_signed(100 * x)} points"


def _e(text: object) -> str:
    return escape(str(text), quote=True)


def _short(text: object, n: int = 30) -> str:
    s = str(text)
    return s if len(s) <= n else s[: n - 1] + "…"


def _pct_tick(t: float) -> str:
    return f"{100 * t:.0f}%"


def _g(t: float) -> str:
    return f"{t:g}"


def _row_value(row: Json) -> str:
    return f"{_p(row['value'])} {_iv(row['ci'])}"


def nice_ticks(lo: float, hi: float, max_ticks: int = 6) -> list[float]:
    if hi <= lo:
        hi = lo + 1
    span = hi - lo
    step = 10.0**7
    found = False
    for k in range(-4, 7):
        for m in (1, 2, 2.5, 5):
            s = m * 10.0**k
            if span / s <= max_ticks - 1:
                step, found = s, True
                break
        if found:
            break
    t = math.floor(lo / step + 1e-9) * step
    ticks = []
    while t <= hi + 1e-9:
        ticks.append(round(t, 10))
        t += step
    return ticks


def competitor_name(results: Json) -> str:
    b = results["baseline"]
    if b.get("system"):
        return f"competitor: {b['system']}"
    return f"do-nothing: always '{b.get('always_answers')}'"


def file_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _limit_of(results: Json) -> Any:
    for x in results.get("expectations", []):
        if str(x["expected"]).startswith("missed_costly <="):
            value = float(str(x["expected"]).split("<=")[1])
            return int(value) if value == int(value) else value
    return None


# ------------------------------------------------------------- the page


class Report:
    """Builds the page. derived: every number shown that is not read from a file, with why."""

    def __init__(
        self,
        main: Json,
        main_name: str,
        extras: list[tuple[str, Json]] | None = None,
        sheet: str | Path | None = None,
        expect: str | Path | None = None,
        title: str | None = None,
        paper: str = "a4",
    ) -> None:
        self.main, self.main_name = main, main_name
        kind = kind_of(main)
        if kind is None:
            raise ReportError(
                f"{main_name}: not a file written by the kit (results.json, or the JSON of "
                "threshold, calibration, stability, curve, judge, transitions, passall)"
            )
        self.kind: str = kind
        self.extras: list[tuple[str, str, Json]] = []
        for name, data in extras or []:
            k = kind_of(data)
            if k is None:
                raise ReportError(f"--with {name}: not a file written by the kit")
            self.extras.append((name, k, data))
        self.sheet_path = Path(sheet) if sheet else None
        self.expect_path = Path(expect) if expect else None
        self.expect: Json | None = (
            json.loads(self.expect_path.read_text(encoding="utf-8")) if self.expect_path else None
        )
        self.title: str = title or (self.expect or {}).get("task") or "Agent evaluation"
        self.paper = paper
        self.derived: dict[str, str] = {}
        self._ids = 0

    # --- helpers
    def derive(self, text: str, why: str) -> str:
        self.derived.setdefault(text, why)
        return text

    def _id(self, stem: str) -> str:
        self._ids += 1
        return f"{stem}{self._ids}"

    def results(self) -> Json | None:
        return self.main if self.kind == "results" else None

    # --- page
    def html(self) -> str:
        body = [self._header(), self._banner()]
        r = self.results()
        if r:
            body += [self._accuracy(r), self._costly(r), self._expectations(r), self._confusion(r)]
            for key in r:
                if key.startswith("by_") and isinstance(r[key], list):
                    body.append(self._breakdown(key[3:], r[key], r))
        body.append(self._section_for(self.kind, self.main, self.main_name, main=True))
        for name, k, data in self.extras:
            body.append(self._section_for(k, data, name))
        body.append(self._footer())
        paper = "A4" if self.paper == "a4" else "Letter"
        return (
            '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{_e(self.title)} · mbyt report</title>\n<style>\n{CSS.replace('@PAPER@', paper)}</style>\n"
            '</head>\n<body>\n<main class="page">\n' + "\n".join(b for b in body if b) + "\n</main>\n</body>\n</html>\n"
        )

    def _header(self) -> str:
        r = self.results()
        lines = []
        if r:
            s = r["sample"]
            judged = r.get("judged_system") or next(iter(r["systems"]))
            lines.append(
                f"System judged: <strong>{_e(judged)}</strong> · {s['cases']} cases in {s['groups']} groups"
                + (" (weighted)" if s.get("weighted") else "")
                + f" · measured {_e(str(r.get('measured_at_utc', ''))[:10])}"
            )
            shown = list(s.get("classes", {}).items())
            if shown:
                part = ", ".join(f"{_e(_short(k, 24))} {_p(v)}" for k, v in shown[:8])
                if len(shown) > 8:
                    more = self.derive(str(len(shown) - 8), "count of classes not listed in the header")
                    part += f", and {more} more"
                lines.append(f"Classes in the sample: {part}")
        else:
            lines.append(f"From the output of the kit's <strong>{_e(self.kind.replace('_', ' '))}</strong> tool.")
        return (
            f'<header class="top">{MARK_SVG}<div><p class="brand"><span class="word">mbyt</span> '
            "Measure Before You Train · report</p>"
            f"<h1>{_e(self.title)}</h1>" + "".join(f'<p class="sub">{x}</p>' for x in lines) + "</div></header>"
        )

    def _banner(self) -> str:
        r = self.results()
        if not r or "decision" not in r:
            why = (
                "No expectations were given to measure, so there is no decision to show."
                if r
                else "This file is not a measurement against expectations, so there is no decision to show."
            )
            return _banner_html(NO_DECISION, why, "")
        d = r["decision"]
        st = DECISIONS[decision_code(d)]
        outcome = str(d.get("outcome", ""))
        extra = "" if outcome.strip().upper() == st["label"] else f'<p class="as">Outcome as written: {_e(outcome)}</p>'
        return _banner_html(st, str(d.get("reason", "")), extra)

    # --- section 1
    def _accuracy(self, r: Json) -> str:
        judged = r.get("judged_system")
        b = r["baseline"]
        rows: list[Json] = [
            {"label": competitor_name(r), "value": b["accuracy"], "ci": b["ci95"], "kind": "competitor"}
        ]
        for name, s in r["systems"].items():
            rows.append(
                {
                    "label": name,
                    "value": s["accuracy"],
                    "ci": s["ci95"],
                    "kind": "judged" if name == judged else "system",
                }
            )
        acc = self._dot_chart(
            rows,
            0.0,
            1.0,
            nice_ticks(0, 1, 5),
            _pct_tick,
            _row_value,
            "Accuracy of each system and of the competitor, with 95% intervals",
            band=b["ci95"],
        )
        diffs: list[Json] = [
            {
                "label": name,
                "value": s["diff_vs_baseline"],
                "ci": s["diff_ci95"],
                "kind": "judged" if name == judged else "system",
            }
            for name, s in r["systems"].items()
            if name != b.get("system")
        ]
        lo = min([0.0] + [d["ci"][0] for d in diffs])
        hi = max([0.0] + [d["ci"][1] for d in diffs])
        ticks = nice_ticks(lo, hi, 6)

        def diff_tick(t: float) -> str:
            return _signed(100 * t, 0) if t else "0"

        def diff_value(row: Json) -> str:
            return f"{_signed(100 * row['value'])} {_iv(row['ci'])}"

        diff = self._dot_chart(
            diffs,
            ticks[0],
            ticks[-1],
            ticks,
            diff_tick,
            diff_value,
            "Difference from the competitor in points, with 95% intervals",
            zero=0.0,
        )
        lines = []
        for d in diffs:
            above = d["ci"][0] > 0
            lines.append(
                f"<li><strong>{_e(d['label'])}</strong>: {_pts(d['value'])} {_iv(d['ci'])}, "
                + ("the interval is above zero." if above else "the interval includes zero or is below it.")
                + "</li>"
            )
        return (
            "<section><h2>1. Does it beat a competitor that reads nothing?</h2>"
            '<p class="note">Dot: measured accuracy. Line: 95% interval (groups resampled). '
            "The shaded band is the competitor's interval.</p>"
            + acc
            + LEGEND
            + "<h3>Difference from the competitor</h3>"
            + diff
            + f'<ul class="facts">{"".join(lines)}</ul></section>'
        )

    # --- section 2
    def _costly(self, r: Json) -> str:
        limit = (self.expect or {}).get("max_missed_costly")
        if limit is None:
            limit = _limit_of(r)
        rows = [(n, s) for n, s in r["systems"].items() if s.get("costly")]
        if not rows:
            return (
                '<section><h2>2. The mistakes that cost</h2><p class="absent">Not measured: the sheet '
                "had no <code>matters</code> column.</p></section>"
            )
        judged = r.get("judged_system")
        top = max([s["costly"]["cases_that_matter"] for _, s in rows] + [limit or 0])
        ticks = [t for t in nice_ticks(0, top, 6) if t == int(t)]
        hi = float(max(ticks[-1], top))
        w, lbl, x0, x1, rh, top_y = 800, 230, 240, 540, 36, 30
        h = top_y + len(rows) * rh + 34

        def sx(v: float) -> float:
            return x0 + v / hi * (x1 - x0)

        cid = self._id("costly")
        out = [
            f'<svg viewBox="0 0 {w} {h}" class="chart" role="img" aria-labelledby="{cid}">'
            f'<title id="{cid}">Cases that matter missed by each system, against the limit written in advance</title>'
            '<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<rect width="6" height="6" fill="{PAPER}"/><rect width="3" height="6" fill="{TEXT}"/></pattern></defs>'
        ]
        for t in ticks:
            x = sx(t)
            out.append(
                f'<line x1="{x:.1f}" y1="{top_y - 6}" x2="{x:.1f}" y2="{h - 28}" stroke="{GRID}"/>'
                f'<text x="{x:.1f}" y="{h - 12}" class="tick" text-anchor="middle">'
                f"{self.derive(str(int(t)), 'axis tick')}</text>"
            )
        for i, (name, s) in enumerate(rows):
            c = s["costly"]
            y = top_y + i * rh + 8
            over = limit is not None and c["missed"] > limit
            fill = "url(#hatch)" if over else (ACCENT if name == judged else OTHER)
            weight = ' font-weight="700"' if name == judged else ""
            out.append(
                f'<text x="{lbl}" y="{y + 14}" text-anchor="end" class="lbl"{weight}>{_e(_short(name))}</text>'
                f'<rect x="{x0}" y="{y}" width="{sx(c["cases_that_matter"]) - x0:.1f}" height="20" '
                f'fill="{MINT}" fill-opacity="0.45" stroke="{TEXT}" stroke-width="1"/>'
                f'<rect x="{x0}" y="{y}" width="{max(sx(c["missed"]) - x0, 0):.1f}" height="20" fill="{fill}" '
                f'stroke="{TEXT}" stroke-width="1"/>'
                f'<text x="{x1 + 12}" y="{y + 14}" class="val">{c["missed"]} of {c["cases_that_matter"]} missed'
                + (" · over the limit" if over else "")
                + "</text>"
            )
        if limit is not None:
            x = sx(limit)
            out.append(
                f'<line x1="{x:.1f}" y1="{top_y - 8}" x2="{x:.1f}" y2="{h - 28}" stroke="{TEXT}" '
                f'stroke-width="2" stroke-dasharray="6 3"/><text x="{x:.1f}" y="{top_y - 14}" class="lbl" '
                f'text-anchor="middle">limit {limit}, written before</text>'
            )
        out.append("</svg>")
        facts = []
        for name, s in rows:
            c = s["costly"]
            line = f"<li><strong>{_e(name)}</strong>: missed {c['missed']} of {c['cases_that_matter']} ({_e(c['definition'])})"
            if c.get("false_alarms") is not None:
                line += f"; false alarms {c['false_alarms']} of {c['cases_that_do_not_matter']}"
            if c.get("missed_ids"):
                line += f". Read: {_e(', '.join(c['missed_ids'][:12]))}" + (" …" if len(c["missed_ids"]) > 12 else "")
            facts.append(line + "</li>")
        note = (
            ""
            if limit is not None
            else '<p class="absent">No <code>max_missed_costly</code> was written before looking: no limit line.</p>'
        )
        return (
            '<section><h2>2. The mistakes that cost</h2><p class="note">Bar: cases that matter the system missed. '
            "Light track: all the cases that matter. Dashed line: the limit written in advance. "
            "Hatched bars are over it.</p>" + "".join(out) + note + f'<ul class="facts">{"".join(facts)}</ul></section>'
        )

    # --- section 3
    def _expectations(self, r: Json) -> str:
        if "expectations" not in r:
            return (
                '<section><h2>3. What was expected, written before looking</h2><p class="absent">No expectations '
                "file was given to <code>measure</code>.</p></section>"
            )
        p = r.get("preregistration", {})
        status = (
            f"Locked at {_e(p.get('locked_at_utc'))}, {_e(p.get('note'))}."
            if p.get("locked")
            else f"<strong>Not pre-registered</strong> ({_e(p.get('note'))})."
        )
        rows = "".join(
            f"<tr><td>{_e(x.get('id') or '-')}</td><td><code>{_e(x['expected'])}</code></td>"
            f'<td>{_e(x["observed"])}</td><td class="v-{_e(str(x["verdict"]).split()[0])}">{_e(x["verdict"])}</td>'
            f'<td class="why">{_e(x.get("why", ""))}</td></tr>'
            for x in r["expectations"]
        )
        return (
            f"<section><h2>3. What was expected, written before looking</h2><p>For <strong>{_e(r.get('judged_system'))}"
            f'</strong>. {status}</p><table class="grid"><thead><tr><th>Id</th><th>Expected</th><th>Observed</th>'
            f"<th>Verdict</th><th>Why it was expected</th></tr></thead><tbody>{rows}</tbody></table></section>"
        )

    # --- section 4
    def _confusion(self, r: Json) -> str:
        head = "<section><h2>4. Where the answers go: confusion by class</h2>"
        classes = list(r["sample"].get("classes", {}))
        if len(classes) > MAX_CLASSES:
            n = self.derive(str(len(classes)), "count of classes in the sample")
            return head + (
                f'<p class="absent">Not drawn: the answers take {n} different values, more than '
                f"{MAX_CLASSES} (the task returns values, not classes). See the breakdown by column, if "
                "one was measured.</p></section>"
            )
        tables: dict[str, dict[str, dict[str, int]]] = {
            n: s["confusion"] for n, s in r["systems"].items() if isinstance(s.get("confusion"), dict)
        }
        from_sheet = not tables
        if from_sheet:
            if not self.sheet_path:
                return head + (
                    '<p class="absent">Not drawn: <code>results.json</code> has no per-row answers. '
                    "Pass the label sheet with <code>--sheet labels.csv</code> to draw it.</p></section>"
                )
            sheet = load_sheet(self.sheet_path)
            fp = fingerprint(sheet)
            if fp != r["sample"].get("fingerprint"):
                return head + (
                    f'<p class="absent">Not drawn: the sheet <code>{_e(self.sheet_path.name)}</code> has '
                    f"fingerprint <code>{_e(fp)}</code>, the results were measured on <code>"
                    f"{_e(r['sample'].get('fingerprint'))}</code>. It is not the same labelled sample.</p></section>"
                )
            for name in r["systems"]:
                if name not in sheet["pred"]:
                    continue
                t: dict[str, dict[str, int]] = {}
                for lab, p in zip(sheet["labels"], sheet["pred"][name]):
                    t.setdefault(lab, {})
                    t[lab][p] = t[lab].get(p, 0) + 1
                tables[name] = t
        judged = r.get("judged_system")
        names = list(r["systems"])
        order = sorted(tables, key=lambda n: (n != judged, names.index(n)))
        parts = [
            self._confusion_table(name, tables[name], classes, r["systems"][name].get("per_class", {}), name == judged)
            for name in order
        ]
        src = (
            f"computed from <code>{_e(self.sheet_path.name)}</code>"
            if from_sheet and self.sheet_path
            else "read from the results"
        )
        return head + (
            f'<p class="note">Rows: the label given by hand. Columns: the system\'s answer. Counts of cases, '
            f"not weighted, {src}. The diagonal (bold, framed) is right. Darker cells hold more of the row.</p>"
            + "".join(parts)
            + "</section>"
        )

    def _confusion_table(
        self, name: str, t: dict[str, dict[str, int]], classes: list[str], per_class: Json, judged: bool
    ) -> str:
        cols = list(classes)
        others = sorted({p for row in t.values() for p in row if p not in classes})
        if others:
            cols.append(OTHER_ANSWERS)
        head = "".join(f'<th scope="col">{_e(_short(c, 14))}</th>' for c in cols)
        body = []
        for lab in classes:
            row = t.get(lab, {})
            total = sum(row.values()) or 1
            cells = []
            for c in cols:
                n = sum(v for p, v in row.items() if p in others) if c == OTHER_ANSWERS else row.get(c, 0)
                a = n / total
                cls = ' class="diag"' if c == lab else ""
                shown = self.derive(str(n), "confusion count computed from the sheet") if n else DOT
                cells.append(f'<td{cls} style="background:rgba({MINT_RGB},{a:.3f})">{shown}</td>')
            pc = per_class.get(lab)
            right = f"{pc['correct']} of {pc['cases']}" if pc else ""
            body.append(
                f'<tr><th scope="row">{_e(_short(lab, 18))}</th>{"".join(cells)}<td class="right">{right}</td></tr>'
            )
        mark = ' <span class="tag">judged</span>' if judged else ""
        return (
            f'<div class="cm"><h3>{_e(name)}{mark}</h3><table class="confusion"><thead><tr><th>label ↓ '
            f"answer →</th>{head}<th>right</th></tr></thead><tbody>{''.join(body)}</tbody></table></div>"
        )

    def _breakdown(self, column: str, groups: list[Json], r: Json) -> str:
        rows: list[Json] = []
        for g in groups:
            b = g["baseline"]
            rows.append(
                {"label": f"{g['group']} · {b['name']}", "value": b["accuracy"], "ci": b["ci95"], "kind": "competitor"}
            )
            for name, s in g["systems"].items():
                if name == r["baseline"].get("system"):
                    continue
                rows.append(
                    {
                        "label": f"{g['group']} · {name}",
                        "value": s["accuracy"],
                        "ci": s["ci95"],
                        "kind": "judged" if name == r.get("judged_system") else "system",
                    }
                )
        chart = self._dot_chart(
            rows,
            0.0,
            1.0,
            nice_ticks(0, 1, 5),
            _pct_tick,
            _row_value,
            f"Accuracy inside each value of {column}, with 95% intervals",
        )
        return (
            f'<section><h2>By {_e(column)}</h2><p class="note">Accuracy inside each value of <code>{_e(column)}'
            f"</code>, 95% intervals, groups resampled.</p>{chart}</section>"
        )

    # --- optional sections
    def _section_for(self, kind: str, data: Json, name: str, main: bool = False) -> str:
        if kind == "results":
            return "" if main else self._compare(data, name)
        fn: dict[str, Callable[[Json, str], str]] = {
            "threshold": self._threshold,
            "calibration": self._calibration,
            "stability": self._stability,
            "stability_runs": self._stability_runs,
            "curve": self._curve,
            "judge": self._judge,
            "transitions": self._transitions,
            "passall": self._passall,
        }
        return fn[kind](data, name)

    def _src(self, name: str) -> str:
        return f'<p class="src">From <code>{_e(Path(name).name)}</code>.</p>'

    def _threshold(self, d: Json, name: str) -> str:
        table = (
            '<table class="grid"><thead><tr><th>Rule</th><th>Missed</th><th>False alarms</th><th>Cost</th></tr></thead>'
            f"<tbody><tr><td>acts at score ≥ 0.5</td><td>{d['at_0.5']['missed']}</td><td>{d['at_0.5']['false_alarms']}"
            f"</td><td>{d['at_0.5']['cost']:g}</td></tr><tr><td>threshold chosen for the cost, on folds</td>"
            f"<td>{d['cost_chosen']['missed']}</td><td>{d['cost_chosen']['false_alarms']}</td>"
            f"<td>{d['cost_chosen']['cost']:g}</td></tr></tbody></table>"
        )
        chart = ""
        curve = d.get("curve")
        if curve:
            ymax = max([p["missed"] for p in curve] + [p["false_alarms"] for p in curve] + [1])
            yt = [t for t in nice_ticks(0, ymax, 6) if t == int(t)]
            series: list[Json] = [
                {
                    "points": [(p["threshold"], p["missed"]) for p in curve],
                    "dash": None,
                    "color": ACCENT,
                    "label": "missed that matter",
                    "step": True,
                },
                {
                    "points": [(p["threshold"], p["false_alarms"]) for p in curve],
                    "dash": "6 4",
                    "color": TEXT,
                    "label": "false alarms",
                    "step": True,
                },
            ]
            vlines = [(0.5, "2 3"), (float(d["threshold_on_all_cases"]), None)]
            chart = self._line_chart(
                series,
                (0, 1),
                (0, max(yt[-1], ymax)),
                nice_ticks(0, 1, 6),
                yt,
                _g,
                _g,
                "threshold on the score",
                "cases",
                f"Missed cases that matter and false alarms at each threshold for {d['system']}",
                vlines=vlines,
                rug=d.get("thresholds_per_fold"),
            )
        folds = ", ".join(f"{t:g}" for t in d["thresholds_per_fold"])
        return (
            f"<section><h2>Threshold for a written cost: {_e(d['system'])}</h2><p>{d['cases']} cases, "
            f"{d['cases_that_matter']} that matter. Cost: {_e(d['cost_rule'])}. Thresholds chosen in the {d['folds']} "
            f"folds: {folds} (short ticks at the bottom); on all cases: {d['threshold_on_all_cases']:g} (solid line). "
            "Dotted line: the default 0.5.</p>"
            + chart
            + table
            + (
                ""
                if curve
                else '<p class="absent">No curve in this file: write it with <code>threshold --json</code>.</p>'
            )
            + self._src(name)
            + "</section>"
        )

    def _calibration(self, d: Json, name: str) -> str:
        series: list[Json] = [
            {"points": [(0, 0), (1, 1)], "dash": "4 4", "color": MUTED, "label": ""},
            {
                "points": [(b["mean_confidence"], b["accuracy"]) for b in d["bins"]],
                "dash": None,
                "color": ACCENT,
                "label": "",
                "marker": "circle",
            },
        ]
        chart = self._line_chart(
            series,
            (0, 1),
            (0, 1),
            nice_ticks(0, 1, 6),
            nice_ticks(0, 1, 6),
            _pct_tick,
            _pct_tick,
            "confidence the system gives",
            "share right",
            f"Calibration of {d['system']}",
            square=True,
        )
        rows = "".join(
            f"<tr><td>{b['from']:g} to {b['to']:g}</td><td>{b['cases']}</td><td>{_p(b['mean_confidence'])}</td>"
            f"<td>{_p(b['accuracy'])}</td></tr>"
            for b in d["bins"]
        )
        return (
            f"<section><h2>Does the confidence say anything? {_e(d['system'])}</h2><p>{d['cases']} cases. "
            f"Accuracy {_p(d['accuracy'])}, mean confidence {_p(d['mean_confidence'])}. Expected calibration error: "
            f"{100 * d['ece']:.1f} points. Mean confidence when right {_p(d['mean_confidence_when_right'])}, when wrong "
            f'{_p(d["mean_confidence_when_wrong"])}.</p><p class="note">One dot per confidence bin, joined in order. '
            "Dotted diagonal: the system is right as often as it says. Below it, it is surer than it should be.</p>"
            f'<div class="pair">{chart}<table class="grid"><thead><tr>'
            f"<th>Confidence</th><th>Cases</th><th>Says</th><th>Is right</th></tr></thead><tbody>{rows}</tbody></table>"
            "</div>" + self._src(name) + "</section>"
        )

    def _stability(self, d: Json, name: str) -> str:
        rows: list[Json] = [
            {"label": "same answer twice", "value": d["same_answer_rate"], "ci": d["ci95"], "kind": "judged"},
            {"label": "accuracy, first answers", "value": d["accuracy_first"], "ci": None, "kind": "system"},
            {"label": "accuracy, second answers", "value": d["accuracy_second"], "ci": None, "kind": "system"},
        ]
        chart = self._dot_chart(
            rows, 0.0, 1.0, nice_ticks(0, 1, 5), _pct_tick, _row_value, f"Stability of {d['system']}"
        )
        changed = ", ".join(d["changed_ids"][:15]) + (" …" if len(d["changed_ids"]) > 15 else "")
        return (
            f"<section><h2>Same question twice: {_e(d['system'])}</h2><p>{d['cases_asked_twice']} cases asked twice; "
            f"same answer on {d['same_answer']} ({_p(d['same_answer_rate'])} {_iv(d['ci95'])}). A difference between "
            f"two versions smaller than the share of answers that change by themselves is not a difference.</p>{chart}"
            f'<p class="note">Changed: {_e(changed) or "none"}</p>' + self._src(name) + "</section>"
        )

    def _stability_runs(self, d: Json, name: str) -> str:
        rows: list[Json] = [
            {"label": run, "value": a, "ci": None, "kind": "system"} for run, a in zip(d["runs"], d["accuracy_per_run"])
        ]
        rows.append(
            {"label": "same answer in every run", "value": d["same_answer_rate"], "ci": d["ci95"], "kind": "judged"}
        )
        chart = self._dot_chart(rows, 0.0, 1.0, nice_ticks(0, 1, 5), _pct_tick, _row_value, "Accuracy of each run")
        return (
            f"<section><h2>Stability across {len(d['runs'])} runs</h2><p>{d['cases']} cases. Accuracy: mean "
            f"{_p(d['accuracy_mean'])}, lowest {_p(d['accuracy_lowest'])}, highest {_p(d['accuracy_highest'])}. "
            f"Right in every run: {d['right_every_time']}; in at least one: {d['right_at_least_once']}.</p>{chart}"
            + self._src(name)
            + "</section>"
        )

    def _curve(self, d: Json, name: str) -> str:
        points = d["points"]
        xmax = max(p["labels"] for p in points)
        xt = [t for t in nice_ticks(0, xmax, 6) if t == int(t)]
        series: list[Json] = [
            {
                "points": [(p["labels"], p["accuracy"]) for p in points],
                "dash": None,
                "color": ACCENT,
                "label": "model (mean)",
                "marker": "circle",
            },
            {
                "points": [(p["labels"], p["floor"]) for p in points],
                "dash": "6 4",
                "color": TEXT,
                "label": "floor: most common label",
                "marker": "square",
            },
        ]
        band = ([(p["labels"], p["lowest"]) for p in points], [(p["labels"], p["highest"]) for p in points])
        chart = self._line_chart(
            series,
            (0, max(xt[-1], xmax)),
            (0, 1),
            xt,
            nice_ticks(0, 1, 6),
            _g,
            _pct_tick,
            "labelled cases used for training",
            "accuracy on held-out groups",
            "Learning curve",
            band=band,
        )
        rows = "".join(
            f"<tr><td>{p['labels']}</td><td>{_p(p['accuracy'])}</td><td>{_p(p['lowest'])}</td>"
            f"<td>{_p(p['highest'])}</td><td>{_p(p['floor'])}</td></tr>"
            for p in points
        )
        return (
            f"<section><h2>How many labels are enough</h2><p>TF-IDF and logistic regression, {d['repeats']} random "
            f"splits by group, {100 * d['test_share']:.0f}% of the groups held out each time. The band runs from the "
            f"lowest to the highest split. When the curve stops rising, more labels of the same kind buy little.</p>"
            f'{chart}<table class="grid"><thead><tr><th>Labels</th><th>Accuracy</th><th>Lowest</th><th>Highest</th>'
            f"<th>Floor</th></tr></thead><tbody>{rows}</tbody></table>" + self._src(name) + "</section>"
        )

    def _compare(self, old: Json, name: str) -> str:
        new = self.main
        same = old["sample"].get("fingerprint") == new["sample"].get("fingerprint")
        warn = (
            ""
            if same
            else (
                f'<p class="warn">The two results were measured on different labelled samples (<code>'
                f"{_e(old['sample'].get('fingerprint'))}</code> before, <code>{_e(new['sample'].get('fingerprint'))}</code> "
                "after). A change in the numbers can come from the sample, not from the system.</p>"
            )
        )
        names = list(old["systems"]) + [n for n in new["systems"] if n not in old["systems"]]
        rows: list[Json] = []
        trs = []
        for n in names:
            o, w = old["systems"].get(n), new["systems"].get(n)
            if o:
                rows.append({"label": f"{n} · before", "value": o["accuracy"], "ci": o["ci95"], "kind": "system"})
            if w:
                rows.append(
                    {
                        "label": f"{n} · after",
                        "value": w["accuracy"],
                        "ci": w["ci95"],
                        "kind": "judged" if n == new.get("judged_system") else "system",
                    }
                )
            oc = o["costly"]["missed"] if o and o.get("costly") else "n/a"
            nc = w["costly"]["missed"] if w and w.get("costly") else "n/a"
            before = f"{_p(o['accuracy'])} {_iv(o['ci95'])}" if o else "n/a"
            after = f"{_p(w['accuracy'])} {_iv(w['ci95'])}" if w else "n/a"
            trs.append(f"<tr><td>{_e(n)}</td><td>{before}</td><td>{after}</td><td>{oc}</td><td>{nc}</td></tr>")
        chart = self._dot_chart(rows, 0.0, 1.0, nice_ticks(0, 1, 5), _pct_tick, _row_value, "Accuracy before and after")
        dec = ""
        if "decision" in old and "decision" in new:
            dec = (
                f"<p>Decision before: <strong>{_e(old['decision']['outcome'])}</strong>. Decision after: "
                f"<strong>{_e(new['decision']['outcome'])}</strong>.</p>"
            )
        return (
            f'<section><h2>Before and after</h2><p class="note">Before: <code>{_e(Path(name).name)}</code>, measured '
            f"{_e(str(old.get('measured_at_utc', ''))[:10])}. After: this page's results.</p>{warn}{chart}"
            '<table class="grid"><thead><tr><th>System</th><th>Accuracy before</th><th>After</th><th>Missed before</th>'
            f"<th>After</th></tr></thead><tbody>{''.join(trs)}</tbody></table>{dec}</section>"
        )

    def _judge(self, d: Json, name: str) -> str:
        rows: list[Json] = []
        for part in ("dev", "test"):
            t = d.get(part)
            if not t:
                continue
            kind = "judged" if part == "test" else "system"
            rows.append({"label": f"TPR, {part}", "value": t["tpr"], "ci": t["tpr_ci95"], "kind": kind})
            rows.append({"label": f"TNR, {part}", "value": t["tnr"], "ci": t["tnr_ci95"], "kind": kind})
        a = d.get("applied")
        if a:
            rows.append(
                {
                    "label": "failure rate the judge reports",
                    "value": a["observed_rate"],
                    "ci": a["observed_ci95"],
                    "kind": "competitor",
                }
            )
            if a["corrected_rate"] is not None:
                rows.append(
                    {
                        "label": "corrected failure rate",
                        "value": a["corrected_rate"],
                        "ci": a["corrected_ci95"],
                        "kind": "judged",
                    }
                )
        chart = self._dot_chart(
            rows, 0.0, 1.0, nice_ticks(0, 1, 5), _pct_tick, _row_value, f"Judge {d['judge']} against human labels"
        )
        t = d["test"]
        text = (
            f"<p>Judge <strong>{_e(d['judge'])}</strong>, failure = <code>{_e(d['failure_value'])}</code>. Split: "
            f"{_e(d['split'])}. On the test part it catches {t['caught']} of {t['failures']} failures (TPR) and raises "
            f"{t['false_alarms']} false alarms on {t['good']} good cases (TNR {_p(t['tnr'])}). Only the test line "
            "counts: the dev cases have shaped the judge.</p>"
        )
        if a:
            if a["corrected_rate"] is None:
                text += (
                    f"<p>On {a['cases']} cases without human labels the judge reports {a['judged_failures']} failures "
                    f"({_p(a['observed_rate'])}). The rate cannot be corrected: TPR + TNR − 1 is not above zero.</p>"
                )
            else:
                text += (
                    f"<p>On {a['cases']} cases without human labels the judge reports {a['judged_failures']} failures: "
                    f"{_p(a['observed_rate'])} {_iv(a['observed_ci95'])}. Corrected with the test TPR and TNR: "
                    f"<strong>{_p(a['corrected_rate'])}</strong> {_iv(a['corrected_ci95'])}.</p>"
                )
        warns = "".join(f'<p class="warn">{_e(w)}</p>' for w in d.get("warnings", []))
        return f"<section><h2>Judge correction</h2>{text}{chart}{warns}" + self._src(name) + "</section>"

    def _transitions(self, d: Json, name: str) -> str:
        cols = d["columns_first_fail"]
        top = max([v for line in d["matrix"] for v in line] + [1])
        head = "".join(f'<th scope="col">{_e(_short(c, 14))}</th>' for c in cols)
        body = []
        for s, line, total in zip(d["rows_last_ok"], d["matrix"], d["row_totals"]):
            cells = "".join(
                f'<td style="background:rgba({MINT_RGB},{v / top:.3f})">{v if v else DOT}</td>' for v in line
            )
            body.append(f'<tr><th scope="row">{_e(_short(s, 18))}</th>{cells}<td class="right">{total}</td></tr>')
        foot = "".join(f"<td>{v}</td>" for v in d["column_totals"])
        hot = "".join(
            f"<li>{_e(h['last_ok'])} → {_e(h['first_fail'])}: {h['cases']} ({_e(', '.join(h['ids']))}"
            + (" …" if h["cases"] > len(h["ids"]) else "")
            + ")</li>"
            for h in d["hottest"]
        )
        return (
            f"<section><h2>Where the first failure appears</h2><p>{d['cases']} cases: {d['succeeded']} succeeded end to "
            f"end, {d['failed']} failed. Rows: last step that succeeded. Columns: step of the first failure. Darker "
            f'cells hold more cases.</p><table class="confusion"><thead><tr><th>last ok ↓ first fail →</th>'
            f'{head}<th>total</th></tr></thead><tbody>{"".join(body)}<tr><th scope="row">total</th>{foot}'
            f'<td class="right">{d["failed"]}</td></tr></tbody></table><h3>Hottest cells, read these cases first'
            f'</h3><ul class="facts">{hot}</ul>' + self._src(name) + "</section>"
        )

    def _passall(self, d: Json, name: str) -> str:
        rows: list[Json] = [
            {
                "label": n,
                "value": s["pass_all_rate"],
                "ci": s["ci95"],
                "kind": "competitor" if n == d["competitor"] else "system",
            }
            for n, s in d["systems"].items()
        ]
        chart = self._dot_chart(
            rows, 0.0, 1.0, nice_ticks(0, 1, 5), _pct_tick, _row_value, "Pass-all rate of each system"
        )
        lines = []
        for n, s in d["systems"].items():
            line = f"<li><strong>{_e(n)}</strong>: {s['groups_passing']} of {d['groups']} groups pass"
            if "diff_vs_competitor" in s:
                line += f"; {_pts(s['diff_vs_competitor'])} {_iv(s['diff_ci95'])} vs {_e(d['competitor'])}"
            lines.append(line + "</li>")
        scope = f" Only the checks {_e(', '.join(d['blocking']))}." if d.get("blocking") else ""
        return (
            f"<section><h2>Pass-all rate</h2><p>A group passes only if every one of its rows is right. {d['groups']} "
            f'groups, {d["rows"]} rows.{scope}</p>{chart}<ul class="facts">{"".join(lines)}</ul>'
            + self._src(name)
            + "</section>"
        )

    def _footer(self) -> str:
        r = self.results()
        bits = []
        if r:
            bits.append(f"Measured {_e(r.get('measured_at_utc', 'n/a'))}")
            bits.append(f"kit {_e(r.get('kit_version', 'n/a'))}")
            bits.append(f"sample fingerprint <code>{_e(r['sample'].get('fingerprint'))}</code>")
            boot = r.get("bootstrap")
            if boot:
                bits.append(f"bootstrap {boot['resamples']} resamples by {_e(boot['unit'])}, seed {boot['seed']}")
        if self.expect_path:
            digest = file_sha256(self.expect_path)
            lock_path = Path(str(self.expect_path) + ".lock")
            lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else None
            state = (
                "matches the lock"
                if lock and lock.get("sha256") == digest
                else "differs from the lock"
                if lock
                else "never locked"
            )
            bits.append(
                f'expectations <code>{_e(self.expect_path.name)}</code> sha256 <code class="hash">{digest}</code> '
                f"({state})"
            )
        elif r and "expectations" in r:
            bits.append("expectations hash: not shown (pass <code>--expect</code> with the expectations file)")
        names = [self.main_name] + ([str(self.sheet_path)] if self.sheet_path else []) + [n for n, _, _ in self.extras]
        bits.append("inputs: " + ", ".join(f"<code>{_e(Path(n).name)}</code>" for n in names))
        return (
            "<footer><p>" + " · ".join(bits) + "</p><p>Made with <code>mbyt report</code>. Every number on this "
            "page is read from these files; the report computes only the axis ticks and, from the sheet, the "
            "confusion counts. No script, no font and no request leave this file.</p></footer>"
        )

    # --- charts
    def _dot_chart(
        self,
        rows: list[Json],
        lo: float,
        hi: float,
        ticks: list[float],
        tick_fmt: Callable[[float], str],
        value_fmt: Callable[[Json], str],
        title: str,
        band: Sequence[float] | None = None,
        zero: float | None = None,
    ) -> str:
        w, lbl, x0, x1, rh, top = 800, 230, 240, 560, 34, 12
        h = top + len(rows) * rh + 30
        span = (hi - lo) or 1

        def sx(v: float) -> float:
            return x0 + (min(max(v, lo), hi) - lo) / span * (x1 - x0)

        cid = self._id("dot")
        out = [
            f'<svg viewBox="0 0 {w} {h}" class="chart" role="img" aria-labelledby="{cid}">'
            f'<title id="{cid}">{_e(title)}</title>'
        ]
        for t in ticks:
            x = sx(t)
            out.append(
                f'<line x1="{x:.1f}" y1="{top - 4}" x2="{x:.1f}" y2="{h - 26}" stroke="{GRID}"/>'
                f'<text x="{x:.1f}" y="{h - 10}" class="tick" text-anchor="middle">'
                f"{_e(self.derive(tick_fmt(t), 'axis tick'))}</text>"
            )
        if band:
            out.append(
                f'<rect x="{sx(band[0]):.1f}" y="{top - 4}" width="{sx(band[1]) - sx(band[0]):.1f}" '
                f'height="{h - 22 - top}" fill="{MINT}" fill-opacity="0.55"/>'
            )
        if zero is not None:
            x = sx(zero)
            out.append(
                f'<line x1="{x:.1f}" y1="{top - 4}" x2="{x:.1f}" y2="{h - 26}" stroke="{TEXT}" '
                'stroke-width="1.5" stroke-dasharray="5 3"/>'
            )
        for i, row in enumerate(rows):
            y = top + i * rh + rh / 2
            kind = row["kind"]
            colour = ACCENT if kind == "judged" else (TEXT if kind == "competitor" else OTHER)
            weight = ' font-weight="700"' if kind == "judged" else ""
            out.append(
                f'<text x="{lbl}" y="{y + 4:.1f}" text-anchor="end" class="lbl"{weight}>{_e(_short(row["label"]))}</text>'
            )
            if row.get("ci"):
                a, b = sx(row["ci"][0]), sx(row["ci"][1])
                out.append(
                    f'<line x1="{a:.1f}" y1="{y:.1f}" x2="{b:.1f}" y2="{y:.1f}" stroke="{colour}" '
                    f'stroke-width="3"/><line x1="{a:.1f}" y1="{y - 6:.1f}" x2="{a:.1f}" y2="{y + 6:.1f}" '
                    f'stroke="{colour}" stroke-width="2"/><line x1="{b:.1f}" y1="{y - 6:.1f}" x2="{b:.1f}" '
                    f'y2="{y + 6:.1f}" stroke="{colour}" stroke-width="2"/>'
                )
            if row["value"] is not None:
                out.append(_marker(kind, sx(row["value"]), y))
            out.append(f'<text x="{x1 + 12}" y="{y + 4:.1f}" class="val"{weight}>{_e(value_fmt(row))}</text>')
        out.append("</svg>")
        return "".join(out)

    def _line_chart(
        self,
        series: list[Json],
        xr: tuple[float, float],
        yr: tuple[float, float],
        xt: list[float],
        yt: list[float],
        xfmt: Callable[[float], str],
        yfmt: Callable[[float], str],
        xtitle: str,
        ytitle: str,
        title: str,
        vlines: Sequence[tuple[float, str | None]] = (),
        band: tuple[list[tuple[float, float]], list[tuple[float, float]]] | None = None,
        rug: list[float] | None = None,
        square: bool = False,
    ) -> str:
        w = 520 if square else 800
        left, right, top, bottom = 64, (w - 30 if square else w - 220), 16, (400 if square else 250)
        h = bottom + 50

        def sx(v: float) -> float:
            return left + (v - xr[0]) / ((xr[1] - xr[0]) or 1) * (right - left)

        def sy(v: float) -> float:
            return bottom - (v - yr[0]) / ((yr[1] - yr[0]) or 1) * (bottom - top)

        cid = self._id("line")
        out = [
            f'<svg viewBox="0 0 {w} {h}" class="chart{" square" if square else ""}" role="img" '
            f'aria-labelledby="{cid}"><title id="{cid}">{_e(title)}</title>'
        ]
        for t in xt:
            out.append(
                f'<line x1="{sx(t):.1f}" y1="{top}" x2="{sx(t):.1f}" y2="{bottom}" stroke="{GRID}"/>'
                f'<text x="{sx(t):.1f}" y="{bottom + 18}" class="tick" text-anchor="middle">'
                f"{_e(self.derive(xfmt(t), 'axis tick'))}</text>"
            )
        for t in yt:
            out.append(
                f'<line x1="{left}" y1="{sy(t):.1f}" x2="{right}" y2="{sy(t):.1f}" stroke="{GRID}"/>'
                f'<text x="{left - 8}" y="{sy(t) + 4:.1f}" class="tick" text-anchor="end">'
                f"{_e(self.derive(yfmt(t), 'axis tick'))}</text>"
            )
        mid = (top + bottom) / 2
        out.append(
            f'<text x="{(left + right) / 2:.1f}" y="{bottom + 40}" class="axis" text-anchor="middle">{_e(xtitle)}</text>'
            f'<text x="14" y="{mid:.1f}" class="axis" text-anchor="middle" '
            f'transform="rotate(-90 14 {mid:.1f})">{_e(ytitle)}</text>'
        )
        if band:
            lo_pts, hi_pts = band
            poly = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in hi_pts + lo_pts[::-1])
            out.append(
                f'<polygon points="{poly}" fill="{MINT}" fill-opacity="0.6" stroke="{TEXT}" stroke-width="0.8"/>'
            )
        for x, dash in vlines:
            d = f' stroke-dasharray="{dash}"' if dash else ""
            out.append(
                f'<line x1="{sx(x):.1f}" y1="{top}" x2="{sx(x):.1f}" y2="{bottom}" stroke="{TEXT}" stroke-width="1.2"{d}/>'
            )
        for x in rug or []:
            out.append(
                f'<line x1="{sx(x):.1f}" y1="{bottom - 8}" x2="{sx(x):.1f}" y2="{bottom}" stroke="{ACCENT}" '
                'stroke-width="2"/>'
            )
        for s in series:
            p = s["points"]
            if s.get("step"):
                path = []
                for j, (x, y) in enumerate(p):
                    if j:
                        path.append(f"{sx(x):.1f},{sy(p[j - 1][1]):.1f}")
                    path.append(f"{sx(x):.1f},{sy(y):.1f}")
                coords = " ".join(path)
            else:
                coords = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in p)
            dash = f' stroke-dasharray="{s["dash"]}"' if s.get("dash") else ""
            if s.get("label") or len(p) > 1:
                out.append(f'<polyline points="{coords}" fill="none" stroke="{s["color"]}" stroke-width="2"{dash}/>')
            if s.get("marker"):
                for x, y in p:
                    if s["marker"] == "square":
                        out.append(
                            f'<rect x="{sx(x) - 4:.1f}" y="{sy(y) - 4:.1f}" width="8" height="8" fill="{PAPER}" '
                            f'stroke="{s["color"]}" stroke-width="2"/>'
                        )
                    else:
                        out.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="4.5" fill="{s["color"]}"/>')
            if s.get("label") and p:
                x, y = p[-1]
                out.append(
                    f'<text x="{sx(x) + 8:.1f}" y="{sy(y) + 4:.1f}" class="lbl" text-anchor="start" '
                    f'fill="{s["color"]}">{_e(s["label"])}</text>'
                )
        out.append("</svg>")
        return "".join(out)


def _banner_html(st: dict[str, str], reason: str, extra: str) -> str:
    """The decision as a word and a symbol in an Ink pill; the border style tells it apart in grayscale too."""
    return (
        f'<section class="banner" style="border:{st["border"]} {TEXT}" aria-label="Decision: {_e(st["label"])}">'
        '<p class="kicker">Decision</p><p class="verdict"><span class="pill">'
        f'<span class="sym" aria-hidden="true">{st["symbol"]}</span> {_e(st["label"])}</span></p>'
        f'<p class="reason">{_e(reason)}</p>{extra}</section>'
    )


def _marker(kind: str, x: float, y: float) -> str:
    if kind == "competitor":
        return (
            f'<rect x="{x - 6:.1f}" y="{y - 6:.1f}" width="12" height="12" fill="{PAPER}" stroke="{TEXT}" '
            'stroke-width="2.5"/>'
        )
    if kind == "judged":
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{ACCENT}" stroke="{TEXT}" stroke-width="1"/>'
    return (
        f'<path d="M{x:.1f} {y - 7:.1f} L{x + 7:.1f} {y:.1f} L{x:.1f} {y + 7:.1f} L{x - 7:.1f} {y:.1f} Z" '
        f'fill="{OTHER}" stroke="{TEXT}" stroke-width="1.5"/>'
    )


# The brand kit's mbyt-mark-light.svg, inlined (never recoloured), with a class and a label for the page.
MARK_SVG = MARK_LIGHT_SVG.replace(
    '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160"',
    '<svg class="mark" xmlns="http://www.w3.org/2000/svg" width="56" height="56" role="img" '
    'aria-label="mbyt: Measure Before You Train"',
    1,
)

LEGEND = (
    '<p class="legend"><svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">'
    f'<rect x="2" y="2" width="12" height="12" fill="{PAPER}" stroke="{TEXT}" stroke-width="2.5"/></svg> '
    'competitor that reads nothing (or the rule named)   <svg viewBox="0 0 16 16" width="14" height="14" '
    f'aria-hidden="true"><circle cx="8" cy="8" r="7" fill="{ACCENT}"/></svg> system judged   '
    '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M8 1 L15 8 L8 15 L1 8 Z" '
    f'fill="{OTHER}" stroke="{TEXT}" stroke-width="1.2"/></svg> other systems</p>'
)

CSS = f"""/* Contrast ratios (WCAG 2.1): see the module docstring of mbyt/report.py. All text pairs pass AA. */
@page {{ size: @PAPER@; margin: 14mm 12mm; }}
* {{ box-sizing: border-box; }}
html {{ background: {PAGE_BG}; }}
body {{ margin: 0; color: {TEXT}; background: {PAGE_BG}; font: 17px/1.5 {SERIF}; }}
.page {{ max-width: 880px; margin: 0 auto; padding: 28px 24px 40px; border-top: 14px solid {ACCENT}; }}
.top {{ display: flex; gap: 16px; align-items: flex-start; border-bottom: 1.5px solid {GRID}; padding-bottom: 14px; }}
.mark {{ flex: none; margin: 2px 0 0 -6px; }}
.brand {{ margin: 0; color: {MUTED}; font: 700 12px/1.6 {SANS}; letter-spacing: .14em; text-transform: uppercase; }}
.brand .word {{ color: {TEXT}; font-size: 18px; letter-spacing: 0; text-transform: none; margin-right: 6px; }}
h1, h2, h3 {{ font-family: {SANS}; font-weight: 700; color: {TEXT}; }}
h1 {{ margin: 2px 0 6px; font-size: 26px; line-height: 1.2; }}
h2 {{ font-size: 19px; margin: 0 0 8px; }}
h3 {{ font-size: 15px; margin: 16px 0 6px; }}
.sub {{ margin: 2px 0; color: {MUTED}; font-size: 15px; }}
section {{ margin: 24px 0 0; }}
h2, h3 {{ break-after: avoid; page-break-after: avoid; }}
.banner, .chart, table, .cm, .pair, .warn, .absent {{ break-inside: avoid; page-break-inside: avoid; }}
.banner {{ padding: 14px 18px; border-radius: 6px; }}
.banner .kicker {{ margin: 0; color: {MUTED}; font: 700 12px/1.6 {SANS}; letter-spacing: .14em; text-transform: uppercase; }}
.banner .verdict {{ margin: 6px 0 10px; }}
.pill {{ display: inline-block; background: {TEXT}; color: {PAPER}; border-radius: 999px; padding: 6px 22px;
  font: 700 22px/1.4 {SANS}; letter-spacing: .06em; }}
.pill .sym {{ display: inline-block; min-width: 1em; text-align: center; }}
.banner .reason {{ margin: 0; font-size: 17px; }}
.banner .as {{ margin: 6px 0 0; font-size: 14px; color: {MUTED}; }}
.chart {{ display: block; width: 100%; height: auto; margin: 6px 0; }}
.chart.square {{ max-width: 420px; }}
.chart text {{ font-family: {SANS}; fill: {TEXT}; }}
.chart .tick {{ font-size: 12px; fill: {MUTED}; }}
.chart .lbl, .chart .val {{ font-size: 13px; }}
.chart .axis {{ font-size: 12px; fill: {MUTED}; }}
.note, .src, .legend {{ color: {MUTED}; font-size: 14px; margin: 4px 0; }}
.legend {{ font-family: {SANS}; font-size: 13px; }}
.legend svg {{ vertical-align: -2px; }}
.absent {{ border-left: 4px solid {GRID}; padding: 6px 10px; margin: 6px 0; }}
.warn {{ border-left: 6px double {TEXT}; padding: 6px 10px; margin: 6px 0; font-weight: 600; }}
.warn::before {{ content: "Warning: "; font-family: {SANS}; text-transform: uppercase; letter-spacing: .08em; font-size: 13px; }}
.facts {{ margin: 6px 0; padding-left: 20px; }}
table {{ border-collapse: collapse; font-size: 14px; margin: 8px 0; }}
th {{ font-family: {SANS}; }}
.grid th, .grid td {{ border-bottom: 1px solid {GRID}; padding: 5px 8px; text-align: left; vertical-align: top; }}
.grid td.why {{ color: {MUTED}; }}
.v-confirmed {{ font-weight: 700; }}
.v-refuted {{ font-weight: 700; text-decoration: underline; }}
.cm {{ display: inline-block; vertical-align: top; margin: 0 22px 8px 0; }}
.confusion th, .confusion td {{ border: 1px solid {GRID}; padding: 4px 7px; text-align: center; min-width: 34px; }}
.confusion td {{ font-family: {SANS}; }}
.confusion thead th {{ font-weight: 600; font-size: 12px; }}
.confusion tbody th {{ text-align: right; font-weight: 600; }}
.confusion td.diag {{ font-weight: 800; outline: 2px solid {TEXT}; outline-offset: -2px; }}
.confusion td.right {{ background: {PAPER}; color: {MUTED}; white-space: nowrap; }}
.tag {{ font: 700 11px/1.4 {SANS}; border: 1px solid {ACCENT}; color: {ACCENT}; border-radius: 3px; padding: 0 4px; }}
.pair {{ display: flex; gap: 20px; align-items: flex-start; flex-wrap: wrap; }}
.pair .chart {{ flex: 1 1 360px; }}
a {{ color: {ACCENT}; }}
code {{ font-family: {MONO}; font-size: .85em; }}
.hash {{ word-break: break-all; }}
footer {{ margin-top: 30px; border-top: 1.5px solid {GRID}; padding-top: 10px; color: {MUTED}; font-size: 13px; }}
@media print {{
  .page {{ max-width: none; padding: 0 0 0; border-top-width: 8px; }}
  body {{ font-size: 11pt; }}
}}
"""


# ------------------------------------------------------------- card


CARD_W, CARD_H = 1200, 630
CARD_BAR_X, CARD_BAR_Y, CARD_BAR_W = 64, 330, 700  # result-card-template: bars start at 64, 700 px = 100%


def card_fields(results: Json, title: str, judge: Json | None = None) -> Json:
    """What the card says, shared by the SVG and the Pillow renderers.

    Only fields that come from the run, as mbyt prints them (one decimal, the same intervals): run name,
    decision, agent and baseline accuracy, costly errors, judge agreement (only when judge data is given:
    the test TPR and TNR, as `mbyt judge` prints them) and the date.
    """
    if kind_of(results) != "results":
        raise ReportError("a card needs the results.json written by measure")
    judged = results.get("judged_system") or next(iter(results["systems"]))
    s = results["systems"][judged]
    b = results["baseline"]
    limit = _limit_of(results)
    costly = s.get("costly")
    footer = []
    if costly:
        line = f"costly errors: {costly['missed']} of {costly['cases_that_matter']}"
        footer.append(line + (f", limit {limit}" if limit is not None else ""))
    if judge and judge.get("test"):
        t = judge["test"]
        footer.append(f"judge agreement: TPR {_p(t['tpr'])}, TNR {_p(t['tnr'])}")
    date = str(results.get("measured_at_utc", ""))[:10]
    if date:
        footer.append(date)
    lo, hi = s["ci95"]
    return {
        "title": title,
        "decision": DECISIONS[decision_code(results["decision"])] if "decision" in results else NO_DECISION,
        "agent_label": _short(f"AGENT · {judged}", 44),
        "agent": s["accuracy"],
        "agent_ci": (lo, hi),
        "agent_text": f"{_p(s['accuracy'])}  {_iv(s['ci95'])}",
        "base_label": _short(f"BASELINE · {b['system']}", 44) if b.get("system") else "NO-INPUT BASELINE",
        "base": b["accuracy"],
        "base_text": _p(b["accuracy"]),
        "footer": "   ·   ".join(footer),
    }


CARD_TITLE_ONE_LINE = 56  # characters that fit the 1072 px text width at 30 px
CARD_TITLE_PER_LINE = 70  # characters a line at 24 px, two lines at most


def _card_title(title: str) -> tuple[int, list[str]]:
    """Font size and lines of the card title: one line at 30 px, else wrapped on words into two at 24 px."""
    if len(title) <= CARD_TITLE_ONE_LINE:
        return 30, [title]
    lines: list[str] = []
    rest = title.split()
    while rest and len(lines) < 2:
        line = rest.pop(0)
        while rest and len(line) + 1 + len(rest[0]) <= CARD_TITLE_PER_LINE:
            line += " " + rest.pop(0)
        lines.append(line)
    if rest:  # longer than two lines: the second line ends in an ellipsis
        lines[-1] = _short(lines[-1] + " " + " ".join(rest), CARD_TITLE_PER_LINE)
    lines = [_short(x, CARD_TITLE_PER_LINE) for x in lines]  # a single word longer than a line
    return 24, lines


def _card_layout(f: Json) -> Json:
    """Sizes and positions shared by both renderers (result-card-template geometry)."""
    title_size, title_lines = _card_title(f["title"])
    label = f["decision"]["label"]
    pill_w = max(330, round(68 + 17.8 * len(label)))  # bold 24 px with 0.06 em tracking: about 17.8 px a letter
    x0, w = CARD_BAR_X, CARD_BAR_W
    lo, hi = f["agent_ci"]
    footer_size = 22 if len(f["footer"]) <= 70 else max(15, int(22 * 72 / len(f["footer"])))
    return {
        "title_lines": title_lines,
        "title_size": title_size,
        # one line sits on y=178; two lines on y=160 and y=190, both above the pill (y=206)
        "title_ys": [178] if len(title_lines) == 1 else [160, 190],
        "pill_w": pill_w,
        "agent_w": round(w * f["agent"], 1),
        "ci_x1": round(x0 + w * lo, 1),
        "ci_x2": round(x0 + w * hi, 1),
        "base_w": round(w * f["base"], 1),
        "base_x": round(x0 + w * f["base"], 1),
        "footer_size": footer_size,
    }


def card_svg(results: Json, title: str, judge: Json | None = None) -> str:
    """The result card as SVG, laid out like the brand kit's result-card-template.svg."""
    f = card_fields(results, title, judge)
    lay = _card_layout(f)
    d = f["decision"]
    x0, w = CARD_BAR_X, CARD_BAR_W
    caps = f'font-family=\'{SANS}\' font-weight="700" font-size="16" fill="{GREY}" letter-spacing="2.2"'
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_W}" height="{CARD_H}" viewBox="0 0 {CARD_W} {CARD_H}">',
        f'<rect width="{CARD_W}" height="{CARD_H}" fill="{CREAM}"/><rect width="{CARD_W}" height="14" fill="{BLUE}"/>',
        brand_mark(64, 56, 64, INK),
        f'<path fill="{INK}" d="{CARD_WORDMARK}"/><path fill="{GREY}" d="{CARD_LABEL}"/>',
        *(
            f'<text x="64" y="{y}" font-family=\'{SANS}\' font-size="{lay["title_size"]}" fill="{INK}">{_e(line)}</text>'
            for line, y in zip(lay["title_lines"], lay["title_ys"])
        ),
        f'<rect x="64" y="206" width="{lay["pill_w"]}" height="64" rx="32" fill="{INK}"/>',
        f'<text x="{64 + lay["pill_w"] / 2:g}" y="247" text-anchor="middle" font-family=\'{SANS}\' font-weight="700" '
        f'font-size="24" letter-spacing="1.44" fill="{CREAM}">{_e(d["label"])}</text>',
        f'<text x="{x0}" y="320" {caps}>{_e(f["agent_label"])}</text>',
        f'<rect x="{x0}" y="{CARD_BAR_Y}" width="{lay["agent_w"]:g}" height="44" rx="3" fill="{BLUE}"/>',
        f'<line x1="{lay["ci_x1"]:g}" y1="352" x2="{lay["ci_x2"]:g}" y2="352" stroke="{INK}" stroke-width="4"/>',
        f'<text x="{x0 + w + 20}" y="362" xml:space="preserve" font-family=\'{SANS}\' font-weight="700" '
        f'font-size="26" fill="{INK}">'
        f"{_e(f['agent_text'])}</text>",
        f'<text x="{x0}" y="430" {caps}>{_e(f["base_label"])}</text>',
        f'<rect x="{x0}" y="440" width="{lay["base_w"]:g}" height="44" rx="3" fill="{MINT}"/>',
        f'<text x="{x0 + w + 20}" y="472" font-family=\'{SANS}\' font-weight="700" font-size="26" fill="{INK}">'
        f"{_e(f['base_text'])}</text>",
        f'<line x1="{lay["base_x"]:g}" y1="300" x2="{lay["base_x"]:g}" y2="504" stroke="{INK}" stroke-width="3" '
        'stroke-dasharray="10 7"/>',
        f'<rect x="64" y="548" width="1072" height="1.5" fill="{RULE}"/>',
        f'<text x="64" y="590" xml:space="preserve" font-family=\'{SANS}\' font-size="{lay["footer_size"]}" fill="{GREY}">'
        f"{_e(f['footer'])}</text>",
        f'<text x="1136" y="590" text-anchor="end" font-family=\'{MONO}\' font-size="18" fill="{BLUE}">'
        "measure-before-you-train</text>",
        "</svg>\n",
    ]
    return "".join(out)


def write_card(results: Json, title: str, path: str | Path, judge: Json | None = None) -> str:
    """Writes the card. .svg needs nothing; .png uses CairoSVG, else Pillow. Returns the renderer used."""
    path = Path(path)
    svg = card_svg(results, title, judge)
    if path.suffix.lower() == ".svg":
        path.write_text(svg, encoding="utf-8")
        return "svg"
    try:
        import cairosvg
    except ImportError:
        pass
    else:
        cairosvg.svg2png(bytestring=svg.encode("utf-8"), write_to=str(path), output_width=1200, output_height=630)
        return "cairosvg"
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise ReportError(
            '--card as PNG needs CairoSVG (or Pillow): pip install "measure-before-you-train[report]". '
            "Or ask for an SVG card: --card card.svg"
        ) from None
    _card_pillow(card_fields(results, title, judge), path, Image, ImageDraw, ImageFont)
    return "pillow"


def _card_pillow(f: Json, path: Path, image: Any, image_draw: Any, image_font: Any) -> None:
    """The same layout without CairoSVG: text in DejaVu (the mark and wordmark become plain text)."""

    def font(size: int, bold: bool = False, mono: bool = False) -> Any:
        names = (
            ("DejaVuSansMono.ttf",)
            if mono
            else ("DejaVuSans-Bold.ttf", "Arial Bold.ttf")
            if bold
            else ("DejaVuSans.ttf", "Arial.ttf")
        )
        for name in names:
            try:
                return image_font.truetype(name, size)
            except OSError:
                continue
        return image_font.load_default(size=size)

    lay = _card_layout(f)
    x0, w = CARD_BAR_X, CARD_BAR_W
    im = image.new("RGB", (CARD_W, CARD_H), CREAM)
    g = image_draw.Draw(im)
    g.rectangle((0, 0, CARD_W, 13), fill=BLUE)
    g.text((64, 104), "mbyt", font=font(40, True), fill=INK, anchor="ls")
    g.text((1136, 96), "RESULT CARD", font=font(16, True), fill=GREY, anchor="rs")
    for line, y in zip(lay["title_lines"], lay["title_ys"]):
        g.text((64, y), line, font=font(lay["title_size"] - 4), fill=INK, anchor="ls")
    g.rounded_rectangle((64, 206, 64 + lay["pill_w"], 270), 32, fill=INK)
    g.text((64 + lay["pill_w"] / 2, 247), f["decision"]["label"], font=font(22, True), fill=CREAM, anchor="ms")
    g.text((x0, 320), f["agent_label"], font=font(15, True), fill=GREY, anchor="ls")
    g.rounded_rectangle((x0, CARD_BAR_Y, x0 + lay["agent_w"], CARD_BAR_Y + 44), 3, fill=BLUE)
    g.line((lay["ci_x1"], 352, lay["ci_x2"], 352), fill=INK, width=4)
    g.text((x0 + w + 20, 362), f["agent_text"], font=font(24, True), fill=INK, anchor="ls")
    g.text((x0, 430), f["base_label"], font=font(15, True), fill=GREY, anchor="ls")
    g.rounded_rectangle((x0, 440, x0 + lay["base_w"], 484), 3, fill=MINT)
    g.text((x0 + w + 20, 472), f["base_text"], font=font(24, True), fill=INK, anchor="ls")
    for y in range(300, 504, 17):  # dashes of 10, gaps of 7
        g.line((lay["base_x"], y, lay["base_x"], min(y + 10, 504)), fill=INK, width=3)
    g.rectangle((64, 548, 1136, 549), fill=RULE)
    g.text((64, 590), f["footer"], font=font(lay["footer_size"] - 2), fill=GREY, anchor="ls")
    g.text((1136, 590), "measure-before-you-train", font=font(16, mono=True), fill=BLUE, anchor="rs")
    im.save(path, "PNG")


# ------------------------------------------------------------- pdf


def write_pdf(html: str, path: str | Path, paper: str = "a4") -> None:
    try:
        from weasyprint import CSS as WeasyCSS
        from weasyprint import HTML
    except ImportError:
        raise ReportError(
            '--pdf needs WeasyPrint, which is not installed: pip install "measure-before-you-train[report]" '
            "(or pip install weasyprint). The HTML page needs nothing."
        ) from None
    size = "A4" if paper == "a4" else "Letter"
    HTML(string=html).write_pdf(
        str(path), stylesheets=[WeasyCSS(string=f"@page {{ size: {size}; margin: 14mm 12mm; }}")]
    )


# ------------------------------------------------------------- threshold --json


def threshold_curve(
    fields: list[str], rows: list[dict[str, Any]], name: str, cost_miss: float = 10.0, cost_alarm: float = 1.0
) -> list[Json]:
    """Missed cases that matter, false alarms and cost at every threshold seen on the sheet (all cases)."""
    from .tools import _column

    scores = _column(fields, rows, name, "score")
    matters = [_flag(r.get("matters", ""), "matters", r.get("id", "?")) for r in rows]
    out = []
    for t in sorted({0.0, 1.0, *scores}):
        miss = sum(1 for s, m in zip(scores, matters) if m and s < t)
        alarm = sum(1 for s, m in zip(scores, matters) if not m and s >= t)
        out.append(
            {
                "threshold": round(t, 4),
                "missed": miss,
                "false_alarms": alarm,
                "cost": cost_miss * miss + cost_alarm * alarm,
            }
        )
    return out


# ------------------------------------------------------------- command line


def build(
    results_path: str,
    extra_paths: Sequence[str] = (),
    sheet: str | Path | None = None,
    expect: str | Path | None = None,
    title: str | None = None,
    paper: str = "a4",
) -> Report:
    main = json.loads(Path(results_path).read_text(encoding="utf-8"))
    extras = [(p, json.loads(Path(p).read_text(encoding="utf-8"))) for p in extra_paths]
    return Report(main, results_path, extras, sheet=sheet, expect=expect, title=title, paper=paper)


def cmd_report(args: argparse.Namespace) -> int:
    extra = [p for group in args.extra for p in group]
    rep = build(args.results, extra, sheet=args.sheet, expect=args.expect, title=args.title, paper=args.paper)
    page = rep.html()
    out = Path(args.out)
    out.write_text(page, encoding="utf-8")
    print(f"Report written to {out}")
    if args.pdf:
        pdf = out.with_suffix(".pdf") if args.pdf is True else Path(args.pdf)
        write_pdf(page, pdf, args.paper)
        print(f"PDF ({'A4' if args.paper == 'a4' else 'Letter'}) written to {pdf}")
    if args.card:
        judge = next((data for _, k, data in rep.extras if k == "judge"), None)
        used = write_card(rep.main, rep.title, args.card, judge)
        print(f"Card written to {args.card} ({used})")
    return 0


def add_parser(sub: Any) -> None:
    """Registers 'report' on the command line's subparsers."""
    p = sub.add_parser("report", help="one self-contained HTML page (and PDF, PNG card) from results.json")
    p.add_argument("results", help="results.json from measure (or the JSON of another tool)")
    p.add_argument("-o", "--out", default="report.html", help="HTML file to write (default report.html)")
    p.add_argument(
        "--pdf",
        nargs="?",
        const=True,
        metavar="PDF",
        help="also write a PDF (default: next to the HTML); needs [report]",
    )
    p.add_argument("--paper", choices=["a4", "letter"], default="a4")
    p.add_argument(
        "--card", metavar="PNG", help="also write a 1200x630 result card (.png needs [report]; .svg needs nothing)"
    )
    p.add_argument("--sheet", metavar="CSV", help="the label sheet, for the confusion matrix")
    p.add_argument(
        "--with",
        dest="extra",
        action="append",
        nargs="+",
        default=[],
        metavar="JSON",
        help="JSON of threshold, calibration, stability, curve, judge, transitions, passall, or an earlier results.json",
    )
    p.add_argument("--expect", metavar="JSON", help="the expectations file: task name, and its hash in the footer")
    p.add_argument("--title", help="name of the agent and task (default: 'task' in --expect)")
    p.set_defaults(fn=cmd_report)
