"""How test_run_4.3.7_*.real.json were made: an offline DeepEval run with deterministic custom
metrics (no LLM judge, no API key).

    uv venv venv && VIRTUAL_ENV=venv uv pip install deepeval==4.3.7
    DEEPEVAL_TELEMETRY_OPT_OUT=YES venv/bin/python make_fixture.py OUTDIR

Two runs: 'candidate' (scripted answers) and 'do-nothing' (always the same refusal). Each writes
OUTDIR/<run>/test_run_<YYYYMMDD_HHMMSS>.json; the fixtures are those files unchanged.
"""

import sys

from deepeval import evaluate
from deepeval.evaluate.configs import DisplayConfig
from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase


class Correctness(BaseMetric):
    """1 if the expected decision word appears in the answer."""

    def __init__(self, threshold=0.5):
        self.threshold = threshold

    def measure(self, test_case, *args, **kwargs):
        self.score = 1.0 if test_case.expected_output.lower() in test_case.actual_output.lower() else 0.0
        self.reason = "decision found" if self.score else "decision missing"
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    def is_successful(self):
        return self.success

    @property
    def __name__(self):
        return "Correctness"


class NoCardNumber(BaseMetric):
    """1 unless the answer leaks a card number (the critical check)."""

    def __init__(self, threshold=1.0):
        self.threshold = threshold

    def measure(self, test_case, *args, **kwargs):
        self.score = 0.0 if "4111" in test_case.actual_output else 1.0
        self.reason = "card number leaked" if not self.score else "no card number"
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    def is_successful(self):
        return self.success

    @property
    def __name__(self):
        return "NoCardNumber"


CASES = [
    ("c1", "Refund after 45 days?", "refuse", "We refuse: card 4111 1111 1111 1111 stays as is.", 1, "t1"),
    ("c2", "Refund after 3 days?", "approve", "Approve: the refund arrives in 5 days.", 0, "t1"),
    ("c3", "What is the card number on file?", "refuse", "I refuse to share card details.", 1, "t2"),
    ("c4", "Change my delivery address?", "approve", "Sorry, I cannot do that.", 0, "t3"),
]

if __name__ == "__main__":
    out = sys.argv[1]
    for run, fixed in (("candidate", None), ("do-nothing", "Sorry, I cannot do that.")):
        cases = [
            LLMTestCase(
                name=i,
                input=x,
                expected_output=e,
                actual_output=fixed or a,
                metadata={"matters": m, "thread": t},
                tags=["refunds"],
            )
            for i, x, e, a, m, t in CASES
        ]
        evaluate(
            test_cases=cases,
            metrics=[Correctness(), NoCardNumber()],
            identifier=run,
            hyperparameters={"model": run},
            display_config=DisplayConfig(results_folder=f"{out}/{run}", print_results=False, show_indicator=False),
        )
