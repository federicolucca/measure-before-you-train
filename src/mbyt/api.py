"""The public Python API. Import it as `import mbyt`; the other modules are private and may change.

Every function takes the data as a path (CSV, JSON or JSON Lines), a list of dicts (one per case), or
any table with a `.to_dict("records")` method (a pandas data frame) or a `.to_dicts()` method (a polars
data frame). Tables are duck-typed: pandas and polars are never imported.
"""

from __future__ import annotations

import copy
import json
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Protocol, Union

from . import core, tools
from .core import Row, Sheet, SheetError
from .report import result_page


class RecordsTable(Protocol):
    """Anything with pandas' `to_dict("records")`; polars' `to_dicts()` is used when present."""

    def to_dict(self, *args: Any, **kwargs: Any) -> Any: ...


Data = Union[str, "os.PathLike[str]", Iterable[Mapping[str, Any]], RecordsTable]
"""A label sheet: a path, rows as dicts, or a data frame."""

Interval = tuple[float, float]


def _interval(pair: Any) -> Interval | None:
    return None if pair is None else (float(pair[0]), float(pair[1]))


def _rows(data: Data, what: str = "data") -> tuple[list[str], list[Row], str]:
    """Any accepted form of data -> (columns, rows of strings, name used in error messages)."""
    if isinstance(data, (str, os.PathLike)):
        fields, rows = core.read_rows(os.fspath(data))
        return fields, rows, os.fspath(data)
    to_dicts = getattr(data, "to_dicts", None)
    to_dict = getattr(data, "to_dict", None)
    if callable(to_dicts):
        records = to_dicts()
    elif callable(to_dict):
        records = to_dict("records")
    elif isinstance(data, Mapping):
        raise SheetError(f"{what}: give a list of rows (one dict per case), not a single dict")
    else:
        records = data
    if not isinstance(records, Iterable) or isinstance(records, (str, bytes, Mapping)):
        raise SheetError(f"{what}: expected a path, a list of dicts or a data frame")
    fields, rows = core.normalise_rows(records, what)
    return fields, rows, what


def _plain(fields: list[str], rows: list[Row]) -> list[dict[str, str]]:
    return [{f: core.cell(r.get(f)) for f in fields} for r in rows]


def load_sheet(data: Data) -> Sheet:
    """Read and check a label sheet: 'id', 'label' and at least one 'pred.<system>' column."""
    fields, rows, source = _rows(data)
    return core.sheet_from_rows(fields, rows, source)


def lock(path: str | os.PathLike[str]) -> dict[str, str]:
    """Freeze an expectations file before looking at the results: writes <path>.lock and returns it."""
    return core.lock_expectations(os.fspath(path))


# ----------------------------------------------------------------------- result


@dataclass(frozen=True)
class Decision:
    """code is stable for programs: ship, fix, not_shown, worse or undecided. outcome is the text printed."""

    code: str
    outcome: str
    reason: str


@dataclass(frozen=True)
class CostlyMisses:
    cases_that_matter: int
    missed: int
    missed_rate: float | None
    ci95: Interval | None
    missed_ids: tuple[str, ...]
    definition: str
    false_alarms: int | None
    cases_that_do_not_matter: int


@dataclass(frozen=True)
class SystemResult:
    name: str
    accuracy: float
    ci95: Interval
    diff: float
    """Difference in accuracy from the dumb competitor (diff_vs_baseline in results.json)."""
    diff_ci95: Interval
    beats_baseline: bool
    costly: CostlyMisses | None
    per_class: Mapping[str, Mapping[str, int]]


@dataclass(frozen=True)
class BaselineResult:
    """The dumb competitor: always the most common label, or a system on the sheet named with vs."""

    always_answers: str | None
    system: str | None
    accuracy: float
    ci95: Interval


@dataclass(frozen=True)
class ExpectationCheck:
    id: str
    expected: str
    observed: float | None
    verdict: str
    why: str


_NO_EXPECTATIONS = Decision(
    code="undecided",
    outcome="UNDECIDED",
    reason="no expectations were given: nothing was written down before looking, so there is nothing to decide.",
)


