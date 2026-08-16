# Move patrice_monitor to server.smeghead Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move `patrice_monitor`'s scheduled runs from Mac `launchd` to
`server.smeghead` systemd, so it doesn't depend on the Mac being awake.

**Architecture:** Two new deploy-time artifacts (`scripts/deploy.sh`,
`deploy/systemd/*.{service,timer}`) plus small fixes to existing files
(`run-agent.sh`'s logging/PATH, two agent docs' hardcoded working
directory). No changes to classification logic, DB schema, or the CLI.

**Tech Stack:** bash, systemd (user-level units), rsync, uv, sqlite3.

**Spec:** `docs/superpowers/specs/2026-08-16-linux-server-migration-design.md`

## Global Constraints

- No passwordless `sudo` for `ekim` on `server.smeghead` — any step
  needing root is run by Mike interactively, never scripted.
- Claude auth on the server uses the existing subscription
  (`claude setup-token`), not a separate `ANTHROPIC_API_KEY`.
- Install location on the server is `/opt/patrice-email`.
- Process supervision is user-level systemd under `ekim`
  (`~/.config/systemd/user/`) — `loginctl enable-linger ekim` is already
  enabled.
- Deploys are `rsync`, not a git remote — none exists for this repo.
- Hard cutover only — no window where both the Mac and the server are
  live against the same mailbox. The Mac's `launchd` jobs must be
  disabled (Task 5, Step 1) before the server ever processes a real email.
- `logs/*.log` (hand-managed log file) is removed entirely on both
  platforms in favor of each platform's native log store (journald /
  launchd's `StandardOutPath`+`StandardErrorPath`).

---

## Task 1: Fix agent-doc paths and run-agent.sh logging/PATH

**Files:**
- Modify: `docs/agents/urgent-check.md:1-5`
- Modify: `docs/agents/daily-digest.md:1-5`
- Modify: `scripts/run-agent.sh` (whole file)
- Modify: `.gitignore`

**Interfaces:**
- Produces: `run-agent.sh <job-name> <agent-instructions-doc>` — same CLI
  contract as before (unchanged usage, unchanged exit codes, unchanged
  reliance on `record_run_metrics.py` and `patrice_monitor.cli
  record-run`/`check-failures`). The only behavior change is *where*
  output goes (stdout/stderr instead of `logs/$JOB_NAME.log`) and that
  `PATH` now also includes `~/.local/bin`.

- [ ] **Step 1: Remove the hardcoded working directory from urgent-check.md**

```bash
cd /Users/mike/src/patrice-email
```

Edit `docs/agents/urgent-check.md`, replacing:
```
# Urgent Check — Agent Instructions (every 3 hours)

Run this every 3 hours via the Fastmail-Patrice MCP connection. Working
directory: `/Users/mike/src/patrice-email`. Run `patrice_monitor.cli`
commands with `uv run python -m patrice_monitor.cli <subcommand> ...`.
```
with:
```
# Urgent Check — Agent Instructions (every 3 hours)

Run this every 3 hours via the Fastmail-Patrice MCP connection. Your
working directory is already set correctly by whoever invoked you — don't
cd elsewhere. Run `patrice_monitor.cli` commands with
`uv run python -m patrice_monitor.cli <subcommand> ...`.
```

- [ ] **Step 2: Remove the hardcoded working directory from daily-digest.md**

Edit `docs/agents/daily-digest.md`, replacing:
```
# Daily Digest — Agent Instructions

Run this once a day via the Fastmail-Patrice MCP connection. Working
directory: `/Users/mike/src/patrice-email`.

## Steps
```
with:
```
# Daily Digest — Agent Instructions

Run this once a day via the Fastmail-Patrice MCP connection. Your working
directory is already set correctly by whoever invoked you — don't cd
elsewhere.

## Steps
```

- [ ] **Step 3: Verify no hardcoded Mac path remains in the agent docs**

Run: `grep -rn "/Users/mike" docs/agents/`
Expected: no output (empty match).

- [ ] **Step 4: Rewrite run-agent.sh to log via stdout/stderr and find claude on server.smeghead**

Replace the full contents of `scripts/run-agent.sh` with:

