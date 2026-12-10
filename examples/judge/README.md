# Example: checking a judge (kit 0.12.0)

**Everything here is synthetic.** A support assistant writes replies; the failure that matters is a reply that promises a refund the written policy does not allow. A made-up judge reads each reply and says `fail` or `pass`. It stands in for an LLM judge or any other classifier, and says nothing about any real one.

| File | What it is |
|---|---|
| `build_example.py` | Regenerates everything (fixed seed, standard library only) |
| `labels.csv` | 200 replies in 160 conversations, with the human verdict in `label` and the judge's in `pred.judge`. Failures are over-represented, as in a set built from error analysis |
| `production.csv` | 1,000 later replies judged by the same judge, with no human label |

## The command sequence

```bash
python examples/judge/build_example.py
python -m mbyt judge examples/judge/labels.csv --system judge --apply examples/judge/production.csv
```

The labelled replies are split by conversation into a development part (where you would tune the judge) and a test part (used once). Only the test TPR and TNR are used to correct the rate the judge reports on `production.csv`. The build script prints how many failures it really put there, so you can see how far the raw rate and the corrected rate are from it.

The output of one full run is in `RUN_OUTPUT_0.12.0.md` at the root of the repository.
