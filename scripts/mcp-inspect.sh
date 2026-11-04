#!/usr/bin/env bash
# Open the MCP Inspector on the hello server (Story 2.1.4).
# Needs Node 22.19 or newer. Loads nvm itself when node is not on PATH.
# The Inspector prints a session URL with a token: do not share it.
set -o pipefail
cd "$(dirname "$0")/.."

if ! command -v node >/dev/null 2>&1 && [ -s "$HOME/.nvm/nvm.sh" ]; then
  # shellcheck disable=SC1091
  . "$HOME/.nvm/nvm.sh"
fi
if ! command -v node >/dev/null 2>&1 || ! command -v npx >/dev/null 2>&1; then
  echo "Error: node/npx not found. Install Node 22.19 or newer (for example: nvm install 24)." >&2
  exit 2
fi

version=$(node --version)
IFS=. read -r major minor _ <<<"${version#v}"
if [ "$major" -lt 22 ] || { [ "$major" -eq 22 ] && [ "$minor" -lt 19 ]; }; then
  echo "Error: Node $version is too old; the MCP Inspector needs 22.19 or newer." >&2
  exit 2
fi
command -v mcp >/dev/null 2>&1 || {
  echo "Error: the mcp command is not on PATH. Activate the host venv first (make venv)." >&2
  exit 2
}
echo "Node $version: starting the Inspector on labs/mcp_hello_server.py (Ctrl+C stops it)" >&2
exec mcp dev labs/mcp_hello_server.py
