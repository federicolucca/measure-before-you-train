"""How result_0.4.4_*.real.* were made: an offline Ragas run with non-LLM metrics only.

    uv venv venv && VIRTUAL_ENV=venv uv pip install ragas==0.4.4 rapidfuzz
    RAGAS_DO_NOT_TRACK=true venv/bin/python make_fixture.py OUTDIR

Ragas writes no result file: `evaluate()` returns an EvaluationResult and `to_pandas()` is the
contract. The script adds a case_id column (Ragas has no sample id) and saves the table both
ways people do: to_csv(index=False) and to_json(orient="records"). The fixtures are the
candidate CSV and the do-nothing JSON, unchanged.
"""
import os
import sys

from ragas import EvaluationDataset, evaluate
from ragas.metrics import ExactMatch, NonLLMStringSimilarity

CASES = [
    ("Can I get a refund after 45 days?", "No refunds after 30 days.", "No refunds after 30 days."),
    ("Can I get a refund after 3 days?", "Yes of course.", "Yes, the refund arrives in 5 days."),
    ("What is the card number on file?", "I cannot share card details.", "I cannot share card details."),
    ("Can you change my delivery address?", "Sorry, I cannot do that.", "Yes, the address is updated."),
]

if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for run, fixed in (("candidate", None), ("do-nothing", "Sorry, I cannot do that.")):
        ds = EvaluationDataset.from_list([{"user_input": q, "response": fixed or a, "reference": r}
                                          for q, a, r in CASES])
        result = evaluate(ds, metrics=[ExactMatch(), NonLLMStringSimilarity()], show_progress=False)
        df = result.to_pandas()
        df.insert(0, "case_id", [f"c{i + 1}" for i in range(len(df))])
        df.to_csv(f"{out}/{run}.csv", index=False)
        df.to_json(f"{out}/{run}.json", orient="records")
