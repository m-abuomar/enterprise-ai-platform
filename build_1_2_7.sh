#!/usr/bin/env bash
# 1.2.7 build script (v3, final) — run from a CLEAN 1.2.6 baseline
# (after the git revert + new-branch steps). Builds the final structure:
#
#   src/eai/                  <- core package (importable as `eai`, via
#                                 PYTHONPATH=src, not `src.eai`)
#     chunking_strategies/, embedding_providers/, vector_store_adapters/
#     rag_pipeline_v0.py      <- stays in core (tested, documented pipeline)
#     scripts/                <- operational CLI tools (importable as eai.scripts.X)
#       check_chroma.py, check_ollama.py, check_qdrant.py, check_pgvector.py,
#       check_env_sync.py, measure_1_2_5.py, reset_vector_db.py,
#       vector_db_comparison.py
#   labs/                     <- Story 2-4 learning scripts, NOT under src/
#   scripts/                  <- unchanged: bash-only infra scripts stay here
#     setup-venv.sh, verify-oci-infra.sh, verify-azure-infra.sh,
#     wait-for-a1-capacity.sh
#
# Uses git mv/git rm throughout (history preserved). Nothing is committed
# by this script — review with git status/git diff before committing.
set -euo pipefail

echo "== 1.2.7 build: eai package + eai.scripts + labs =="

# --- 1. Create new directories ---
mkdir -p src/eai/chunking_strategies src/eai/embedding_providers src/eai/vector_store_adapters src/eai/scripts
mkdir -p labs

# --- 2. Move core package files (rag_pipeline_v0.py stays in core) ---
for f in settings.py document_loader.py chunking.py embeddings.py vector_db_adapters.py rag_pipeline_v0.py; do
  git mv "src/$f" "src/eai/$f"
done

git mv src/chunking_strategies/__init__.py src/eai/chunking_strategies/__init__.py
git mv src/chunking_strategies/recursive.py src/eai/chunking_strategies/recursive.py
git mv src/chunking_strategies/token.py src/eai/chunking_strategies/token.py
rm -rf src/chunking_strategies

git mv src/embedding_providers/__init__.py src/eai/embedding_providers/__init__.py
git mv src/embedding_providers/ollama.py src/eai/embedding_providers/ollama.py
git mv src/embedding_providers/sentence_transformers.py src/eai/embedding_providers/sentence_transformers.py
rm -rf src/embedding_providers

git mv src/vector_store_adapters/__init__.py src/eai/vector_store_adapters/__init__.py
git mv src/vector_store_adapters/chroma.py src/eai/vector_store_adapters/chroma.py
git mv src/vector_store_adapters/qdrant.py src/eai/vector_store_adapters/qdrant.py
git mv src/vector_store_adapters/pgvector.py src/eai/vector_store_adapters/pgvector.py
rm -rf src/vector_store_adapters

cat > src/eai/__init__.py << 'EOF'
"""eai: the Enterprise AI Platform's core RAG package (chunking,
embeddings, vector store adapters, and pipeline orchestration).
Operational CLI tooling lives in eai.scripts; early learning-path
scripts live in labs/ at the repo root, outside this package."""
EOF
git add src/eai/__init__.py

# --- 3. Move operational scripts into eai.scripts/ ---
# (both the ones already in scripts/, and reset_vector_db.py/
#  vector_db_comparison.py, which were flat under src/)
for f in check_chroma.py check_ollama.py check_qdrant.py check_pgvector.py check_env_sync.py measure_1_2_5.py; do
  git mv "scripts/$f" "src/eai/scripts/$f"
done
git mv src/reset_vector_db.py src/eai/scripts/reset_vector_db.py
git mv src/vector_db_comparison.py src/eai/scripts/vector_db_comparison.py

cat > src/eai/scripts/__init__.py << 'EOF'
"""eai.scripts: operational CLI tools (healthchecks, comparison/reset
utilities, one-off measurement scripts) — run via `python -m
eai.scripts.<name>`, not imported by the rest of the eai package."""
EOF
git add src/eai/scripts/__init__.py

