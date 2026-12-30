#!/usr/bin/env bash
# scripts/mcp-end-to-end.sh
# Runs the documented MCP client commands through their make targets, in README order, against
# the app container (Story 2.4.3, part b). Not part of CI; the clean-clone run in 2.4.5 uses it.
#   make mcp-end-to-end [MCP_E2E_ARGS=--skip-ask]    or    ./scripts/mcp-end-to-end.sh [--skip-ask]
# Needs `make up` (the app container) and, unless --skip-ask, the model reachable from the container.
# Over stdio each run starts its own server. Then the script starts one HTTP server in the app
# container for the MCP_URL runs and stops it at the end. It prints labels, seconds, line counts
# and the first lines of each output, never environment values, and uses 127.0.0.1 URLs only.
# MCP_E2E_QUESTION overrides the question (no double quotes, dollar signs or backticks in it).
# Exits non-zero if any step fails. make reports any failure of a target as status 2.
set -uo pipefail

PORT=3001
URL="http://127.0.0.1:${PORT}/mcp"
QUESTION="${MCP_E2E_QUESTION:-What does the Docker restart policy do?}"
START_TIMEOUT=150
SKIP_ASK=0

COUNT='from tests.mcp.server.real_server_helpers import real_server_processes; print(len(real_server_processes()))'
KILL='import os, signal; from tests.mcp.server.real_server_helpers import real_server_processes; [os.kill(int(p), signal.SIGTERM) for p, _ in real_server_processes()]'
LISTEN="import socket, sys; s = socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(('127.0.0.1', $PORT)) == 0 else 1)"

RESULTS=()
FAILED=0
STEP_NO=0
SERVER_UP=0
SERVER_CLIENT_PID=""
TMP=""

usage() {
  cat <<'USAGE'
Usage: scripts/mcp-end-to-end.sh [--skip-ask]
  --skip-ask   skip the two runs that call the model (use when the model is not running)
Needs the app container up (make up). Run from anywhere; it changes to the repository root.
USAGE
}

for arg in "$@"; do
  case "$arg" in
    --skip-ask) SKIP_ASK=1 ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $arg" >&2
      usage >&2
      exit 2
      ;;
  esac
done

count_inside() { docker compose exec -T app python -c "$COUNT" </dev/null 2>/dev/null; }
stop_inside() { docker compose exec -T app python -c "$KILL" </dev/null; }

stop_server() {
  SERVER_UP=0
  if [ -n "$SERVER_CLIENT_PID" ]; then
    kill "$SERVER_CLIENT_PID" 2>/dev/null
    wait "$SERVER_CLIENT_PID" 2>/dev/null
  fi
  stop_inside >/dev/null 2>&1
  sleep 3
}

cleanup() {
  if [ "$SERVER_UP" -eq 1 ]; then
    stop_server
  fi
  if [ -n "$TMP" ] && [ -d "$TMP" ]; then
    rm -r -- "$TMP"
  fi
}

check_list() { grep -q '^Resources:' "$1" && grep -q '^Resource templates:' "$1" && grep -q 'eai://sources' "$1"; }
check_sources_json() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); sys.exit(0 if isinstance(d, list) and d and all(isinstance(x, dict) and x.get("source") for x in d) else 1)' "$1" 2>/dev/null; }
check_ask() { grep -qx 'Sources:' "$1"; }

# step LABEL CHECK_FUNCTION COMMAND...: run, time, check, print, record.
step() {
  local label="$1" check="$2"
  shift 2
  local out="$TMP/out_$STEP_NO.txt" err="$TMP/err_$STEP_NO.txt"
  STEP_NO=$((STEP_NO + 1))
  local began=$SECONDS
  "$@" >"$out" 2>"$err" </dev/null
  local code=$?
  local secs=$((SECONDS - began))
  local lines
  lines="$(wc -l <"$out" | tr -d ' ')"
  local problem=""
  if [ "$code" -ne 0 ]; then
    problem="exit status $code"
  elif ! "$check" "$out"; then
    problem="the output did not pass its check"
  fi
  if [ -z "$problem" ]; then
    echo "ok   $label (${secs} s, ${lines} lines)"
    RESULTS+=("ok   $label")
  else
    echo "FAIL $label: $problem (${secs} s, ${lines} lines)"
    RESULTS+=("FAIL $label")
    FAILED=1
    head -n 3 "$err" | cut -c1-160 | sed 's/^/     stderr: /'
  fi
  head -n 3 "$out" | cut -c1-120 | sed 's/^/     | /'
}

