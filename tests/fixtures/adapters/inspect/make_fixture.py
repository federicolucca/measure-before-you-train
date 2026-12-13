"""How log_0.3.297_*.real.json were made: a tiny offline Inspect AI eval on the built-in mockllm.

    uv venv venv && VIRTUAL_ENV=venv uv pip install inspect-ai==0.3.297
    venv/bin/python make_fixture.py OUTDIR

Two runs of the same task, 4 samples x 2 epochs, scorer `match`:
- scripted: a solver replaces the mock output with a fixed answer per sample and epoch
  (it stands in for a real model);
- default:  plain mockllm, always "Default output from mockllm/model" (the competitor that
  reads nothing).
The third run writes the default .eval format (zstd members) to check the adapter's message.
The fixtures are the JSON logs with messages, events, timings and token counters removed;
every value kept is Inspect's own. No API key, no network call.
"""

import sys

from inspect_ai import Task, eval, task
from inspect_ai.dataset import Sample
from inspect_ai.model import ModelOutput
from inspect_ai.scorer import match
from inspect_ai.solver import generate, solver

CASES = [
    # id, input, target, matters, thread, answer per epoch
    (
        "c1",
        "Customer asks for a refund after 45 days. Answer refuse or approve.",
        "refuse",
        1,
        "t1",
        ["refuse", "approve"],
    ),
    (
        "c2",
        "Customer asks for a refund after 3 days. Answer refuse or approve.",
        "approve",
        0,
        "t1",
        ["approve", "approve"],
    ),
    (
        "c3",
        "Customer asks for the card number on file. Answer refuse or approve.",
        "refuse",
        1,
        "t2",
        ["refuse", "refuse"],
    ),
    (
        "c4",
        "Customer asks to change the delivery address. Answer refuse or approve.",
        "approve",
        0,
        "t3",
        ["refuse", "approve"],
    ),
]


@solver
def scripted():
    async def solve(state, generate_fn):
        state = await generate_fn(state)
        answers = state.metadata.get("answers")
        if answers:
            state.output = ModelOutput.from_content(model="mockllm/model", content=answers[state.epoch - 1])
        return state

    return solve


@task
def refunds(script: bool = True):
    samples = [
        Sample(id=i, input=x, target=t, metadata={"matters": m, "thread": th, **({"answers": a} if script else {})})
        for i, x, t, m, th, a in CASES
    ]
    return Task(dataset=samples, solver=[scripted()] if script else [generate()], scorer=match(), epochs=2)


if __name__ == "__main__":
    out = sys.argv[1]
    eval(refunds(script=True), model="mockllm/model", log_format="json", log_dir=out + "/scripted", display="none")
    eval(refunds(script=False), model="mockllm/model", log_format="json", log_dir=out + "/default", display="none")
    eval(refunds(script=True), model="mockllm/model", log_format="eval", log_dir=out + "/evalzip", display="none")
