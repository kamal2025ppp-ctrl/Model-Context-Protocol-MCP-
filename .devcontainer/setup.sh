#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p .tools
# Pin the release binary and verify the SHA-256 digest from the release metadata.
if [[ "$(uname -m)" != x86_64 ]]; then
  echo "Choose an x86-64 Codespaces machine." >&2
  exit 1
fi
opa_path="$PWD/.tools/opa"
digest="5a3fe2aee94c370a5cdf59acca2101e2a48ae17d2cf911d45f0af6cdd3fe4e6a"
if ! echo "$digest  $opa_path" | sha256sum --check --status; then
  curl --fail --location --retry 3 --proto '=https' \
    https://github.com/open-policy-agent/opa/releases/download/v1.23.0/opa_linux_amd64_static \
    --output "$opa_path.tmp"
  echo "$digest  $opa_path.tmp" | sha256sum --check
  chmod 700 "$opa_path.tmp"
  mv "$opa_path.tmp" "$opa_path"
fi
"$opa_path" version
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend install --no-audit --no-fund
npm --prefix frontend run build
echo "MCP Sentinel dependencies and dashboard are ready."
