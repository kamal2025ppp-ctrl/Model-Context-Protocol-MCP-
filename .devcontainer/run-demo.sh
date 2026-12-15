#!/usr/bin/env bash
# Called only under the startup lock by start.sh.
set -euo pipefail
umask 077
directory=data/demo-codespaces
args=(--directory "$directory" --port 8000 --codespaces)
if [[ -f "$directory/.sentinel-demo.json" ]]; then
  args+=(--resume)
elif [[ -e "$directory" ]]; then
  # A previous initialization failed; keep all its files for inspection.
  archived="data/demo-codespaces-incomplete-$(date -u +%Y%m%dT%H%M%S)-$$"
  mv -T -- "$directory" "$archived"
  echo "Preserved incomplete demo at $archived"
fi
exec .venv/bin/python -m app.demo "${args[@]}"
