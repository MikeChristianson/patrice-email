#!/usr/bin/env bash
# Deploys the current working tree to server.smeghead and rebuilds its
# virtualenv. Safe to re-run any time — this is the same command used for
# the initial move (Task 5) and for every deploy after that.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REMOTE_HOST="server.smeghead"
REMOTE_DIR="/opt/patrice-monitor"

if [ ! -f "$REPO_ROOT/.env" ]; then
  echo "refusing to deploy: no .env in $REPO_ROOT — rsync --delete would remove the server's" >&2
  exit 1
fi

rsync -avz --delete \
  --exclude .venv \
  --exclude .git \
  --exclude __pycache__ \
  --exclude .pytest_cache \
  --exclude '*.db' \
  --exclude .claude \
  --exclude .superpowers \
  --exclude logs \
  "$REPO_ROOT/" "$REMOTE_HOST:$REMOTE_DIR/"

ssh "$REMOTE_HOST" "export PATH=\"\$HOME/.local/bin:\$PATH\" && cd \"$REMOTE_DIR\" && uv sync"

ssh "$REMOTE_HOST" "mkdir -p ~/.config/systemd/user && cp \"$REMOTE_DIR\"/deploy/systemd/*.service \"$REMOTE_DIR\"/deploy/systemd/*.timer ~/.config/systemd/user/ && systemctl --user daemon-reload"

ssh "$REMOTE_HOST" "chmod 600 \"$REMOTE_DIR/.env\""
