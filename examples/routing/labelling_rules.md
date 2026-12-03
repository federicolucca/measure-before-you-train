# Labelling rules (written before labelling)

Question the label answers: **which queue should have handled this ticket?**

- One label per ticket: `billing`, `technical`, `account`, `shipping`, `other`.
- Label by the **main request**, not by the topics mentioned in passing ("I paid by card" in a bug report is still `technical`).
- Refunds, invoices, receipts, plan changes, charges: `billing`.
- Login, password, profile, users, closing an account: `account`.
- Orders, parcels, couriers, delivery addresses: `shipping`.
- Thanks, partnership offers, job requests, spam, unsubscribe: `other`.
- `matters` = 1 only for **urgent billing**: a double charge, a charge after cancellation, a payment the customer never authorised. Every other ticket is 0, even if the customer writes "urgent".
- Follow-ups in the same thread get the same label as the first message.
- Do not look at the `pred.*` columns while labelling.
