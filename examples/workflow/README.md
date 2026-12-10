# Example: an agent that works in steps (kit 0.12.0)

**Everything here is synthetic.** A made-up order-support agent follows one of three paths, depending on the request:

| Request | Path |
|---|---|
| cancel | parse_request → choose_tool → find_order → cancel_order → reply |
| refund | parse_request → choose_tool → find_order → read_policy → issue_refund → reply |
| question | parse_request → choose_tool → read_policy → reply |

Every case was first judged end to end (`outcome`). For each failed case the reviewer wrote down the first step that went wrong (`first_fail`) and the last step that had gone right before it (`last_ok`, `start` if none). Later errors are not recorded: they usually follow from the first.

| File | What it is |
|---|---|
| `build_example.py` | Regenerates `cases.csv` (fixed seed, standard library only) |
| `cases.csv` | 200 cases: intent, path, outcome, last_ok, first_fail |

## The command sequence

```bash
python examples/workflow/build_example.py
python -m mbyt transitions examples/workflow/cases.csv \
    --states parse_request,choose_tool,find_order,read_policy,cancel_order,issue_refund,reply -o matrix.csv
```

Rows are the last state that succeeded, columns the state of the first failure. The cells with the most cases say where to read first. The agent was built with two weak spots, and the matrix should point at both.

The output of one full run is in `RUN_OUTPUT_0.12.0.md` at the root of the repository.
