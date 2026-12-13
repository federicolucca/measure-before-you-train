"""Measure Before You Train: a small kit to evaluate an AI agent on your own data.

    import mbyt
    result = mbyt.measure("labels.csv", expect="expectations.json")
    result.decision.code       # "ship", "fix", "not_shown", "worse" or "undecided"
    result.to_markdown()       # the one-page result, as `mbyt measure --page`

The names listed in __all__ are the public API (semantic versioning applies to them and to the
command line). Everything else is private and may change.
"""

__version__ = "0.15.0"

from .adapters import (
    from_deepeval,
    from_inspect,
    from_jsonl,
    from_openai_evals,
    from_promptfoo,
    from_ragas,
)
from .api import (
    BaselineResult,
    Comparison,
    CostlyMisses,
    Decision,
    ExpectationCheck,
    JudgeApplied,
    JudgeRates,
    JudgeReport,
    Result,
    SystemChange,
    SystemResult,
    baseline,
    compare,
    dumb,
    judge_check,
    load_sheet,
    lock,
    measure,
)
from .core import Sheet, SheetError
from .stats import grouped_bootstrap

__all__ = [
    "BaselineResult",
    "Comparison",
    "CostlyMisses",
    "Decision",
    "ExpectationCheck",
    "JudgeApplied",
    "JudgeRates",
    "JudgeReport",
    "Result",
    "Sheet",
    "SheetError",
    "SystemChange",
    "SystemResult",
    "__version__",
    "baseline",
    "compare",
    "dumb",
    "from_deepeval",
    "from_inspect",
    "from_jsonl",
    "from_openai_evals",
    "from_promptfoo",
    "grouped_bootstrap",
    "from_ragas",
    "judge_check",
    "load_sheet",
    "lock",
    "measure",
]
