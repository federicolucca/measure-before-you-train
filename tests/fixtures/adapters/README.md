# Adapter fixtures

Every file name carries the version of the tool it belongs to.

- `*.real.*`: real output of that tool version, produced offline on 2026-12-13 with synthetic
  prompts, no API key, no paid call. Each folder has the script or config that made it
  (`make_fixture.py`, `promptfooconfig.yaml`, `make_fixture/`). Where noted, keys the adapters
  never read (token counters, events, messages, timings) or local paths were removed; every
  value kept is the tool's own.
- `*.handwritten.*`: written by hand from the tool's types and docs, for cases the real runs do
  not cover (errors, nesting, old column names, duplicate names). They are not tool output.

| Folder | Tool and version | Real files | How |
|---|---|---|---|
| `promptfoo/` | promptfoo 0.128.0 | `results_0.128.0.real.json` | `npx promptfoo@0.128.0 eval --repeat 2 -o results.json`, echo provider (config echo, token counters and `response.raw` removed) |
| `inspect/` | Inspect AI 0.3.297 | `log_0.3.297_scripted.real.json`, `log_0.3.297_mockllm-default.real.json` | `make_fixture.py` on the built-in `mockllm/model` (messages, events, timings removed) |
| `deepeval/` | DeepEval 4.3.7 | `test_run_4.3.7_candidate.real.json`, `test_run_4.3.7_do-nothing.real.json` | `make_fixture.py`, custom deterministic metrics (unchanged) |
| `ragas/` | Ragas 0.4.4 | `result_0.4.4_candidate.real.csv`, `result_0.4.4_do-nothing.real.json` | `make_fixture.py`, non-LLM metrics (unchanged) |
| `openai-evals/` | openai/evals main @ 8eac7a7 (no releases) | `evallog_8eac7a7_scripted.real.jsonl`, `evallog_8eac7a7_dummy.real.jsonl` | `make_fixture/`, `oaieval` with a scripted fn and the built-in `dummy` (absolute paths made relative) |
| `jsonl/` | mbyt's own convention, version 1 | none (it is our format) | |

## What the real runs corrected in the hand-written research fixtures

The first fixtures (in the adapter research notes) were written from source code before any run.
Diffing them with the real outputs changed the adapters as follows:

- **promptfoo**: with `--repeat N` every repetition gets its own `testIdx`; the case is
  `repeatGroupId` ("test-0-vars-0"), not `testIdx`. The row-level `error` string is set on plain
  assertion failures too ("Aggregate score 0.33 < 0.5 threshold"), so only `failureReason == 2`
  means an error. `prompt.raw` is the rendered prompt, not the template; `prompt.label` carries
  the prompt id/label. An unknown assertion key (`critical: true`, issue 13129) is kept in
  `componentResults[].assertion`, so the adapter can read it today.
- **Inspect AI**: `output.completion` *is* serialized in 0.3.297 (the notes said it was not); the
  adapter uses it and falls back to `choices[0].message.content`. `.eval` members are zstd
  (method 93) by default: confirmed, Python 3.13's `zipfile` raises NotImplementedError, and
  `inspect log convert X.eval --to json --output-dir DIR` (the command the adapter prints) works.
- **DeepEval**: the source-derived shape was right (camelCase keys, `metricsData[]`, None keys
  left out). Real files also carry `prompts: []` and `official: false`.
- **Ragas**: as predicted, no id column and no pass/fail; `to_json(orient="records")` rounds floats
  to 10 digits while `to_csv` keeps 16.
- **OpenAI evals**: the `final_report` line is written second, not last; events are not in sample
  order; the stock `Match` eval writes only `match` events (no `sampling` events). The adapter
  sorts by sample index and reads only `match` events.
