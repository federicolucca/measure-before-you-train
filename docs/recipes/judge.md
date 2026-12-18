# Check your LLM judge before you trust it

A support assistant writes replies. The failure that matters is a reply that
promises a refund the written policy does not allow. In this synthetic example,
a scripted judge stands in for an LLM: it marks replies `fail` or `pass`.
Nothing calls an LLM or measures a real model.

Use the checkout, not just the installed package, and run these commands from
its root. See [Install](../install.md) for the editable installation.

| File | What to look for |
| --- | --- |
| `examples/judge/build_example.py` | Rebuilds the synthetic example with a fixed seed. |
| `examples/judge/labels.csv` | `label` is the human-equivalent verdict; `pred.judge` is the judge's verdict. Several replies share a conversation. |
| `examples/judge/production.csv` | Later judged replies without human labels. The generator prints the hidden failure rate so you can check the correction here. |

## Run the example

```bash
python examples/judge/build_example.py
python -m mbyt judge examples/judge/labels.csv --system judge --apply examples/judge/production.csv
```
The judge command prints:

```text
Judge 'judge', failure = 'fail'. Split: 50% of the groups at random (seed 0).
part    cases  failures  caught     TPR  95% interval     good  false alarms     TNR  95% interval
dev        98        28      22   78.6%  [60.5, 89.8]       70             6   91.4%  [82.5, 96.0]
test      102        39      30   76.9%  [61.7, 87.4]       63             6   90.5%  [80.7, 95.6]
TPR: share of the failures the judge catches. TNR: share of the good cases it lets pass. Only the test line counts: the dev cases have shaped the judge.

On 1000 cases without human labels the judge reports 155 failures: 15.5% [13.4, 17.9].
Corrected with the test TPR and TNR: 8.9% [0.0, 19.2].
corrected = (observed + TNR - 1) / (TPR + TNR - 1). The interval resamples the test cases and the judged cases.
```

## Read the held-out result

- **Split and cases:** the command splits conversations, not replies, so one
  conversation cannot appear in both development and test. Half the groups does
  not necessarily mean half the replies in each split.
- **Failures, caught and TPR:** on test, the judge catches 30 of 39 failures
  (76.9%). TPR is the share of actual failures it catches, not the share of its
  warnings that turn out to be failures.
- **Good, false alarms and TNR:** it wrongly flags six of 63 good replies, so
  it correctly lets 57 through (90.5% TNR). The intervals show uncertainty in
  these estimated rates. Use the test line for the correction: the development
  cases are the ones you could have used to tune the judge.

## Decide what rate to report

The raw 15.5% is the judge's flag rate. The corrected 8.9% estimates the
underlying failure rate using the held-out TPR and TNR. It is closer to the
generator's known 7.2% in this example, but its interval spans 0.0–19.2%.
Report that uncertainty rather than treating 8.9% as an exact count.
The correction is for the aggregate rate; it does not fix individual verdicts.

Use it when the same judge and definition of failure are used on both sets,
and the held-out error rates are credible for the cases being measured.
If the system, prompt, label definition or mix of cases changes enough to
invalidate those rates, get new human labels. If TPR + TNR is close to 1,
the denominator is close to zero and the result is unstable; use more
representative human labels instead of trusting the corrected point estimate.

See the [judge command reference](../cli/judge.md) for the supported flags.
