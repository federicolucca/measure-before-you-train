"""Every command of the command line runs on the bundled examples and prints what it promises."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mbyt import cli  # noqa: E402

E = ROOT / "examples"

try:
    import sklearn  # noqa: F401

    HAVE_SKLEARN = True
except ImportError:
    HAVE_SKLEARN = False


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


class Commands(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def check(self, argv, *phrases, code=0):
        got, out, err = run(*argv)
        self.assertEqual(got, code, out + err)
        for phrase in phrases:
            self.assertIn(phrase, out + err)
        return out

    def test_margin(self):
        self.check(["margin", "50", "250"], "Wilson interval", "    50")

    def test_sample_and_lock(self):
        self.check(
            [
                "sample",
                E / "routing" / "production_log.csv",
                "-n",
                "40",
                "--stratify",
                "channel",
                "-o",
                self.tmp / "s.csv",
            ],
            "cases out of",
        )
        exp = self.tmp / "e.json"
        exp.write_text('{"system": "agent", "expectations": []}', encoding="utf-8")
        self.check(["lock", exp], "Locked e.json")

    def test_sample_refuses_a_missing_stratum_column(self):
        self.check(["sample", E / "routing" / "production_log.csv", "--stratify", "nope"], "error:", code=1)

    def test_measure_writes_both_files(self):
        out = self.check(
            [
                "measure",
                E / "routing" / "labels.csv",
                "--expect",
                E / "routing" / "expectations.json",
                "-o",
                self.tmp / "r.json",
                "--page",
                self.tmp / "p.md",
                "--resamples",
                "300",
            ],
            "DECISION: not shown",
            "Results written to",
            "One-page result written to",
        )
        self.assertIn("dumb: always billing", out)

    def test_measure_by_field(self):
        self.check(
            ["measure", E / "extraction" / "labels.csv", "--vs", "firstmatch", "--by", "field", "--resamples", "200"],
            "By field:",
        )

    def test_compare(self):
        self.check(
            ["compare", E / "routing" / "results.json", E / "routing" / "results_with_competitors.json"],
            "accuracy before",
        )
        self.check(
            ["compare", E / "tickets" / "results.json", E / "tickets" / "results_round2.json"],
            "WARNING: the two results were measured on different labelled samples",
            code=2,
        )

    def test_agree(self):
        self.check(
            [
                "agree",
                E / "routing" / "labels.csv",
                E / "routing" / "second_annotator.csv",
                "--disagreements",
                self.tmp / "d.csv",
            ],
            "Cohen's kappa",
        )
        self.check(["kappa", E / "tickets" / "labels_round2.csv", E / "tickets" / "second_annotator.csv"], "kappa")

    def test_dumb(self):
        self.check(
            ["dumb", E / "routing" / "labels.csv", "--key", "channel", "-o", self.tmp / "d.csv"], "pred.dumb_memory"
        )
        self.check(["dumb", E / "routing" / "labels.csv", "-o", self.tmp / "d2.csv"], "Tip: --key")

    def test_threshold_calibration_stability(self):
        t = E / "tickets" / "labels_tools.csv"
        self.check(["threshold", t, "--system", "model", "-o", self.tmp / "t.csv"], "threshold chosen for the cost")
        self.check(["calibration", t, "--system", "model"], "Expected calibration error")
        self.check(["stability", t, "--system", "model"], "asked twice")
        self.check(["stability", t], "error:", code=1)

    def test_stability_runs(self):
        sheet = self.tmp / "runs.csv"
        sheet.write_text("id,label,pred.r1,pred.r2\n1,x,x,x\n2,y,x,y\n", encoding="utf-8")
        self.check(["stability", sheet, "--runs", "r1", "r2"], "2 runs of the same system")

    def test_passall(self):
        self.check(
            [
                "passall",
                E / "extraction" / "labels.csv",
                "--vs",
                "firstmatch",
                "--blocking",
                "total,vat_id",
                "--resamples",
                "200",
                "-o",
                self.tmp / "p.json",
            ],
            "Pass-all rate",
            "fails on",
        )

    def test_judge(self):
        self.check(
            [
                "judge",
                E / "judge" / "labels.csv",
                "--system",
                "judge",
                "--apply",
                E / "judge" / "production.csv",
                "--resamples",
                "200",
                "-o",
                self.tmp / "j.json",
            ],
            "Corrected with the test TPR and TNR",
        )

    def test_transitions(self):
        self.check(
            [
                "transitions",
                E / "workflow" / "cases.csv",
                "--states",
                "parse_request,choose_tool,find_order,read_policy,cancel_order,issue_refund,reply",
                "-o",
                self.tmp / "t.csv",
            ],
            "Hottest cells",
        )

    @unittest.skipUnless(HAVE_SKLEARN, "scikit-learn not installed")
    def test_baseline_and_curve(self):
        t = E / "tickets" / "labels_tools.csv"
        self.check(["baseline", t, "-o", self.tmp / "b.csv"], "pred.tfidf_lr")
        self.check(["curve", t, "--sizes", "10", "50", "--repeats", "2", "-o", self.tmp / "c.json"], "Floor:")

    @unittest.skipIf(HAVE_SKLEARN, "scikit-learn is installed")
    def test_baseline_without_sklearn_says_what_to_install(self):
        self.check(["baseline", E / "tickets" / "labels_tools.csv", "-o", self.tmp / "b.csv"], "scikit-learn", code=1)


if __name__ == "__main__":
    unittest.main()
