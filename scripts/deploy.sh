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

ssh "$REMOTE_HOST" "export PATH=\"\$HOME/.local/bin:\$PATH\" && cd $REMOTE_DIR && uv sync"
