"""Run with:  python -m unittest discover tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mbyt.core import (SheetError, draw_sample, fingerprint, load_expectations, load_sheet,  # noqa: E402
                       lock_expectations, measure, write_csv)
from mbyt.stats import cohen_kappa, margin_at, wilson  # noqa: E402

EXAMPLE = ROOT / "examples" / "tickets"
FIELDS = ["id", "thread", "label", "matters", "pred.a", "acted.a"]


def sheet_from(rows):
    tmp = Path(tempfile.mkdtemp()) / "sheet.csv"
    write_csv(tmp, FIELDS, rows)
    return load_sheet(tmp)


def make_rows(n_right, n_wrong, missed, matter=10):
    """100 cases, 60% class x. System 'a' is right on n_right of them."""
    rows = []
    for i in range(100):
        label = "x" if i < 60 else "y"
        rows.append({"id": f"c{i}", "thread": f"t{i}", "label": label, "matters": int(i >= 100 - matter),
                     "pred.a": label if i < n_right else ("y" if label == "x" else "x"),
                     "acted.a": 1})
    for r in [r for r in rows if r["matters"]][:missed]:
        r["acted.a"] = 0
    assert n_right + n_wrong == 100
    return rows


class Stats(unittest.TestCase):
    def test_wilson_known_value(self):
        lo, hi = wilson(50, 100)
        self.assertAlmostEqual(lo, 0.4038, places=3)
        self.assertAlmostEqual(hi, 0.5962, places=3)

    def test_margin_shrinks_with_n(self):
        self.assertGreater(margin_at(100), margin_at(200))

    def test_kappa(self):
        self.assertEqual(cohen_kappa(["a", "b", "a"], ["a", "b", "a"]), 1.0)
        self.assertAlmostEqual(cohen_kappa(["a", "a", "b", "b"], ["a", "b", "a", "b"]), 0.0)


class Decision(unittest.TestCase):
    EXP = {"system": "a", "max_missed_costly": 1, "expectations": []}

    def test_stop_when_not_better_than_dumb(self):
        result = measure(sheet_from(make_rows(62, 38, 0)), self.EXP, n_boot=500)
        self.assertEqual(result["baseline"]["always_answers"], "x")
        self.assertEqual(result["decision"]["outcome"], "STOP")

    def test_fix_when_too_many_costly_misses(self):
        result = measure(sheet_from(make_rows(95, 5, 3)), self.EXP, n_boot=500)
        self.assertEqual(result["systems"]["a"]["costly"]["missed"], 3)
        self.assertEqual(result["decision"]["outcome"], "FIX AND RE-MEASURE")

    def test_ship(self):
        result = measure(sheet_from(make_rows(95, 5, 1)), self.EXP, n_boot=500)
        self.assertEqual(result["decision"]["outcome"], "SHIP, AND RE-MEASURE ON CHANGE")

    def test_acting_on_everything_is_not_a_pass(self):
        rows = make_rows(95, 5, 0)
        exp = dict(self.EXP, max_false_alarms=20)
        result = measure(sheet_from(rows), exp, n_boot=500)
        self.assertEqual(result["systems"]["a"]["costly"]["false_alarms"], 90)
        self.assertEqual(result["decision"]["outcome"], "FIX AND RE-MEASURE")

    def test_undecided_without_a_limit(self):
        result = measure(sheet_from(make_rows(95, 5, 0)), {"system": "a", "expectations": []}, n_boot=500)
        self.assertEqual(result["decision"]["outcome"], "UNDECIDED")

    def test_same_seed_same_intervals(self):
        sheet = sheet_from(make_rows(80, 20, 0))
        self.assertEqual(measure(sheet, n_boot=300, seed=3)["systems"], measure(sheet, n_boot=300, seed=3)["systems"])


class Sheet(unittest.TestCase):
    def test_unlabelled_row_is_refused(self):
        rows = make_rows(90, 10, 0)
        rows[0]["label"] = ""
        with self.assertRaises(SheetError):
            sheet_from(rows)

    def test_fingerprint_ignores_predictions(self):
        a, b = make_rows(90, 10, 0), make_rows(70, 30, 0)
        self.assertEqual(fingerprint(sheet_from(a)), fingerprint(sheet_from(b)))

    def test_sample_weights_average_one(self):
        rows = [{"id": str(i), "kind": "rare" if i < 20 else "common"} for i in range(1000)]
        picked = draw_sample(rows, 100, "kind", 15, seed=1)
        weights = [float(r["weight"]) for r in picked]
        self.assertAlmostEqual(sum(weights) / len(weights), 1.0, places=2)
        self.assertGreaterEqual(sum(1 for r in picked if r["kind"] == "rare"), 15)

    def test_lock_detects_edits(self):
        tmp = Path(tempfile.mkdtemp()) / "e.json"
        tmp.write_text(json.dumps({"system": "a", "expectations": []}))
        lock_expectations(tmp)
        self.assertTrue(load_expectations(tmp)[1]["locked"])
        tmp.write_text(json.dumps({"system": "a", "max_missed_costly": 9, "expectations": []}))
        self.assertFalse(load_expectations(tmp)[1]["locked"])


class Example(unittest.TestCase):
    """The numbers printed in the field guide must come out of the code."""

    def test_round_1(self):
        exp, _ = load_expectations(EXAMPLE / "expectations.json")
        result = measure(load_sheet(EXAMPLE / "labels.csv"), exp)
        self.assertEqual(result["sample"]["cases"], 156)
        self.assertEqual(result["baseline"]["accuracy"], 0.541)
        self.assertEqual(result["systems"]["keyword"]["accuracy"], 0.5657)
        self.assertEqual(result["systems"]["keyword"]["costly"]["missed"], 18)
        self.assertEqual(result["systems"]["cautious"]["costly"]["missed"], 10)
        self.assertEqual(result["decision"]["outcome"], "STOP")

    def test_round_2(self):
        exp, _ = load_expectations(EXAMPLE / "expectations_round2.json")
        result = measure(load_sheet(EXAMPLE / "labels_round2.csv"), exp)
        self.assertEqual(result["systems"]["keyword_v2"]["accuracy"], 0.9267)
        self.assertEqual(result["systems"]["keyword_v2"]["costly"]["missed"], 1)
        self.assertEqual(result["decision"]["outcome"], "SHIP, AND RE-MEASURE ON CHANGE")


if __name__ == "__main__":
    unittest.main()