```bash
#!/usr/bin/env bash
# Portable runner for a patrice_monitor scheduled agent.
#
# Invoked identically by launchd (macOS) and systemd (server.smeghead) —
# all the platform-specific scheduling glue stays out of this file. Status
# lines and the captured run output go to stdout/stderr, which each
# platform's own supervisor captures natively: launchd via the plist's
# StandardOutPath/StandardErrorPath, systemd via the journal (with
# rotation, unlike a hand-managed file).
#
# Usage: run-agent.sh <job-name> <agent-instructions-doc>
#   job-name: short identifier used for logging and the failure-tracking
#             "job" column (must match what docs/agents/<doc> itself
#             passes to `record-run --job` and `check-failures --job`,
#             e.g. "urgent" or "digest")
#   agent-instructions-doc: path (relative to repo root) to the markdown
#             file the agent should read and follow, e.g.
#             docs/agents/urgent-check.md

set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "Usage: $0 <job-name> <agent-instructions-doc>" >&2
  exit 64
fi

JOB_NAME="$1"
AGENT_DOC="$2"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# launchd (and a systemd service without an explicit Environment=PATH=)
# does not source shell rc files, so make sure uv/claude/curl are found
# on both macOS (Homebrew) and server.smeghead (claude installed under
# ~/.local/bin).
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if [ ! -f .env ]; then
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) ${JOB_NAME}: .env not found in ${REPO_ROOT}, aborting" >&2
  exit 1
fi
set -a
# shellcheck disable=SC1091
source .env
set +a

echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) starting ${JOB_NAME} (${AGENT_DOC}) ==="

# Captured to a temp file (rather than streamed straight to stdout) so
# the JSON result blob for *this* run can be parsed back out afterward
# without hunting for it inside everything else this run printed.
RUN_OUTPUT="$(mktemp)"
trap 'rm -f "$RUN_OUTPUT"' EXIT

set +e
claude -p "Read and follow the instructions in ${AGENT_DOC} exactly, from start to finish. Your working directory is already ${REPO_ROOT} — do not cd elsewhere." \
  --model claude-sonnet-5 \
  --output-format json \
  --allowedTools Bash,mcp__Fastmail-Patrice__search_email,mcp__Fastmail-Patrice__read_email,mcp__Fastmail-Patrice__search_events \
  --disallowedTools Edit,Write,WebFetch,WebSearch,NotebookEdit \
  >"$RUN_OUTPUT" 2>&1
CLAUDE_EXIT=$?
set -e

cat "$RUN_OUTPUT"

# Best-effort: attach cost/duration/turns/permission-denials/etc to the
# run_log row the agent's own record-run call already inserted. Never
# fails the script — a run whose JSON result blob is missing or
# malformed (e.g. claude crashed before printing it) just skips this.
uv run python "$REPO_ROOT/scripts/record_run_metrics.py" "$JOB_NAME" "$RUN_OUTPUT" || true

if [ "$CLAUDE_EXIT" -ne 0 ]; then
  echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) ${JOB_NAME} FAILED — claude exited ${CLAUDE_EXIT} before it could self-report ===" >&2
  # The agent instructions normally call `record-run`/`check-failures`
  # themselves as their last steps. If claude itself crashed (bad
  # network, auth issue, etc.) it never got that far, so record the
  # failure here as a fallback and still run the 3-strikes check.
  uv run python -m patrice_monitor.cli record-run --job "$JOB_NAME" --status failure \
    --error "claude -p exited ${CLAUDE_EXIT}" || true
  uv run python -m patrice_monitor.cli check-failures --job "$JOB_NAME" --threshold 3 || true
  exit "$CLAUDE_EXIT"
fi

echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) ${JOB_NAME} completed ==="
```

- [ ] **Step 5: Syntax-check the script**

Run: `bash -n scripts/run-agent.sh`
Expected: no output, exit 0.

- [ ] **Step 6: Remove the logs/ gitignore entry**

Edit `.gitignore`, removing the `logs/` line (the other six lines stay
unchanged).

- [ ] **Step 7: Delete the now-orphaned local logs directory**

Run: `rm -rf logs/`
Expected: directory removed; nothing else in the repo references it
(confirm with `grep -rn "logs/" --include='*.sh' --include='*.py' .` —
expected: no output).