# --- 4. Move legacy learning-path scripts into labs/ (repo root, not under src/) ---
git mv src/llm_first_call.py labs/llm_first_call.py
git mv src/ml_pipeline.py labs/ml_pipeline.py
git mv src/rag_stack_hello.py labs/rag_stack_hello.py

cat > labs/__init__.py << 'EOF'
"""labs: early learning-path scripts (Stories 2-4), kept for historical
and portfolio value but not part of the production eai package."""
EOF
git add labs/__init__.py

# --- 5. Delete confirmed-obsolete files ---
git rm src/main.py
git rm tests/test_main.py
git rm tests/test_llm_first_call.py
git rm tests/test_ml_pipeline.py

# --- 6. Fix absolute import paths (and docstring/comment mentions) ---
CORE_MODULES="settings document_loader chunking embeddings vector_db_adapters rag_pipeline_v0"
SUB_PACKAGES="chunking_strategies embedding_providers vector_store_adapters"
SCRIPTS_MODULES="reset_vector_db vector_db_comparison check_chroma check_ollama check_qdrant check_pgvector check_env_sync measure_1_2_5"
LABS_MODULES="llm_first_call ml_pipeline rag_stack_hello"

fix_refs() {
  # $1 = space-separated module names, $2 = replacement prefix (e.g. "eai.", "eai.scripts.", "labs.")
  for mod in $1; do
    matches=$(grep -rl --include='*.py' -E "\bsrc\.${mod}\b" . 2>/dev/null || true)
    if [ -n "$matches" ]; then
      while read -r f; do
        sed -i -E "s/\bsrc\.${mod}\b/${2}${mod}/g" "$f"
        echo "   fixed $f ($mod -> ${2}${mod})"
      done <<< "$matches"
    fi
  done
}

echo "-- Fixing core module references (src.X -> eai.X) --"
fix_refs "$CORE_MODULES" "eai."
echo "-- Fixing sub-package references (src.X -> eai.X) --"
fix_refs "$SUB_PACKAGES" "eai."
echo "-- Fixing scripts-bound references (src.X -> eai.scripts.X) --"
fix_refs "$SCRIPTS_MODULES" "eai.scripts."
echo "-- Fixing labs-bound references (src.X -> labs.X) --"
fix_refs "$LABS_MODULES" "labs."

# --- 7. Fix the Makefile ---
echo "-- Fixing Makefile --"
sed -i \
  -e 's|docker compose exec app python scripts/check_ollama\.py|docker compose exec app python -m eai.scripts.check_ollama|' \
  -e 's|docker compose exec app python scripts/check_chroma\.py|docker compose exec app python -m eai.scripts.check_chroma|' \
  -e 's|docker compose exec app python scripts/check_qdrant\.py|docker compose exec app python -m eai.scripts.check_qdrant|' \
  -e 's|docker compose exec app python scripts/check_pgvector\.py|docker compose exec app python -m eai.scripts.check_pgvector|' \
  -e 's|python -m src\.rag_pipeline_v0|python -m eai.rag_pipeline_v0|' \
  -e 's|python -m src\.vector_db_comparison|python -m eai.scripts.vector_db_comparison|' \
  -e 's|python -m src\.reset_vector_db|python -m eai.scripts.reset_vector_db|' \
  Makefile

if ! grep -q 'measure-1-2-5' Makefile; then
  sed -i -E 's/^\.PHONY: (.*)reset-db (.*)$/.PHONY: \1reset-db measure-1-2-5 \2/' Makefile
fi
if ! grep -qE '^measure-1-2-5:' Makefile; then
  python3 - << 'PYEOF'
with open('Makefile') as f:
    content = f.read()