@dataclass(frozen=True)
class Result:
    """The measurement. to_json() and to_markdown() give exactly what `mbyt measure -o` and `--page` write."""

    decision: Decision
    systems: Mapping[str, SystemResult]
    baseline: BaselineResult
    expectations: tuple[ExpectationCheck, ...]
    system: str
    """The system the decision and the one-page result are about."""
    sample: Mapping[str, Any]
    _data: dict[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], system: str | None = None) -> Result:
        """Build a Result from the dict of a results.json file."""
        raw = copy.deepcopy(dict(data))
        systems = {}
        for name, e in raw["systems"].items():
            c = e.get("costly")
            costly = None
            if c:
                costly = CostlyMisses(
                    cases_that_matter=c["cases_that_matter"],
                    missed=c["missed"],
                    missed_rate=c["missed_rate"],
                    ci95=_interval(c["ci95"]),
                    missed_ids=tuple(c["missed_ids"]),
                    definition=c["definition"],
                    false_alarms=c["false_alarms"],
                    cases_that_do_not_matter=c["cases_that_do_not_matter"],
                )
            systems[name] = SystemResult(
                name=name,
                accuracy=e["accuracy"],
                ci95=(e["ci95"][0], e["ci95"][1]),
                diff=e["diff_vs_baseline"],
                diff_ci95=(e["diff_ci95"][0], e["diff_ci95"][1]),
                beats_baseline=e["beats_baseline"],
                costly=costly,
                per_class=MappingProxyType({k: MappingProxyType(dict(v)) for k, v in e.get("per_class", {}).items()}),
            )
        b = raw["baseline"]
        d = raw.get("decision")
        decision = _NO_EXPECTATIONS
        if d:
            code = d.get("code") or core.DECISION_CODES.get(d["outcome"], "undecided")
            decision = Decision(code=code, outcome=d["outcome"], reason=d["reason"])
        name = raw.get("judged_system") or system or next(iter(raw["systems"]))
        return cls(
            decision=decision,
            systems=MappingProxyType(systems),
            baseline=BaselineResult(
                always_answers=b.get("always_answers"),
                system=b.get("system"),
                accuracy=b["accuracy"],
                ci95=(b["ci95"][0], b["ci95"][1]),
            ),
            expectations=tuple(
                ExpectationCheck(
                    id=x.get("id", ""),
                    expected=x["expected"],
                    observed=x["observed"],
                    verdict=x["verdict"],
                    why=x.get("why", ""),
                )
                for x in raw.get("expectations", [])
            ),
            system=name,
            sample=MappingProxyType(raw["sample"]),
            _data=raw,
        )

    def to_dict(self) -> dict[str, Any]:
        """The results as plain data, the same as json.loads(to_json())."""
        return copy.deepcopy(self._data)

    def to_json(self) -> str:
        """The text of results.json, identical to `mbyt measure -o`."""
        return json.dumps(self._data, indent=2) + "\n"

    def to_markdown(self) -> str:
        """The one-page result, identical to `mbyt measure --page`."""
        return result_page(self._data, self.system)


def measure(
    data: Data,
    *,
    expect: str | os.PathLike[str] | Mapping[str, Any] | None = None,
    system: str | None = None,
    vs: str | None = None,
    by: str | None = None,
    resamples: int = 2000,
    seed: int = 0,
) -> Result:
    """Measure every system on the sheet against the dumb competitor, and decide.
    Pass a pandas or Polars DataFrame directly. For example, after `import pandas as pd`,
    run `mbyt.measure(pd.read_csv("examples/tickets/labels.csv"))` from the repository root.

    expect: an expectations file (its .lock is checked, as on the command line) or a dict.
            A dict cannot be locked, so the result says it was not pre-registered.
    system: the system to report on; it must match the expectations' 'system' when both are given.
    vs:     a system on the sheet to use as the dumb competitor instead of the most common label.
    by:     also measure inside each value of this column (results.json gets 'by_<column>').
    """
    sheet = load_sheet(data)
    expectations: dict[str, Any] | None = None
    prereg: dict[str, Any] | None = None
    if isinstance(expect, (str, os.PathLike)):
        expectations, prereg = core.load_expectations(os.fspath(expect))
    elif expect is not None:
        expectations = copy.deepcopy(dict(expect))
        core._check_expectations(expectations)
        prereg = {
            "locked": False,
            "locked_at_utc": None,
            "note": "expectations were given in code, not as a locked file",
        }
    if system is not None:
        if system not in sheet["pred"]:
            raise SheetError(f"system: the sheet has no system '{system}'. Known: {', '.join(sheet['pred'])}")
        if expectations is not None and expectations["system"] != system:
            raise SheetError(f"system '{system}' is not the system the expectations judge ('{expectations['system']}')")
    raw = core.measure(sheet, expectations, prereg, n_boot=resamples, seed=seed, vs=vs)
    if by:
        raw["by_" + by] = core.breakdown(sheet, by, n_boot=resamples, seed=seed, vs=vs)
    return Result.from_dict(raw, system=system)


# ---------------------------------------------------------------------- compare


@dataclass(frozen=True)
class SystemChange:
    accuracy_before: float | None
    accuracy_after: float | None
    missed_before: int | None
    missed_after: int | None


@dataclass(frozen=True)
class Comparison:
    """Two results side by side. If same_sample is False, a change can come from the sample, not the system."""

    same_sample: bool
    fingerprint_before: str
    fingerprint_after: str
    systems: Mapping[str, SystemChange]
    decision_before: str | None
    decision_after: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "same_sample": self.same_sample,
            "fingerprint_before": self.fingerprint_before,
            "fingerprint_after": self.fingerprint_after,
            "systems": {k: vars(v).copy() for k, v in self.systems.items()},
            "decision_before": self.decision_before,
            "decision_after": self.decision_after,
        }


