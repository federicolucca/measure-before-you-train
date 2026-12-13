"""The GitHub Action: inputs, fail-on policy, outputs, texts, and both steps end to end on the tickets example."""

import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mbyt import _action as A  # noqa: E402

T = ROOT / "examples" / "tickets"
ROUND1 = json.loads((T / "results.json").read_text(encoding="utf-8"))
ROUND2 = json.loads((T / "results_round2.json").read_text(encoding="utf-8"))


def with_decision(result, code, outcome=None):
    r = copy.deepcopy(result)
    r["decision"] = {"code": code, "outcome": outcome or code, "reason": f"because {code}"}
    return r


def without_expectations(result):
    r = copy.deepcopy(result)
    for k in ("decision", "expectations", "judged_system", "preregistration"):
        r.pop(k, None)
    return r


class Inputs(unittest.TestCase):
    def test_fail_on(self):
        self.assertEqual(A.parse_fail_on(""), ["worse"])
        self.assertEqual(A.parse_fail_on("none"), [])
        self.assertEqual(A.parse_fail_on(" Worse, not-shown,worse "), ["worse", "not-shown"])
        self.assertEqual(A.parse_fail_on("worse\nundecided"), ["worse", "undecided"])
        with self.assertRaisesRegex(A.ActionError, "unknown value"):
            A.parse_fail_on("worse,notshown")

    def test_limit(self):
        self.assertIsNone(A.parse_limit(""))
        self.assertEqual(A.parse_limit(" 3 "), 3)
        for bad in ("two", "-1", "1.5"):
            with self.assertRaises(A.ActionError):
                A.parse_limit(bad)

    def test_read_inputs(self):
        inp = A.read_inputs({"MBYT_LABELS": "x.csv", "MBYT_SYSTEMS": "a, b", "RUNNER_TEMP": "/tmp/r"})
        self.assertEqual(inp["systems"], ["a", "b"])
        self.assertEqual(inp["adapter"], "none")
        self.assertEqual(inp["fail_on"], ["worse"])
        self.assertTrue(inp["comment"] and inp["report"])
        self.assertFalse(inp["card"])
        self.assertEqual(inp["out"], str(Path("/tmp/r") / "mbyt-gate"))
        with self.assertRaisesRegex(A.ActionError, "'labels' is required"):
            A.read_inputs({})
        with self.assertRaisesRegex(A.ActionError, "adapter"):
            A.read_inputs({"MBYT_LABELS": "x", "MBYT_ADAPTER": "langsmith"})
        with self.assertRaisesRegex(A.ActionError, "true or false"):
            A.read_inputs({"MBYT_LABELS": "x", "MBYT_COMMENT": "maybe"})


class Policy(unittest.TestCase):
    def test_round1_not_shown(self):
        self.assertEqual(A.evaluate(ROUND1, "keyword", ["worse"], 2), [])
        reasons = A.evaluate(ROUND1, "keyword", ["not-shown"], 2)
        self.assertEqual(len(reasons), 1)
        self.assertTrue(reasons[0].startswith("not-shown:"))
        reasons = A.evaluate(ROUND1, "keyword", ["costly-miss-limit"], 2)
        self.assertIn("missed 18 of 22", reasons[0])

    def test_round2_passes_everything(self):
        self.assertEqual(A.evaluate(ROUND2, "keyword_v2", list(A.FAIL_ON), 2), [])

    def test_worse_also_fails_not_shown(self):
        r = with_decision(ROUND1, "worse")
        self.assertEqual(
            [x.split(":")[0] for x in A.evaluate(r, "keyword", ["worse", "not-shown"], 2)], ["worse", "not-shown"]
        )

    def test_undecided(self):
        r = with_decision(ROUND2, "undecided")
        self.assertEqual(A.evaluate(r, "keyword_v2", ["undecided"], 2), ["undecided: because undecided"])
        reasons = A.evaluate(without_expectations(ROUND2), "keyword_v2", ["undecided"], None)
        self.assertIn("no expectations", reasons[0])

    def test_costly_limit_override_and_unknowns(self):
        self.assertEqual(A.evaluate(ROUND2, "keyword_v2", ["costly-miss-limit"], 1), [])
        self.assertIn("the limit is 0", A.evaluate(ROUND2, "keyword_v2", ["costly-miss-limit"], 0)[0])
        self.assertIn("no limit", A.evaluate(ROUND2, "keyword_v2", ["costly-miss-limit"], None)[0])
        r = copy.deepcopy(ROUND2)
        r["systems"]["keyword_v2"]["costly"] = None
        self.assertIn("no 'matters' column", A.evaluate(r, "keyword_v2", ["costly-miss-limit"], 2)[0])

    def test_without_decision_uses_the_intervals(self):
        r1 = without_expectations(ROUND1)
        self.assertEqual(A.evaluate(r1, "keyword", ["worse"], None), [])
        self.assertEqual(len(A.evaluate(r1, "keyword", ["not-shown"], None)), 1)
        r = copy.deepcopy(r1)
        r["systems"]["keyword"]["diff_ci95"] = [-0.2, -0.01]
        self.assertEqual(len(A.evaluate(r, "keyword", ["worse"], None)), 1)
        self.assertEqual(A.evaluate(without_expectations(ROUND2), "keyword_v2", ["worse", "not-shown"], None), [])

    def test_override_note(self):
        self.assertEqual(A.override_note(None, 2), "")
        self.assertEqual(A.override_note(2, 2), "")
        self.assertIn("pre-registered limit is 2", A.override_note(5, 2))
        self.assertIn("none was written down", A.override_note(5, None))


