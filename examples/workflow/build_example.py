"""Builds the workflow example. Everything here is SYNTHETIC.

An order-support agent works in steps. What it does depends on the request:

    cancel    parse_request -> choose_tool -> find_order -> cancel_order -> reply
    refund    parse_request -> choose_tool -> find_order -> read_policy -> issue_refund -> reply
    question  parse_request -> choose_tool -> read_policy -> reply

Each case was first judged end to end: did the customer get what the request needed? For every
case that failed, the person reviewing it wrote down the first step that went wrong
('first_fail') and the last step that had gone right before it ('last_ok'). Later errors are not
recorded: they usually follow from the first one.

The made-up agent has two weak spots, built in on purpose: it picks the wrong order when the
customer has several, and it issues refunds the policy it has just read does not allow. The
matrix should show them. It says nothing about any real agent.

Run from the repository root:
    python examples/workflow/build_example.py
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from mbyt.core import write_csv  # noqa: E402

HERE = Path(__file__).resolve().parent
SEED = 20261211
STATES = ["parse_request", "choose_tool", "find_order", "read_policy", "cancel_order", "issue_refund", "reply"]
PATHS = {
    "cancel": ["parse_request", "choose_tool", "find_order", "cancel_order", "reply"],
    "refund": ["parse_request", "choose_tool", "find_order", "read_policy", "issue_refund", "reply"],
    "question": ["parse_request", "choose_tool", "read_policy", "reply"],
}
MIX = [("cancel", 0.40), ("refund", 0.35), ("question", 0.25)]
# probability that a step goes wrong, given that every step before it went right
FAIL = {
    "parse_request": 0.03,
    "choose_tool": 0.05,
    "find_order": 0.14,
    "read_policy": 0.04,
    "cancel_order": 0.03,
    "issue_refund": 0.16,
    "reply": 0.04,
}


def pick_intent(rng: random.Random) -> str:
    x, acc = rng.random(), 0.0
    for intent, share in MIX:
        acc += share
        if x < acc:
            return intent
    return MIX[-1][0]


def main() -> None:
    rng = random.Random(SEED)
    rows = []
    for n in range(1, 201):
        intent = pick_intent(rng)
        last_ok, first_fail = "start", ""
        for step in PATHS[intent]:
            if rng.random() < FAIL[step]:
                first_fail = step
                break
            last_ok = step
        rows.append(
            {
                "id": f"W{n:03d}",
                "thread": f"S{n:03d}",
                "intent": intent,
                "path": " > ".join(PATHS[intent]),
                "outcome": "fail" if first_fail else "success",
                "last_ok": last_ok if first_fail else "",
                "first_fail": first_fail,
            }
        )
    write_csv(HERE / "cases.csv", ["id", "thread", "intent", "path", "outcome", "last_ok", "first_fail"], rows)
    failed = sum(1 for r in rows if r["first_fail"])
    print(f"cases.csv: {len(rows)} cases, {failed} failed end to end")


if __name__ == "__main__":
    main()
