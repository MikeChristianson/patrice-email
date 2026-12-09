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
live). `legit_tonto_basin_water.json` is also real (2026-09-01) — a
genuine utility Payment Confirmation that got misflagged as
`scam_phishing` on its sending-domain mismatch and an internal-looking
`.svc.cluster.local` login link; added after Mike confirmed it as a
false positive, to guard the `urgent-check.md` exemption for this
sender against regression. `important_prescription_denied.json` is
also real (from Patrice's Trash, one of three near-identical Walmart
"Your prescription refill wasn't approved" emails received
2026-08-31 through 2026-09-10) — added 2026-09-13 when Mike asked to
be notified immediately of these; it guards the `urgent-check.md` rule
that flags this as `important_mail` with `--force-push` so it isn't
held for the next digest. `legit_prescription_ready.json` is a
negative counterpart (also real, same mailbox) confirming routine
pharmacy notifications — refill confirmed, ready, out for delivery,
delivered — still get plain `important_mail` with no force-push.
`legit_talkspace_session_booked.json` is also real (2026-09-30, one of
four booking emails that arrived within minutes of each other) — added
when Mike asked to keep routine Talkspace booking/reminder mail out of
the digest; it guards the `urgent-check.md` exemption that leaves these
unflagged even though they'd otherwise count as appointment mail.

`important_apple_password_reset.json` and `legit_etsy_signin_alert.json`
are also real (2026-12-08): Patrice reset her Apple Account password
thinking it was her Etsy password (she signs into Etsy with Apple). The
first guards the `urgent-check.md` rule that force-pushes password-change
confirmations as `important_mail`; its "reset your password immediately"
boilerplate must not trip the scam check. The second is a routine Etsy
sign-in alert from the same day, which must get no flag at all (neither
scam nor important mail).

The rest are synthetic negative cases covering categories that must NOT be
flagged as scams.
