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
lock="$PWD/data/codespaces-demo.lock"
pid=""
# Recovery and startup happen under the same lock. Preserve incomplete attempts.
if flock -n "$lock" true; then
  nohup flock -n "$lock" bash .devcontainer/run-demo.sh >>"$log" 2>&1 </dev/null &
  pid=$!
fi
for _ in $(seq 1 90); do
  if curl --silent --fail http://127.0.0.1:8000/api/v1/health >/dev/null; then
    echo "Dashboard: https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}/ui/"
    echo "For your private demo password: grep 'Demo password:' data/codespaces-demo.log | tail -1"
    echo "Keep port 8000 Private in the Ports tab."
    exit 0
  fi
  if [[ -n "$pid" ]] && ! kill -0 "$pid" 2>/dev/null; then
    echo "Server exited during startup. Inspect data/codespaces-demo.log privately." >&2
    exit 1
  fi
  sleep 1
done
echo "Server did not become ready. Inspect data/codespaces-demo.log privately." >&2
exit 1
