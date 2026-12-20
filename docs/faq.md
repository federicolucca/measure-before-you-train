# FAQ

## Why not just report accuracy?

Accuracy says how often the agent is right, but not whether a simpler competitor
would do just as well or whether the agent misses cases that matter.
The [protocol](protocol.md#what-the-numbers-are) reports the difference from the
competitor with an interval that resamples whole groups, and counts costly misses.

## What is a "do-nothing" competitor and why must my agent beat it?

It answers without reading the input. For classification, the default always gives the
most common label in the labelled sample. A high score is less useful if that rule
does as well. The [`dumb` command](cli/dumb.md) adds other simple competitors;
use [`measure --vs`](cli/measure.md) to name the one you want on the same sheet.

## How many labelled cases do I need?

Use [`mbyt margin`](cli/margin.md) before labelling to see how precise an accuracy
estimate could be for a given sample size. Once you have labelled cases with a
`text` column, [`mbyt curve`](cli/curve.md) shows how the simple text baseline
changes as it gets more labels. The curve needs the [scikit-learn extra](install.md#extras).

## Does anything leave my machine? Do I need an API key?

The core tools read local files and run offline. They do not call a model or need
an API key; the [HTML report](report.md) is self-contained, too.
If you run an agent or an eval provider elsewhere to get predictions first,
that is separate from the local measurement. See [Install](install.md) for optional extras.

## What does "not shown" mean, and how is it different from "worse"?

Look at the interval for the difference from the competitor. **Not shown** means
it includes zero: this sample does not show that the agent is better, not that
the systems are equal. **Worse** means the whole interval is below zero.
See [the decision table](protocol.md#the-decision).

## Can I use it with promptfoo / Inspect AI / DeepEval / Ragas?

Yes. Use [`mbyt convert`](cli/convert.md) to turn an existing results file into a
label sheet, then run `mbyt measure`. On a pass/fail sheet, "always pass" is not
a useful competitor. The [adapter guide](adapters.md#the-competitor-that-reads-nothing)
shows which exports are supported and how to supply a do-nothing run with `--vs`.
