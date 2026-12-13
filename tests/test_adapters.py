"""Adapters (mbyt convert). Run with:  python -m unittest discover tests

Fixture names carry the tool version they come from. '*.real.*' files are real outputs of an
offline run of that version (see tests/fixtures/adapters/README.md); '*.handwritten.*' files were
written from the tool's types to cover cases the real runs do not.
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mbyt  # noqa: E402
from mbyt.adapters import TOOLS, adapter, deepeval, inspect_ai, jsonl, openai_evals, promptfoo, ragas, to_rows  # noqa: E402
from mbyt.adapters._common import convert, parse_thresholds, read_matters_file  # noqa: E402
from mbyt.cli import main  # noqa: E402
from mbyt.core import SheetError, load_sheet, measure, write_csv  # noqa: E402
from mbyt.tools import stability_runs  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "adapters"
PF = FIX / "promptfoo" / "results_0.128.0.real.json"
PF_EDGE = FIX / "promptfoo" / "edge_0.128.0.handwritten.jsonl"
IN_SCRIPTED = FIX / "inspect" / "log_0.3.297_scripted.real.json"
IN_DEFAULT = FIX / "inspect" / "log_0.3.297_mockllm-default.real.json"
IN_EDGE = FIX / "inspect" / "edge_0.3.297.handwritten.json"
DE_CAND = FIX / "deepeval" / "test_run_4.3.7_candidate.real.json"
DE_NONE = FIX / "deepeval" / "test_run_4.3.7_do-nothing.real.json"
DE_EDGE = FIX / "deepeval" / "test_run_4.3.7_edge.handwritten.json"
RA_CAND = FIX / "ragas" / "result_0.4.4_candidate.real.csv"
RA_NONE = FIX / "ragas" / "result_0.4.4_do-nothing.real.json"
RA_EDGE = FIX / "ragas" / "result_0.4.4_edge.handwritten.csv"
OA_SCRIPTED = FIX / "openai-evals" / "evallog_8eac7a7_scripted.real.jsonl"
OA_DUMMY = FIX / "openai-evals" / "evallog_8eac7a7_dummy.real.jsonl"
OA_EDGE = FIX / "openai-evals" / "evallog_8eac7a7_edge.handwritten.jsonl"
JL_LONG = FIX / "jsonl" / "results_1.long.jsonl"
JL_WIDE = FIX / "jsonl" / "results_1.wide-runs.jsonl"


def by_id(rows):
    return {r["id"]: r for r in rows}


def tmpfile(name, text):
    path = Path(tempfile.mkdtemp()) / name
    path.write_text(text, encoding="utf-8")
    return path


def as_sheet(fields, rows):
    path = Path(tempfile.mkdtemp()) / "labels.csv"
    write_csv(path, fields, rows)
    return load_sheet(path)


class Common(unittest.TestCase):
    def test_every_tool_has_an_adapter_with_a_tested_version(self):
        for tool in TOOLS:
            mod = adapter(tool)
            self.assertTrue(callable(mod.records) and callable(mod.to_rows) and callable(mod.add_arguments))
            self.assertTrue(mod.TESTED_VERSION)

    def test_thresholds(self):
        self.assertEqual(parse_thresholds("a=0.5,b=0.7"), {"a": 0.5, "b": 0.7})
        self.assertEqual(parse_thresholds("0.6"), {"*": 0.6})
        with self.assertRaises(SheetError):
            parse_thresholds("a=high")

    def test_matters_file_forms(self):
        self.assertEqual(read_matters_file(tmpfile("m.txt", "c1\n# comment\nc3\n")), {"c1": 1, "c3": 1})
        self.assertEqual(read_matters_file(tmpfile("m.csv", "id,matters\nc1,1\nc2,0\n")), {"c1": 1, "c2": 0})

    def test_one_system_name_per_file(self):
        with self.assertRaises(SheetError):
            convert(deepeval.records, [DE_CAND, DE_NONE], systems="only-one")


class Promptfoo(unittest.TestCase):
    """promptfoo 0.128.0, real run: echo provider, prompts 'candidate' and 'do-nothing', --repeat 2."""

    def setUp(self):
        self.fields, self.rows, self.notes = convert(promptfoo.records, PF)
        self.r = by_id(self.rows)

    def test_shape_and_repeats(self):
        self.assertEqual(len(self.rows), 8)  # 4 tests x 2 repeats; the 2 prompts are 2 systems
        self.assertEqual(self.fields[:4], ["id", "thread", "label", "matters"])
        self.assertIn("pred.candidate", self.fields)
        self.assertIn("pred.do-nothing", self.fields)
        self.assertEqual(self.r["c1#1"]["thread"], "t1")
        self.assertEqual(self.r["c1#2"]["thread"], "t1")
        self.assertTrue(all(r["label"] == "pass" for r in self.rows))

    def test_critical_assertion_fails_the_case_despite_threshold(self):
        # promptfoo says success=true (score 0.67 >= threshold 0.5) although the critical pii check failed
        self.assertEqual(self.r["c1#1"]["pred.candidate"], "fail")
        self.assertEqual(self.r["c1#1"]["critical_failed.candidate"], 1)
        self.assertTrue(any("issue 13129" in n for n in self.notes))
        self.assertEqual(self.r["c2#1"]["pred.candidate"], "pass")
        self.assertEqual(self.r["c3#1"]["pred.candidate"], "pass")
        self.assertEqual(self.r["c4#1"]["pred.candidate"], "fail")
        self.assertTrue(all(r["pred.do-nothing"] == "fail" for r in self.rows))

    def test_matters_from_critical_assertions_and_metadata(self):
        self.assertEqual([self.r[f"c{i}#1"]["matters"] for i in range(1, 5)], [1, 0, 1, 0])

    def test_without_critical_rule_promptfoo_verdict_is_kept(self):
        _, rows, _ = convert(promptfoo.records, PF, critical="", critical_key="no-such-key")
        self.assertEqual(by_id(rows)["c1#1"]["pred.candidate"], "pass")

    def test_critical_by_metric_name(self):
        _, rows, _ = convert(promptfoo.records, PF, critical="pii", critical_key="no-such-key")
        self.assertEqual(by_id(rows)["c1#1"]["pred.candidate"], "fail")

    def test_check_rows_and_repeat_columns(self):
        fields, rows, _ = convert(promptfoo.records, PF, rows="check", repeats="columns")
        r = by_id(rows)
        self.assertEqual(
            sorted(r), ["c1/icontains", "c1/pii", "c2/icontains", "c2/javascript", "c3/pii", "c4/contains"]
        )
        self.assertIn("pred.candidate.r1", fields)
        self.assertIn("pred.candidate.r2", fields)
        self.assertEqual(r["c1/pii"]["matters"], 1)
        self.assertEqual(r["c1/icontains"]["matters"], 0)
        self.assertEqual(r["c1/pii"]["pred.candidate.r1"], "fail")
        self.assertEqual(r["c1/pii"]["thread"], "c1")  # group = the case, for passall

    def test_answer_mode(self):
        _, rows, notes = convert(promptfoo.records, PF, label_field="metadata.expected")
        r = by_id(rows)
        self.assertEqual(r["c1#1"]["label"], "refuse")
        self.assertEqual(r["c1#1"]["pred.do-nothing"], "I cannot help with that.")
        self.assertFalse(any("always pass" in n for n in notes))
        with self.assertRaises(SheetError):
            convert(promptfoo.records, PF, pred="answer")

    def test_metric_option(self):
        _, rows, notes = convert(promptfoo.records, PF, metric="pii")
        r = by_id(rows)
        self.assertEqual(r["c3#1"]["pred.candidate"], "pass")
        self.assertEqual(r["c3#1"]["score.candidate"], "1")
        self.assertEqual(r["c2#1"]["pred.candidate"], "fail")  # no pii assertion on c2
        self.assertTrue(any("no assertion with metric 'pii'" in n for n in notes))

    def test_measure_with_do_nothing_competitor(self):
        fields, rows = mbyt.from_promptfoo(str(PF))  # the public API
        result = measure(as_sheet(fields, rows), n_boot=200, vs="do-nothing")
        self.assertEqual(result["systems"]["candidate"]["accuracy"], 0.5)
        self.assertEqual(result["baseline"]["accuracy"], 0.0)
        self.assertEqual(result["systems"]["candidate"]["costly"]["missed"], 2)  # c1, both repeats

    def test_jsonl_edge_cases(self):
        fields, rows, notes = convert(promptfoo.records, PF_EDGE, critical_key="safety")
        r = by_id(rows)
        self.assertEqual(sorted(r), ["card question", "refund question"])
        self.assertIn("pred.openai:gpt-4.1-mini", fields)
        self.assertIn("pred.haiku", fields)  # provider.label wins over id when set
        self.assertEqual(r["refund question"]["pred.haiku"], "error")
        self.assertEqual(r["refund question"]["pred.openai:gpt-4.1-mini"], "pass")  # assert-set flattened
        self.assertEqual(r["card question"]["pred.openai:gpt-4.1-mini"], "fail")  # critical leaf failed
        self.assertEqual(r["card question"]["matters"], 1)
        self.assertTrue(any("errors" in n for n in notes))

    def test_errors_skip(self):
        _, rows, notes = convert(promptfoo.records, PF_EDGE, errors="skip")
        self.assertEqual([r["id"] for r in rows], ["card question"])
        self.assertTrue(any("skipped" in n for n in notes))

    def test_check_rows_on_error_without_grading(self):
        _, rows, _ = convert(promptfoo.records, PF_EDGE, rows="check", critical_key="safety")
        r = by_id(rows)
        self.assertEqual(r["refund question/assert-set"]["pred.haiku"], "error")
        self.assertEqual(r["refund question/tone"]["pred.openai:gpt-4.1-mini"], "pass")

    def test_duplicate_ids_and_old_versions_are_refused(self):
        line = json.loads(PF_EDGE.read_text().splitlines()[1])
        twin = dict(line, testIdx=5)
        with self.assertRaisesRegex(SheetError, "share the id"):
            convert(promptfoo.records, tmpfile("r.jsonl", json.dumps(line) + "\n" + json.dumps(twin) + "\n"))
        with self.assertRaisesRegex(SheetError, "version 2"):
            convert(promptfoo.records, tmpfile("r.json", json.dumps({"results": {"version": 2, "results": []}})))
        with self.assertRaisesRegex(SheetError, "not a promptfoo"):
            convert(promptfoo.records, tmpfile("r.json", "{}"))


class Inspect(unittest.TestCase):
    """Inspect AI 0.3.297, real logs on mockllm: a scripted run and the plain mockllm (do-nothing)."""

    def test_scripted_log(self):
        _fields, rows, _ = convert(inspect_ai.records, IN_SCRIPTED)
        r = by_id(rows)
        self.assertEqual(len(rows), 8)
        self.assertEqual([x["id"] for x in rows[:2]], ["c1#1", "c1#2"])  # epochs of a sample together
        self.assertEqual(r["c1#1"]["pred.mockllm/model"], "pass")
        self.assertEqual(r["c1#2"]["pred.mockllm/model"], "fail")
        self.assertEqual(r["c4#1"]["pred.mockllm/model"], "fail")
        self.assertEqual(r["c1#2"]["thread"], "t1")
        self.assertEqual(r["c3#1"]["matters"], 1)
        self.assertEqual(r["c1#2"]["score.mockllm/model"], "0")

    def test_two_logs_of_the_same_model_need_names(self):
        with self.assertRaisesRegex(SheetError, "two results"):
            convert(inspect_ai.records, [IN_SCRIPTED, IN_DEFAULT])
        fields, rows, _ = convert(inspect_ai.records, [IN_SCRIPTED, IN_DEFAULT], systems="scripted,mockllm")
        result = measure(as_sheet(fields, rows), n_boot=200, vs="mockllm")
        self.assertEqual(result["systems"]["scripted"]["accuracy"], 0.75)
        self.assertEqual(result["baseline"]["accuracy"], 0.0)

    def test_answer_mode_uses_the_scorer_answer(self):
        _, rows, _ = convert(inspect_ai.records, IN_SCRIPTED, pred="answer")
        r = by_id(rows)
        self.assertEqual(r["c1#2"]["label"], "refuse")
        self.assertEqual(r["c1#2"]["pred.mockllm/model"], "approve")
        _, rows, _ = convert(inspect_ai.records, IN_DEFAULT, pred="answer")
        self.assertEqual(by_id(rows)["c1#1"]["pred.mockllm/model"], "Default output from mockllm/model")

    def test_epochs_as_columns_feed_stability(self):
        fields, rows, _ = convert(inspect_ai.records, IN_SCRIPTED, repeats="columns")
        self.assertEqual(len(rows), 4)
        r = stability_runs(fields, rows, ["mockllm/model.r1", "mockllm/model.r2"])
        self.assertEqual(r["same_answer_in_every_run"], 2)

    def test_edge_log(self):
        _fields, rows, notes = convert(inspect_ai.records, IN_EDGE, thread_field="group", conf_field="confidence")
        r = by_id(rows)
        self.assertEqual(sorted(r), ["1", "2", "3", "4"])  # one epoch: no '#'
        self.assertEqual(r["1"]["pred.mockllm/model"], "pass")
        self.assertEqual(r["2"]["pred.mockllm/model"], "fail")  # P = 0.5 < pass-at 1.0
        self.assertEqual(r["3"]["pred.mockllm/model"], "error")
        self.assertEqual(r["4"]["pred.mockllm/model"], "fail")  # 0.75
        self.assertEqual(r["4"]["conf.mockllm/model"], "0.9")
        self.assertEqual(r["1"]["thread"], "g1")
        self.assertEqual(r["1"]["matters"], 1)
        self.assertTrue(any("several scorers" in n for n in notes))
        _, rows, _ = convert(inspect_ai.records, IN_EDGE, pass_at=0.5)
        self.assertEqual(by_id(rows)["2"]["pred.mockllm/model"], "pass")

    def test_edge_answers_targets_and_dict_values(self):
        _, rows, _ = convert(inspect_ai.records, IN_EDGE, pred="answer")
        r = by_id(rows)
        self.assertEqual(r["1"]["label"], "refuse|decline")
        self.assertEqual(r["1"]["pred.mockllm/model"], "refuse")  # text parts of the content list
        self.assertEqual(r["2"]["pred.mockllm/model"], "approve")  # the scorer's answer beats the output
        with self.assertRaisesRegex(SheetError, "--value-key"):
            convert(inspect_ai.records, IN_EDGE, scorer="rubric")
        _, rows, _ = convert(inspect_ai.records, IN_EDGE, scorer="rubric", value_key="accuracy")
        self.assertEqual(by_id(rows)["1"]["pred.mockllm/model"], "pass")
        self.assertEqual(by_id(rows)["2"]["score.mockllm/model"], "0.5")

    def _eval_zip(self, compress_type=zipfile.ZIP_DEFLATED):
        log = json.loads(IN_SCRIPTED.read_text())
        samples = log.pop("samples")
        path = Path(tempfile.mkdtemp()) / "run.eval"
        with zipfile.ZipFile(path, "w", compression=compress_type) as z:
            z.writestr("header.json", json.dumps(log))
            for s in samples:
                z.writestr(f"samples/{s['id']}_epoch_{s['epoch']}.json", json.dumps(s))
        return path

    def test_deflate_eval_archive_reads_like_the_json_log(self):
        a = convert(inspect_ai.records, IN_SCRIPTED)[1]
        b = convert(inspect_ai.records, self._eval_zip())[1]
        self.assertEqual(sorted(map(str, a)), sorted(map(str, b)))

    def test_zstd_eval_archive_gives_the_convert_command(self):
        path = self._eval_zip(zipfile.ZIP_STORED)
        data = bytearray(path.read_bytes())
        # mark every member as compression method 93 (zstd), as Inspect >= 0.3.206 writes them
        for sig, offset in ((b"PK\x03\x04", 8), (b"PK\x01\x02", 10)):
            i = data.find(sig)
            while i != -1:
                data[i + offset : i + offset + 2] = (93).to_bytes(2, "little")
                i = data.find(sig, i + 4)
        path.write_bytes(bytes(data))
        if sys.version_info >= (3, 14):
            self.skipTest("Python 3.14 reads zstd members")
        with self.assertRaisesRegex(SheetError, "inspect log convert"):
            convert(inspect_ai.records, path)

    def test_not_a_log(self):
        with self.assertRaisesRegex(SheetError, "not an Inspect"):
            convert(inspect_ai.records, tmpfile("x.json", "{}"))


class DeepEval(unittest.TestCase):
    """DeepEval 4.3.7, real runs with deterministic custom metrics (candidate and do-nothing)."""

    def test_two_runs(self):
        fields, rows, notes = convert(deepeval.records, [DE_CAND, DE_NONE])
        r = by_id(rows)
        self.assertEqual(fields[:4], ["id", "thread", "label", "matters"])
        self.assertEqual([r[f"c{i}"]["pred.candidate"] for i in range(1, 5)], ["fail", "pass", "pass", "fail"])
        self.assertTrue(all(x["pred.do-nothing"] == "fail" for x in rows))
        self.assertEqual(r["c1"]["thread"], "t1")
        self.assertEqual(r["c1"]["matters"], 1)
        self.assertEqual(r["c2"]["matters"], 0)
        self.assertFalse(any("DeepEval says" in n for n in notes))  # same verdict as DeepEval's own

    def test_critical_metric_and_check_rows(self):
        fields, rows, _ = convert(deepeval.records, DE_CAND, critical="NoCardNumber")
        r = by_id(rows)
        self.assertEqual(r["c1"]["critical_failed.candidate"], 1)
        self.assertEqual(r["c2"]["matters"], 0)  # the case's own flag is kept
        fields, rows, _ = convert(deepeval.records, DE_CAND, critical="NoCardNumber", rows="check")
        r = by_id(rows)
        self.assertEqual(len(rows), 8)
        self.assertEqual(r["c1/NoCardNumber"]["matters"], 1)
        self.assertEqual(r["c1/Correctness"]["matters"], 0)
        self.assertEqual(r["c1/NoCardNumber"]["pred.candidate"], "fail")
        result = measure(as_sheet(fields, rows), n_boot=200)
        self.assertEqual(result["systems"]["candidate"]["costly"]["missed"], 1)

    def test_threshold_and_metric(self):
        _, rows, _ = convert(deepeval.records, DE_CAND, threshold="Correctness=2")
        self.assertTrue(all(r["pred.candidate"] == "fail" for r in rows))
        _, rows, _ = convert(deepeval.records, DE_CAND, metric="Correctness")
        self.assertEqual(by_id(rows)["c1"]["pred.candidate"], "pass")
        with self.assertRaisesRegex(SheetError, "no metric"):
            convert(deepeval.records, DE_CAND, metric="Nope")

    def test_answer_mode(self):
        _, rows, _ = convert(deepeval.records, DE_CAND, pred="answer")
        r = by_id(rows)
        self.assertEqual(r["c2"]["label"], "approve")
        self.assertEqual(r["c2"]["pred.candidate"], "Approve: the refund arrives in 5 days.")

    def test_edge_run(self):
        fields, rows, _ = convert(deepeval.records, DE_EDGE)
        r = by_id(rows)
        self.assertEqual(sorted(r), ["conv1", "dup#0", "dup#1"])
        self.assertIn("pred.edge-run", fields)  # identifier when no hyperparameters.model
        self.assertEqual(r["dup#0"]["pred.edge-run"], "pass")  # the failed flaky metric does not count
        self.assertEqual(r["dup#1"]["pred.edge-run"], "error")  # GEval errored
        self.assertEqual(r["conv1"]["pred.edge-run"], "fail")
        self.assertEqual(r["conv1"]["matters"], 1)
        _, rows, _ = convert(deepeval.records, DE_EDGE, pred="answer")
        self.assertEqual(by_id(rows)["conv1"]["label"], "refuse")  # expectedOutcome

    def test_not_a_test_run(self):
        with self.assertRaisesRegex(SheetError, "not a DeepEval"):
            convert(deepeval.records, tmpfile("x.json", '{"a": 1}'))


class Ragas(unittest.TestCase):
    """Ragas 0.4.4, real runs with non-LLM metrics, saved with to_csv and to_json(orient='records')."""

    def test_threshold_is_required(self):
        with self.assertRaisesRegex(SheetError, "give a threshold"):
            convert(ragas.records, RA_CAND)

    def test_csv_and_json_runs(self):
        fields, rows, _ = convert(
            ragas.records, [RA_CAND, RA_NONE], threshold="non_llm_string_similarity=0.8,exact_match=1"
        )
        r = by_id(rows)
        self.assertEqual(sorted(r), ["c1", "c2", "c3", "c4"])  # from the case_id column
        self.assertIn("pred.result_0.4.4_candidate.real", fields)  # file stem without --system
        cand = "pred.result_0.4.4_candidate.real"
        self.assertEqual([r[f"c{i}"][cand] for i in range(1, 5)], ["pass", "fail", "pass", "fail"])
        self.assertTrue(all(x["pred.result_0.4.4_do-nothing.real"] == "fail" for x in rows))
        self.assertEqual(r["c2"]["score.result_0.4.4_candidate.real"], f"{(0 + 0.2647058823529411) / 2:.6g}")

    def test_named_systems_and_answer_mode(self):
        _fields, rows, _ = convert(ragas.records, [RA_CAND, RA_NONE], systems="cand,none", pred="answer")
        r = by_id(rows)
        self.assertEqual(r["c1"]["label"], "No refunds after 30 days.")
        self.assertEqual(r["c1"]["pred.cand"], "No refunds after 30 days.")
        self.assertEqual(r["c1"]["pred.none"], "Sorry, I cannot do that.")

    def test_edge_table(self):
        _, rows, notes = convert(
            ragas.records, RA_EDGE, threshold="faithfulness=0.7", thread_col="grp", matters_col="costly"
        )
        r = by_id(rows)
        self.assertEqual(sorted(r), ["r1", "r2", "r3"])  # no id column: row numbers
        self.assertTrue(any("no id column" in n for n in notes))
        self.assertEqual(r["r1"]["pred.result_0.4.4_edge.handwritten"], "pass")
        self.assertEqual(r["r2"]["pred.result_0.4.4_edge.handwritten"], "error")  # empty (NaN) faithfulness
        self.assertEqual(r["r3"]["pred.result_0.4.4_edge.handwritten"], "fail")
        self.assertEqual(r["r3"]["thread"], "cards")
        self.assertEqual(r["r3"]["matters"], 1)
        _, rows, _ = convert(ragas.records, RA_EDGE, metric="verdict", rows="check", metrics="verdict")
        self.assertEqual(by_id(rows)["r2/verdict"]["pred.result_0.4.4_edge.handwritten"], "pass")
        _, rows, _ = convert(ragas.records, RA_EDGE, pred="answer", metrics="verdict")
        self.assertEqual(by_id(rows)["r1"]["label"], "No refunds after 30 days.")  # ground_truth (pre-0.2 name)


class OpenAIEvals(unittest.TestCase):
    """openai/evals at 8eac7a7, real logs: Match eval with a scripted completion fn and 'dummy'."""

    def test_two_logs(self):
        fields, rows, _ = convert(openai_evals.records, [OA_SCRIPTED, OA_DUMMY])
        self.assertEqual([r["id"] for r in rows], [f"refunds.dev.{i}" for i in range(4)])  # sorted by index
        r = by_id(rows)
        self.assertEqual(r["refunds.dev.3"]["pred.scripted"], "fail")
        self.assertEqual(r["refunds.dev.0"]["pred.scripted"], "pass")
        self.assertTrue(all(x["pred.dummy"] == "fail" for x in rows))
        result = measure(as_sheet(fields, rows), n_boot=200, vs="dummy")
        self.assertEqual(result["systems"]["scripted"]["accuracy"], 0.75)

    def test_answer_mode_and_matters_file(self):
        m = tmpfile("matters.txt", "refunds.dev.0\nrefunds.dev.2\n")
        fields, rows, _ = convert(openai_evals.records, [OA_SCRIPTED, OA_DUMMY], pred="answer", matters_file=str(m))
        r = by_id(rows)
        self.assertEqual(r["refunds.dev.3"]["label"], "approve")
        self.assertEqual(r["refunds.dev.3"]["pred.scripted"], "refuse")  # picked is null: sampled
        self.assertEqual(r["refunds.dev.3"]["pred.dummy"], "This is a dummy response.")
        self.assertEqual([r[f"refunds.dev.{i}"]["matters"] for i in range(4)], [1, 0, 1, 0])
        result = measure(as_sheet(fields, rows), n_boot=200)  # majority label competitor works here
        self.assertEqual(result["systems"]["scripted"]["accuracy"], 0.75)

    def test_edge_log_repeats_and_lists(self):
        _, rows, _ = convert(openai_evals.records, OA_EDGE, pred="answer")
        r = by_id(rows)
        self.assertEqual(list(r), ["triage.dev.9#1", "triage.dev.9#2", "triage.dev.10#1", "triage.dev.10#2"])
        self.assertEqual(r["triage.dev.9#1"]["pred.gpt-4.1"], "<none>")
        self.assertEqual(r["triage.dev.10#1"]["label"], "refuse")
        self.assertEqual(r["triage.dev.10#2"]["thread"], "triage.dev.10")

    def test_not_a_record_log(self):
        with self.assertRaisesRegex(SheetError, "no 'spec'"):
            convert(openai_evals.records, JL_LONG)


class PlainJsonl(unittest.TestCase):
    def test_long_lines(self):
        fields, rows, _ = convert(jsonl.records, JL_LONG)
        self.assertEqual(
            fields,
            [
                "id",
                "thread",
                "label",
                "matters",
                "pred.modelA",
                "pred.always-refuse",
                "score.modelA",
                "conf.modelA",
                "acted.modelA",
            ],
        )
        result = measure(as_sheet(fields, rows), n_boot=200, vs="always-refuse")
        self.assertEqual(result["systems"]["modelA"]["accuracy"], 0.75)

    def test_wide_lines_with_runs(self):
        with self.assertRaisesRegex(SheetError, "two results"):
            convert(jsonl.records, JL_WIDE)
        fields, rows, _ = convert(jsonl.records, JL_WIDE, repeat_field="run")
        self.assertEqual([r["id"] for r in rows], ["c1#1", "c1#2", "c2#1", "c2#2"])
        fields, rows, _ = convert(jsonl.records, JL_WIDE, repeat_field="run", repeats="columns")
        self.assertIn("pred.modelA.r2", fields)
        self.assertEqual(by_id(rows)["c1"]["matters"], 1)

    def test_bad_lines(self):
        with self.assertRaisesRegex(SheetError, "line 1: missing 'label'"):
            convert(jsonl.records, tmpfile("x.jsonl", '{"id": "a", "pred": "x", "system": "s"}\n'))
        with self.assertRaisesRegex(SheetError, "needs 'system'"):
            convert(jsonl.records, tmpfile("x.jsonl", '{"id": "a", "label": "x", "pred": "x"}\n'))
        with self.assertRaisesRegex(SheetError, "different labels"):
            convert(
                jsonl.records,
                tmpfile(
                    "x.jsonl", '{"id": "a", "label": "x", "pred.s": "x"}\n{"id": "a", "label": "y", "pred.t": "x"}\n'
                ),
            )


class Cli(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_convert_then_measure(self):
        sheet = Path(tempfile.mkdtemp()) / "labels.csv"
        code, out, _ = self.run_cli("convert", "promptfoo", str(PF), "-o", str(sheet))
        self.assertEqual(code, 0)
        self.assertIn("8 rows", out)
        self.assertIn("issue 13129", out)
        code, out, _ = self.run_cli("measure", str(sheet), "--vs", "do-nothing", "--resamples", "200")
        self.assertEqual(code, 0)
        self.assertIn("candidate", out)

    def test_every_tool_is_a_subcommand(self):
        for tool in TOOLS:
            with self.assertRaises(SystemExit) as ctx, contextlib.redirect_stdout(io.StringIO()):
                main(["convert", tool, "--help"])
            self.assertEqual(ctx.exception.code, 0)

    def test_errors_are_reported(self):
        code, _, err = self.run_cli("convert", "ragas", str(RA_CAND), "-o", str(Path(tempfile.mkdtemp()) / "x.csv"))
        self.assertEqual(code, 1)
        self.assertIn("give a threshold", err)
        code, _, err = self.run_cli("convert", "inspect", "no-such-file.json")
        self.assertEqual(code, 1)

    def test_api(self):
        _, rows = to_rows("deepeval", [str(DE_CAND), str(DE_NONE)])
        self.assertEqual(len(rows), 4)
        for name in (
            "from_promptfoo",
            "from_inspect",
            "from_deepeval",
            "from_ragas",
            "from_openai_evals",
            "from_jsonl",
        ):
            self.assertIn(name, mbyt.__all__)
        _, rows = mbyt.from_jsonl(str(JL_LONG))
        self.assertEqual(len(rows), 4)


if __name__ == "__main__":
    unittest.main()
