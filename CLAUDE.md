# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

`patrice_monitor` watches Mike's mother-in-law Patrice's Fastmail inbox (via
the **Fastmail-Patrice** MCP connection, read-only) for scam/phishing
attempts, unusual purchases, important mail, and unanswered family calendar
invites — part of keeping an eye on her during an Alzheimer's/dementia
diagnostic workup. See `docs/superpowers/specs/2026-08-01-email-monitoring-design.md`
for the full design rationale and `docs/superpowers/plans/2026-08-01-email-monitoring.md`
for the implementation history.

This is a sensitive, personal caregiving context, not a generic side
project — treat Patrice as family, not a "user" or "subject," when writing
code, commit messages, or docs that describe her.

Naming note: the repo directory (`patrice-email`) is the one holdout —
the Python package, `pyproject.toml`'s project name, the systemd units,
and the server install path all use "patrice-monitor" instead. Left as
mismatched deliberately; renaming the repo directory touches things
outside git's view and wasn't worth the churn.

## Commands

All commands run through `uv` (dependency management, no manual venv):

```bash
uv run pytest                          # full offline test suite
uv run pytest tests/test_db.py -v      # single test file
uv run pytest -k test_name             # single test by name
uv run pytest -m network               # the one test that hits ntfy.sh for real (skipped by default)
uv add --dev <package>                 # add a dev dependency
```

The CLI itself (what the scheduled agents shell out to):

```bash
uv run python -m patrice_monitor.cli <subcommand> ...
```

Manually trigger a full agent run (same thing the scheduled systemd timers run on server.smeghead):

```bash
./scripts/run-agent.sh urgent docs/agents/urgent-check.md
./scripts/run-agent.sh digest docs/agents/daily-digest.md
```

## Architecture

The system has two halves, and the split matters:

1. **Deterministic Python (`patrice_monitor/`)** — SQLite state, ntfy
   delivery, digest text formatting, and a CLI wrapping all of it. This
   half is unit-tested and behaves like normal software.
2. **LLM judgment (`docs/agents/*.md`)** — the actual classification logic
   (is this email a scam, is this purchase unusual, is this mail
   important) lives in plain-English instructions that a scheduled,
   headless Claude Code invocation reads and follows each run. This is
   *not* unit-testable code — it's validated against the fixture set in
   `fixtures/emails/` (see "Fixture-based validation" below) and via live
   dry runs, not pytest.

When changing classification behavior, edit `docs/agents/urgent-check.md`
or `daily-digest.md`, not Python — there is no classifier in code to patch.

### Module responsibilities (`patrice_monitor/`)

- `config.py` — reads `NTFY_TOPIC` and `DB_PATH` from the environment
  (`.env`, gitignored, never committed — see `.env.example`).
- `db.py` — SQLite schema (`init_db`) and every data-access function.
  Four tables: `processed_emails` (dedup watermark), `flagged_items`
  (scam/purchase/important-mail log — this is the digest source and
  audit trail), `invite_rsvp_tracking` (calendar invites awaiting RSVP),
  `run_log` (success/failure history, drives the 3-consecutive-failures
  alert).
- `ntfy.py` — `send_notification()`, wraps `curl` via `subprocess` (no
  `requests`/HTTP library dependency). Uses `--data-raw` deliberately, not
  `-d` — a `-d` value starting with `@` makes curl read a local file
  instead of sending it, which an attacker-controlled email subject could
  exploit to silently suppress an alert. Also sanitizes CR/LF out of every
  header-bound value (title/message/priority/filename) to prevent header
  injection from email-derived content.
- `digest.py` — pure text formatting, zero dependencies on `db`/`ntfy`.
  Produces a short inline teaser (must stay under ntfy's 4096-byte inline
  cap regardless of item count — it summarizes with a count, never
  enumerates) plus a full-text attachment body. Output must be plain
  prose/bullets only, no tables, no manually inserted line breaks — this
  is what lets the digest attachment render correctly in iOS Quick Look
  instead of requiring horizontal scroll.
- `cli.py` — `argparse` wrapper around the above. `URGENT_CATEGORIES =
  {"scam_phishing", "unusual_purchase"}` is the gate that decides which
  `flag` calls fire an immediate ntfy push vs. get logged silently for the
  next digest.

