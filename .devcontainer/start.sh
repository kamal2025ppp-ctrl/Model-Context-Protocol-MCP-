#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
if [[ "${CODESPACES:-}" != true ]]; then
  echo "This launcher is for GitHub Codespaces only." >&2
  exit 1
fi
mkdir -p data
export MCP_SENTINEL_OPA_EXECUTABLE="$PWD/.tools/opa"
if [[ ! -x "$MCP_SENTINEL_OPA_EXECUTABLE" || ! -x .venv/bin/python || ! -f frontend/dist/index.html ]]; then
  echo "Run bash .devcontainer/setup.sh first." >&2
  exit 1
fi
log="$PWD/data/codespaces-demo.log"
touch "$log"
chmod 600 "$log"
# Hold a lock for the whole server lifetime: reopening a Codespace must not
# start a second writer, reset its database or change the port's visibility.
if flock -n "$PWD/data/codespaces-demo.lock" true; then
  args=(--directory data/demo-codespaces --port 8000 --codespaces)
  if [[ -f data/demo-codespaces/.sentinel-demo.json ]]; then
    args+=(--resume)
  fi
  nohup flock -n "$PWD/data/codespaces-demo.lock" \
    .venv/bin/python -m app.demo "${args[@]}" >>"$log" 2>&1 </dev/null &
fi
for _ in $(seq 1 90); do
  if curl --silent --fail http://127.0.0.1:8000/api/v1/health >/dev/null; then
    echo "Dashboard: https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}/ui/"
    echo "For your private demo password: grep 'Demo password:' data/codespaces-demo.log | tail -1"
    echo "Keep port 8000 Private in the Ports tab."
    exit 0
  fi
  sleep 1
done
echo "Server did not become ready. Inspect data/codespaces-demo.log privately." >&2
exit 1
