# Daily Digest — Agent Instructions

Run this once a day via the Fastmail-Patrice MCP connection. Your working
directory is already set correctly by whoever invoked you — don't cd
elsewhere.

## Steps

1. Run: `uv run python -m patrice_monitor.cli send-digest`
   This does everything: queries all `important_mail` items not yet
   included in a digest, queries the last 24 hours of urgent flags,
   formats the digest text, and sends it via ntfy — a short inline
   teaser plus the full text as an attached file (see the design spec's
   "Notification delivery (ntfy)" section for why it's an attachment).
   No further formatting or judgment is needed from you for this step;
   the `digest` module already enforces the plain-prose/no-tables
   formatting rule.
2. Record the outcome:
   - On success: `uv run python -m patrice_monitor.cli record-run --job digest --status success`
   - On failure: `uv run python -m patrice_monitor.cli record-run --job digest --status failure --error "<short description>"`
3. Always run: `uv run python -m patrice_monitor.cli check-failures --job digest --threshold 3`
