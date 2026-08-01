# Classifier fixtures

Used to validate the agent instructions in `docs/agents/urgent-check.md`
and `docs/agents/daily-digest.md` before running them against Patrice's
live mailbox (see Task 12 of the implementation plan). Not consumed by
pytest — these are for manual/agent-driven review.

`scam_final_order_notice.json` and `scam_aws_sns.json` are real phishing
emails found in Patrice's mailbox on 2026-08-01 (see the design spec's
"Real examples informing this design" section). The rest are synthetic
negative cases covering categories that must NOT be flagged as scams.
