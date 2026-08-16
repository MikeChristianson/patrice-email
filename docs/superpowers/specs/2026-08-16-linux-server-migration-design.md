# Move patrice_monitor to server.smeghead — Design

## Purpose

`patrice_monitor` currently runs on Mike's Mac via two `launchd` jobs. This
moves it to `server.smeghead` (Mike's home Linux server, already running
Home Assistant), running under systemd instead, so it doesn't depend on the
Mac being awake and logged in. `scripts/run-agent.sh` was written
platform-agnostic from the start specifically for this move (see its header
comment and `CLAUDE.md`'s "Deployment model" section) — this design is
mostly plumbing, not a rethink of the system.

## Server facts (established during brainstorming, not assumptions)

- `server.smeghead`: Ubuntu 22.04, systemd 249, timezone `America/Phoenix`
  (matches Mike's Mac — no offset math needed for the 7am digest or the
  3-hour urgent-check cadence).
- Reachable as `ekim@server.smeghead` (SSH config pins the IP directly, no
  DNS dependency).
- `claude` CLI is already installed (`~/.local/bin/claude`, v2.1.221), but
  not on `PATH` in a non-interactive SSH session — `run-agent.sh`'s existing
  explicit `PATH` export needs `~/.local/bin` added alongside the
  Homebrew paths it already has for the Mac.
- `node`, `npm`, `uv` were not found in a non-interactive check; bootstrap
  installs them only if actually missing (idempotent either way, since the
  non-interactive PATH check already gave one false negative for `claude`).
- No passwordless `sudo` for `ekim` — anything needing root happens once,
  interactively, with Mike at the keyboard.
- `loginctl enable-linger ekim` succeeds without `sudo` (self-service) and
  has already been run — user-level systemd units will survive logout/reboot.
- No git remote exists for this repo today (local-only on the Mac).
- Claude Code's own login lives in the macOS Keychain; the `Fastmail-Patrice`
  MCP connector is a remote HTTP MCP server (`https://api.fastmail.com/mcp`)
  authenticated via OAuth. Neither transfers by copying a file — the server
  needs its own one-time interactive logins for both, regardless of which
  auth approach is used.

## Decisions

- **Claude auth**: server uses the same Claude subscription login as Mike's
  interactive sessions (`claude login`, one-time, interactive), not a
  separate `ANTHROPIC_API_KEY`. No new billing relationship; usage there
  shares Mike's existing plan limits.
- **Code transfer**: `rsync` from the Mac, not a git remote. The repo has no
  remote today and Mike doesn't need push/pull history on the server side —
  a single idempotent `rsync` command serves both the initial move and every
  future deploy.
- **Install location**: `/opt/patrice-email`, matching how Home Assistant is
  already laid out on this box (`/opt/home-assistant`), rather than a
  per-user home-directory checkout. Requires one one-time `sudo mkdir -p
  /opt/patrice-email && sudo chown ekim:ekim /opt/patrice-email` during
  bootstrap (done in the same sudo-requiring session as the `apt` installs,
  so no extra cost).
- **Process supervision**: user-level systemd units under `ekim`
  (`~/.config/systemd/user/`), not root-owned system units. Matches how it
  runs today (a normal user's account, not root), and linger already makes
  it survive logout/reboot without needing root for install or updates.
- **Timer semantics**: idiomatic systemd (`OnCalendar` + `Persistent=true`),
  not an attempt to reproduce launchd's exact `StartInterval` semantics.
  `Persistent=true` is a small deliberate improvement over today: a missed
  firing (server rebooted, was down) catches up immediately instead of
  silently waiting for the next scheduled mark.
- **Logging**: drop the hand-rolled `logs/*.log` file entirely, on both
  platforms. `run-agent.sh` currently redirects every status line straight
  to a manually-managed file via `>>`, which means it never writes to its
  own stdout/stderr — so on the Mac, launchd's `StandardOutPath`/
  `StandardErrorPath` are already dead weight, and on the server, journald
  would capture almost nothing if that behavior were left as-is. Changing
  `run-agent.sh` to write status lines to stdout/stderr instead lets each
  platform's native log store do the job it's already there for:
  journald on the server (with automatic rotation — `logs/*.log` had none,
  a latent unbounded-growth issue since day one), launchd's existing
  `StandardOutPath`/`StandardErrorPath` on the Mac. `record_run_metrics.py`
  is unaffected — it already reads the `claude -p` JSON output from its own
  temp-file capture, independent of the log file.
- **DB migration**: the existing `patrice_monitor.db` (dedup watermark +
  `flagged_items` audit trail) moves to the server via one-time `scp`, not
  ongoing sync. Preserves history and avoids the first server run re-flagging
  everything it has no memory of.
- **Cutover style**: hard cutover, not a parallel validation period. Running
  both machines against the same mailbox with independently-diverging DBs
  would double-fire real ntfy alerts — there is no way to "validate in
  parallel" without either suppressing one side's notifications (new code,
  rejected as scope creep for a deployment task) or accepting that risk. The
  sequencing below guarantees the Mac is inert before the server ever
  processes anything for real.
- **Mac cleanup**: `launchctl bootout` both jobs early in the cutover
  (step 2 below), before the server ever touches the mailbox for real —
  not after the server is confirmed working. Doing it early is what
  guarantees there's no window where both machines are live against the
  same inbox; waiting until "confirmed working" would reopen exactly the
  double-alert risk this decision exists to avoid. Plists and the repo
  checkout stay in place, unused — cheap to revert if the server has
  problems, cheap to delete later once trusted.

## New/changed files

- `docs/agents/urgent-check.md` + `daily-digest.md` (changed) — drop the
  hardcoded `Working directory: /Users/mike/src/patrice-email` line from
  each. `run-agent.sh` already tells `claude -p` its working directory
  dynamically (`Your working directory is already ${REPO_ROOT}`); the
  hardcoded line in the docs is redundant on the Mac and actively wrong
  once the working directory is `/opt/patrice-email` on the server.
- `scripts/deploy.sh` (new) — `rsync`s the repo to
  `server.smeghead:/opt/patrice-email/` (excludes `.venv/`, `.git/`,
  `__pycache__/`, `.pytest_cache/`, `*.db`; includes `.env`, since its
  values aren't machine-specific), then `ssh`es over to run `uv sync`.
  Idempotent — same command for the initial move and every future deploy.
- `deploy/systemd/patrice-monitor-urgent.service` + `.timer` (new) —
  `Type=oneshot`, `WorkingDirectory=/opt/patrice-email`,
  `ExecStart=/opt/patrice-email/scripts/run-agent.sh urgent
  docs/agents/urgent-check.md`. Timer: `OnCalendar=00/3:00:00`,
  `Persistent=true`.
- `deploy/systemd/patrice-monitor-digest.service` + `.timer` (new) — same
  shape, `ExecStart=... digest docs/agents/daily-digest.md`. Timer:
  `OnCalendar=*-*-* 07:00:00`, `Persistent=true`.
- `scripts/run-agent.sh` (changed) — status/marker lines that currently
  `>>` into a hand-managed `logs/$JOB_NAME.log` instead go to stdout/stderr;
  the `LOG_DIR`/`LOG_FILE` plumbing is removed. `PATH` export gains
  `~/.local/bin`. `RUN_OUTPUT` temp-file capture (feeding
  `record_run_metrics.py`) is unchanged.
- `~/Library/LaunchAgents/com.mike.patricemonitor.*.plist` (changed) —
  `StandardOutPath`/`StandardErrorPath` stay as-is; they'll now actually
  contain the run-agent.sh output instead of being empty.
- `logs/` directory + its `.gitignore` entry — removed. Nothing writes there
  on either platform anymore.
- `CLAUDE.md` — "Deployment model" section updated to describe the server
  as the live deployment, Mac as dormant fallback, and to document the
  journald/launchd-native logging approach in place of the old `logs/*.log`
  description.

## Cutover sequence

1. Bootstrap the server: install `node`/`npm`/`uv` only if missing, create
   and `chown` `/opt/patrice-email`, `claude login`, complete the
   Fastmail-Patrice MCP OAuth login. All safe to do anytime — nothing is
   live yet.
2. `launchctl bootout` both Mac jobs. Mac stops touching its `.db` from
   this point on.
3. `scp` the current `patrice_monitor.db` to the server.
4. `./scripts/deploy.sh` to push the code (includes the `run-agent.sh` and
   `.env` changes).
5. On the server: `uv sync`, then `uv run pytest` — confirms the existing
   offline suite passes on Linux before trusting it with anything live.
6. Manually run each job once (`./scripts/run-agent.sh urgent
   docs/agents/urgent-check.md`, same for `digest`). Check
   `journalctl --user -u patrice-monitor-<job>.service` for a clean exit,
   then confirm the run behaved correctly (any real ntfy pushes that fire
   are expected and fine — the Mac is already inert per step 2).
7. Install the systemd units, `systemctl --user enable --now` both timers.
8. Watch the first day or two of real scheduled firings: `systemctl --user
   list-timers` / `journalctl --user -u patrice-monitor-urgent.timer` for
   schedule adherence, `journalctl --user -u patrice-monitor-<job>.service`
   for content.

## Out of scope

- A `--dry-run` / notification-suppression mode for parallel validation —
  rejected in favor of hard cutover (see Decisions).
- A git remote / push-to-deploy workflow — rejected in favor of `rsync` per
  Mike's stated preference ("just move everything over").
- Root-owned system-level systemd units — rejected in favor of user-level
  with linger.
- Any change to the classification logic in `docs/agents/*.md` — this is a
  pure infrastructure move, not a behavior change.