### Fixture-based validation

`fixtures/emails/*.json` includes three **real** phishing emails pulled
from Patrice's live mailbox (not synthetic examples) — see the design
spec's "Real examples informing this design" section and
`fixtures/emails/README.md` for what makes each one a scam and why
sender-domain trust alone doesn't catch them. Any change to
`docs/agents/urgent-check.md`'s classification rules should be re-checked
against all fixtures by hand (there's no automated harness for this) to
confirm the change doesn't break an existing correct classification while
fixing whatever prompted the change.

### Deployment model

Runs on `server.smeghead` (Mike's home Linux server), at
`/opt/patrice-monitor`, under two user-level systemd timers as `ekim`:
`patrice-monitor-urgent.timer` (every 3 hours) and
`patrice-monitor-digest.timer` (daily at 8pm, ±15min randomized
delay). Unit files live in
`deploy/systemd/` in this repo and are installed to
`~/.config/systemd/user/` on the server; `loginctl enable-linger ekim` is
what lets them run without an active login session. Both invoke
`scripts/run-agent.sh`, which is deliberately platform-agnostic (sources
`.env`, invokes headless `claude -p`, writes status to stdout/stderr) so
the identical script works here under systemd and on the Mac fallback
below under launchd. `journalctl --user -u patrice-monitor-<job>.service`
is where to look for what a run did — though systemd 249 on this server
silently drops the full JSON result line from the journal on longer runs
(only the start/complete/FAILED markers reliably show up). Per-run cost,
duration, and a result summary are always in the `run_log` table instead
(`record_run_metrics.py` writes them independent of what the journal
captured), which is the more reliable place to check.

Deploys are `./scripts/deploy.sh` from a Mac checkout — an idempotent
`rsync` to `/opt/patrice-monitor`, followed by `uv sync` and a systemd
`daemon-reload` on the server. There's no git remote for this repo;
rsync is the whole deploy mechanism.

Mac fallback: `~/Library/LaunchAgents/com.mike.patricemonitor.*.plist`
are configured and ready, but disabled (`launchctl bootout`) — the
server is the sole live system. See
`docs/superpowers/specs/2026-08-16-linux-server-migration-design.md` for
the full design rationale.

**Falling back to the Mac** (only if the server is down/broken and can't
be fixed quickly): stop the server's timers first (`ssh server.smeghead
"systemctl --user disable --now patrice-monitor-urgent.timer
patrice-monitor-digest.timer"`) so there's never a window with both
machines live against the same mailbox. Copy the server's
`patrice_monitor.db` back to the Mac (`scp
server.smeghead:/opt/patrice-monitor/patrice_monitor.db
/Users/mike/src/patrice-email/patrice_monitor.db`) so the Mac isn't
working from a stale dedup watermark. Then re-enable the Mac jobs:
`launchctl bootstrap gui/$(id -u)
~/Library/LaunchAgents/com.mike.patricemonitor.urgentcheck.plist` (and
`.digest.plist`).

`claude -p` runs with `--allowedTools` scoped to `Bash` plus the specific
`mcp__Fastmail-Patrice__*` read tools the agent docs actually call, and
`--disallowedTools Edit,Write,WebFetch,WebSearch,NotebookEdit`. Two things
worth knowing if you change the agent docs: (1) MCP tools are denied by
default in headless mode unless explicitly allowlisted — Bash is not
(this account's settings already skip Bash permission prompts), so a new
MCP tool call in the docs needs a matching addition to `run-agent.sh`'s
`--allowedTools`; (2) the Fastmail-Patrice MCP connector only exposes
read-only tools (search/read/list) — there is no send/delete/update/RSVP
capability on it, which is a real safety boundary, not just a convention.

### Known Fastmail MCP quirks

`search_email`'s relative-date filter only supports day/week/month/year
units (`after:1d`, not `after:90m`) — a bad unit is silently ignored
rather than erroring, which turns a scoped search into an unbounded
full-history scan. If you add a new time-windowed search anywhere, use
day-granularity and lean on `is-processed` dedup rather than trying to get
an exact window from the query string.
