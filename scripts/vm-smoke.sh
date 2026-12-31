#!/usr/bin/env bash
# scripts/vm-smoke.sh
# Quick health check of the production stack on the VM (Story 1.8.4). Run it on the VM:
#   ssh -i ~/.ssh/oci_capstone_compute ubuntu@<ip> 'bash -s' < scripts/vm-smoke.sh
# or use: make deploy-smoke. Prints key names and counts only, never secret values.
# The MCP server is checked only when it has been started.
# Exits non-zero if any check fails. Costs a fraction of one Neuron (one 16-token LLM call).
set -uo pipefail

DEPLOY_DIR="${DEPLOY_DIR:-$HOME/eai}"
COLLECTION="${SMOKE_COLLECTION:-capstone_docs}"
MIN_AVAILABLE_MB="${MIN_AVAILABLE_MB:-200}"
FAILED=0
ok() { echo "ok   $*"; }
fail() { echo "FAIL $*"; FAILED=1; }

cd "$DEPLOY_DIR" || { echo "FAIL no deploy directory at $DEPLOY_DIR"; exit 1; }

echo "== Chroma =="
health="$(docker inspect -f '{{.State.Health.Status}}' eai-prod-chroma-1 2>/dev/null || echo missing)"
if [ "$health" = "healthy" ]; then ok "chroma container healthy"; else fail "chroma container: $health"; fi

echo "== Image and configuration =="
if docker image inspect eai-app:prod >/dev/null 2>&1; then
  ok "image eai-app:prod present"
else
  fail "image eai-app:prod missing (run make deploy-image)"
fi
if [ -f .env ]; then
  perm="$(stat -c %a .env)"
  if [ "$perm" = "600" ]; then ok ".env permissions 600"; else fail ".env permissions $perm (expected 600)"; fi
  for key in CLOUDFLARE_ACCOUNT_ID CLOUDFLARE_API_TOKEN EAI_LLM_PROVIDER EAI_LLM_MODEL_NAME; do
    if grep -q "^${key}=." .env; then ok "$key set"; else fail "$key missing or empty in .env"; fi
  done
else
  fail ".env missing in $DEPLOY_DIR"
fi

echo "== Index and LLM path (one app container) =="
if ! docker compose -f docker-compose.prod.yml --profile cli run --rm -T --no-deps \
  -e SMOKE_COLLECTION="$COLLECTION" -e SMOKE_RERANKER="${SMOKE_RERANKER:-}" -e SMOKE_EMBEDDING="${SMOKE_EMBEDDING:-}" \
  app python -m eai.scripts.smoke_checks < /dev/null; then
  fail "index/LLM/reranker/embedding/agents check did not pass"
fi

echo "== MCP server =="
# Not every VM runs it (deploy-stack does not start it), so a missing or stopped one is skipped.
if ! docker inspect eai-prod-mcp-1 >/dev/null 2>&1; then
  echo "skip mcp not started (make deploy-mcp-up)"
else
  state="$(docker inspect -f '{{.State.Status}} {{.State.Health.Status}}' eai-prod-mcp-1)"
  case "$state" in
    "running healthy")
      ok "mcp container healthy"
      # lists the resources through a client inside the container; no model call
      if out="$(docker compose -f docker-compose.prod.yml exec -T mcp python -m eai.mcp.client \
        --list-resources --url http://127.0.0.1:3001/mcp 2>&1 < /dev/null)"; then
        ok "mcp lists its resources"
      else
        fail "mcp did not list its resources: $(echo "$out" | tail -n 1 | cut -c1-200)"
      fi
      ;;
    exited* | created*) echo "skip mcp stopped (make deploy-mcp-up)" ;;
    *) fail "mcp container: $state" ;;
  esac
fi

echo "== Host =="
free -m | awk 'NR==1 || /^Mem/ || /^Swap/'
df -h / | tail -n 1
avail="$(free -m | awk '/^Mem/ {print $7}')"
if [ "$avail" -ge "$MIN_AVAILABLE_MB" ]; then
  ok "memory available ${avail} MB"
else
  fail "memory available only ${avail} MB (minimum ${MIN_AVAILABLE_MB})"
fi

echo
if [ "$FAILED" -eq 0 ]; then echo "SMOKE PASSED"; else echo "SMOKE FAILED"; fi
exit "$FAILED"
