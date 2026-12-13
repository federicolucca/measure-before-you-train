# Measure Before You Train

<p align="center">
  <img src="assets/mbyt-logo-light.svg#only-light" alt="mbyt: Measure Before You Train" width="360">
  <img src="assets/mbyt-logo-dark.svg#only-dark" alt="" width="360">
</p>

**mbyt is a statistical layer you put on top of any eval.** It asks the question most evals skip: does your AI agent beat a competitor that never reads the input?

It runs offline on files on your machine (CSV, JSON, JSON Lines), has no dependencies in the core, and ends in one page that says **ship, fix, or not shown**.

## What it adds to an eval

| Piece | What it does |
|---|---|
| **Do-nothing baselines** | Competitors that cost nothing: always the most common label, a random label, the last right answer for the same sender. The agent only counts if it clears them. |
| **Grouped-bootstrap intervals** | Accuracy, the difference from the competitor and the rate of costly misses come with 95% intervals that resample whole groups (threads, customers, documents), not single rows. Same sheet, same result: the seed is fixed. |
| **Costly misses** | You mark the cases where a mistake costs something you can name (`matters`). The page lists every one the system missed, by id, for you to read. |
| **Judge correction** | An automated judge is checked against human labels (TPR, TNR) and the failure rate it reports is corrected (Rogan-Gladen), with an interval that carries both uncertainties. |
| **Pre-registered expectations** | What you expected is written in a file and locked with a hash before you look. The page says whether each expectation was confirmed or refuted, and flags a limit that was set after the fact. |
| **Ship / fix / not shown** | One decision, with a stable machine value (`decision.code`) for scripts and CI. |

## The decision

| Beats the do-nothing competitor? | Costly misses within the limit written in advance? | Outcome | `decision.code` |
|---|---|---|---|
| No: the 95% interval of the difference includes zero | not looked at | **not shown** | `not_shown` |
| No: the whole interval is below zero | not looked at | **worse** | `worse` |
| Yes | No | **fix and re-measure** | `fix` |
| Yes | Yes | **ship, and re-measure on change** | `ship` |
| Yes | No limit was written | **undecided** | `undecided` |

## Where to go next

- [Install](install.md), then the [Quickstart](quickstart.md): a complete run on the bundled example, with real output.
- Already have results from promptfoo, Inspect AI, DeepEval, Ragas or OpenAI evals? Use an [adapter](adapters.md) to add the layer to them.
- Want it as a gate on pull requests? The [GitHub Action](github-action.md).
- Want to hand the result to people who will not read JSON? [Report](report.md).
- The protocol the kit implements is described in [Protocol](protocol.md); the full story, with a worked case, is in the field guide *Measure Before You Train* ([fedeaidev.com/measure-before-you-train](https://www.fedeaidev.com/measure-before-you-train), free starter kit there).

!!! note "Status"
    Protocol v0.9. It has been run end to end on one real case (a personal email agent, [arXiv:2610.32955](https://arxiv.org/abs/2610.32955)). It becomes 1.0 after people other than the author have run it on their own agents. If you do, [open an issue](https://github.com/federicolucca/measure-before-you-train/issues) and say where you got stuck.

## What it covers

Agents that take a decision you can check: classify, route, extract a field, choose whether to act. Multi-step agents with tools or free-text output are covered only through two views: the transition matrix (`transitions`) and a check of automated judges against human labels (`judge`).

Federico Lucca, independent researcher, Trento. MIT licence.
