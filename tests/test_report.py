"""Tests of mbyt report. Run with:  python -m pytest  (or python -m unittest discover tests)

Snapshots: tests/report/snapshots/<case>.html, built from the fixtures in tests/report/fixtures
(the JSON the kit's commands write on the bundled examples). After an intended change of the page:
    MBYT_UPDATE_SNAPSHOTS=1 python -m unittest tests.test_report
"""

import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mbyt import report  # noqa: E402
from mbyt._brand import PALETTE  # noqa: E402
from mbyt.cli import main  # noqa: E402

FIX = ROOT / "tests" / "report" / "fixtures"
SNAP = ROOT / "tests" / "report" / "snapshots"
EX = ROOT / "examples"

# case -> (main JSON, --with JSONs, --sheet, --expect)
CASES = {
    "tickets_round1": (
        "tickets_results.json",
        ["tickets_threshold.json", "tickets_calibration.json", "tickets_stability.json", "tickets_curve.json"],
        EX / "tickets" / "labels.csv",
        EX / "tickets" / "expectations.json",
    ),
    "tickets_round2": (
        "tickets_results_round2.json",
        ["tickets_results.json"],
        EX / "tickets" / "labels_round2.csv",
        EX / "tickets" / "expectations_round2.json",
    ),
    "routing": (
        "routing_results.json",
        ["routing_threshold.json", "routing_calibration.json", "routing_stability.json"],
        EX / "routing" / "labels.csv",
        EX / "routing" / "expectations.json",
    ),
    "extraction": (
        "extraction_results.json",
        ["extraction_passall.json"],
        None,
        EX / "extraction" / "expectations.json",
    ),
    "judge": ("judge.json", [], None, None),
    "workflow": ("workflow_transitions.json", [], None, None),
}


def build(case):
    main_json, extras, sheet, expect = CASES[case]
    return report.build(str(FIX / main_json), [str(FIX / x) for x in extras], sheet=sheet, expect=expect)


class Text(HTMLParser):
    """Visible text of the page: everything but <style> and attributes."""

    def __init__(self):
        super().__init__()
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


NUMBER = re.compile(r"\d+(?:\.\d+)?")


def renderings(value) -> set:
    """The ways the report may write a number read from a file."""
    out = set()
    if isinstance(value, bool):
        return out
    if isinstance(value, (int, float)):
        v = float(value)
        out |= {
            str(value),
            f"{v:g}",
            f"{abs(v):g}",
            f"{abs(100 * v):.1f}",
            f"{abs(100 * v):.0f}",
            f"{abs(v):.2f}",
            f"{abs(v):.3f}",
            f"{abs(v):.4f}",
        }
        if v == int(v):
            out.add(str(abs(int(v))))
    elif isinstance(value, str):
        out |= set(NUMBER.findall(value))
    elif isinstance(value, dict):
        for k, x in value.items():
            out |= renderings(k) | renderings(x)
    elif isinstance(value, list):
        for x in value:
            out |= renderings(x)
    return out


