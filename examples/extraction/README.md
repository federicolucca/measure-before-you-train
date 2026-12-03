# Example: extracting fields from invoices (chapter 11)

**Everything here is synthetic.** Fifty invoices are generated from three layouts (A: clean; B: customer block first; C: German, comma decimals) and eight suppliers. The "agent" is a made-up extractor with a different reliability per field; when it is wrong it returns a plausible wrong value (the subtotal, the purchase-order number, the customer's VAT id). The competitor, `firstmatch`, is a real rule: one regular expression per field.

The point of the example is that **the result differs by field**: the agent is better on some fields, not shown to be better on one, and worse on another. One overall number hides that.

## The sheet

One row per document x field (50 x 5 = 250 rows). `thread` is the document, so the intervals resample documents. `label` is the gold value in the normalised form of `labelling_rules.md`; `pred.agent` and `pred.firstmatch` are exact strings; an answer is right only if it is identical to the label. `matters` = 1 on the `total` of invoices above 1,000.

| File | What it is |
|---|---|
| `build_example.py` | Regenerates everything (fixed seed, standard library only) |
| `documents.csv` | The 50 documents as text, so you can read why a rule or the agent got a field wrong |
| `labels.csv` | The 250 rows |
| `expectations.json`, `.lock` | What was expected, written before measuring |
| `labelling_rules.md` | The rules the gold values follow |

## Regenerate

```bash
python examples/extraction/build_example.py
```

## The command sequence

```bash
python -m mbyt margin 50 250
python -m mbyt lock examples/extraction/expectations.json

# Overall and per field. For free values "always the most common value" is not a competitor,
# so --vs names the rule that is: firstmatch.
python -m mbyt measure examples/extraction/labels.csv --vs firstmatch --by field \
    --expect examples/extraction/expectations.json -o examples/extraction/results.json --page examples/extraction/result_page.md

# The same, by layout
python -m mbyt measure examples/extraction/labels.csv --vs firstmatch --by layout
```

The output of one full run is in `RUN_OUTPUT_0.11.0.md` at the root of the repository.

## What to expect

Overall the agent is above the rule (95.2% against 75.2%) and the written expectations are confirmed. Per field it is **better** on `date`, `supplier_name` and `total`, **not shown** on `invoice_number` (the rule needs the `INV-` prefix, which these documents always have) and **worse** on `vat_id` (the rule knows the customer's own id and skips it). Per layout it is worse on the clean layout A. Read the fields one by one before shipping.
