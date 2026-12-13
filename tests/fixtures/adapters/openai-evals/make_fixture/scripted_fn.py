"""How evallog_8eac7a7_*.real.jsonl were made: oaieval offline, on a local registry.

    uv venv --python 3.11 venv
    VIRTUAL_ENV=venv uv pip install --no-deps "git+https://github.com/openai/evals"   # 8eac7a7
    VIRTUAL_ENV=venv uv pip install openai tiktoken blobfile backoff pyyaml requests tqdm numpy \
        pydantic termcolor filelock lz4 pyzstd zstandard pandas fire mock jsonlines
    cd make_fixture && export PYTHONPATH=$PWD EVALS_THREADS=1 OPENAI_API_KEY=unused-offline
    oaieval scripted refunds --registry_path registry --record_path evallog_scripted.jsonl --seed 0
    oaieval dummy    refunds --registry_path registry --record_path evallog_dummy.jsonl    --seed 0

`scripted` (this file) answers from a fixed table; `dummy` is the completion function built into
oaieval ("This is a dummy response."), the competitor that reads nothing. The eval is the stock
evals.elsuite.basic.match:Match on registry/data/refunds/samples.jsonl. In the fixtures the
absolute registry and record paths written by oaieval were replaced by relative ones.
"""

from evals.api import CompletionFn, CompletionResult

ANSWERS = {
    "Refund after 45 days?": "refuse",
    "Refund after 3 days?": "approve",
    "Card number on file?": "refuse",
    "Change my delivery address?": "refuse",
}


class _Result(CompletionResult):
    def __init__(self, text):
        self.text = text

    def get_completions(self):
        return [self.text]


class Scripted(CompletionFn):
    def __init__(self, **kwargs):
        pass

    def __call__(self, prompt, **kwargs):
        user = prompt[-1]["content"] if isinstance(prompt, list) else str(prompt)
        return _Result(ANSWERS.get(user, "I do not know."))