class Snapshots(unittest.TestCase):
    def test_snapshots(self):
        update = os.environ.get("MBYT_UPDATE_SNAPSHOTS") == "1"
        SNAP.mkdir(parents=True, exist_ok=True)
        for case in CASES:
            with self.subTest(case=case):
                page = build(case).html()
                path = SNAP / f"{case}.html"
                if update or not path.exists():
                    path.write_text(page, encoding="utf-8")
                self.assertEqual(
                    page,
                    path.read_text(encoding="utf-8"),
                    f"{case}: the page changed. If intended: MBYT_UPDATE_SNAPSHOTS=1",
                )

    def test_deterministic(self):
        for case in CASES:
            self.assertEqual(build(case).html(), build(case).html())

    def test_every_number_comes_from_the_inputs(self):
        for case, (main_json, extras, _, expect) in CASES.items():
            with self.subTest(case=case):
                rep = build(case)
                page = rep.html()
                allowed = set(report.FIXED_NUMBERS) | renderings(" ".join(rep.derived))
                for name in [main_json, *extras]:
                    allowed |= renderings(json.loads((FIX / name).read_text(encoding="utf-8")))
                    allowed |= renderings(name)
                if expect:
                    allowed |= renderings(json.loads(Path(expect).read_text(encoding="utf-8")))
                    allowed |= renderings(Path(expect).name)
                    allowed.add(report.file_sha256(expect))
                    allowed |= renderings(report.file_sha256(expect))
                if CASES[case][2]:
                    allowed |= renderings(Path(CASES[case][2]).name)
                parser = Text()
                parser.feed(page)
                text = " ".join(parser.parts)
                stray = sorted({n for n in NUMBER.findall(text) if n not in allowed})
                self.assertEqual(stray, [], f"{case}: numbers not read from the inputs nor listed as derived")

    def test_derived_numbers_are_only_ticks_counts_and_confusion(self):
        rep = build("tickets_round1")
        rep.html()
        reasons = set(rep.derived.values())
        self.assertLessEqual(
            reasons,
            {
                "axis tick",
                "confusion count computed from the sheet",
                "count of classes not listed in the header",
                "count of classes in the sample",
            },
        )

    def test_no_external_requests(self):
        for case in CASES:
            page = build(case).html()
            self.assertNotRegex(page, r"(?i)(src|href)\s*=|url\(\s*['\"]?http|@import|<script|<link")


