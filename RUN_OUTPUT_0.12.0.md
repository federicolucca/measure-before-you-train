# Run output, kit 0.12.0

Every command below was run from the repository root, in the order shown, and the output is pasted verbatim (nothing edited, nothing rounded again).
Only numbers printed here may be used in the book. Data is SYNTHETIC. Intervals are 95%; bootstrap intervals use 2,000 resamples, seed 0, resampling whole groups.

Python 3.12.10. The outputs of kit 0.11.0 (routing, extraction, tickets) are unchanged and stay in `RUN_OUTPUT_0.11.0.md`.


## Pass-all rate (`examples/extraction/`)


### 1. A document passes only if all five fields are right. Competitor: the regular-expression rule

```
$ python -m mbyt passall examples/extraction/labels.csv --vs firstmatch
Pass-all rate: a group passes only if every one of its rows is right. 50 groups, 250 rows.
system                  passing  pass-all  95% interval     vs firstmatch  95% interval   
firstmatch                   24     48.0%  [34.0, 60.0]    
agent                        38     76.0%  [64.0, 86.0]             +28.0  [10.0, 46.0]   
  firstmatch fails on: date 26 (0 only this), supplier_name 26 (0 only this), total 10 (0 only this)
  agent fails on: vat_id 4 (4 only this), supplier_name 3 (3 only this), invoice_number 2 (2 only this), total 2 (2 only this), date 1 (1 only this)
Drill down with: python -m mbyt measure <sheet> --by field. Groups failing 'only this' are the ones a fix there would turn.
[exit code 0]
```


### 2. Only the checks that would block a release: the total and the VAT id

```
$ python -m mbyt passall examples/extraction/labels.csv --vs firstmatch --blocking total,vat_id
Pass-all rate: a group passes only if every one of its rows is right. 50 groups, 100 rows, only the checks total, vat_id.
system                  passing  pass-all  95% interval     vs firstmatch  95% interval   
firstmatch                   40     80.0%  [68.0, 90.0]    
agent                        44     88.0%  [78.0, 96.0]              +8.0  [-6.0, 24.0]   
  firstmatch fails on: total 10 (10 only this)
  agent fails on: vat_id 4 (4 only this), total 2 (2 only this)
Drill down with: python -m mbyt measure <sheet> --by field. Groups failing 'only this' are the ones a fix there would turn.
[exit code 0]
```


## Checking a judge (`examples/judge/`)


### 1. Build the synthetic data

```
$ python examples/judge/build_example.py
labels.csv: 200 replies in 160 conversations, 67 labelled fail
production.csv: 1000 replies in 800 conversations; the script put a failure in 72 of them (7.2%)
[exit code 0]
```


### 2. TPR and TNR on development and test, then the corrected rate on 1,000 unlabelled replies

```
$ python -m mbyt judge examples/judge/labels.csv --system judge --apply examples/judge/production.csv
Judge 'judge', failure = 'fail'. Split: 50% of the groups at random (seed 0).
part    cases  failures  caught     TPR  95% interval     good  false alarms     TNR  95% interval   
dev        98        28      22   78.6%  [60.5, 89.8]       70             6   91.4%  [82.5, 96.0]   
test      102        39      30   76.9%  [61.7, 87.4]       63             6   90.5%  [80.7, 95.6]   
TPR: share of the failures the judge catches. TNR: share of the good cases it lets pass. Only the test line counts: the dev cases have shaped the judge.

On 1000 cases without human labels the judge reports 155 failures: 15.5% [13.4, 17.9].
Corrected with the test TPR and TNR: 8.9% [0.0, 19.2].
corrected = (observed + TNR - 1) / (TPR + TNR - 1). The interval resamples the test cases and the judged cases.
[exit code 0]
```


## Transition matrix (`examples/workflow/`)


### 1. Build the synthetic data

```
$ python examples/workflow/build_example.py
cases.csv: 200 cases, 56 failed end to end
[exit code 0]
```


### 2. Where the first failure appears

```
$ python -m mbyt transitions examples/workflow/cases.csv --states parse_request,choose_tool,find_order,read_policy,cancel_order,issue_refund,reply
200 cases: 144 succeeded end to end, 56 failed.
Rows: last state that succeeded. Columns: state where the first failure appears.
               parse_request   choose_tool    find_order   read_policy  cancel_order  issue_refund         reply         total
start                      6             .             .             .             .             .             .             6
parse_request              .             5             .             .             .             .             .             5
choose_tool                .             .            27             .             .             .             .            27
find_order                 .             .             .             1             2             .             .             3
read_policy                .             .             .             .             .             7             4            11
cancel_order               .             .             .             .             .             .             2             2
issue_refund               .             .             .             .             .             .             2             2
total                      6             5            27             1             2             7             8            56
Hottest cells, read these cases first:
  choose_tool -> find_order: 27 (W003, W004, W017, W021, W033, W037, W047, W050, W076, W084 ...)
  read_policy -> issue_refund: 7 (W046, W090, W105, W125, W152, W156, W170)
  start -> parse_request: 6 (W023, W053, W079, W176, W192, W194)
[exit code 0]
```


## Tests


### 1. The whole suite

```
$ python -m unittest discover tests
.....................................
----------------------------------------------------------------------
Ran 37 tests in 3.292s

OK
[exit code 0]
```

