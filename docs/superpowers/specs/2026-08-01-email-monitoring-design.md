# Patrice Email Monitoring — Design

## Purpose

Patrice (Mike's mother-in-law) is midway through a dementia/Alzheimer's diagnostic
workup (psych eval 2026-09-02, neurology follow-up ~mid-September). This project
watches her Fastmail inbox for things her family should know about but might
otherwise miss: scam/phishing attempts, unusual purchases, a running digest
of important mail, and calendar invites from family that go unanswered.

Access is via the existing **Fastmail-Patrice** MCP connection. Recipient for all
alerts is Mike only, via ntfy push notification to his configured topic (kept
out of this doc — see local Claude config, not committed to this repo).
Not a general household alerting system — no other family members receive
notifications from this system directly.

## Scope (v1)

Four signal categories:

1. **Scam / phishing** — urgent, near-real-time alert.
2. **Unusual purchases** — urgent, near-real-time alert.
3. **Important mail** — daily digest, plain list (no reply-tracking). A
   running "these are the important emails Patrice received" summary —
   bills, appointment confirmations, doctor/clinic correspondence,
   insurance, legal. No attempt to judge whether she replied or followed
   up, since her low reply rate turns out to be normal: a lot of important
   mail (e.g. "test results available") is a call to action that happens
   on a patient portal, not by email reply, so "unanswered" isn't a
   meaningful signal here. You/Ginny judge from the list whether anything
   needs chasing.
4. **Unanswered calendar invites from Ginny** — urgent alert if a family
   calendar invite (e.g. an appointment invite) sits with no RSVP for 2+
   days. Unlike generic important mail, a non-response to a direct family
   invite is worth fast attention — closer in urgency to a missed
   appointment than to a passive FYI email.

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
  For each new email: checks for scam/phishing, checks for unusual
  purchases, and logs anything judged "important" (bills, appointment
  confirmations, doctor/clinic correspondence, insurance, legal) to the
  digest source table. Also checks calendar invites from Ginny
  (`@christiansons.net`) for RSVP status; an invite with no response after
  2+ days fires an immediate ntfy push. Scam/phishing and unusual-purchase
  flags also fire immediately; important-mail entries do not.
- **Digest job — daily.** Composes one summary: the day's important-mail
  list, plus a recap of anything the urgent job flagged that day. Sends one
  ntfy push.

## Notification delivery (ntfy)

Researched against ntfy's public-server limits to make sure the delivery
mechanism itself won't be a source of problems:

- **Message body cap is 4,096 bytes.** Above that, ntfy silently converts
  the push into a file attachment instead of inline text. Urgent alerts
  (one flagged email/invite at a time) are naturally short and won't hit
  this. The daily digest could, on a busy day, so the digest composer
  keeps the inline push short — title + count + a couple of highlights —
  and attaches the full digest as a file rather than risking an
  auto-converted, unreadably-formatted wall of text.
- **Full digest is delivered as an attached text/markdown file**, not a
  hosted page — no server to stand up, rides on the same ntfy push,
  15MB/attachment limit is nowhere close to relevant at digest-sized text.
  Trade-off: ntfy.sh attachments expire after 3 hours, so this is a
  "read it soon" mechanism, not a browsable history — the SQLite log
  remains the durable record if something needs to be looked up later.
  A hosted history view (e.g. behind Tailscale) is a possible future
  addition, not built now.
- **Readable on iPhone without side-scrolling.** iOS Quick Look (how
  Files/Mail/ntfy preview attachments) wraps plain text automatically —
  the only way to break that is to hard-wrap lines ourselves or use
  fixed-width layouts. So the digest generator must write plain
  sentences/paragraphs and simple bullet lines: no manually inserted line
  breaks mid-sentence, no ASCII tables or columns.
- **Rate limits are a non-issue.** Public ntfy.sh allows a burst of 60
  requests, refilling 1 every 5s (~17k/day per visitor). Our volume —
  hourly urgent checks plus one daily digest, worst case ~25-30 pushes/day
  — is far under that.

## Data model — local SQLite

Stored in the project repo, not in Fastmail. Three tables — watermark/dedup,
flagged content, and invite RSVP tracking:

- `processed_emails(email_id, processed_at)` — dedup / watermark so a run
  never rescans or double-alerts. Also used to resume after a failed run.
- `flagged_items(id, timestamp, category, sender, subject, excerpt, reasoning)`
  — one row per scam/phishing, unusual-purchase, or important-mail entry.
  This is the digest source and the audit trail. Category is
  `scam_phishing`, `unusual_purchase`, or `important_mail`. Urgent
  categories (`scam_phishing`, `unusual_purchase`) trigger an immediate
  ntfy push when written; `important_mail` rows are written silently and
  picked up by the next daily digest, then not repeated in later digests.
- `invite_rsvp_tracking(id, event_id, summary, sender, start_time, first_seen_at, flagged_at)`
  — one row per calendar invite from a known family sender, so we know
  when we first saw it (to compute the 2-day window) and whether we've
  already sent the urgent alert (`flagged_at`, to avoid re-alerting on the
  same invite every hour).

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

**Important mail.** "Important" = bills, appointment confirmations, and
doctor/clinic/insurance/legal correspondence. Logged to the digest
regardless of whether she replies — many of these are calls to action that
happen on a patient portal or by phone, not by email reply, so reply status
isn't a meaningful signal and isn't tracked. Family mail (e.g. from Ginny)
is excluded from this list; it's handled separately (see RSVP tracking
below and Known Senders).

**Unanswered family calendar invites.** Any calendar invite from a known
family sender (currently just Ginny, `@christiansons.net`) is tracked from
first sighting. If it still shows no RSVP (accepted/declined) after 2 days,
fire an urgent ntfy once — tracked via `invite_rsvp_tracking.flagged_at` so
it doesn't re-alert every subsequent hourly run.

## Known senders / trusted list

`@christiansons.net` (Ginny Christianson, Mike's wife) is a trusted family
sender — also Fastmail-hosted. Mail from this domain is never flagged as
scam/phishing and is excluded from the important-mail digest (it's family
correspondence, not a bill/doctor/legal notice). Calendar invites from
Ginny (e.g. the neurology and psych-eval appointment invites already in
Patrice's inbox) go through RSVP tracking instead, per above.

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
  or writing to `flagged_items`/`invite_rsvp_tracking`, so a day or two of
  real output can be sanity-checked before trusting the job unattended.

## Open questions for v2 (not blocking v1)

- Confusion/distress detection (repetition, disordered writing, emotional
  language) — deferred, revisit once we have a normal-correspondence
  baseline.
- Pattern-based purchase anomaly detection — deferred, cheap to add once
  `flagged_items` has a few weeks of merchant history.
- Whether other family members (Ginny, siblings) should get their own
  digest — v1 is Mike-only.