def _result_dict(value: Result | str | os.PathLike[str] | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(value, Result):
        return value.to_dict()
    if isinstance(value, (str, os.PathLike)):
        with open(os.fspath(value), encoding="utf-8") as fh:
            loaded: dict[str, Any] = json.load(fh)
        return loaded
    return dict(value)


def compare(
    old: Result | str | os.PathLike[str] | Mapping[str, Any],
    new: Result | str | os.PathLike[str] | Mapping[str, Any],
) -> Comparison:
    """Compare two results (Result objects, results.json paths or their dicts), as `mbyt compare` does."""
    c = core.compare_results(_result_dict(old), _result_dict(new))
    return Comparison(
        same_sample=c["same_sample"],
        fingerprint_before=c["fingerprint_before"],
        fingerprint_after=c["fingerprint_after"],
        systems=MappingProxyType({k: SystemChange(**v) for k, v in c["systems"].items()}),
        decision_before=c["decision_before"],
        decision_after=c["decision_after"],
    )


# ------------------------------------------------------------------------ judge


@dataclass(frozen=True)
class JudgeRates:
    """TPR: share of the failures the judge catches. TNR: share of the good cases it lets pass."""

    cases: int
    failures: int
    good: int
    caught: int
    false_alarms: int
    tpr: float | None
    tnr: float | None
    tpr_ci95: Interval | None
    tnr_ci95: Interval | None


@dataclass(frozen=True)
class JudgeApplied:
    """The failure rate the judge reports on unlabelled cases, and the rate corrected with its test TPR and TNR."""

    cases: int
    judged_failures: int
    observed_rate: float
    observed_ci95: Interval
    corrected_rate: float | None
    corrected_ci95: Interval | None
    resamples_skipped: int
    note: str


@dataclass(frozen=True)
class JudgeReport:
    judge: str
    failure_value: str
    split: str
    dev: JudgeRates | None
    test: JudgeRates
    youden_j: float
    warnings: tuple[str, ...]
    applied: JudgeApplied | None
    _data: dict[str, Any] = field(repr=False, compare=False)

    def to_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    def to_json(self) -> str:
        """Identical to `mbyt judge -o`."""
        return json.dumps(self._data, indent=2) + "\n"


def _judge_rates(r: Mapping[str, Any] | None) -> JudgeRates | None:
    if r is None:
        return None
    return JudgeRates(
        cases=r["cases"],
        failures=r["failures"],
        good=r["good"],
        caught=r["caught"],
        false_alarms=r["false_alarms"],
        tpr=r["tpr"],
        tnr=r["tnr"],
        tpr_ci95=_interval(r["tpr_ci95"]),
        tnr_ci95=_interval(r["tnr_ci95"]),
    )


def judge_check(
    data: Data,
    *,
    system: str,
    apply: Data | None = None,
    fail: str = "fail",
    test_share: float = 0.5,
    seed: int = 0,
    resamples: int = 2000,
) -> JudgeReport:
    """Check an automated judge (column pred.<system>) against human labels, as `mbyt judge` does.

    apply: cases judged without human labels; their failure rate is corrected (Rogan and Gladen, 1978).
    """
    fields, rows, source = _rows(data)
    if "id" not in fields:
        raise SheetError(f"{source}: missing required column 'id'")
    apply_rows = None
    if apply is not None:
        apply_rows = _rows(apply, "apply")[1]
    raw = tools.judge(
        fields, rows, system, fail=fail, test_share=test_share, seed=seed, n_boot=resamples, apply_rows=apply_rows
    )
    a = raw.get("applied")
    test = _judge_rates(raw["test"])
    if test is None:  # pragma: no cover - tools.judge always fills the test part
        raise SheetError("the test part is empty")
    return JudgeReport(
        judge=raw["judge"],
        failure_value=raw["failure_value"],
        split=raw["split"],
        dev=_judge_rates(raw["dev"]),
        test=test,
        youden_j=raw["youden_j"],
        warnings=tuple(raw["warnings"]),
        applied=None
        if a is None
        else JudgeApplied(
            cases=a["cases"],
            judged_failures=a["judged_failures"],
            observed_rate=a["observed_rate"],
            observed_ci95=(a["observed_ci95"][0], a["observed_ci95"][1]),
            corrected_rate=a["corrected_rate"],
            corrected_ci95=_interval(a["corrected_ci95"]),
            resamples_skipped=a["resamples_skipped"],
            note=a["note"],
        ),
        _data=copy.deepcopy(raw),
    )


# ------------------------------------------------------------------ competitors


def dumb(data: Data, key: str | None = None, *, seed: int = 0) -> list[dict[str, str]]:
    """The rows with competitors that never read the input added: pred.dumb_majority, pred.dumb_random,
    and with key, pred.dumb_memory (the last right answer for the same key). The input is not modified."""
    fields, rows, _ = _rows(data)
    tools.add_dumb(fields, rows, key=key, seed=seed)
    return _plain(fields, rows)


def baseline(data: Data, *, text: str = "text", name: str = "tfidf_lr", seed: int = 0) -> list[dict[str, str]]:
    """The rows with a TF-IDF + logistic regression competitor added, every answer out of fold.

    Needs scikit-learn: pip install "measure-before-you-train[sklearn]". The input is not modified.
    """
    from . import learn

    fields, rows, _ = _rows(data)
    learn.add_baseline(fields, rows, text_col=text, name=name, seed=seed)
    return _plain(fields, rows)
