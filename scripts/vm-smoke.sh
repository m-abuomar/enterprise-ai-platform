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
PY='
import os
import sys

import chromadb

from eai.llm.base import get_llm_provider_from_config
from eai.settings import AppConfig, DeploymentSettings

bad = 0
settings = DeploymentSettings()
name = os.environ["SMOKE_COLLECTION"]
try:
    client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
    count = client.get_collection(name).count()
    if count > 0:
        print(f"ok   collection {name}: {count} chunks")
    else:
        print(f"FAIL collection {name} is empty")
        bad += 1
except Exception as exc:
    print(f"FAIL collection {name}: {type(exc).__name__}: {str(exc)[:120]}")
    bad += 1
try:
    config = AppConfig.load()
    llm = get_llm_provider_from_config(config)
    if hasattr(llm, "max_tokens"):
        llm.max_tokens = 16
    reply = llm.generate("Reply with the single word OK").strip()
    if reply:
        print(f"ok   llm {config.llm.provider} / {config.llm.model_name}: {reply[:40]!r}")
    else:
        print("FAIL llm returned an empty reply")
        bad += 1
except Exception as exc:
    print(f"FAIL llm: {type(exc).__name__}: {exc}")
    bad += 1
try:
    import yaml
    from sentence_transformers import CrossEncoder

    with open("config.yml") as fh:
        model = os.environ.get("SMOKE_RERANKER") or yaml.safe_load(fh)["reranker"]["model_name"]
    CrossEncoder(model)
    print(f"ok   reranker model loads: {model}")
except Exception as exc:
    print(f"FAIL reranker model: {type(exc).__name__}: {str(exc)[:120]}")
    bad += 1
try:
    import eai.embeddings.providers.ollama  # noqa: F401
    import eai.embeddings.providers.sentence_transformers  # noqa: F401
    from eai.embeddings.base import get_embedding_provider, get_embedding_provider_from_config
    from eai.settings import AppConfig

    override = os.environ.get("SMOKE_EMBEDDING")
    if override:
        emb = get_embedding_provider("sentence_transformers", model_name=override)
    else:
        emb = get_embedding_provider_from_config(AppConfig.load())
    name = getattr(emb, "model_name", "?")
    print(f"ok   embedding provider builds: {type(emb).__name__} model={name} dim={emb.dimension}")
except Exception as exc:
    print(f"FAIL embedding model: {type(exc).__name__}: {str(exc)[:120]}")
    bad += 1
try:
    from eai.scripts.agents.check_agents import check_agents

    print(f"ok   agents build: {check_agents(AppConfig.load())}")
except Exception as exc:
    print(f"FAIL agents: {type(exc).__name__}: {str(exc)[:120]}")
    bad += 1
sys.exit(1 if bad else 0)
'
if ! docker compose -f docker-compose.prod.yml --profile cli run --rm -T --no-deps \
  -e SMOKE_COLLECTION="$COLLECTION" -e SMOKE_RERANKER="${SMOKE_RERANKER:-}" -e SMOKE_EMBEDDING="${SMOKE_EMBEDDING:-}" app python -c "$PY" < /dev/null; then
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
