"""The MCP server's tool functions (called directly, no `mcp` needed) and the server listing (skipped without mcp)."""

import asyncio
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mbyt import mcp_server  # noqa: E402

TICKETS = ROOT / "examples" / "tickets"
JUDGE = ROOT / "examples" / "judge"


class ToolFunctions(unittest.TestCase):
    def test_measure_returns_page_and_json(self):
        out = mcp_server.measure(
            str(TICKETS / "labels.csv"), expectations_path=str(TICKETS / "expectations.json"), system="keyword"
        )
        self.assertIn("decision", out["result"])
        self.assertTrue(out["page"].lstrip().startswith("#"))
        self.assertIsNone(out["written_to"])
        saved = json.loads((TICKETS / "results.json").read_text())
        self.assertEqual(out["result"]["decision"]["outcome"], saved["decision"]["outcome"])

    def test_measure_does_not_write_by_default(self):
        before = sorted(p.name for p in TICKETS.iterdir())
        mcp_server.measure(str(TICKETS / "labels.csv"))
        self.assertEqual(before, sorted(p.name for p in TICKETS.iterdir()))

    def test_refuses_non_files(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in (d, str(Path(d) / "nope.csv"), ""):
                with self.assertRaises(ValueError):
                    mcp_server.measure(bad)

    def test_out_path_writes_a_new_file_only(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "r.json"
            out = mcp_server.measure(str(TICKETS / "labels.csv"), out_path=str(target))
            self.assertEqual(out["written_to"], str(target.resolve()))
            self.assertEqual(json.loads(target.read_text()), out["result"])
            with self.assertRaises(ValueError):  # no overwrite
                mcp_server.measure(str(TICKETS / "labels.csv"), out_path=str(target))
            with self.assertRaises(ValueError):  # no new folders
                mcp_server.measure(str(TICKETS / "labels.csv"), out_path=str(Path(d) / "x" / "r.json"))

    def test_baseline_reports_dumb_accuracy_and_tfidf_flag(self):
        out = mcp_server.baseline(str(TICKETS / "labels.csv"))
        self.assertIn("dumb_majority", out["accuracy"])
        self.assertIn("dumb_random", out["accuracy"])
        self.assertNotIn("dumb_memory", out["accuracy"])
        if importlib.util.find_spec("sklearn") is None:
            self.assertTrue(out["tfidf"].startswith("skipped"))
            self.assertNotIn("tfidf_lr", out["accuracy"])
        else:
            self.assertEqual(out["tfidf"], "included")
            self.assertIn("tfidf_lr", out["accuracy"])
        keyed = mcp_server.baseline(str(TICKETS / "labels.csv"), key="thread")
        self.assertIn("dumb_memory", keyed["accuracy"])

    def test_judge_check(self):
        with open(JUDGE / "labels.csv", encoding="utf-8") as fh:
            header = fh.readline().strip().split(",")
        system = next(c[5:] for c in header if c.startswith("pred."))
        out = mcp_server.judge_check(str(JUDGE / "labels.csv"), system, apply_path=str(JUDGE / "production.csv"))
        self.assertIn("youden_j", out)
        self.assertIsNotNone(out["applied"])

    def test_compare(self):
        out = mcp_server.compare(str(TICKETS / "results.json"), str(TICKETS / "results_round2.json"))
        self.assertIn("same_sample", out)
        self.assertIn("systems", out)

    def test_missing_extra_gives_a_clear_error(self):
        if importlib.util.find_spec("mcp") is not None:
            self.skipTest("mcp is installed")
        with self.assertRaises(ImportError) as cm:
            mcp_server.build_server()
        self.assertIn("measure-before-you-train[mcp]", str(cm.exception))


@unittest.skipIf(importlib.util.find_spec("mcp") is None, "the mcp extra is not installed")
class Server(unittest.TestCase):
    def test_lists_four_tools(self):
        server = mcp_server.build_server()
        tools = asyncio.run(server.list_tools())
        self.assertEqual(sorted(t.name for t in tools), ["baseline", "compare", "judge_check", "measure"])


if __name__ == "__main__":
    unittest.main()