class Content(unittest.TestCase):
    def test_banner_per_outcome(self):
        cases = {
            "not shown": "NOT SHOWN",
            "STOP": "NOT SHOWN",
            "worse": "WORSE",
            "FIX AND RE-MEASURE": "FIX AND RE-MEASURE",
            "SHIP, AND RE-MEASURE ON CHANGE": "SHIP",
            "UNDECIDED": "UNDECIDED",
        }
        base = json.loads((FIX / "tickets_results.json").read_text(encoding="utf-8"))
        for outcome, label in cases.items():
            base["decision"] = {"outcome": outcome, "reason": "because"}
            page = report.Report(base, "r.json").html()
            self.assertIn(f"</span> {label}</span></p>", page, outcome)

    def test_decision_code_wins(self):
        self.assertEqual(report.decision_code({"code": "fix", "outcome": "anything"}), "fix")

    def test_confusion_absent_without_sheet(self):
        page = report.build(str(FIX / "tickets_results.json")).html()
        self.assertIn("Pass the label sheet with <code>--sheet labels.csv</code>", page)

    def test_confusion_refuses_another_sample(self):
        page = report.build(str(FIX / "tickets_results.json"), sheet=EX / "tickets" / "labels_round2.csv").html()
        self.assertIn("It is not the same labelled sample", page)

    def test_confusion_counts_match_per_class(self):
        rep = build("tickets_round2")
        page = rep.html()
        self.assertIn('<td class="diag" style="background:rgba(153,213,204,0.869)">73</td>', page)
        self.assertIn("73 of 84", page)

    def test_limit_line_and_over_limit_label(self):
        page = build("tickets_round1").html()
        self.assertIn("limit 2, written before", page)
        self.assertIn("18 of 22 missed · over the limit", page)

    def test_too_many_classes(self):
        page = build("extraction").html()
        self.assertIn("Not drawn: the answers take", page)
        self.assertIn("By field", page)

    def test_footer(self):
        page = build("tickets_round1").html()
        self.assertIn(
            "32edccdcc2e658d33725eb47251844b795b77873defb4fe56249edc24eaf96ee</code> (matches the lock)", page
        )
        kit = json.loads((FIX / "tickets_results.json").read_text(encoding="utf-8"))["kit_version"]
        self.assertIn(f"kit {kit}", page)
        self.assertNotIn(str(ROOT), page)

    def test_only_brand_colours(self):
        allowed = {c.lower() for c in PALETTE}
        results = json.loads((FIX / "tickets_results_round2.json").read_text(encoding="utf-8"))
        judge = json.loads((FIX / "judge.json").read_text(encoding="utf-8"))
        docs = {case: build(case).html() for case in CASES}
        docs["card"] = report.card_svg(results, "t", judge)
        for name, doc in docs.items():
            with self.subTest(doc=name):
                hexes = {h.lower() for h in re.findall(r"#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b", doc)}
                self.assertLessEqual(hexes, allowed)
                rgba = set(re.findall(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", doc))
                self.assertLessEqual(rgba, {("153", "213", "204")})  # mint, faded
                self.assertNotRegex(doc, r"(?i)gradient|drop-shadow|box-shadow|text-shadow")

    def test_official_mark_inlined(self):
        page = build("tickets_round1").html()
        self.assertIn('aria-label="mbyt: Measure Before You Train"', page)
        body = report.MARK_LIGHT_SVG.split(">", 1)[1].rsplit("</svg>", 1)[0]  # the kit's mark, unchanged
        self.assertIn(body, page)

    def test_brand_copy_matches_the_kit(self):
        # The wheel cannot read brand/ at run time, so _brand.py carries a copy; it must stay identical.
        kit = ROOT / "brand"
        if not (kit / "mbyt-mark-light.svg").exists():
            self.skipTest("brand/ not in this checkout")
        from mbyt import _brand

        self.assertEqual(
            _brand.MARK_LIGHT_SVG.strip(), (kit / "mbyt-mark-light.svg").read_text(encoding="utf-8").strip()
        )
        template = (kit / "result-card-template.svg").read_text(encoding="utf-8")
        for part in (_brand.CARD_WORDMARK, _brand.CARD_LABEL, _brand.mark(64, 56, 64, _brand.INK)):
            self.assertIn(part, template)
        brand_md = (kit / "BRAND.md").read_text(encoding="utf-8")
        for colour in PALETTE:
            self.assertIn(colour.lower(), brand_md.lower())

    def test_unknown_file(self):
        with self.assertRaises(report.ReportError):
            report.Report({"hello": 1}, "x.json")


class Outputs(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def run_cli(self, *argv):
        with redirect_stdout(io.StringIO()):
            return main(list(argv))

    def test_cli_html_and_svg_card(self):
        out, card = self.tmp / "r.html", self.tmp / "c.svg"
        code = self.run_cli(
            "report",
            str(FIX / "tickets_results_round2.json"),
            "-o",
            str(out),
            "--card",
            str(card),
            "--expect",
            str(EX / "tickets" / "expectations_round2.json"),
        )
        self.assertEqual(code, 0)
        self.assertIn("<!DOCTYPE html>", out.read_text(encoding="utf-8"))
        svg = card.read_text(encoding="utf-8")
        self.assertIn('width="1200" height="630"', svg)
        self.assertIn("SHIP", svg)
        self.assertIn("92.7%", svg)
        self.assertIn("1 of 19", svg)
        self.assertNotIn("judge agreement", svg)

    def test_card_layout_follows_the_template(self):
        results = json.loads((FIX / "tickets_results_round2.json").read_text(encoding="utf-8"))
        svg = report.card_svg(results, "Round 2")
        acc = results["systems"][results["judged_system"]]["accuracy"]
        base = results["baseline"]["accuracy"]
        self.assertIn(f'width="{round(700 * acc, 1):g}" height="44" rx="3" fill="#2456C8"', svg)
        self.assertIn(f'width="{round(700 * base, 1):g}" height="44" rx="3" fill="#99D5CC"', svg)
        x = f"{round(64 + 700 * base, 1):g}"
        self.assertIn(f'<line x1="{x}" y1="300" x2="{x}" y2="504" stroke="#12324A" stroke-width="3" ', svg)
        self.assertIn('stroke-dasharray="10 7"', svg)
        self.assertRegex(svg, r'<rect x="64" y="206" width="\d+" height="64" rx="32" fill="#12324A"/>')
        self.assertIn(results["measured_at_utc"][:10], svg)

    def test_card_long_title_wraps_without_losing_words(self):
        results = json.loads((FIX / "tickets_results_round2.json").read_text(encoding="utf-8"))
        title = "Route a support ticket to one of five queues, and escalate the ones that cannot wait."
        svg = report.card_svg(results, title)
        self.assertNotIn("…", svg)
        self.assertIn('y="160" font-family', svg)
        self.assertIn('y="190" font-family', svg)
        self.assertIn(">that cannot wait.</text>", svg)
        size, lines = report._card_title(title)
        self.assertEqual((size, " ".join(lines)), (24, title))
        self.assertTrue(all(len(x) <= report.CARD_TITLE_PER_LINE for x in lines))
        size, lines = report._card_title("Round 2")
        self.assertEqual((size, lines), (30, ["Round 2"]))
        size, lines = report._card_title(" ".join(["word"] * 60))
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[1].endswith("…"))

    def test_card_judge_agreement_only_with_judge_data(self):
        results = json.loads((FIX / "tickets_results_round2.json").read_text(encoding="utf-8"))
        judge = json.loads((FIX / "judge.json").read_text(encoding="utf-8"))
        self.assertNotIn("judge agreement", report.card_svg(results, "t"))
        svg = report.card_svg(results, "t", judge)
        t = judge["test"]
        self.assertIn(f"judge agreement: TPR {100 * t['tpr']:.1f}%, TNR {100 * t['tnr']:.1f}%", svg)
        card = self.tmp / "c.svg"
        self.run_cli(
            "report", str(FIX / "tickets_results_round2.json"), "-o", str(self.tmp / "r.html"),
            "--with", str(FIX / "judge.json"), "--card", str(card),
        )  # fmt: skip
        self.assertIn("judge agreement", card.read_text(encoding="utf-8"))

    def test_pdf_without_weasyprint(self):
        with mock.patch.dict(sys.modules, {"weasyprint": None}), self.assertRaises(report.ReportError) as ctx:
            report.write_pdf("<html></html>", self.tmp / "r.pdf")
        self.assertIn("measure-before-you-train[report]", str(ctx.exception))

    def test_cli_pdf_error_is_clean(self):
        with (
            mock.patch.dict(sys.modules, {"weasyprint": None}),
            mock.patch("sys.stderr", new_callable=io.StringIO) as err,
        ):
            code = self.run_cli("report", str(FIX / "tickets_results.json"), "-o", str(self.tmp / "r.html"), "--pdf")
        self.assertEqual(code, 1)
        self.assertIn("needs WeasyPrint", err.getvalue())

    def test_png_card_without_any_renderer(self):
        results = json.loads((FIX / "tickets_results.json").read_text(encoding="utf-8"))
        with (
            mock.patch.dict(sys.modules, {"cairosvg": None, "PIL": None}),
            self.assertRaises(report.ReportError),
        ):
            report.write_card(results, "t", self.tmp / "c.png")

    def test_png_card_pillow_fallback(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow not installed")
        results = json.loads((FIX / "tickets_results.json").read_text(encoding="utf-8"))
        with mock.patch.dict(sys.modules, {"cairosvg": None}):
            used = report.write_card(results, "t", self.tmp / "c.png")
        self.assertEqual(used, "pillow")
        from PIL import Image

        with Image.open(self.tmp / "c.png") as img:
            self.assertEqual(img.size, (1200, 630))

    def test_tool_json_outputs(self):
        sheet = str(EX / "tickets" / "labels_tools.csv")
        for argv, kind in (
            (["threshold", sheet, "--system", "model", "--json"], "threshold"),
            (["calibration", sheet, "--system", "model", "-o"], "calibration"),
            (["stability", sheet, "--system", "model", "-o"], "stability"),
        ):
            path = self.tmp / f"{kind}.json"
            self.assertEqual(self.run_cli(*argv, str(path)), 0)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(report.kind_of(data), kind)
        self.assertEqual(
            json.loads((self.tmp / "threshold.json").read_text(encoding="utf-8")),
            json.loads((FIX / "tickets_threshold.json").read_text(encoding="utf-8")),
        )


if __name__ == "__main__":
    unittest.main()
