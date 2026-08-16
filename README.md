# Watching Over Patrice's Email

## What this is

This is a small automated helper that keeps an eye on Patrice's email
inbox, running quietly in the background. It was built while she's going
through the process of being evaluated for Alzheimer's/dementia, as one
small way to catch things that might slip through the cracks — without
anyone having to read through her whole inbox by hand.

It's not a replacement for checking in on her. It's a safety net for the
specific kinds of things that are easy to miss and can cause real harm:
scams, confusing financial mail, and appointments she might not have
responded to.

## What it actually watches for

Every few hours, it looks at what's landed in her inbox since the last
check and flags four things:

- **Scam and phishing emails.** Things like fake "your order is closing,
  call this number" messages, or scams that hide their real payload
  somewhere unusual (like a fake AWS notification with the scam text
  buried in a technical field most people would never notice) so they
  slip past normal spam filters. The examples it's tuned against are real
  phishing emails found in her own inbox, not made-up cases.
- **Unusual purchases.** A receipt or order confirmation over $100, or
  from a store/sender it's never seen associated with her before.
- **Important mail**, rolled into one daily summary: things like doctor's
  office notices, bills, insurance, or legal correspondence. This isn't
  about whether she replied — a lot of "important" mail these days is a
  "log into the portal" kind of thing, not something you'd email back
  about — it's just so there's a running record of what's landed that
  matters.
- **Calendar invites from family that go unanswered.** If Ginny sends an
  appointment invite and it sits with no response for a couple of days,
  that gets flagged too, since a non-response to a direct invite from
  family is worth noticing.

## What it does when it finds something

Right now, alerts go to Mike's phone as a push notification — an
immediate one for anything urgent (a likely scam or an unusual purchase),
and a daily morning summary for everything else. Nobody else in the
family gets pinged directly by this system yet; if that would be useful
for you too, ask Mike — it wasn't hard to add, just wasn't needed yet.

## What it doesn't do

- It doesn't touch Patrice's email in any way — it only reads. It can't
  delete, reply to, forward, or mark anything, and it can't send email as
  her. Nothing about this is visible if she ever looks at her own account
  — no folders, no tags, nothing added to her inbox.
- It doesn't watch for signs of confusion in how she writes, repeated
  emails, or emotional distress. Those were considered and deliberately
  left out for now — they're much harder to get right without a lot of
  false alarms, and it felt better to start narrow and trustworthy than
  broad and noisy.
- It's not a substitute for a phone call. It catches specific, concrete
  problems — it doesn't know how she's actually doing.

## A few real examples it was built around

Three phishing emails found in her actual inbox are what this system is
tuned to catch:

1. An email claiming to be a "final order notice," from a random Gmail
   address, addressed to a name that wasn't even hers, with no real order
   details — just "your receipt has been attached as proof of purchase."
   Classic fake-charge bait meant to get someone to panic and call a
   number to "dispute" it.
2. A fake AWS notification that looked legitimate on the surface (it
   really did come from Amazon's systems) but had scam text — a fake
   $490 charge and a phone number to call — hidden in a technical field
   most spam filters and most people would never think to check.
3. A garbled "invoice created" notification with almost no real content
   — gibberish in the body, addressed to a name that isn't hers even
   though it landed in her inbox. The kind of low-effort probe that
   checks whether an address is live rather than trying to extract
   anything on its own — a sign the address is already circulating on
   scam lists.

All three are the kind of thing that's easy for a person to miss,
especially someone already dealing with memory issues, and this system
checks for exactly these patterns.

## Current status

- Running automatically on a dedicated home server, checking roughly
  every 3 hours with a daily summary each morning. It doesn't depend on
  Mike's laptop being on or connected to anything.
- Still fairly new, and being watched closely — if something looks off
  (a false alarm, a missed alert, anything that seems wrong), let Mike
  know. It's meant to get more trustworthy over time, not to be perfect
  on day one.
