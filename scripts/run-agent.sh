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
