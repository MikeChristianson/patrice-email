# Classifier fixtures

Used to validate the agent instructions in `docs/agents/urgent-check.md`
and `docs/agents/daily-digest.md` before running them against Patrice's
live mailbox (see Task 12 of the implementation plan). Not consumed by
pytest — these are for manual/agent-driven review.

`scam_final_order_notice.json`, `scam_aws_sns.json`, and
`scam_invoice_probe.json` are real phishing/spam emails found in
Patrice's mailbox (the first two on 2026-08-01, see the design spec's
"Real examples informing this design" section; the third — a garbled,
near-content-free "invoice created" spam probe with a mismatched sender
and `to:`-header addressee — added 2026-08-01 after the system went
live). The rest are synthetic negative cases covering categories that
must NOT be flagged as scams.