skip_step() {
  echo "skip $1"
  RESULTS+=("skip $1")
}

start_server() {
  docker compose exec -T app python -m eai.mcp.server --transport streamable-http --port "$PORT" --host 0.0.0.0 \
    </dev/null >"$TMP/server_out.txt" 2>"$TMP/server_err.txt" &
  SERVER_CLIENT_PID=$!
  SERVER_UP=1
  local began=$SECONDS
  until docker compose exec -T app python -c "$LISTEN" </dev/null >/dev/null 2>&1; do
    if [ $((SECONDS - began)) -ge "$START_TIMEOUT" ]; then
      echo "FAIL the HTTP server did not listen within ${START_TIMEOUT} s"
      tail -n 3 "$TMP/server_err.txt" | cut -c1-160 | sed 's/^/     server stderr: /'
      return 1
    fi
    if ! kill -0 "$SERVER_CLIENT_PID" 2>/dev/null; then
      echo "FAIL the HTTP server process ended before it listened"
      tail -n 3 "$TMP/server_err.txt" | cut -c1-160 | sed 's/^/     server stderr: /'
      return 1
    fi
    sleep 3
  done
  echo "ok   HTTP server listening after $((SECONDS - began)) s"
  return 0
}

cd "$(dirname "$0")/.." || exit 1
TMP="$(mktemp -d)" || exit 1
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

total_began=$SECONDS

echo "== Pre-flight =="
if ! docker compose exec -T app true </dev/null >/dev/null 2>&1; then
  echo "FAIL the app container is not running (run make up)"
  exit 1
fi
before="$(count_inside)"
if [ "$before" != "0" ]; then
  echo "FAIL ${before:-?} MCP server process(es) already running in the app container; stop them first"
  exit 1
fi
echo "ok   app container up, no MCP server running"

echo "== Over stdio (each run starts its own server) =="
step "stdio: list resources" check_list make --no-print-directory mcp-resources
step "stdio: read eai://sources" check_sources_json make --no-print-directory mcp-resources RESOURCE_URI=eai://sources
if [ "$SKIP_ASK" -eq 1 ]; then
  skip_step "stdio: ask (--skip-ask)"
else
  step "stdio: ask" check_ask make --no-print-directory mcp-ask QUESTION="$QUESTION"
fi

echo "== Over streamable HTTP (one server started here) =="
if start_server; then
  RESULTS+=("ok   HTTP server started")
  step "http: list resources" check_list make --no-print-directory mcp-resources MCP_URL="$URL"
  step "http: read eai://sources" check_sources_json make --no-print-directory mcp-resources RESOURCE_URI=eai://sources MCP_URL="$URL"
  if [ "$SKIP_ASK" -eq 1 ]; then
    skip_step "http: ask (--skip-ask)"
  else
    step "http: ask" check_ask make --no-print-directory mcp-ask QUESTION="$QUESTION" MCP_URL="$URL"
  fi
else
  RESULTS+=("FAIL HTTP server started")
  FAILED=1
  skip_step "http steps (the server did not start)"
fi
stop_server

echo "== Leftover check =="
after="$(count_inside)"
if [ "$after" = "0" ]; then
  echo "ok   no MCP server process left in the app container"
  RESULTS+=("ok   no leftover server process")
else
  echo "FAIL ${after:-?} MCP server process(es) left in the app container"
  RESULTS+=("FAIL leftover server process(es)")
  FAILED=1
fi

echo
echo "== Summary ($((SECONDS - total_began)) s) =="
for line in "${RESULTS[@]}"; do
  echo "  $line"
done
if [ "$FAILED" -eq 0 ]; then
  echo "All steps passed."
else
  echo "At least one step failed."
fi
exit "$FAILED"
