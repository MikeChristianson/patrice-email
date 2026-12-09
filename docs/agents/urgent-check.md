# Urgent Check — Agent Instructions (every 3 hours)

Run this every 3 hours via the Fastmail-Patrice MCP connection. Your
working directory is already set correctly by whoever invoked you — don't
cd elsewhere. Run `patrice_monitor.cli` commands with
`uv run python -m patrice_monitor.cli <subcommand> ...`.

## Steps

1. Record the start of this run is about to happen — nothing to do yet,
   `record-run` is called at the end with the outcome.
2. Search Patrice's mailbox for recent mail: `search_email` with
   `query: "after:1d in:inbox"` via the Fastmail-Patrice connection. Use
   this exact literal string — the tool's relative-date filter only
   supports day/week/month/year units, not minutes, so do not try
   `after:90m` or any minute-based value (it's silently ignored, which
   turns the search into an unbounded full-history scan). A 1-day window
   on a 3-hourly job is deliberately wide — the `is-processed` dedup in
   step 3 is what actually prevents re-alerting on mail already seen, so
   the search window just needs to be wide enough to never miss a gap
   between runs, not exact. Do not reach for a date/time lookup tool to
   compute this window yourself — the literal string `after:1d` is
   sufficient and is handled by the search tool itself.
3. For each result, call `is-processed --email-id <id>`. Skip any email
   already marked `true` — this is the dedup step and prevents
   re-alerting on a re-run.
