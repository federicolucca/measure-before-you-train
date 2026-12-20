"""The public Python API, the decision code, measure --format and the console entry point.

Runs under pytest and under `python -m unittest discover tests`.
"""

import contextlib
import dataclasses
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib import metadata
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mbyt  # noqa: E402
from mbyt import cli, tools  # noqa: E402
from mbyt.core import read_csv  # noqa: E402

TICKETS = ROOT / "examples" / "tickets"
EXTRACTION = ROOT / "examples" / "extraction"
JUDGE = ROOT / "examples" / "judge"


def run_cli(*argv):
    """Runs the command line in-process; returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


def without_timestamp(text):
    return re.sub(r'"measured_at_utc": "[^"]*"', '"measured_at_utc": ""', text)


def rows_for(n_right, missed, matter=10, acted_everywhere=True):
    """100 cases, 60% class x; system 'a' right on the first n_right; 'missed' costly cases not acted on."""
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
                "acted.a": 1 if acted_everywhere else int(i >= 100 - matter),
            }
        )
    for r in [r for r in rows if r["matters"]][:missed]:
        r["acted.a"] = 0
    return rows


class FakeFrame:
    """Stands in for a pandas DataFrame: only to_dict('records'), with the value types pandas gives."""

    def __init__(self, records):
        self.records = records

    def to_dict(self, orient="dict"):
        if orient != "records":
            raise AssertionError("mbyt must ask for records")
        return [dict(r) for r in self.records]


class FakePolars:
    """Stands in for a polars DataFrame: to_dicts() is preferred over to_dict()."""

    def __init__(self, records):
        self.records = records

    def to_dicts(self):
        return [dict(r) for r in self.records]

    def to_dict(self, *args, **kwargs):
        raise AssertionError("to_dicts() must be used when present")


class PublicSurface(unittest.TestCase):
    def test_grouped_bootstrap_matches_the_internal_method(self):
        from mbyt.stats import cluster_bootstrap

        groups = [str(i // 2) for i in range(40)]
        hits = [1.0 if i % 3 else 0.0 for i in range(40)]
        stats = {"acc": lambda rows: sum(hits[i] for i in rows) / len(rows)}
        got = mbyt.grouped_bootstrap(groups, stats, n_boot=300, seed=7)
        self.assertEqual(got, cluster_bootstrap(groups, [1.0] * 40, {}, stats, n_boot=300, seed=7))
        lo, hi = got["acc"]
        self.assertLessEqual(lo, sum(hits) / 40)
        self.assertGreaterEqual(hi, sum(hits) / 40)
        with self.assertRaises(ValueError):
            mbyt.grouped_bootstrap([], stats)

    def test_all_is_the_documented_api(self):
        expected = {
            "measure",
            "load_sheet",
            "compare",
            "judge_check",
            "dumb",
            "baseline",
            "lock",
            "SheetError",
            "__version__",
            "Result",
            "Decision",
            "SystemResult",
            "BaselineResult",
            "ExpectationCheck",
            "CostlyMisses",
            "Comparison",
            "SystemChange",
            "JudgeReport",
            "JudgeRates",
            "JudgeApplied",
            "Sheet",
            "from_promptfoo",
            "from_inspect",
            "from_deepeval",
            "from_ragas",
            "from_openai_evals",
            "from_jsonl",
            "grouped_bootstrap",
        }
        self.assertEqual(set(mbyt.__all__), expected)
        for name in mbyt.__all__:
            self.assertTrue(hasattr(mbyt, name), name)

    def test_version_is_semver(self):
        self.assertRegex(mbyt.__version__, r"^\d+\.\d+\.\d+$")

    def test_alias_distributions_pin_the_same_version(self):
        for name in ("mbyt", "mbyt-mcp"):
            with self.subTest(name=name):
                text = (ROOT / "alias" / name / "pyproject.toml").read_text(encoding="utf-8")
                self.assertEqual(re.search(r'^version = "([^"]+)"', text, re.M).group(1), mbyt.__version__)
                pins = re.findall(r"measure-before-you-train(?:\[\w+\])?==([0-9.]+)", text)
                self.assertTrue(pins)
                self.assertEqual(set(pins), {mbyt.__version__})

    def test_mcp_registry_entry_matches_the_mbyt_mcp_package(self):
        server = json.loads((ROOT / "examples" / "mcp" / "server.json").read_text(encoding="utf-8"))
        readme = (ROOT / "alias" / "mbyt-mcp" / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"<!-- mcp-name: {server['name']} -->", readme)
        self.assertEqual(server["packages"][0]["identifier"], "mbyt-mcp")
        self.assertEqual({server["version"], server["packages"][0]["version"]}, {mbyt.__version__})
        self.assertLessEqual(len(server["description"]), 100)


class MeasureApi(unittest.TestCase):
    def test_round_1_matches_the_field_guide(self):
        r = mbyt.measure(TICKETS / "labels.csv", expect=TICKETS / "expectations.json")
        self.assertIsInstance(r, mbyt.Result)
        self.assertEqual(r.decision.code, "not_shown")
        self.assertEqual(r.decision.outcome, "not shown")
        self.assertEqual(r.system, "keyword")
        self.assertEqual(r.baseline.always_answers, "how_to")
        self.assertEqual(r.baseline.accuracy, 0.541)
        self.assertEqual(r.systems["keyword"].accuracy, 0.5657)
        self.assertEqual(r.systems["keyword"].costly.missed, 18)
        self.assertFalse(r.systems["keyword"].beats_baseline)
        self.assertTrue(r.expectations)
        self.assertEqual(r.sample["cases"], 156)

    def test_round_2_ships(self):
        r = mbyt.measure(str(TICKETS / "labels_round2.csv"), expect=str(TICKETS / "expectations_round2.json"))
        self.assertEqual(r.decision.code, "ship")
        self.assertEqual(r.systems["keyword_v2"].costly.missed, 1)

    def test_result_is_frozen(self):
        r = mbyt.measure(TICKETS / "labels.csv", resamples=100)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            r.system = "other"
        with self.assertRaises(TypeError):
            r.systems["new"] = None

    def test_to_json_and_to_markdown_are_identical_to_the_cli_files(self):
        tmp = Path(tempfile.mkdtemp())
        code, _, _ = run_cli(
            "measure",
            TICKETS / "labels.csv",
            "--expect",
            TICKETS / "expectations.json",
            "-o",
            tmp / "r.json",
            "--page",
            tmp / "p.md",
        )
        self.assertEqual(code, 0)
        written = (tmp / "r.json").read_text(encoding="utf-8")
        page = (tmp / "p.md").read_text(encoding="utf-8")
        # the same result read back gives the same bytes
        again = mbyt.Result.from_dict(json.loads(written))
        self.assertEqual(again.to_json(), written)
        self.assertEqual(again.to_markdown(), page)
        # measured again through the API: only the timestamp can differ
        r = mbyt.measure(TICKETS / "labels.csv", expect=TICKETS / "expectations.json")
        self.assertEqual(without_timestamp(r.to_json()), without_timestamp(written))
        self.assertEqual(r.to_dict(), json.loads(r.to_json()))
        stamp = json.loads(written)["measured_at_utc"][:10]
        self.assertEqual(r.to_markdown().replace(r.to_dict()["measured_at_utc"][:10], stamp), page)

    def test_to_dict_is_a_copy(self):
        r = mbyt.measure(TICKETS / "labels.csv", resamples=100)
        r.to_dict()["systems"].clear()
        self.assertTrue(r.to_dict()["systems"])

    def test_by_column_and_vs(self):
        r = mbyt.measure(EXTRACTION / "labels.csv", vs="firstmatch", by="field", resamples=200)
        self.assertEqual(r.baseline.system, "firstmatch")
        groups = {g["group"] for g in r.to_dict()["by_field"]}
        self.assertEqual(groups, {"date", "invoice_number", "supplier_name", "total", "vat_id"})

    def test_expectations_as_a_dict_are_not_preregistered(self):
        r = mbyt.measure(TICKETS / "labels.csv", expect={"system": "keyword", "max_missed_costly": 5})
        self.assertEqual(r.decision.code, "not_shown")
        self.assertFalse(r.to_dict()["preregistration"]["locked"])

    def test_without_expectations_the_decision_is_undecided(self):
        r = mbyt.measure(TICKETS / "labels.csv", resamples=100)
        self.assertEqual(r.decision.code, "undecided")
        self.assertNotIn("decision", r.to_dict())
        self.assertEqual(r.expectations, ())
        self.assertIn("[not decided: no expectations were written]", r.to_markdown())

    def test_system_chooses_the_page_and_must_match_the_expectations(self):
        r = mbyt.measure(TICKETS / "labels.csv", system="cautious", resamples=100)
        self.assertEqual(r.system, "cautious")
        self.assertIn("| System judged | `cautious` |", r.to_markdown())
        with self.assertRaises(mbyt.SheetError):
            mbyt.measure(TICKETS / "labels.csv", system="nope", resamples=100)
        with self.assertRaises(mbyt.SheetError):
            mbyt.measure(TICKETS / "labels.csv", system="cautious", expect=TICKETS / "expectations.json")


class DecisionCode(unittest.TestCase):
    EXP = {"system": "a", "max_missed_costly": 1, "expectations": []}

    def code(self, rows, exp=None):
        return mbyt.measure(rows, expect=exp or self.EXP, resamples=300).decision.code

    def test_every_outcome_has_its_code(self):
        self.assertEqual(self.code(rows_for(62, 0)), "not_shown")
        self.assertEqual(self.code(rows_for(20, 0)), "worse")
        self.assertEqual(self.code(rows_for(95, 3)), "fix")
        self.assertEqual(self.code(rows_for(95, 1)), "ship")
        self.assertEqual(self.code(rows_for(95, 0), {"system": "a"}), "undecided")
        self.assertEqual(self.code(rows_for(95, 0), dict(self.EXP, max_false_alarms=20)), "fix")

    def test_code_is_in_results_json_next_to_the_outcome(self):
        d = mbyt.measure(rows_for(95, 1), expect=self.EXP, resamples=200).to_dict()["decision"]
        self.assertEqual(d["code"], "ship")
        self.assertEqual(d["outcome"], "SHIP, AND RE-MEASURE ON CHANGE")
        self.assertEqual(list(d), ["outcome", "reason", "code"])

    def test_old_results_without_code_get_one(self):
        tmp = Path(tempfile.mkdtemp())
        run_cli("measure", TICKETS / "labels.csv", "--expect", TICKETS / "expectations.json", "-o", tmp / "r.json")
        data = json.loads((tmp / "r.json").read_text(encoding="utf-8"))
        del data["decision"]["code"]
        self.assertEqual(mbyt.Result.from_dict(data).decision.code, "not_shown")


class DataForms(unittest.TestCase):
    """A path (CSV, JSON, JSONL), a list of dicts, or a data frame give the same result."""

    def setUp(self):
        self.fields, self.rows = read_csv(TICKETS / "labels.csv")
        self.reference = mbyt.measure(TICKETS / "labels.csv", resamples=200).to_dict()

    def same(self, data):
        got = mbyt.measure(data, resamples=200).to_dict()
        for key in ("sample", "baseline", "systems"):
            self.assertEqual(got[key], self.reference[key], key)

    def test_list_of_dicts(self):
        self.same([dict(r) for r in self.rows])

    def test_json_and_jsonl_files(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "s.json").write_text(json.dumps(self.rows), encoding="utf-8")
        (tmp / "s.jsonl").write_text("\n".join(json.dumps(r) for r in self.rows) + "\n", encoding="utf-8")
        (tmp / "rows.json").write_text(json.dumps({"rows": self.rows}), encoding="utf-8")
        self.same(tmp / "s.json")
        self.same(str(tmp / "s.jsonl"))
        self.same(tmp / "rows.json")
        code, out, _ = run_cli("measure", tmp / "s.jsonl")
        self.assertEqual(code, 0)
        self.assertIn("Sample: 156 cases", out)

    def test_pandas_like_frame_with_pandas_value_types(self):
        records = []
        for r in self.rows:
            rec = dict(r)
            rec["matters"] = float(r["matters"])  # integer columns with gaps become floats in pandas
            rec["weight"] = float(r["weight"])  # numbers arrive as floats
            rec["notes"] = float("nan")  # missing cells are NaN
            rec["extra"] = None
            records.append(rec)
        with patch.dict(sys.modules, pandas=None):
            self.same(FakeFrame(records))

    def test_polars_like_frame(self):
        with patch.dict(sys.modules, polars=None):
            self.same(FakePolars(self.rows))

    def test_load_sheet_accepts_rows_and_refuses_what_is_not_a_table(self):
        sheet = mbyt.load_sheet(self.rows)
        self.assertEqual(len(sheet["ids"]), 156)
        self.assertEqual(sheet["pred"].keys(), mbyt.load_sheet(TICKETS / "labels.csv")["pred"].keys())
        with self.assertRaises(mbyt.SheetError):
            mbyt.load_sheet({"id": ["1"], "label": ["a"]})
        with self.assertRaises(mbyt.SheetError):
            mbyt.load_sheet([["not", "a", "dict"]])
        with self.assertRaises(mbyt.SheetError):
            mbyt.load_sheet([{"id": "1", "label": "a"}])  # no pred.* column

    def test_mixed_columns_are_filled_with_empty_cells(self):
        rows = [{"id": "1", "label": "a", "pred.s": "a"}, {"id": "2", "label": "b", "pred.s": "a", "thread": "t"}]
        sheet = mbyt.load_sheet(rows)
        self.assertEqual(sheet["groups"], ["1", "t"])


def test_measure_pandas_dataframe():
    import pytest

    pd = pytest.importorskip("pandas")
    path = TICKETS / "labels.csv"
    assert mbyt.measure(pd.read_csv(path), resamples=200) == mbyt.measure(path, resamples=200)


def test_measure_polars_dataframe():
    import pytest

    pl = pytest.importorskip("polars")
    path = TICKETS / "labels.csv"
    assert mbyt.measure(pl.read_csv(path), resamples=200) == mbyt.measure(path, resamples=200)


class OtherFunctions(unittest.TestCase):
    def test_compare_results_paths_and_objects(self):
        tmp = Path(tempfile.mkdtemp())
        a = mbyt.measure(TICKETS / "labels.csv", expect=TICKETS / "expectations.json", resamples=200)
        b = mbyt.measure(TICKETS / "labels_round2.csv", expect=TICKETS / "expectations_round2.json", resamples=200)
        (tmp / "a.json").write_text(a.to_json(), encoding="utf-8")
        c = mbyt.compare(a, b)
        self.assertIsInstance(c, mbyt.Comparison)
        self.assertFalse(c.same_sample)
        self.assertEqual(c.decision_before, "not shown")
        self.assertEqual(c.decision_after, "SHIP, AND RE-MEASURE ON CHANGE")
        self.assertEqual(c.systems["keyword"].accuracy_before, 0.5657)
        self.assertEqual(c.systems["keyword"].accuracy_after, b.systems["keyword"].accuracy)
        self.assertIsNone(c.systems["keyword_v2"].accuracy_before)
        same = mbyt.compare(tmp / "a.json", a)
        self.assertTrue(same.same_sample)
        self.assertEqual(same.to_dict()["systems"]["keyword"]["missed_before"], 18)

    def test_judge_check_matches_the_tool(self):
        report = mbyt.judge_check(JUDGE / "labels.csv", system="judge", apply=JUDGE / "production.csv", resamples=300)
        fields, rows = read_csv(JUDGE / "labels.csv")
        _, prod = read_csv(JUDGE / "production.csv")
        raw = tools.judge(fields, rows, "judge", apply_rows=prod, n_boot=300)
        self.assertEqual(report.to_dict(), raw)
        self.assertEqual(report.test.tpr, raw["test"]["tpr"])
        self.assertLess(report.applied.corrected_rate, report.applied.observed_rate)
        self.assertEqual(json.loads(report.to_json()), raw)
        with self.assertRaises(mbyt.SheetError):
            mbyt.judge_check([{"label": "fail", "pred.j": "fail"}], system="j")

    def test_dumb_adds_competitors_and_leaves_the_input_alone(self):
        _, rows = read_csv(TICKETS / "labels_tools.csv")
        before = [dict(r) for r in rows]
        out = mbyt.dumb(rows, key="source")
        self.assertEqual(rows, before)
        self.assertEqual({r["pred.dumb_majority"] for r in out}, {"how_to"})
        self.assertIn("pred.dumb_memory", out[0])
        self.assertIn("pred.dumb_random", mbyt.dumb(TICKETS / "labels_tools.csv")[0])
        self.assertTrue(mbyt.measure(out, resamples=100).systems["dumb_memory"])

    def test_lock(self):
        tmp = Path(tempfile.mkdtemp()) / "e.json"
        tmp.write_text(json.dumps({"system": "a", "expectations": []}), encoding="utf-8")
        lock = mbyt.lock(tmp)
        self.assertEqual(lock["file"], "e.json")
        self.assertTrue(Path(str(tmp) + ".lock").exists())


try:
    import sklearn  # noqa: F401

    HAVE_SKLEARN = True
except ImportError:
    HAVE_SKLEARN = False


class BaselineApi(unittest.TestCase):
    @unittest.skipUnless(HAVE_SKLEARN, "scikit-learn not installed")
    def test_baseline_rows_can_be_measured(self):
        out = mbyt.baseline(TICKETS / "labels_tools.csv")
        self.assertTrue(all(r["pred.tfidf_lr"] for r in out))
        self.assertIn("tfidf_lr", mbyt.measure(out, resamples=100).systems)

    @unittest.skipIf(HAVE_SKLEARN, "scikit-learn is installed")
    def test_baseline_says_what_to_install(self):
        with self.assertRaises(mbyt.SheetError) as ctx:
            mbyt.baseline(TICKETS / "labels_tools.csv")
        self.assertIn("scikit-learn", str(ctx.exception))


class FormatFlag(unittest.TestCase):
    ARGS = ("measure", TICKETS / "labels.csv", "--expect", TICKETS / "expectations.json", "--resamples", "300")

    def test_text_is_the_default(self):
        self.assertEqual(run_cli(*self.ARGS)[1], run_cli(*self.ARGS, "--format", "text")[1])
        self.assertIn("DECISION: not shown", run_cli(*self.ARGS)[1])

    def test_json_prints_the_results_file(self):
        tmp = Path(tempfile.mkdtemp())
        code, out, err = run_cli(*self.ARGS, "--format", "json", "-o", tmp / "r.json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["decision"]["code"], "not_shown")
        self.assertEqual(without_timestamp(out), without_timestamp((tmp / "r.json").read_text(encoding="utf-8")))
        self.assertIn("Results written to", err)

    def test_markdown_prints_the_page(self):
        tmp = Path(tempfile.mkdtemp())
        code, out, err = run_cli(*self.ARGS, "--format", "markdown", "--page", tmp / "p.md")
        self.assertEqual(code, 0)
        self.assertEqual(out, (tmp / "p.md").read_text(encoding="utf-8"))
        self.assertTrue(out.startswith("# Agent evaluation: one-page result"))
        self.assertIn("One-page result written to", err)

    def test_json_includes_the_breakdown(self):
        code, out, _ = run_cli(
            "measure", EXTRACTION / "labels.csv", "--vs", "firstmatch", "--by", "field", "--format", "json"
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["by_field"]), 5)

    def test_unknown_format_is_refused(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["measure", str(TICKETS / "labels.csv"), "--format", "html"])


class EntryPoint(unittest.TestCase):
    def env(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
        return env

    def test_python_dash_m(self):
        out = subprocess.run(
            [sys.executable, "-m", "mbyt", "--version"], capture_output=True, text=True, env=self.env(), check=True
        )
        self.assertEqual(out.stdout.strip(), mbyt.__version__)

    def test_errors_exit_with_1(self):
        out = subprocess.run(
            [sys.executable, "-m", "mbyt", "measure", "no_such_file.csv"],
            capture_output=True,
            text=True,
            env=self.env(),
        )
        self.assertEqual(out.returncode, 1)
        self.assertIn("error:", out.stderr)

    def test_console_script_is_declared(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('mbyt = "mbyt.cli:main"', text)

    def test_installed_console_script(self):
        try:
            dist = metadata.distribution("measure-before-you-train")
        except metadata.PackageNotFoundError:
            self.skipTest("the package is not installed")
        scripts = {e.name: e.value for e in dist.entry_points if e.group == "console_scripts"}
        self.assertEqual(scripts.get("mbyt"), "mbyt.cli:main")
        exe = shutil.which("mbyt", path=os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""))
        if exe is None:
            self.skipTest("the mbyt command is not on PATH")
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), dist.version)


if __name__ == "__main__":
    unittest.main()
