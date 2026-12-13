"""Inspect AI eval log -> label sheet.

Tested on Inspect AI 0.3.297 (real logs of an offline run on the built-in mockllm model).

Input: a JSON log (`inspect eval ... --log-format json`, or `inspect log convert X.eval --to json
--output-dir DIR`). A `.eval` file is a ZIP; since Inspect 0.3.206 its members are zstd-compressed,
which Python's stdlib reads only from 3.14. The adapter tries anyway and, if it cannot, prints the
`inspect log convert` command.

Where things are: `eval.model`, `eval.task`, `eval.config.epochs`; `samples[]` with `id`,
`epoch` (1-based), `target` (str or list), `scores{scorer: {value, answer, explanation, metadata}}`,
`output.choices[0].message.content` (also `output.completion` in 0.3.297), `metadata`, `error`.

Default mapping (--pred outcome): one row per sample (x epoch), label 'pass', pred = pass when the
scorer value reaches --pass-at (C=1, P=0.5, I=0, N=0, True=1, numbers as they are; default 1.0),
fail otherwise, 'error' when the sample errored. --pred answer: label = target, pred = the
scorer's extracted answer (else the output text). score.<model> = the value as a number.
"""

from __future__ import annotations

import argparse
import json
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..core import Row, SheetError
from . import _common
from ._common import ERROR, FAIL, PASS, PathLike, Record, as_float, load_json, record, truthy

TESTED_VERSION = "0.3.297"
LETTERS = {"C": 1.0, "I": 0.0, "P": 0.5, "N": 0.0}


def _convert_hint(path: PathLike) -> str:
    return (
        f"run:  inspect log convert {path} --to json --output-dir {Path(path).parent / 'json'}\n"
        "then pass the .json file it writes"
    )


def _read_eval_zip(path: PathLike) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            head_name = "header.json" if "header.json" in names else "_journal/start.json"
            if head_name not in names:
                raise SheetError(f"{path}: no header.json in the .eval archive (an unfinished run?)")
            log: dict[str, Any] = json.loads(z.read(head_name))
            log["samples"] = [
                json.loads(z.read(n)) for n in sorted(names) if n.startswith("samples/") and n.endswith(".json")
            ]
            return log
    except NotImplementedError:
        raise SheetError(
            f"{path}: this .eval log is zstd-compressed and Python's standard library cannot "
            "read it before 3.14.\n" + _convert_hint(path)
        ) from None
    except zipfile.BadZipFile:
        raise SheetError(f"{path}: not a valid .eval (ZIP) file") from None


def load_log(path: PathLike) -> dict[str, Any]:
    if Path(path).suffix.lower() == ".eval":
        return _read_eval_zip(path)
    data = load_json(path)
    if not isinstance(data, dict) or "eval" not in data:
        raise SheetError(f"{path}: not an Inspect eval log (no 'eval' key)")
    return data


def value_to_float(value: Any, value_key: str | None = None) -> float:
    if isinstance(value, dict):
        if not value_key:
            raise SheetError(f"the scorer returns several values ({', '.join(value)}): choose one with --value-key")
        if value_key not in value:
            raise SheetError(f"--value-key '{value_key}' not in the score value ({', '.join(value)})")
        value = value[value_key]
    if isinstance(value, str) and value.strip().upper() in LETTERS:
        return LETTERS[value.strip().upper()]
    f = as_float(value)
    if f is None:
        raise SheetError(f"score value {value!r} is not a letter (C/I/P/N), a boolean or a number")
    return f


def _output_text(sample: dict[str, Any]) -> str:
    out = sample.get("output") or {}
    if isinstance(out.get("completion"), str):
        return str(out["completion"])
    choices = out.get("choices") or []
    content = ((choices[0] or {}).get("message") or {}).get("content") if choices else None
    if isinstance(content, list):
        return "".join(str(p.get("text", "")) for p in content if isinstance(p, dict) and p.get("type") == "text")
    return str(content or "")