content = content.replace(
    '@echo "  check-pgvector - Verify pgvector connectivity"\n',
    '@echo "  check-pgvector - Verify pgvector connectivity"\n\t@echo "  measure-1-2-5 - Run the 1.2.5 chunking-strategy/batching measurement script"\n',
    1,
)
content = content.replace(
    'check-pgvector:\n\tdocker compose exec app python -m eai.scripts.check_pgvector\n',
    'check-pgvector:\n\tdocker compose exec app python -m eai.scripts.check_pgvector\nmeasure-1-2-5:\n\tdocker compose exec app python -m eai.scripts.measure_1_2_5\n',
    1,
)
with open('Makefile', 'w') as f:
    f.write(content)
PYEOF
  echo "   added measure-1-2-5 target"
fi

# --- 8. pyproject.toml: pytest's pythonpath "." -> "src" ---
echo "-- Fixing pyproject.toml --"
if grep -q 'pythonpath = \["\."\]' pyproject.toml; then
  sed -i 's/pythonpath = \["\."\]/pythonpath = ["src"]/' pyproject.toml
  echo "   pythonpath: [\".\"] -> [\"src\"]"
fi

# --- 9. Dockerfile: PYTHONPATH + defuse the broken production CMD ---
echo "-- Fixing Dockerfile --"
if ! grep -q 'PYTHONPATH' Dockerfile; then
  sed -i '/^WORKDIR \/app$/a ENV PYTHONPATH=/app/src' Dockerfile
  echo "   added ENV PYTHONPATH=/app/src"
fi
if grep -qF 'CMD ["python", "src/main.py"]' Dockerfile; then
  sed -i 's|CMD \["python", "src/main.py"\]|# TODO: no long-running production service exists yet (see Story 4+\n# in the roadmap) — src/main.py was a placeholder and has been removed.\n# Replace this CMD with a real entrypoint once one exists.\nCMD ["python", "-c", "print(\\"No production entrypoint yet — see Dockerfile TODO\\")"]|' Dockerfile
  echo "   replaced broken production CMD with an explicit TODO placeholder"
fi

# --- 10. .pre-commit-config.yaml: check-env-sync entry path ---
echo "-- Fixing .pre-commit-config.yaml --"
if grep -qF 'entry: python3 scripts/check_env_sync.py' .pre-commit-config.yaml; then
  sed -i 's|entry: python3 scripts/check_env_sync\.py|entry: env PYTHONPATH=src python3 -m eai.scripts.check_env_sync|' .pre-commit-config.yaml
  echo "   updated check-env-sync hook entry"
fi

# --- 11. CI: expand the smoke-test dependency check (separate 1.2.7 item,
#          folded in here since the file was already open) ---
echo "-- Fixing .github/workflows/dev-env.yml --"
if grep -qF 'import ollama, pytest; print' .github/workflows/dev-env.yml; then
  sed -i 's|import ollama, pytest; print|import ollama, pytest, yaml, pydantic_settings, chromadb, sentence_transformers, qdrant_client, psycopg2; print|' .github/workflows/dev-env.yml
  echo "   expanded smoke-test dependency list"
fi

# --- 12. Verify nothing was missed ---
echo ""
echo "== Checking for any remaining old-style src.<module> references =="
if grep -rn -E "\bsrc\.(settings|document_loader|chunking|embeddings|vector_db_adapters|rag_pipeline_v0|vector_db_comparison|reset_vector_db|chunking_strategies|embedding_providers|vector_store_adapters|check_chroma|check_ollama|check_qdrant|check_pgvector|check_env_sync|measure_1_2_5|llm_first_call|ml_pipeline|rag_stack_hello|main)\b" \
    --include='*.py' --include='Makefile' --include='*.yaml' --include='*.yml' . 2>/dev/null; then
  echo "  ^^ ^^ ^^ REVIEW THESE ^^ ^^ ^^"
else
  echo "  none found (good)"
fi

echo ""
echo "== Done. Review with: git status / git diff --staged =="
echo "== Then run: pytest -v =="
echo "== Still needs a manual follow-up: README.md (module paths + Project"
echo "==       Structure diagram) — not touched by this script."
