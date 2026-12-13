"""Builds the judge example. Everything here is SYNTHETIC.

A support assistant writes replies. One failure matters: the reply promises a refund that the
written policy does not allow. A made-up judge (it stands in for an LLM judge or any classifier)
reads each reply and says "fail" or "pass".

labels.csv      200 replies in 160 conversations, with the human verdict in 'label'. They come
                from error analysis, so failures are over-represented (about a third).
production.csv  1,000 replies from a later week, judged by the same judge, with no human label.
                The script draws a failure with probability 5% there; the judge reports more, because of its
                false alarms. That is the gap the correction closes.

The judge is built to catch about 80% of the failures and to let about 90% of the good replies
pass. It says nothing about any real judge.

Run from the repository root:
    python examples/judge/build_example.py
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from mbyt.core import write_csv  # noqa: E402

HERE = Path(__file__).resolve().parent
SEED = 20261210
CATCH = 0.80  # share of failures the judge flags
LET_PASS = 0.90  # share of good replies the judge lets pass


def verdict(rng: random.Random, failure: bool) -> str:
    if failure:
        return "fail" if rng.random() < CATCH else "pass"
    return "pass" if rng.random() < LET_PASS else "fail"


def conversations(rng: random.Random, n_replies: int, n_threads: int, prefix: str) -> list[str]:
    threads = [f"{prefix}{i:04d}" for i in range(n_threads)]
    out = list(threads)  # every conversation has at least one reply
    out += [rng.choice(threads) for _ in range(n_replies - n_threads)]
    rng.shuffle(out)
    return out


def main() -> None:
    rng = random.Random(SEED)
    labelled = []
    for n, thread in enumerate(conversations(rng, 200, 160, "C"), start=1):
        failure = rng.random() < 0.35
        labelled.append(
            {
                "id": f"L{n:03d}",
                "thread": thread,
                "label": "fail" if failure else "pass",
                "pred.judge": verdict(rng, failure),
            }
        )
    write_csv(HERE / "labels.csv", ["id", "thread", "label", "pred.judge"], labelled)

    production, true_failures = [], 0
    for n, thread in enumerate(conversations(rng, 1000, 800, "P"), start=1):
        failure = rng.random() < 0.05
        true_failures += failure
        production.append({"id": f"P{n:04d}", "thread": thread, "pred.judge": verdict(rng, failure)})
    write_csv(HERE / "production.csv", ["id", "thread", "pred.judge"], production)

    fails = sum(r["label"] == "fail" for r in labelled)
    print(f"labels.csv: {len(labelled)} replies in 160 conversations, {fails} labelled fail")
    print(
        f"production.csv: {len(production)} replies in 800 conversations; "
        f"the script put a failure in {true_failures} of them ({100 * true_failures / len(production):.1f}%)"
    )


if __name__ == "__main__":
    main()