def records(
    path: PathLike,
    *,
    pred: str | None = None,
    scorer: str | None = None,
    value_key: str | None = None,
    pass_at: float = 1.0,
    matters_field: str = "matters",
    thread_field: str = "thread",
    conf_field: str | None = None,
    notes: list[str] | None = None,
    **_: Any,
) -> list[Record]:
    notes = notes if notes is not None else []
    log = load_log(path)
    if log.get("status") not in (None, "success"):
        notes.append(f"{path}: the run status is '{log.get('status')}', not 'success'")
    samples: list[dict[str, Any]] = log.get("samples") or []
    if not samples:
        raise SheetError(f"{path}: the log has no samples (written with --no-log-samples, or header only)")
    ev = log.get("eval") or {}
    system = ev.get("model") or "model"
    if scorer is None:
        declared = [str(s["name"]) for s in (log.get("results") or {}).get("scores") or [] if s.get("name")]
        seen = [str(k) for k in next((s.get("scores") for s in samples if s.get("scores")), None) or {}]
        choices = declared or seen
        if not choices:
            raise SheetError(f"{path}: no scores in the log")
        scorer = choices[0]
        if len(set(choices)) > 1:
            notes.append(f"{path}: several scorers ({', '.join(dict.fromkeys(choices))}); using '{scorer}' (--scorer)")
    if pred not in (None, "outcome", "answer"):
        raise SheetError("--pred must be 'outcome' or 'answer'")
    epochs = {s.get("epoch") for s in samples}
    multi_epoch = len(epochs) > 1 or (ev.get("config") or {}).get("epochs", 1) > 1
    out: list[Record] = []
    for s in samples:
        meta = s.get("metadata") or {}
        sid = str(s.get("id"))
        sc: dict[str, Any] | None = (s.get("scores") or {}).get(scorer)
        target = s.get("target")
        if isinstance(target, list):
            target = target[0] if len(target) == 1 else "|".join(str(t) for t in target)
        common: dict[str, Any] = {
            "thread": str(meta[thread_field]) if thread_field and meta.get(thread_field) not in (None, "") else None,
            "matters": int(truthy(meta[matters_field])) if matters_field in meta else None,
            "repeat": s.get("epoch") if multi_epoch else None,
        }
        if sc is None or s.get("error"):
            if s.get("error") is None:
                notes.append(f"sample {sid} epoch {s.get('epoch')}: no '{scorer}' score; written as an error")
            out.append(record(sid, system, target if pred == "answer" else PASS, ERROR, error=True, **common))
            continue
        score = value_to_float(sc.get("value"), value_key)
        if conf_field:
            common["conf"] = as_float((sc.get("metadata") or {}).get(conf_field))
        if pred == "answer":
            answer = sc.get("answer")
            answer = answer if answer not in (None, "") else _output_text(s)
            out.append(record(sid, system, target, answer, score=score, **common))
        else:
            verdict = PASS if score >= float(pass_at) else FAIL
            out.append(record(sid, system, PASS, verdict, score=score, **common))
    return out


def to_rows(path: PathLike | Sequence[PathLike], **opts: Any) -> tuple[list[str], list[Row]]:
    """Inspect log(s) -> (fields, rows) of a label sheet."""
    return _common.to_rows(records, path, **opts)


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--pred",
        choices=["outcome", "answer"],
        default=None,
        help="outcome (default): pass/fail from the scorer; answer: label = target, pred = extracted answer",
    )
    p.add_argument("--scorer", help="scorer name (default: the first one in the log)")
    p.add_argument("--value-key", help="key of the value to use when the scorer returns a dict")
    p.add_argument(
        "--pass-at", type=float, default=1.0, help="value from which a sample passes (default 1.0: P=0.5 fails)"
    )
    p.add_argument("--matters-field", default="matters", help="sample metadata key that marks a costly case")
    p.add_argument(
        "--thread-field", default="thread", help="sample metadata key with the thread (default: the sample id)"
    )
    p.add_argument("--conf-field", help="key in the score metadata with a 0-1 confidence")