- [ ] **Step 8: Real end-to-end verification on the Mac**

Run: `./scripts/run-agent.sh urgent docs/agents/urgent-check.md`

This is a genuine invocation of the live urgent-check job — the same
thing launchd has been running every 3 hours. Expected: prints a
`=== ... starting urgent ...` line, then the agent's own output, then
`=== ... urgent completed ===`, exits 0. No `logs/` directory gets
recreated. Confirm the DB recorded it:

Run: `sqlite3 patrice_monitor.db "SELECT job, status, run_at, cost_usd FROM run_log ORDER BY id DESC LIMIT 1;"`
Expected: a row with `job=urgent`, `status=success`, a recent `run_at`,
and a non-null `cost_usd`.

- [ ] **Step 9: Commit**

```bash
git add docs/agents/urgent-check.md docs/agents/daily-digest.md \
        scripts/run-agent.sh .gitignore
git rm -r --cached logs 2>/dev/null || true
git commit -m "Drop hand-rolled log file; fix agent-doc hardcoded working directory"
```

---

## Task 2: Add scripts/deploy.sh

**Files:**
- Create: `scripts/deploy.sh`

**Interfaces:**
- Produces: `./scripts/deploy.sh` — no arguments, run from the repo root
  on the Mac. Idempotent; syncs the working tree to
  `server.smeghead:/opt/patrice-email/` and rebuilds the server's
  `.venv`. Depends on `/opt/patrice-email` already existing and being
  owned by `ekim` (created in Task 4) — running it before that will fail
  with an rsync permission error, which is expected until Task 4 is done.

- [ ] **Step 1: Write the deploy script**

```bash
#!/usr/bin/env bash
# Deploys the current working tree to server.smeghead and rebuilds its
# virtualenv. Safe to re-run any time — this is the same command used for
# the initial move (Task 5) and for every deploy after that.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REMOTE_HOST="server.smeghead"
REMOTE_DIR="/opt/patrice-email"

rsync -avz --delete \
  --exclude .venv \
  --exclude .git \
  --exclude __pycache__ \
  --exclude .pytest_cache \
  --exclude '*.db' \
  "$REPO_ROOT/" "$REMOTE_HOST:$REMOTE_DIR/"

ssh "$REMOTE_HOST" "cd $REMOTE_DIR && uv sync"
```

- [ ] **Step 2: Make it executable**

Run: `chmod +x scripts/deploy.sh`

- [ ] **Step 3: Syntax-check the script**

Run: `bash -n scripts/deploy.sh`
Expected: no output, exit 0.

- [ ] **Step 4: Commit**

