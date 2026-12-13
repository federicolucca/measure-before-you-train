# Adapters: from another eval tool to a label sheet

`mbyt convert <tool> IN [IN ...] -o labels.csv [options]` reads the result file of an eval tool
and writes a label sheet (see "The label sheet" in the main README); then every command of the
kit works on it: `measure`, `passall`, `stability --runs`, `threshold`, `calibration`.
Standard library only: no adapter imports the tool it reads, and nothing goes over the network.

| Tool | Command | Version tested | Real output validated |
|---|---|---|---|
| [promptfoo](promptfoo/) | `convert promptfoo results.json` | 0.128.0 | yes: `npx promptfoo@0.128.0 eval`, echo provider |
| [Inspect AI](inspect/) | `convert inspect log.json` | 0.3.297 | yes: `mockllm/model`, JSON log; `.eval` (zstd) checked for the convert message |
| [DeepEval](deepeval/) | `convert deepeval test_run_*.json` | 4.3.7 | yes: custom deterministic metrics, no key |
| [Ragas](ragas/) | `convert ragas result.csv` | 0.4.4 | yes: non-LLM metrics, no key |
| [OpenAI evals](openai-evals/) | `convert openai-evals log.jsonl` | main @ 8eac7a7 (no releases) | yes: `oaieval` with a scripted fn and `dummy` |
| [plain JSONL](jsonl/) | `convert jsonl results.jsonl` | mbyt convention 1 | n/a (our own format) |

Each example runs on the fixtures in `tests/fixtures/adapters/<tool>/` (real outputs of an
offline run of that version; synthetic prompts) and shows `convert` then `measure`. Run the
commands from the root of a checkout after `pip install -e .`.

## The competitor that reads nothing

The kit always asks first: does the system beat a competitor that does not read the input?
Eval tools give a pass/fail verdict per case, not an answer to compare with a label, so the
adapters write, by default (`--pred outcome`), `label = pass` on every row and
`pred.<system> = pass / fail / error`. Accuracy is then the pass rate. On such a sheet the
default competitor, "always the most common label", is "always pass": it would score 100% and
is no competitor at all (convert prints a note). Use one of these instead:

1. **A do-nothing run in the same eval, with `--vs`.** Run the same tests once more with a system
   that ignores the input, and give its name to `measure --vs`:
   promptfoo `echo` provider or a fixed-reply prompt; Inspect's plain `mockllm/model`;
   oaieval's built-in `dummy`; for DeepEval and Ragas a run whose `actual_output` / `response`
   is the same canned reply on every case. Then "beats the dumb competitor" means: passes
   more checks than doing nothing would.
2. **Another provider or model in the same run, with `--vs`**: the current production model is the
   competitor the new one must beat.
3. **`--pred answer`** when the answer is a class (refuse / approve, a queue, a label): the label
   is the expected answer (promptfoo `--label-field metadata.expected`, Inspect `target`,
   DeepEval `expectedOutput`, Ragas `reference`, OpenAI evals `expected`), pred is the
   system's answer, and the default competitor is again "always the most common expected
   answer". Do not use it for free text: two correct sentences rarely match exactly.

Per check (`--rows check`, one row per assertion or metric) the same holds: label `pass`,
compare with `--vs`. `passall` then gives the share of cases where every check holds, and
`passall --blocking NAME` restricts it to the checks that block a release.

## Options shared by every adapter

| Option | Meaning |
|---|---|
| `IN [IN ...]` | one or more result files; several files = several systems (or runs) on the same cases |
| `--system a,b` | name of the system in each file (one per file); needed when two files name the same model |
| `--repeats rows` (default) | repeats / epochs as rows `<id>#<k>` sharing one `thread`: intervals resample whole cases |
| `--repeats columns` | one column `pred.<system>.r<k>` per run, for `mbyt stability SHEET --runs <system>.r1 <system>.r2` |
| `--errors keep` (default) | a result that errored is written as pred `error` (counts as wrong); `skip` drops that case for every system |
| `--matters-file F` | ids that matter: one per line, or a CSV with `id,matters` (OpenAI evals logs have no metadata) |
| `--pred outcome\|answer` | the tool's verdict (default) or the system's answer against the expected one (all but jsonl) |
| `--rows case\|check` | one row per case (default) or per assertion/metric (promptfoo, DeepEval, Ragas) |

`critical` checks: a failed critical assertion (promptfoo) or metric (DeepEval, Ragas) fails the
case whatever the other checks or the test threshold say, the rule proposed in
[promptfoo issue 13129](https://github.com/promptfoo/promptfoo/issues/13129) (open, not merged).
A scorer error stays `error`. The count goes into `critical_failed.<system>`.

Python: `mbyt.from_promptfoo(path)` (also `from_inspect`, `from_deepeval`, `from_ragas`,
`from_openai_evals`, `from_jsonl`, all in the public API) returns `(fields, rows)` with the same
options as keyword arguments. The rows go straight into the rest of the API:

```python
import mbyt
fields, rows = mbyt.from_promptfoo("results.json")
result = mbyt.measure(rows, vs="do-nothing")
```