class Parsing(unittest.TestCase):
    def test_judged_system(self):
        self.assertEqual(A.judged_system(ROUND2), "keyword_v2")
        bare = without_expectations(ROUND2)
        self.assertEqual(A.judged_system(bare), "keyword")
        self.assertEqual(A.judged_system(bare, "keyword_v2"), "keyword_v2")
        self.assertEqual(A.judged_system(bare, None, ["keyword_v2"]), "keyword_v2")
        with self.assertRaisesRegex(A.ActionError, "not on the sheet"):
            A.judged_system(bare, "gpt")

    def test_outputs(self):
        out = A.outputs(ROUND2, "keyword_v2")
        self.assertEqual(out["decision"], "ship")
        self.assertEqual(out["decision-text"], "SHIP, AND RE-MEASURE ON CHANGE")
        self.assertEqual(out["accuracy"], "0.9267")
        self.assertEqual(out["interval"], "0.8844,0.9662")
        self.assertEqual(out["diff"], "0.3667")
        self.assertEqual(out["diff-interval"], "0.2653,0.4698")
        self.assertEqual((out["costly-misses"], out["cases-that-matter"]), ("1", "19"))
        bare = without_expectations(ROUND2)
        bare["systems"]["keyword"]["costly"] = None
        out = A.outputs(bare, "keyword")
        self.assertEqual(out["decision"], "none")
        self.assertEqual(out["costly-misses"], "")

    def test_set_outputs_is_multiline_safe(self):
        path = Path(tempfile.mkdtemp()) / "out"
        A.set_outputs({"a": "x", "b": "two\nlines"}, str(path))
        text = path.read_text(encoding="utf-8")
        self.assertRegex(text, r"^a<<MBYT_\w+\nx\nMBYT_\w+\nb<<MBYT_\w+\ntwo\nlines\nMBYT_\w+\n$")

    def test_pull_request(self):
        pr = {"number": 7, "head": {"repo": {"full_name": "me/repo"}}}
        self.assertEqual(A.pull_request("pull_request", {"pull_request": pr}, "me/repo"), (7, ""))
        num, why = A.pull_request("pull_request", {"pull_request": pr}, "upstream/repo")
        self.assertIsNone(num)
        self.assertIn("fork", why)
        self.assertEqual(A.pull_request("pull_request_target", {"pull_request": pr}, "upstream/repo"), (7, ""))
        self.assertIsNone(A.pull_request("push", {}, "me/repo")[0])

    def test_texts(self):
        state = {
            "outputs": A.outputs(ROUND1, "keyword"),
            "reasons": A.evaluate(ROUND1, "keyword", ["not-shown"], 2),
            "fail_on": ["not-shown"],
            "note": A.override_note(5, 2),
            "table": A.table(ROUND1, ["keyword", "cautious"]),
            "card": True,
        }
        body = A.comment_text(state, "# page", "https://run", "https://artifact")
        self.assertTrue(body.startswith(A.MARKER + "\n"))
        for phrase in (
            "FAILED",
            "`not_shown`",
            "| `cautious` |",
            "always `how_to`",
            "report and card (artifact)",
            "[workflow run](https://run)",
            "<details>",
            "# page",
            "pre-registered limit is 2",
        ):
            self.assertIn(phrase, body)
        summary = A.summary_text({**state, "reasons": []}, "# page")
        self.assertIn("passed", summary)
        self.assertNotIn(A.MARKER, summary)