(Full end-to-end verification of this script happens in Task 5, Step 3,
once `/opt/patrice-email` exists — don't run it for real yet.)

```bash
git add scripts/deploy.sh
git commit -m "Add scripts/deploy.sh for rsync-based deploys to server.smeghead"
```

---

## Task 3: Add systemd unit files

**Files:**
- Create: `deploy/systemd/patrice-monitor-urgent.service`
- Create: `deploy/systemd/patrice-monitor-urgent.timer`
- Create: `deploy/systemd/patrice-monitor-digest.service`
- Create: `deploy/systemd/patrice-monitor-digest.timer`

**Interfaces:**
- Produces: four unit files, installed to `~/.config/systemd/user/` on
  the server in Task 5, Step 8. `ExecStart` in both `.service` files
  hardcodes `/opt/patrice-email` (systemd units don't inherit a shell
  `cwd` the way launchd inherits its plist context, so this must be an
  absolute path, matching the Global Constraints' install location).

- [ ] **Step 1: Write the urgent-check service unit**

```ini
[Unit]
Description=Patrice email monitor - urgent check

[Service]
Type=oneshot
WorkingDirectory=/opt/patrice-email
ExecStart=/opt/patrice-email/scripts/run-agent.sh urgent docs/agents/urgent-check.md
```

Save as `deploy/systemd/patrice-monitor-urgent.service`.

- [ ] **Step 2: Write the urgent-check timer unit**

```ini
[Unit]
Description=Run patrice-monitor-urgent every 3 hours

[Timer]
OnCalendar=00/3:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

Save as `deploy/systemd/patrice-monitor-urgent.timer`.

- [ ] **Step 3: Write the digest service unit**

```ini
[Unit]
Description=Patrice email monitor - daily digest

[Service]
Type=oneshot
WorkingDirectory=/opt/patrice-email
ExecStart=/opt/patrice-email/scripts/run-agent.sh digest docs/agents/daily-digest.md
```

Save as `deploy/systemd/patrice-monitor-digest.service`.

- [ ] **Step 4: Write the digest timer unit**

```ini
[Unit]
Description=Run patrice-monitor-digest daily at 7am

[Timer]
OnCalendar=*-*-* 07:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

Save as `deploy/systemd/patrice-monitor-digest.timer`.

- [ ] **Step 5: Verify unit syntax against the server's real systemd**

`server.smeghead` has systemd; macOS doesn't, so this is the only place
these can actually be validated. This only checks syntax — it does not
install or enable anything.

```bash
scp deploy/systemd/*.service deploy/systemd/*.timer server.smeghead:/tmp/
ssh server.smeghead "systemd-analyze --user verify /tmp/patrice-monitor-urgent.service /tmp/patrice-monitor-urgent.timer /tmp/patrice-monitor-digest.service /tmp/patrice-monitor-digest.timer; rm -f /tmp/patrice-monitor-*.service /tmp/patrice-monitor-*.timer"
```

Expected: no fatal syntax errors. A warning about `run-agent.sh` not
being executable yet (since `/opt/patrice-email` doesn't exist until
Task 4/5) is expected and fine at this stage — only genuine `.ini`
syntax errors are a real problem here.

- [ ] **Step 6: Commit**

```bash
git add deploy/systemd/
git commit -m "Add systemd unit files for server.smeghead"
```

---

## Task 4: Bootstrap server.smeghead (dependencies + auth)

No live-mailbox risk in this task — nothing here touches the Mac's
running jobs or Patrice's inbox. Fully reversible.

**Files:** none (server-side setup only)

- [ ] **Step 1: Check whether uv is already installed on the server**

Run: `ssh server.smeghead "bash -lc 'uv --version'"`
If this prints a version, skip to Step 3. If it errors with "command not
found", continue to Step 2.

- [ ] **Step 2: Install uv (no sudo required)**

Run: `ssh server.smeghead "curl -LsSf https://astral.sh/uv/install.sh | sh"`
Expected: install completes and reports where `uv` was placed
(typically `~/.local/bin/uv`).

- [ ] **Step 3: Verify uv is on PATH in a login shell**

Run: `ssh server.smeghead "bash -lc 'uv --version'"`
Expected: a version string, no "command not found".

- [ ] **Step 4 (Mike, interactive — needs sudo password): create /opt/patrice-email**

Tell Mike to run this himself (I cannot supply his sudo password):

```bash
ssh server.smeghead
sudo mkdir -p /opt/patrice-email
sudo chown ekim:ekim /opt/patrice-email
exit
```

- [ ] **Step 5: Verify ownership**

Run: `ssh server.smeghead "ls -ld /opt/patrice-email"`
Expected: owner and group both `ekim`.

- [ ] **Step 6 (Mike, interactive — needs his Anthropic account): set up a long-lived Claude auth token**

Tell Mike to run this himself, since it requires his own Anthropic
account/browser:

```bash
ssh server.smeghead
~/.local/bin/claude setup-token
# Follow the printed instructions (this is built specifically for
# headless/server setups tied to an existing Claude subscription — it
# should not require ANTHROPIC_API_KEY or any manual env var).
exit
```

- [ ] **Step 7: Verify Claude auth works**

Run: `ssh server.smeghead "~/.local/bin/claude -p 'Reply with exactly the word OK and nothing else.' --output-format json"`
Expected: the JSON result's `"result"` field is `"OK"` (or very close to
it), `"is_error": false`, and no authentication-error text. This is a
trivial real API call — negligible cost, confirms the token works before
relying on it for anything scheduled.

---

## Task 5: Cutover

This is the sequenced, point-of-no-return task. Steps 1–2 must happen in
order and before Step 3 starts writing real data on the server — that
ordering is what prevents the Mac and server from ever being live
against the same mailbox at once (see Global Constraints).

**Files:** none (deployment + operational steps)

- [ ] **Step 1: Disable the Mac launchd jobs**

```bash
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.mike.patricemonitor.urgentcheck.plist
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.mike.patricemonitor.digest.plist
```

Verify: `launchctl list | grep patricemonitor`
Expected: no output — both jobs are unloaded. (Files stay in
`~/Library/LaunchAgents/`, untouched, per the spec's Mac-cleanup
decision.)

- [ ] **Step 2: Copy the database to the server**

```bash
scp /Users/mike/src/patrice-email/patrice_monitor.db server.smeghead:/opt/patrice-email/patrice_monitor.db
```

Verify row counts match on both sides:

```bash
sqlite3 /Users/mike/src/patrice-email/patrice_monitor.db "SELECT COUNT(*) FROM flagged_items;"
ssh server.smeghead "sqlite3 /opt/patrice-email/patrice_monitor.db 'SELECT COUNT(*) FROM flagged_items;'"
```

Expected: identical counts.

- [ ] **Step 3: Deploy the code**

```bash
cd /Users/mike/src/patrice-email
./scripts/deploy.sh
```

Verify:

```bash
ssh server.smeghead "ls /opt/patrice-email/patrice_monitor/cli.py /opt/patrice-email/scripts/run-agent.sh /opt/patrice-email/deploy/systemd/patrice-monitor-urgent.service"
```

Expected: all three paths listed, no "No such file" errors.

- [ ] **Step 4: Run the offline test suite on the server**

```bash
ssh server.smeghead "cd /opt/patrice-email && uv run pytest"
```

Expected: same pass count as running `uv run pytest` locally on the Mac
— confirms the Python side works on Linux before trusting it with
anything live.

- [ ] **Step 5 (Mike, interactive — needs his Fastmail login): register and authorize the Fastmail-Patrice MCP connector**

The server has never made an MCP call before, so this connector needs
its own registration and OAuth consent — it doesn't come from the Mac's
config (that's per-user local scope tied to the Mac's exact filesystem
path, not something that transfers). Tell Mike to run:

```bash
ssh server.smeghead
cd /opt/patrice-email
~/.local/bin/claude mcp add --transport http Fastmail-Patrice https://api.fastmail.com/mcp --scope local
~/.local/bin/claude mcp list
```

If `claude mcp list` shows `Fastmail-Patrice` as needing authorization,
start an interactive session (`~/.local/bin/claude`, no `-p`) and ask it
to use the Fastmail-Patrice `search_email` tool once — that's what
triggers the OAuth consent flow. If it prints a callback URL that
requires a locally-reachable redirect (common for HTTP MCP servers) and
the SSH session is otherwise headless, open a second terminal with:

```bash
ssh -L 8765:localhost:8765 server.smeghead
```

then redo the `claude mcp add` above with `--callback-port 8765` added,
so the OAuth redirect tunnels back through that SSH connection to a
browser on the Mac.

- [ ] **Step 6: Verify the MCP connector is authorized**

Run: `ssh server.smeghead "cd /opt/patrice-email && ~/.local/bin/claude mcp list"`
Expected: `Fastmail-Patrice` shown as connected/healthy, not "⏸ Pending
approval".

- [ ] **Step 7: Manually run the urgent-check job on the server**

```bash
ssh server.smeghead "cd /opt/patrice-email && ./scripts/run-agent.sh urgent docs/agents/urgent-check.md"
```

Expected: prints the same `=== ... starting urgent ===` /
`=== ... urgent completed ===` markers seen in Task 1 Step 8, exit 0. A
real ntfy push may fire if anything's actually flagged — expected and
fine, since the Mac is inert per Step 1. Verify the DB recorded it:

```bash
ssh server.smeghead "cd /opt/patrice-email && sqlite3 patrice_monitor.db \"SELECT job, status, run_at FROM run_log ORDER BY id DESC LIMIT 1;\""
```

Expected: `job=urgent`, `status=success`.

- [ ] **Step 8: Manually run the digest job on the server**

```bash
ssh server.smeghead "cd /opt/patrice-email && ./scripts/run-agent.sh digest docs/agents/daily-digest.md"
```

Expected: same success pattern as Step 7, `job=digest` in the DB, and a
real ntfy digest notification arrives (check Mike's phone).

- [ ] **Step 9: Install the systemd unit files**

```bash
ssh server.smeghead "mkdir -p ~/.config/systemd/user && cp /opt/patrice-email/deploy/systemd/*.service /opt/patrice-email/deploy/systemd/*.timer ~/.config/systemd/user/ && systemctl --user daemon-reload"
```

Verify: `ssh server.smeghead "systemctl --user list-unit-files | grep patrice-monitor"`
Expected: all four unit files listed.

- [ ] **Step 10: Enable and start the timers**

```bash
ssh server.smeghead "systemctl --user enable --now patrice-monitor-urgent.timer patrice-monitor-digest.timer"
```

Verify: `ssh server.smeghead "systemctl --user list-timers --all | grep patrice-monitor"`
Expected: both timers listed with a populated `NEXT` firing time.

- [ ] **Step 11: Confirm the systemd-invoked path works, not just the manual one**

Steps 7–8 ran the script directly over SSH, which isn't quite the same
environment systemd gives it (no login-shell context at all). Trigger
one job through systemd itself to validate `ExecStart`/`WorkingDirectory`
and the script's own `PATH` export are sufficient:

```bash
ssh server.smeghead "systemctl --user start patrice-monitor-urgent.service"
ssh server.smeghead "journalctl --user -u patrice-monitor-urgent.service -n 50 --no-pager"
```

Expected: the journal shows the same `starting`/`completed` markers,
with no `PATH`-related "command not found" errors.

---

## Task 6: Update CLAUDE.md and wrap up

**Files:**
- Modify: `CLAUDE.md:37` (the "Manually trigger a full agent run" line)
- Modify: `CLAUDE.md:103-123` (the "Deployment model" section)

- [ ] **Step 1: Update the manual-trigger note**

Edit `CLAUDE.md`, replacing:
```
Manually trigger a full agent run (same thing launchd runs on schedule):
```
with:
```
Manually trigger a full agent run (same thing the scheduled systemd timers run on server.smeghead):
```

- [ ] **Step 2: Rewrite the Deployment model section**

Edit `CLAUDE.md`, replacing the entire section from `### Deployment
model` through the end of that section (currently lines 103–123) with:

```markdown
### Deployment model

Runs on `server.smeghead` (Mike's home Linux server), at
`/opt/patrice-email`, under two user-level systemd timers as `ekim`:
`patrice-monitor-urgent.timer` (every 3 hours) and
`patrice-monitor-digest.timer` (daily at 7am). Unit files live in
`deploy/systemd/` in this repo and are installed to
`~/.config/systemd/user/` on the server; `loginctl enable-linger ekim` is
what lets them run without an active login session. Both invoke
`scripts/run-agent.sh`, the same script that ran on Mike's Mac before
this moved — it's deliberately platform-agnostic (sources `.env`, invokes
headless `claude -p`) so the same script works under either supervisor.
Status output goes to stdout/stderr rather than a hand-managed log file,
so `journalctl --user -u patrice-monitor-<job>.service` is where to look
for what a run actually did.

Deploys are `./scripts/deploy.sh` from a Mac checkout — an idempotent
`rsync` to `/opt/patrice-email` followed by `uv sync` on the server.
There's no git remote for this repo; rsync is the whole deploy mechanism.

The Mac's `launchd` jobs
(`~/Library/LaunchAgents/com.mike.patricemonitor.*.plist`) are disabled
(`launchctl bootout`) but left in place as an inert fallback — see
`docs/superpowers/specs/2026-08-16-linux-server-migration-design.md` for
the migration rationale and cutover sequence.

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
```

- [ ] **Step 3: Commit**

```bash
git add CLAUDE.md
git commit -m "Document server.smeghead as the live deployment in CLAUDE.md"
```

- [ ] **Step 4: Note the monitoring window to Mike**

This isn't a scripted step — just a reminder for whoever runs this plan
to tell Mike: watch `journalctl --user -u patrice-monitor-urgent.service`
and `-digest.service` on `server.smeghead` over the next day or two to
confirm the 3-hour and 7am firings both happen on schedule and stay
clean, per the spec's cutover Step 8.