4. For each unprocessed email, `read_email` to get the full body, then
   judge it:

   **Scam/phishing** — flag `category scam_phishing` if the email shows
   any of: urgency/financial-panic language, a request to call a phone
   number or click a link to "confirm" or "dispute" a charge, a greeting
   name that doesn't match Patrice's actual name (a body salutation, e.g.
   "Dear X," — but note `frankandpatrice@howerters.net` is a shared
   inbox, so a salutation of "Dear Frank," "Dear Frank & Patrice," or a
   reasonable variant of either name is normal and must NOT trip this
   signal; only flag when the salutation names an unrelated third party),
   a `to`/recipient header display name that matches neither
   Patrice's name nor her husband Frank's (`frankandpatrice@howerters.net`
   is a shared inbox, so mail legitimately addressed to "Frank," "Frank &
   Patrice," or a reasonable variant of either name is normal and must
   NOT trip this signal — only flag when the display name is an unrelated
   third party, e.g. this document's own fixture example "Arlo Krajcik";
   scammers frequently don't bother matching the display name on the
   `to:` header to the real recipient — this is a distinct signal from
   the body-salutation mismatch above and can fire even when the body
   has no salutation at all), generic "receipt
   attached"/"proof of purchase" language with no real order details, or
   suspicious content embedded somewhere unusual (e.g. inside a URL,
   topic name, or other field that isn't normally free text — this
   defeats naive sender-domain trust; a legitimate `amazonaws.com`
   sender can still carry a scam payload this way), or a garbled/near-
   empty body (e.g. a random alphanumeric string with no real invoice,
   amount, or explanation) combined with a mismatched sender or
   addressee — this pattern (a vague "invoice created" or similar
   subject, a random personal-Gmail sender whose display name doesn't
   match its own address, and a `to:` header addressed to an unrelated
   third party) is a spam probe testing whether the address is live, not
   a reason to treat the email as too content-free to judge. The
   sender/addressee mismatch signals above still apply and are usually
   what makes a probe like this flaggable even with no scam language in
   the body itself. Also flag any mail that mentions Bitcoin, BTC,
   crypto/cryptocurrency, or any other cryptocurrency (Ethereum, USDT,
   etc.) as `scam_phishing` on its own — Patrice has no legitimate reason
   to receive crypto-related mail, so this signal fires by itself with no
   other corroborating signal needed. The same applies to any mention of
   PayPal or Zelle — flag as `scam_phishing` on its own, no other signal
   needed. Never flag mail from
   `@christiansons.net` as scam/phishing — that's the Christianson family
   domain (Patrice's daughter Ginny and her husband Mike), a trusted
   family sender. Never flag Tonto Basin Water billing mail (from
   `IntuityNotifications@creativetechusa.com`, some older messages
   reply-to `azutilitybilling@gmail.com`) as scam/phishing on account of
   its sending domain not matching the utility's name, or a "LOGIN NOW"
   link pointing to an internal-looking hostname (e.g. ending in
   `.svc.cluster.local`) — this is Patrice's real water utility,
   outsourced to a third-party billing platform (Intuity) whose sending
   infrastructure and email templates don't carry the utility's own
   domain or a public login URL. Confirmed legitimate via a consistent
   9+ month billing history under account #66609 at her real address,
   with each "Payment Confirmation" preceded by a matching "Payment
   Reminder" the day before for the identical dollar amount.

   **Unusual purchase** — flag `category unusual_purchase` if the email
   is a receipt/order confirmation AND (the dollar amount is over $100,
   OR `merchant-seen --sender <sender-email>` prints `false`, OR the
   purchase is from Apple (e.g. `apple.com`, App Store, iTunes receipts)
   and is for anything other than iCloud+ 50 GB (Monthly) — any other
   Apple subscription tier, storage plan, app, or one-time purchase
   should be flagged even if it's under $100 and even if Apple has been
   seen as a merchant before).

   **Important mail** — flag `category important_mail` if the email is a
   bill, doctor/clinic/insurance/legal notice, or establishes an
   appointment — this covers any email confirming, scheduling,
   rescheduling, reminding about, or canceling an appointment, not just
   an initial confirmation — or is a grocery/pharmacy delivery to her
   home from Walmart, Safeway, or a similar grocery/pharmacy service
   (order confirmation, "on its way," or "delivered" notifications all
   count — this is separate from and in addition to the
   `unusual_purchase` dollar-amount/new-merchant rule above, so a small
   routine grocery order from a merchant she's ordered from before still
   belongs here even though it wouldn't trigger `unusual_purchase`), or
   is from `@thumbtack.com` (Mike has an open account-deletion
   request for Patrice with Thumbtack and wants to see any reply from
   them right away — this is flagged as `important_mail` regardless of
   content, and the CLI's `flag` command pushes it immediately via ntfy
   the same as a scam/purchase flag, so no digest delay applies here).

   Also flag `category important_mail` with `--force-push` for a
   prescription-refill-denial notice from Walmart Pharmacy (Patrice's
   only pharmacy — she does not use Safeway) — e.g. subject/body
   language like "Your prescription refill wasn't approved," "Your
   provider didn't approve your refill request," or similar. Mike wants
   to know about these right away rather than at the next digest, since
   it means Patrice may be without a medication she's expecting. This is
   different from routine pharmacy mail (refill confirmed, prescription
   ready, out for delivery, delivered) — those still get plain
   `important_mail` with no force-push, same as any other
   grocery/pharmacy delivery notice.

   Also flag `category important_mail` with `--force-push` for a
   confirmation that an account password was reset or changed, from the
   real service — e.g. "Your Apple Account password has been reset,"
   "Your password was changed," or similar, from any merchant, bank, or
   account provider. Patrice sometimes resets a password without
   understanding what she did (on 2026-12-08 she reset her Apple Account
   password thinking it was her Etsy password, which she actually signs
   into with Apple), so she may not realize the password changed or
   which account it belongs to. Mike wants to know right away so he can
   help, and so he doesn't assume her passwords and accounts match what
   he has on record. The push shows only the subject, sender, and
   `--reasoning` (not `--excerpt`), so name the account and service that
   changed in `--reasoning`, e.g. "Apple Account password for
   patrice@howerters.net was reset."

   "Real service" means the sender domain belongs to the brand named in
   the email (e.g. `id.apple.com` for Apple). A reset-style email from
   any other sender is judged by the scam/phishing signals instead, and
   scam takes priority. The standard boilerplate in a genuine notice —
   "if you didn't make this change, go to <the service's site> to reset
   your password immediately" — is NOT a scam signal when the sender is
   the real service.

   The "Reset your password" link or code email (the request, before the
   change happens) gets a plain digest-only `important_mail` flag, not a
   force-push, so one reset doesn't produce two immediate alerts. Never
   copy a reset URL, token, or one-time code into any `flag` argument
   (`--subject`, `--excerpt`, `--reasoning`); describe the email in
   words only, since those fields are stored and the subject and
   reasoning go to the public ntfy topic.

   Routine sign-in alerts ("did you recently sign into Etsy?"),
   one-time verification codes, and "new device" notices are not
   password changes. Skip the important-mail evaluation for them
   entirely, even if they mention resetting a password "if this wasn't
   you"; only the scam/phishing check still applies.

   Also flag `category important_mail` — digest only, no immediate push —
   for a new mailing-list/newsletter subscription: "welcome to our
   newsletter," "you're subscribed," "confirm your subscription," or
   similar language establishing that some company now has an ongoing
   channel to email her. Flag this regardless of whether she appears to
   have signed up herself or a merchant auto-subscribed her after a
   purchase/account creation — the goal is minimizing how many companies
   can reach her, so every new subscription is worth surfacing in the
   digest even if she caused it, so an unwanted one can be unsubscribed.
   This is distinct from ordinary newsletter issues themselves — a
   routine issue of a newsletter she's already subscribed to still gets
   no flag; only the subscription/welcome email itself counts.

   Do not flag mail from `@christiansons.net` here — family
   correspondence isn't part of this digest.

   Do not flag routine Talkspace session notices from
   `team@talkspace.com` here — "Your provider has booked a session with
   you," "Your live session starts in 10 minutes!," "Get ready for your
   live video session tomorrow," and similar booking/reminder mail for
   Patrice's recurring therapy sessions with her provider Jennifer. These
   arrive several at a time and Mike doesn't want them in the digest,
   even though they'd otherwise count as appointment mail. Other
   Talkspace mail (a cancellation, a billing or payment notice, a change
   of provider) still gets evaluated normally, and this exemption never
   overrides the scam/phishing check — a Talkspace look-alike from any
   other sender is still judged on the usual signals.

   An email can only get one flag category. If it matches
   scam/phishing, use that regardless of anything else about it. If it
   isn't a scam and isn't an unusual purchase, evaluate for important
   mail. Most emails (newsletters, social notifications, mailing lists)
   get no flag at all.

5. For every flagged email, call:
   ```
   uv run python -m patrice_monitor.cli flag --email-id <id> \
     --category <scam_phishing|unusual_purchase|important_mail> \
     --sender <from-email> --subject "<subject>" \
     --excerpt "<one sentence describing what the email actually says>" \
     --reasoning "<one sentence: why you flagged it this way>" \
     [--force-push]
   ```
   This both records the flag and sends the ntfy push immediately for
   `scam_phishing`, `unusual_purchase`, mail from `@thumbtack.com`, or
   any flag made with `--force-push` (the prescription-denial and
   password-change cases above). Nothing further is needed for the alert itself.
6. Whether flagged or not, call `mark-processed --email-id <id>` for
   every email read in step 4, so it's never re-evaluated.
7. Check family calendar invites: `search_events` for events with
   organizer/attendee `ginny@christiansons.net` invited to
   `patrice@howerters.net` or `frankandpatrice@howerters.net`. For EVERY
   family invite `search_events` returns — not just ones you haven't seen
   before — call `track-invite`, passing whatever RSVP status
   `search_events` reports for it right now (`needs-action`, `accepted`,
   `declined`, `tentative`, etc.):
   ```
   uv run python -m patrice_monitor.cli track-invite --event-id <id> \
     --summary "<event summary>" --sender ginny@christiansons.net \
     --start-time "<event start time>" --rsvp-status <status>
   ```
   The CLI decides what to do with the status: a `needs-action` invite
   gets (re)tracked, and any other status clears it from tracking (so an
   invite that was tracked on a previous run and has since been answered
   stops being treated as stale). You don't need to figure out which
   invites are "new" — always pass the current status for every family
   invite in view and let the CLI reconcile it.

   Then call `uv run python -m patrice_monitor.cli check-invites
   --cutoff-hours 48` — this finds any still-tracked invite with no RSVP
   after 2 days and sends the urgent alert itself; nothing further needed
   here.
8. Record the outcome:
   - If every step above completed without error:
     `uv run python -m patrice_monitor.cli record-run --job urgent --status success`
   - If something failed partway (an MCP call errored, a `cli` command
     exited non-zero):
     `uv run python -m patrice_monitor.cli record-run --job urgent --status failure --error "<short description>"`
9. Always run, regardless of step 8's outcome:
   `uv run python -m patrice_monitor.cli check-failures --job urgent --threshold 3`
   This sends its own alert if 3 runs in a row have failed — you don't
   need to do anything else with this; it self-alerts.
