"""The `convert` subcommand: mbyt convert <tool> IN [IN ...] -o labels.csv [options]"""

from __future__ import annotations

import argparse

from ..core import write_csv
from . import TOOLS, adapter
from ._common import convert

HELP = {
    "promptfoo": "promptfoo eval -o results.json (or .jsonl)",
    "inspect": "Inspect AI log (.json; .eval when stdlib can read it)",
    "deepeval": "DeepEval test_run_*.json (results_folder / .deepeval/.latest_run_full.json)",
    "ragas": "Ragas result table: to_pandas().to_csv / to_json(orient='records') / .jsonl",
    "openai-evals": "OpenAI evals record log (oaieval --record_path x.jsonl)",
    "jsonl": "plain JSONL, one result per line (long or wide; see examples/adapters/jsonl)",
}

COMMON = {"inputs", "out", "system", "repeats", "errors", "matters_file", "command", "tool", "fn"}


def cmd_convert(args: argparse.Namespace) -> int:
    mod = adapter(args.tool)
    opts = {k: v for k, v in vars(args).items() if k not in COMMON}
    fields, rows, notes = convert(
        mod.records,
        args.inputs,
        systems=args.system,
        repeats=args.repeats,
        errors=args.errors,
        matters_file=args.matters_file,
        **opts,
    )
    write_csv(args.out, fields, rows)
    systems = [f[5:] for f in fields if f.startswith("pred.")]
    print(
        f"{len(rows)} rows, systems: {', '.join(systems)} -> {args.out} "
        f"(adapter {args.tool}, tested on {args.tool} {getattr(mod, 'TESTED_VERSION', '?')})"
    )
    for note in notes:
        print(f"note: {note}")
    return 0


def add_convert_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = sub.add_parser("convert", help="turn another eval tool's results into a label sheet")
    tools = p.add_subparsers(dest="tool", required=True, metavar="TOOL")
    for name in TOOLS:
        t = tools.add_parser(name, help=HELP[name])
        t.add_argument(
            "inputs", nargs="+", metavar="IN", help="result file(s); several files = several systems or runs"
        )
        t.add_argument("-o", "--out", default="labels.csv")
        t.add_argument("--system", help="name of the system in each input file, comma separated (one per file)")
        t.add_argument(
            "--repeats",
            choices=["rows", "columns"],
            default="rows",
            help="repeats/epochs as rows '<id>#<k>' with one thread (default) or as pred.<system>.r<k> columns",
        )
        t.add_argument(
            "--errors",
            choices=["keep", "skip"],
            default="keep",
            help="keep errored results as pred 'error' (default) or drop those cases for every system",
        )
        t.add_argument("--matters-file", help="ids that matter: a text file (one id per line) or a CSV with id,matters")
        adapter(name).add_arguments(t)
        t.set_defaults(fn=cmd_convert)
