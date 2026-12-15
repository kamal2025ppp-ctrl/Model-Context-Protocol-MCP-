#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${CODESPACES:-}" != true ]]; then
  echo "Codespaces only." >&2
  exit 1
fi
# Match only the isolated launcher process started by run-demo.sh.
pkill -TERM -f '^\.venv/bin/python -m app\.demo --directory data/demo-codespaces --port 8000 --codespaces( --resume)?$' || true
flock -w 30 "$PWD/data/codespaces-demo.lock" true
bash .devcontainer/start.sh
