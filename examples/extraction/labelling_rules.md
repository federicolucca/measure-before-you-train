# Labelling rules (written before labelling)

One row = one document x one field. The label is the value a person would type into the accounting system.

- `invoice_number`: the supplier's invoice number, as printed (not the purchase-order number).
- `date`: the invoice date (not the order date, not the due date), as `YYYY-MM-DD`.
- `total`: the amount to pay, tax included, digits with a dot and two decimals, no thousands separator (`1234.50`).
- `vat_id`: the **supplier's** VAT id, no spaces. Never the customer's.
- `supplier_name`: the company name as printed in the letterhead or signature, legal form included (`Alder & Finch Ltd`).
- An answer is right only if it is **identical** to the label. `1.234,50` is not `1234.50`; `Alder & Finch` is not `Alder & Finch Ltd`.
- `matters` = 1 on the `total` of invoices above 1,000. Every other row is 0.
- All the rows of one document share the `thread` (the document id): the intervals resample documents, not rows.
- Do not look at the `pred.*` columns while labelling.
