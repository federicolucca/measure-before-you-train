"""promptfoo (`promptfoo eval -o results.json` or `-o results.jsonl`) -> label sheet.

Tested on promptfoo 0.128.0 (real output of an offline run with the `echo` provider).

Where things are (results.json, EvaluateSummaryV3): `results.results[]`, one entry per
test x prompt x provider x repeat. `success`, `score`, `failureReason` (0 ok, 1 assertion, 2 error),
`gradingResult.componentResults[]` (one per assertion, `assertion` echoes its config, `critical`
included), `testCase.vars` / `testCase.metadata`, `provider.id` (`label` is often ""),
`prompt.label`, `repeatIndex` (0-based) and `repeatGroupId` with `--repeat N`. With `--repeat`
every repetition gets its own `testIdx`: the case is `repeatGroupId`, not `testIdx`.

Default mapping (--pred outcome): one row per test case, label 'pass', pred.<system> =
pass / fail / error. A failed *critical* assertion fails the case whatever the test threshold
(the rule proposed in promptfoo issue 13129, not merged); a scorer error stays 'error'.
--pred answer: label from --label-field (for example metadata.expected), pred = the output.
--rows check: one row per assertion (field = metric, or type), matters = 1 on critical ones.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..core import Row, SheetError
from . import _common
from ._common import ERROR, FAIL, PASS, PathLike, Record, dig, load_json, load_jsonl, record, split_list, truthy

TESTED_VERSION = "0.128.0"

Obj = dict[str, Any]


def _results(path: PathLike) -> list[Obj]:
    if Path(path).suffix.lower() == ".jsonl":
        return [x for x in load_jsonl(path) if isinstance(x, dict) and "testIdx" in x]
    data = load_json(path)
    summary = data.get("results") if isinstance(data, dict) else None
    rows = summary.get("results") if isinstance(summary, dict) else None
    if not isinstance(summary, dict) or not isinstance(rows, list):
        raise SheetError(
            f"{path}: not a promptfoo results file (no results.results list). "
            "Write it with: promptfoo eval -o results.json"
        )
    version = summary.get("version")
    if version not in (None, 3):
        raise SheetError(
            f"{path}: promptfoo results version {version}; this adapter reads version 3 "
            f"(promptfoo >= 0.40, tested on {TESTED_VERSION}). Re-export with a recent promptfoo."
        )
    return rows


def _leaves(components: Any) -> list[Obj]:
    """Assertion results, with assert-sets flattened into their leaf assertions."""
    out: list[Obj] = []
    for c in components or []:
        if isinstance(c, dict) and c.get("componentResults"):
            out += _leaves(c["componentResults"])
        elif isinstance(c, dict):
            out.append(c)
    return out


def _is_critical(assertion: Any, key: str, names: set[str]) -> bool:
    a = assertion if isinstance(assertion, dict) else {}
    return a.get(key) is True or (a.get("metric") in names) or (a.get("name") in names)


def _system_names(rows: list[Obj]) -> dict[int, str]:
    providers = {
        (r.get("provider") or {}).get("label") or (r.get("provider") or {}).get("id") or "provider" for r in rows
    }
    prompts = {r.get("promptIdx", 0) for r in rows}

    def name(r: Obj) -> str:
        p = r.get("provider") or {}
        parts: list[str] = []
        if len(providers) > 1 or len(prompts) == 1:
            parts.append(p.get("label") or p.get("id") or "provider")
        if len(prompts) > 1:
            pr = r.get("prompt") or {}
            label = pr.get("label") or ""
            parts.append(
                label if label and label != pr.get("raw") and len(label) <= 40 else f"prompt{r.get('promptIdx', 0)}"
            )
        return "/".join(parts)

    return {id(r): name(r) for r in rows}


def records(
    path: PathLike,
    *,
    pred: str | None = None,
    label_field: str | None = None,
    rows: str = "case",
    metric: str | None = None,
    critical: str | Sequence[str] | None = None,
    critical_key: str = "critical",
    id_var: str = "id",
    thread_var: str | None = None,
    matters_key: str = "matters",
    notes: list[str] | None = None,
    **_: Any,
) -> list[Record]:
    notes = notes if notes is not None else []
    results = _results(path)
    if not results:
        raise SheetError(f"{path}: the eval has no results")
    names = _system_names(results)
    crit_names = set(split_list(critical if critical is not None else "critical"))
    answer_mode = pred == "answer" or (pred is None and bool(label_field))
    if pred not in (None, "outcome", "answer"):
        raise SheetError("--pred must be 'outcome' or 'answer'")
    if answer_mode and not label_field:
        raise SheetError(
            "--pred answer needs --label-field, the key holding the expected answer "
            "(for example metadata.expected or vars.expected)"
        )

    # one id per case: vars.<id_var>, else description, else the repeat group / test index
    def case_key(r: Obj) -> str:
        return str(r.get("repeatGroupId") or f"test-{r.get('testIdx')}")

    case_ids: dict[str, str] = {}
    for r in results:
        tc = r.get("testCase") or {}
        vars_ = tc.get("vars") or r.get("vars") or {}
        cid = vars_.get(id_var) if isinstance(vars_, dict) else None
        cid = cid if cid not in (None, "") else (tc.get("description") or case_key(r))
        case_ids.setdefault(case_key(r), str(cid))
    dup = [c for c, n in Counter(case_ids.values()).items() if n > 1]
    if dup:
        raise SheetError(
            f"{path}: two different test cases share the id '{dup[0]}'. Give every test "
            f"a unique vars.{id_var} (or a unique description)."
        )
    any_critical = False
    out: list[Record] = []
    for r in results:
        tc = r.get("testCase") or {}
        meta = tc.get("metadata") or {}
        vars_ = tc.get("vars") or r.get("vars") or {}
        cid = case_ids[case_key(r)]
        system = names[id(r)]
        thread = None
        if thread_var:
            thread = vars_.get(thread_var) if isinstance(vars_, dict) else None
        thread = thread or meta.get("thread") or (vars_.get("thread") if isinstance(vars_, dict) else None)
        repeat = (r["repeatIndex"] + 1) if isinstance(r.get("repeatIndex"), int) else None
        errored = r.get("failureReason") == 2
        grading = r.get("gradingResult") or {}
        leaves = _leaves(grading.get("componentResults"))
        if not leaves and not grading and errored:  # no grading at all: one leaf per configured assertion
            leaves = [{"pass": None, "score": None, "assertion": a} for a in tc.get("assert") or []]
        crit = [c for c in leaves if _is_critical(c.get("assertion"), critical_key, crit_names)]
        crit_cfg = [a for a in tc.get("assert") or [] if _is_critical(a, critical_key, crit_names)]
        any_critical = any_critical or bool(crit or crit_cfg)
        common: dict[str, Any] = {"thread": str(thread) if thread not in (None, "") else None, "repeat": repeat}

        if rows == "check":  # the checks of one case form its group (passall: every check holds)
            common["thread"] = cid
            seen: Counter[str] = Counter()
            for c in leaves:
                a = c.get("assertion") or {}
                base = a.get("metric") or a.get("name") or a.get("type") or "assertion"
                seen[base] += 1
                field = base if seen[base] == 1 else f"{base}#{seen[base]}"
                verdict = ERROR if errored and c.get("pass") is None else (PASS if c.get("pass") else FAIL)
                out.append(
                    record(
                        cid,
                        system,
                        PASS,
                        verdict,
                        field=field,
                        error=verdict == ERROR,
                        matters=int(_is_critical(a, critical_key, crit_names)),
                        score=c.get("score"),
                        **common,
                    )
                )
            continue
        if rows != "case":
            raise SheetError("--rows must be 'case' or 'check'")

        crit_failed = sum(1 for c in crit if c.get("pass") is False)
        matters = (
            1
            if (truthy(meta.get(matters_key)) or truthy(meta.get(critical_key)) or crit or crit_cfg)
            else (0 if matters_key in meta else None)
        )
        score = r.get("score")
        if answer_mode:
            assert label_field is not None  # checked above
            label = dig(tc, label_field)
            if label is None:
                label = dig(r, label_field)
            if label is None:
                raise SheetError(f"case '{cid}': no '{label_field}' in the test case")
            output = (r.get("response") or {}).get("output")
            verdict = ERROR if errored else ("" if output is None else str(output))
            label_out = label
        else:
            label_out = PASS
            if errored:
                verdict = ERROR
            elif metric:
                mine = [c for c in leaves if (c.get("assertion") or {}).get("metric") == metric]
                if not mine:
                    notes.append(f"case '{cid}': no assertion with metric '{metric}'")
                verdict = PASS if mine and all(c.get("pass") for c in mine) else FAIL
                score = (r.get("namedScores") or {}).get(metric)
            elif crit_failed:
                verdict = FAIL
            else:
                verdict = PASS if r.get("success") else FAIL
        rec = record(cid, system, label_out, verdict, matters=matters, score=score, error=verdict == ERROR, **common)
        rec["extra"]["critical_failed"] = crit_failed
        rec["_success"] = r.get("success")
        out.append(rec)

    if rows == "case":
        masked = [r for r in out if r["_success"] and r["extra"]["critical_failed"]]
        if masked:
            notes.append(
                f"{len(masked)} results passed in promptfoo (test threshold) although a critical "
                f"assertion failed; written as 'fail' (rule of promptfoo issue 13129): "
                + ", ".join(sorted({f"{r['id']} ({r['system']})" for r in masked})[:10])
            )
        for r in out:
            r.pop("_success", None)
            if not any_critical:
                r["extra"].pop("critical_failed", None)
    if not any_critical and (critical is not None):
        notes.append(
            f"no assertion is critical (key '{critical_key}' true, or metric/name in {', '.join(sorted(crit_names))})"
        )
    return out


def to_rows(path: PathLike | Sequence[PathLike], **opts: Any) -> tuple[list[str], list[Row]]:
    """promptfoo results (one file or a list) -> (fields, rows) of a label sheet."""
    return _common.to_rows(records, path, **opts)


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--pred",
        choices=["outcome", "answer"],
        default=None,
        help="outcome (default): pred is pass/fail/error; answer: pred is the output, label from --label-field",
    )
    p.add_argument("--label-field", help="dotted key of the expected answer in the test case, e.g. metadata.expected")
    p.add_argument(
        "--rows", choices=["case", "check"], default="case", help="one row per test case (default) or per assertion"
    )
    p.add_argument(
        "--metric", help="judge the case by the assertions with this metric only; score = namedScores[METRIC]"
    )
    p.add_argument(
        "--critical",
        default=None,
        metavar="NAME,...",
        help="assertion metric/name values that are critical (default: 'critical')",
    )
    p.add_argument(
        "--critical-key",
        default="critical",
        help="assertion key that marks it critical when true (default 'critical', promptfoo issue 13129)",
    )
    p.add_argument("--id-var", default="id", help="test var holding the case id (default 'id'; else the description)")
    p.add_argument("--thread-var", help="test var holding the thread (default: metadata.thread, then vars.thread)")
    p.add_argument(
        "--matters-key", default="matters", help="test metadata key that marks a costly case (default 'matters')"
    )
