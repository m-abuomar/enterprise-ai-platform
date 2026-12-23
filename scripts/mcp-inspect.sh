#!/usr/bin/env bash
# Open the MCP Inspector (web UI) on one of the project's MCP servers.
# Usage: scripts/mcp-inspect.sh [hello|eai] [inspector options...]
#   hello (default): labs/mcp/hello/mcp_hello_server.py through `mcp dev` (Story 2.1.4). No options.
#   eai: the real server, `python -m eai.mcp.server` in the app container, through npx
#        (Story 2.2.7). Options go to the Inspector before the server command.
# Needs Node 22.19 or newer. Loads nvm itself when node is not on PATH.
# The Inspector prints a session URL with a token: do not share it.
set -o pipefail
cd "$(dirname "$0")/.."

server="${1:-hello}"
if [ $# -gt 0 ]; then shift; fi
case "$server" in
  hello | eai) ;;
  *)
    echo "Error: unknown server '$server' (use hello or eai)." >&2
    exit 2
    ;;
esac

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

if [ "$server" = "hello" ]; then
  if [ $# -gt 0 ]; then
    echo "Error: the hello server takes no Inspector options (got: $*)." >&2
    exit 2
  fi
  command -v mcp >/dev/null 2>&1 || {
    echo "Error: the mcp command is not on PATH. Activate the host venv first (make venv)." >&2
    exit 2
  }
  echo "Node $version: starting the Inspector on labs/mcp/hello/mcp_hello_server.py (Ctrl+C stops it)" >&2
  exec mcp dev labs/mcp/hello/mcp_hello_server.py
fi

# eai: the real server runs inside the app container, so the container must be up.
if ! command -v docker >/dev/null 2>&1 || ! docker compose exec -T app true >/dev/null 2>&1; then
  echo "Error: the app container is not running. Run make up first." >&2
  exit 2
fi
echo "Node $version: starting the Inspector on eai.mcp.server in the app container (Ctrl+C stops it)" >&2
exec npx -y @modelcontextprotocol/inspector "$@" docker compose exec -T app python -m eai.mcp.server