@unittest.skipUnless(shutil.which("mbyt"), "the mbyt command is not installed")
class Steps(unittest.TestCase):
    """Both steps on the bundled example, as the action runs them (the PR comment is not posted: push event)."""

    def run_gate(self, **inputs):
        tmp = Path(tempfile.mkdtemp())
        env = {"MBYT_" + k.upper(): v for k, v in inputs.items()}
        env.update(
            MBYT_OUTPUT_DIR=str(tmp / "out"),
            MBYT_REPORT="false",
            GITHUB_OUTPUT=str(tmp / "o"),
            GITHUB_STEP_SUMMARY=str(tmp / "s"),
            GITHUB_EVENT_NAME="push",
            PATH=os.environ["PATH"],
        )
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            self.assertEqual(A.main(["measure"], env), 0)
            code = A.main(["finish", str(tmp / "out" / "state.json"), ""], env)
        return code, (tmp / "o").read_text(encoding="utf-8"), (tmp / "s").read_text(encoding="utf-8")

    def test_round2_passes(self):
        code, out, summary = self.run_gate(
            labels=str(T / "labels_round2.csv"),
            expectations=str(T / "expectations_round2.json"),
            fail_on="worse,not-shown,costly-miss-limit,undecided",
        )
        self.assertEqual(code, 0)
        self.assertIn("\nship\n", out)
        self.assertIn("passed", summary)

    def test_round1_fails_on_not_shown(self):
        code, out, summary = self.run_gate(
            labels=str(T / "labels.csv"),
            expectations=str(T / "expectations.json"),
            fail_on="not-shown",
            costly_miss_limit="20",
        )
        self.assertEqual(code, 1)
        self.assertIn("\nnot_shown\n", out)
        self.assertIn("FAILED", summary)
        self.assertIn("Costly-miss limit set in the workflow: 20", summary)
        self.assertTrue(summary.startswith("✗ **MBYT eval gate FAILED**"))

    def test_no_colour_emoji(self):
        # brand kit: no colours outside the palette, so text glyphs that take the reader's text colour
        _, _, summary = self.run_gate(
            labels=str(T / "labels_round2.csv"), expectations=str(T / "expectations_round2.json")
        )
        self.assertTrue(summary.startswith("✓ **MBYT eval gate passed**"))
        self.assertNotRegex(summary, "[✅❌⚠\U0001f300-\U0001faff]")

    def test_system_must_match_the_expectations(self):
        env = {
            "MBYT_LABELS": str(T / "labels.csv"),
            "MBYT_EXPECTATIONS": str(T / "expectations.json"),
            "MBYT_SYSTEM": "keyword_v2",
            "MBYT_OUTPUT_DIR": tempfile.mkdtemp(),
        }
        with mock.patch("sys.stdout"):
            self.assertEqual(A.main(["measure"], env), 1)


class ActionFile(unittest.TestCase):
    def test_inputs_and_outputs_are_declared(self):
        text = (ROOT / "action.yml").read_text(encoding="utf-8")
        for name in (
            "labels",
            "expectations",
            "systems",
            "system",
            "vs",
            "adapter",
            "fail-on",
            "costly-miss-limit",
            "comment",
            "python-version",
            "mbyt-version",
            "report",
            "card",
        ):
            self.assertIn(f"\n  {name}:\n", text)
            if name not in ("python-version", "mbyt-version"):
                self.assertIn(f"MBYT_{name.upper().replace('-', '_')}: ${{{{ inputs.{name} }}}}", text)
        for name in (
            "decision",
            "decision-text",
            "accuracy",
            "interval",
            "diff",
            "diff-interval",
            "costly-misses",
            "cases-that-matter",
            "result-json",
            "result-page",
        ):
            self.assertIn(f"\n  {name}:\n", text)
        self.assertIn("icon: check-circle", text)
        uses = [line.split("uses:")[1].strip() for line in text.splitlines() if line.lstrip("- ").startswith("uses:")]
        self.assertTrue(uses and all(u.startswith("actions/") for u in uses), uses)


if __name__ == "__main__":
    unittest.main()
