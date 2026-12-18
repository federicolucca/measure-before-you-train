"""Run with:  python -m pytest   (or: python -m unittest discover tests)"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mbyt.core import (  # noqa: E402
    SheetError,
    breakdown,
    draw_sample,
    fingerprint,
    load_expectations,
    load_sheet,
    lock_expectations,
    measure,
    write_csv,
)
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
        rows.append(
            {
                "id": f"c{i}",
                "thread": f"t{i}",
                "label": label,
                "matters": int(i >= 100 - matter),
                "pred.a": label if i < n_right else ("y" if label == "x" else "x"),
                "acted.a": 1,
            }
        )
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
        self.assertEqual(result["decision"]["outcome"], "not shown")

    def test_worse_when_the_whole_interval_is_below_zero(self):
        result = measure(sheet_from(make_rows(20, 80, 0)), self.EXP, n_boot=500)
        self.assertEqual(result["decision"]["outcome"], "worse")
        self.assertIn("lies entirely below zero", result["decision"]["reason"])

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
    def test_missing_pred_column_names_found_columns(self):
        tmp = Path(tempfile.mkdtemp()) / "bad.csv"
        write_csv(
            tmp,
            ["id", "label", "prediction"],
            [{"id": "c1", "label": "x", "prediction": "x"}],
        )
        with self.assertRaises(SheetError) as caught:
            load_sheet(tmp)
        message = str(caught.exception)
        self.assertIn("found columns: id, label, prediction", message)
        self.assertIn("expected e.g. 'pred.agent'", message)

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
        self.assertEqual(result["decision"]["outcome"], "not shown")

    def test_round_2(self):
        exp, _ = load_expectations(EXAMPLE / "expectations_round2.json")
        result = measure(load_sheet(EXAMPLE / "labels_round2.csv"), exp)
        self.assertEqual(result["systems"]["keyword_v2"]["accuracy"], 0.9267)
        self.assertEqual(result["systems"]["keyword_v2"]["costly"]["missed"], 1)
        self.assertEqual(result["decision"]["outcome"], "SHIP, AND RE-MEASURE ON CHANGE")


class Breakdown(unittest.TestCase):
    def test_by_column_and_vs_system(self):
        rows = make_rows(80, 20, 0)
        for i, r in enumerate(rows):
            r["field"] = "f1" if i % 2 == 0 else "f2"
            r["pred.rule"] = r["label"] if i % 2 == 0 else "z"
        tmp = Path(tempfile.mkdtemp()) / "sheet.csv"
        write_csv(tmp, FIELDS + ["field", "pred.rule"], rows)
        sheet = load_sheet(tmp)
        out = {g["group"]: g for g in breakdown(sheet, "field", n_boot=200, vs="rule")}
        self.assertEqual(set(out), {"f1", "f2"})
        self.assertEqual(out["f1"]["baseline"]["accuracy"], 1.0)
        self.assertEqual(out["f2"]["baseline"]["accuracy"], 0.0)
        self.assertEqual(out["f1"]["cases"] + out["f2"]["cases"], 100)
        self.assertTrue(out["f2"]["systems"]["a"]["beats_baseline"])
        result = measure(sheet, {"system": "a", "expectations": []}, n_boot=200, vs="rule")
        self.assertEqual(result["baseline"]["system"], "rule")
        self.assertEqual(result["baseline"]["accuracy"], 0.5)
        with self.assertRaises(SheetError):
            breakdown(sheet, "nope")
        with self.assertRaises(SheetError):
            measure(sheet, vs="nope")


class RoutingExample(unittest.TestCase):
    """Chapter 10: a negative result by design. The agent does not beat the dumb competitor."""

    def test_agent_is_not_shown_to_beat_always_billing(self):
        folder = ROOT / "examples" / "routing"
        exp, _ = load_expectations(folder / "expectations.json")
        result = measure(load_sheet(folder / "labels.csv"), exp)
        self.assertEqual(result["sample"]["cases"], 200)
        self.assertEqual(result["baseline"]["always_answers"], "billing")
        self.assertFalse(result["systems"]["agent"]["beats_baseline"])
        self.assertLessEqual(result["systems"]["agent"]["diff_ci95"][0], 0)
        self.assertEqual(result["decision"]["outcome"], "not shown")


class ExtractionExample(unittest.TestCase):
    """Chapter 11: per-field. Better on some fields, not shown or worse on others."""

    def test_per_field_outcomes(self):
        folder = ROOT / "examples" / "extraction"
        sheet = load_sheet(folder / "labels.csv")
        by = {g["group"]: g["systems"]["agent"] for g in breakdown(sheet, "field", vs="firstmatch")}
        self.assertEqual(set(by), {"date", "invoice_number", "supplier_name", "total", "vat_id"})
        self.assertTrue(by["date"]["beats_baseline"] and by["total"]["beats_baseline"])
        self.assertFalse(by["invoice_number"]["beats_baseline"])
        self.assertLess(by["vat_id"]["diff_ci95"][1], 0)


if __name__ == "__main__":
    unittest.main()


from mbyt import tools  # noqa: E402
from mbyt.core import read_csv  # noqa: E402


class Tools(unittest.TestCase):
    def setUp(self):
        self.fields, self.rows = read_csv(EXAMPLE / "labels_tools.csv")

    def test_dumb_competitors(self):
        added = tools.add_dumb(self.fields, self.rows, key="source", seed=0)
        self.assertEqual(added, ["dumb_majority", "dumb_random", "dumb_memory"])
        self.assertEqual({r["pred.dumb_majority"] for r in self.rows}, {"how_to"})
        # the memory competitor only ever repeats a label seen earlier for the same key
        seen = {}
        for r in self.rows:
            self.assertEqual(r["pred.dumb_memory"], seen.get(r["source"], "how_to"))
            seen[r["source"]] = r["label"]

    def test_threshold_is_judged_out_of_fold(self):
        r = tools.threshold(self.fields, self.rows, "model")
        self.assertEqual(r["at_0.5"], {"missed": 11, "false_alarms": 28, "cost": 138.0})
        self.assertEqual(r["cost_chosen"], {"missed": 0, "false_alarms": 66, "cost": 66.0})
        self.assertLessEqual(r["cost_chosen"]["cost"], r["at_0.5"]["cost"])

    def test_threshold_tie_goes_to_caution(self):
        scores, matters = [0.2, 0.4, 0.6, 0.8], [0, 0, 1, 1]
        self.assertEqual(tools.best_threshold(scores, matters, [0, 1, 2, 3], 10, 1), 0.6)

    def test_folds_never_split_a_group(self):
        groups = ["a", "a", "b", "b", "c", "d", "e", "e", "f", "g"]
        for train, test in tools.group_folds(groups, 3, seed=1):
            self.assertFalse({groups[i] for i in train} & {groups[i] for i in test})

    def test_calibration(self):
        r = tools.calibration(self.fields, self.rows, "model")
        self.assertEqual(r["accuracy"], 0.86)
        self.assertEqual(r["ece"], 0.0589)
        self.assertGreater(r["mean_confidence_when_right"], r["mean_confidence_when_wrong"])

    def test_calibration_of_a_perfectly_calibrated_system(self):
        rows = [{"id": str(i), "label": "a", "pred.s": "a" if i < 8 else "b", "conf.s": "0.8"} for i in range(10)]
        self.assertEqual(tools.calibration(["id", "label", "pred.s", "conf.s"], rows, "s")["ece"], 0.0)

    def test_stability(self):
        r = tools.stability(self.fields, self.rows, "model")
        self.assertEqual((r["cases_asked_twice"], r["same_answer"]), (150, 145))
        self.assertEqual(len(r["changed_ids"]), 5)

    def test_agreement(self):
        _, a = read_csv(EXAMPLE / "labels_round2.csv")
        _, b = read_csv(EXAMPLE / "second_annotator.csv")
        r = tools.agree({"first": {x["id"]: x["label"] for x in a}, "second": {x["id"]: x["label"] for x in b}})
        self.assertEqual((r["cases_labelled_by_all"], r["pairs"][0]["same_label"]), (60, 58))
        self.assertEqual(len(r["disagreements"]), 2)

    def test_fleiss_matches_perfect_and_three_raters(self):
        self.assertEqual(tools.fleiss_kappa([["a", "b", "a"], ["a", "b", "a"], ["a", "b", "a"]]), 1.0)
        raters = {
            "r1": {"1": "a", "2": "b", "3": "a", "4": "b"},
            "r2": {"1": "a", "2": "b", "3": "b", "4": "b"},
            "r3": {"1": "a", "2": "a", "3": "a", "4": "b"},
        }
        out = tools.agree(raters, n_boot=200)
        self.assertEqual(len(out["pairs"]), 3)
        self.assertIn("fleiss_kappa", out)


try:
    import sklearn  # noqa: F401

    HAVE_SKLEARN = True
except ImportError:
    HAVE_SKLEARN = False


@unittest.skipUnless(HAVE_SKLEARN, "scikit-learn not installed")
class Learn(unittest.TestCase):
    def setUp(self):
        self.fields, self.rows = read_csv(EXAMPLE / "labels_tools.csv")

    def test_baseline_columns_can_be_measured(self):
        from mbyt import learn

        info = learn.add_baseline(self.fields, self.rows)
        self.assertIn("pred.tfidf_lr", info["columns"])
        self.assertTrue(all(r["pred.tfidf_lr"] for r in self.rows))
        self.assertTrue(all(0.0 <= float(r["conf.tfidf_lr"]) <= 1.0 for r in self.rows))

    def test_curve_rises_on_the_example(self):
        from mbyt import learn

        points = learn.curve(self.fields, self.rows, sizes=[10, 100], repeats=5)["points"]
        self.assertEqual([p["labels"] for p in points], [10, 100])
        self.assertGreater(points[1]["accuracy"], points[0]["accuracy"])


class NewTools(unittest.TestCase):
    """Kit 0.12.0: passall, judge, transitions, stability over k runs."""

    def test_passall_needs_every_row_of_a_group(self):
        fields = ["id", "thread", "field", "label", "pred.a", "pred.rule"]
        rows = [
            {"id": "1", "thread": "d1", "field": "x", "label": "1", "pred.a": "1", "pred.rule": "1"},
            {"id": "2", "thread": "d1", "field": "y", "label": "2", "pred.a": "2", "pred.rule": "0"},
            {"id": "3", "thread": "d2", "field": "x", "label": "3", "pred.a": "0", "pred.rule": "3"},
            {"id": "4", "thread": "d2", "field": "y", "label": "4", "pred.a": "4", "pred.rule": "4"},
        ]
        tmp = Path(tempfile.mkdtemp()) / "s.csv"
        write_csv(tmp, fields, rows)
        r = tools.passall(load_sheet(tmp), vs="rule", n_boot=200)
        self.assertEqual(r["systems"]["a"]["groups_passing"], 1)
        self.assertEqual(r["systems"]["rule"]["groups_passing"], 1)
        self.assertEqual(r["systems"]["a"]["groups_failing_on"], {"x": {"groups": 1, "only_this_check": 1}})
        blocking = tools.passall(load_sheet(tmp), vs="rule", blocking=["y"], n_boot=200)
        self.assertEqual(blocking["systems"]["a"]["groups_passing"], 2)
        self.assertEqual(blocking["rows"], 2)

    def test_passall_on_the_extraction_example(self):
        r = tools.passall(load_sheet(ROOT / "examples" / "extraction" / "labels.csv"), vs="firstmatch")
        self.assertEqual(
            (r["groups"], r["systems"]["agent"]["groups_passing"], r["systems"]["firstmatch"]["groups_passing"]),
            (50, 38, 24),
        )
        self.assertGreater(r["systems"]["agent"]["diff_ci95"][0], 0)

    def test_corrected_rate(self):
        # a perfect judge needs no correction; a judge with J = 0 cannot be corrected
        self.assertAlmostEqual(tools.corrected_rate(0.2, 1.0, 1.0), 0.2)
        self.assertIsNone(tools.corrected_rate(0.2, 0.5, 0.5))
        # 10% true failures, TPR 0.8, TNR 0.9: observed 0.08 + 0.09 = 0.17
        self.assertAlmostEqual(tools.corrected_rate(0.17, 0.8, 0.9), 0.10)

    def test_judge_on_the_example(self):
        fields, rows = read_csv(ROOT / "examples" / "judge" / "labels.csv")
        _, prod = read_csv(ROOT / "examples" / "judge" / "production.csv")
        r = tools.judge(fields, rows, "judge", apply_rows=prod, n_boot=300)
        self.assertEqual(r["dev"]["cases"] + r["test"]["cases"], 200)
        a = r["applied"]
        self.assertLess(a["corrected_rate"], a["observed_rate"])
        lo, hi = a["corrected_ci95"]
        self.assertLessEqual(lo, a["corrected_rate"])
        self.assertGreaterEqual(hi, a["corrected_rate"])

    def test_judge_split_never_splits_a_group(self):
        fields = ["id", "thread", "label", "pred.j"]
        rows = [
            {
                "id": str(i),
                "thread": f"t{i // 2}",
                "label": "fail" if i % 3 == 0 else "pass",
                "pred.j": "fail" if i % 3 == 0 else "pass",
            }
            for i in range(60)
        ]
        r = tools.judge(fields, rows, "j", fail="fail", seed=3)
        self.assertEqual(r["test"]["tpr"], 1.0)
        self.assertEqual(r["dev"]["cases"] % 2, 0)

    def test_transitions(self):
        fields = ["id", "last_ok", "first_fail"]
        rows = [
            {"id": "1", "last_ok": "a", "first_fail": "b"},
            {"id": "2", "last_ok": "a", "first_fail": "b"},
            {"id": "3", "last_ok": "", "first_fail": "a"},
            {"id": "4", "last_ok": "", "first_fail": ""},
        ]
        r = tools.transitions(fields, rows, states=["a", "b"])
        self.assertEqual((r["succeeded"], r["failed"]), (1, 3))
        self.assertEqual(r["rows_last_ok"], ["start", "a"])
        self.assertEqual(r["matrix"], [[1, 0], [0, 2]])
        self.assertEqual(r["hottest"][0]["cases"], 2)

    def test_stability_runs(self):
        fields = ["id", "label", "pred.r1", "pred.r2", "pred.r3"]
        rows = [
            {"id": "1", "label": "x", "pred.r1": "x", "pred.r2": "x", "pred.r3": "x"},
            {"id": "2", "label": "x", "pred.r1": "x", "pred.r2": "y", "pred.r3": "x"},
            {"id": "3", "label": "y", "pred.r1": "x", "pred.r2": "x", "pred.r3": "x"},
        ]
        r = tools.stability_runs(fields, rows, ["r1", "r2", "r3"])
        self.assertEqual((r["same_answer_in_every_run"], r["right_every_time"], r["right_at_least_once"]), (2, 1, 2))
        self.assertEqual(r["changed_ids"], ["2"])
