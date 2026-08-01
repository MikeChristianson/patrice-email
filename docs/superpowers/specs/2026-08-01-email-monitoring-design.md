# Patrice Email Monitoring — Design

## Purpose

Patrice (Mike's mother-in-law) is midway through a dementia/Alzheimer's diagnostic
workup (psych eval 2026-09-02, neurology follow-up ~mid-September). This project
watches her Fastmail inbox for things her family should know about but might
otherwise miss: scam/phishing attempts, unusual purchases, and important mail
that's gone unanswered — an early signal of confusion or missed obligations.

Access is via the existing **Fastmail-Patrice** MCP connection. Recipient for all
alerts is Mike only, via ntfy push notification to his configured topic (kept
out of this doc — see local Claude config, not committed to this repo).
Not a general household alerting system — no other family members receive
notifications from this system directly.

## Scope (v1)

Three signal categories:

1. **Scam / phishing** — urgent, near-real-time alert.
2. **Unusual purchases** — urgent, near-real-time alert.
3. **Missed important mail** — daily digest only (time-sensitive mail —
   bills, appointment confirmations, doctor correspondence — unanswered
   3+ days after receipt).

Explicitly out of scope for v1 (documented for later, not built now):

- Confusion/distress detection via writing style, repetition, or emotional
  language — too high false-positive risk to start with; may revisit once
  we have a baseline of her normal correspondence.
- Pattern-based purchase baselines (frequency/timing anomalies). v1 uses a
  flat $ threshold + unfamiliar-merchant check instead. Once the flagged-item
  log has a few weeks of data, upgrading to "deviates from her usual pattern"
  is a cheap SQL query against existing data, not new plumbing — a natural
  v2, not built now.
- Fastmail tags, notes, or Sieve rules. Everything stays in a local SQLite
  log so nothing about this monitoring is visible if Patrice opens her own
  Fastmail account. Sieve was considered as a volume-reduction prefilter but
  rejected for v1 to keep the whole pipeline in one place.

## Architecture

Two scheduled Claude Code agent runs (via the `schedule` skill), both reading
mail through the Fastmail-Patrice MCP connection. Classification (is this a
scam, is this purchase unusual, is this email important) is done by the agent
itself reading email content — not a separate deterministic script — because
each of those calls requires judgment, not just pattern matching.

- **Urgent job — hourly.** Scans mail received since the last successful run.
  For each new email: checks for scam/phishing, checks for unusual purchases.
  Anything flagged fires an immediate ntfy push and is written to the local
  log. Mail judged "important and expecting a reply" (bills, appointment
  confirmations, doctor correspondence) is written to an `awaiting_reply`
  tracking table, not alerted immediately.
- **Digest job — daily.** Queries the local log for `awaiting_reply` items
  still unanswered after 3+ days, plus a recap of what the urgent job
  flagged that day. Sends one ntfy push.

## Data model — local SQLite

Stored in the project repo, not in Fastmail. Three tables:

- `processed_emails(email_id, processed_at)` — dedup / watermark so a run
  never rescans or double-alerts. Also used to resume after a failed run.
- `flagged_items(id, timestamp, category, sender, subject, excerpt, reasoning)`
  — one row per scam/phishing or unusual-purchase flag. This is the digest
  source and the audit trail. Category is `scam_phishing` or
  `unusual_purchase`.
- `awaiting_reply(id, email_id, received_at, sender, subject, reply_detected_at)`
  — one row per email judged important-and-reply-expected. `reply_detected_at`
  is set once a reply is found in the thread; only null rows older than 3
  days are surfaced in the digest.

## Classification details

**Scam/phishing.** Judged from content, not sender-domain reputation alone —
confirmed necessary from real examples already in her mailbox (see below).
Signals: urgency/financial-panic language, requests to call a phone number
or click a link to "confirm" or "dispute" a charge, name mismatches between
the greeting and her actual name, generic "receipt attached" language with
no real order details, and suspicious content embedded in unusual places
(e.g. an AWS SNS topic name carrying the scam text itself, since the
sending domain there is legitimately `amazonaws.com` and passes normal
reputation checks).

**Unusual purchases.** Flag if a receipt/order-confirmation email is either
(a) over $100, or (b) from a merchant/sender not previously seen in the
`flagged_items` log. First sighting of any merchant is by definition
"unfamiliar," so expect a noisier first week or two before the merchant
history builds up.

**Missed important mail.** "Important" = bills, appointment confirmations,
and doctor/clinic correspondence that would normally warrant a reply.
Calendar invites and mail from known family senders (see Known Senders
below) are not flagged here even if unanswered — an unanswered calendar
invite isn't a sign of anything.

## Known senders / trusted list

`@christiansons.net` (Ginny Christianson, Mike's wife) is a trusted family
sender — also Fastmail-hosted. Mail from this domain is never flagged as
scam/phishing, and calendar invites from Ginny (e.g. the neurology and
psych-eval appointment invites already in Patrice's inbox) are excluded from
the missed-important-mail check regardless of reply status.

## Real examples informing this design

Pulled from a live sample of Patrice's mailbox (2026-08-01) to ground the
classifier rather than design against hypothetical scams:

1. **"Final Order Notice — Successfully Closed on July 31, 2026"** — from
   `rcjmxdrcubzt@gmail.com` ("Mohammad Cummings"), addressed to a name that
   isn't hers ("Arlo Krajcik"), body is just "Your receipt has been attached
   as proof of purchase" with nothing actually attached. Still sitting
   unactioned in her Inbox at time of writing. Textbook fake-charge bait.
2. **"AWS Notification - Subscription Confirmation"** (two near-identical
   copies, both already moved to Trash by the family) — abuses real AWS SNS
   infrastructure so the sending domain is legitimately `amazonaws.com`.
   The scam payload ("PayPal-Credit-Financing... 490-USD... Call
   803-363-3134") is smuggled into the SNS *topic name*, not the visible
   sender. This is the concrete case for why sender-domain trust isn't
   sufficient and the classifier must read body content.

Both will be used (with the test harness described below) as real
fixtures — not hypothetical ones — for validating the scam/phishing prompt
before ever running live against her account.

## Error handling

- MCP/auth failure on a run: log locally and skip — a single failed run is
  not itself alert-worthy. Three consecutive failures does trigger an urgent
  ntfy ("monitoring is broken"), since silent long-term failure is worse
  than one noisy alert.
- Dedup is by `email_id` in `processed_emails`, so a re-run after a crash
  doesn't double-alert.

## Testing

This touches a real person's live inbox, so no automated test suite runs
against Patrice's account directly. Instead:

- An offline fixture set (including the two real examples above, redacted
  as needed, plus a legit receipt and a legit doctor email as negative
  cases) validates the classification prompts before they ever run live.
- A dry-run mode logs what *would* have been flagged without sending ntfy
  or writing to `flagged_items`/`awaiting_reply`, so a day or two of real
  output can be sanity-checked before trusting the job unattended.

## Open questions for v2 (not blocking v1)

- Confusion/distress detection (repetition, disordered writing, emotional
  language) — deferred, revisit once we have a normal-correspondence
  baseline.
- Pattern-based purchase anomaly detection — deferred, cheap to add once
  `flagged_items` has a few weeks of merchant history.
- Whether other family members (Ginny, siblings) should get their own
  digest — v1 is Mike-only.
