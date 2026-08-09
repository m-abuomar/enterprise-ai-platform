# RAG Stack Overview

## What each library owns
- **LangChain**: chains, prompt templates, orchestration glue between components
- **LlamaIndex**: data ingestion/indexing — Documents, Nodes, Index, Query Engine
- **sentence-transformers**: embedding generation (via Hugging Face models)
- **Chroma**: vector database — stores embeddings, handles similarity search at retrieval time

## Pipeline design (current: v0)
Documents loaded (LangChain `DirectoryLoader`+`TextLoader`) → chunked
(`RecursiveCharacterTextSplitter`, 800 chars / 100 overlap) → embedded
(`sentence-transformers/all-MiniLM-L6-v2`, lazily loaded once per process)
→ stored in Chroma (deterministic chunk IDs: `sha256(filename)[:12]_{chunk_index}`,
idempotent upsert) → retrieved via cosine similarity at query time. No LLM
generation wired in yet — that's later Story 4 / Story 5 territory.

- `src/document_loader.py` — load + chunk + embed (0.4.3)
- `src/vector_store.py` — Chroma connect/upsert/query (0.4.4)
- `src/rag_pipeline_v0.py` — ties the above into one runnable end-to-end script (0.4.4)

## Key design decisions
- **Chroma over Qdrant**: simpler to run locally, first-class LangChain/
  LlamaIndex integrations, no cluster config needed at this stage. Runs as
  a Docker Compose service with a persistent volume (`chroma-data`) —
  restart-persistence confirmed in 0.4.5.
- **LangChain over LlamaIndex for loading/chunking**: `langchain-text-splitters`
  was already a dependency; `RecursiveCharacterTextSplitter` is the more
  established default for general markdown/text chunking. LlamaIndex
  remains available if a side-by-side comparison is wanted later.
- **Chunk ID strategy**: hashed from filename only, not full path — required
  for idempotency to hold across both the Docker container and host venv
  paths (see Gotchas).
- **Chunk defaults (800/100)**: reasonable middle ground per plan guidance
  (500–1000/50–100); validated against edge-case docs in 0.4.5, not yet
  tuned against a larger real corpus.

## Two addresses for Chroma, depending on where code runs
- From inside the `app` container (`make check-chroma`, `make shell`):
  `chroma:8000` — Docker Compose's internal DNS.
- From the host machine (venv-path scripts, ad-hoc checks): `localhost:8001`
  — the published container port.
- `CHROMA_HOST`/`CHROMA_PORT` default to the container-path values in
  `.env.example`; override to `localhost`/`8001` when running host-side.

## Testing summary
- **Unit tests** (mocked, fast, CI-safe): `tests/test_document_loader.py`
  (6 tests — load/skip, chunk size/overlap, mocked embedding),
  `tests/test_vector_store.py` (7 tests — chunk ID determinism, upsert
  shape, idempotency, query construction).
- **Retrieval quality** (live, requires running Chroma):
  `tests/test_retrieval_quality.py` — 6 known-answer regression queries
  across notes/ content, all passing. Baseline: 7/8 hand-tested queries
  hit the correct chunk at rank 1 (distances 0.57–0.94); one known,
  accepted limitation (see below).
- **Manual verification** (0.4.5): chunking edge cases (short doc, code
  block + table) hold up well; idempotent upserts confirmed on real runs
  as source files grow; Chroma persistence confirmed across container
  restart; indexing performance ~53ms/chunk (one-time ~6.8s model load
  dominates small batches).

## Known limitations (accepted, not fixed)
- One retrieval query ("Why was Chroma chosen over Qdrant?") doesn't
  reliably hit its source chunk at rank 1 (dist ~1.23 vs. 0.57–0.94 for
  others) — that chunk mixes a decision with unrelated reference detail
  (host/port addressing), diluting the embedding. Deferred: revisit
  chunk-size/splitter tuning once the corpus is larger and gives a better
  signal on whether this generalizes.
- Vector index does **not** auto-refresh when source files change —
  editing indexed content requires an explicit pipeline re-run before
  retrieval reflects it.

## Gotchas found
- LangChain v1.x is a major restructure from the 0.x API most tutorials are
  written against: `langchain` is now a thin package (mostly
  agents/orchestration); concrete building blocks like `PromptTemplate`
  moved to `langchain_core`, with legacy pieces further split into
  `langchain-classic`.
- Chroma's Python client has its own default embedding function (auto-
  downloads a MiniLM ONNX model on first use) — separate from the
  sentence-transformers model used explicitly in the pipeline. The
  pipeline code passes embeddings explicitly to avoid silently mixing two
  embedding spaces.
- LlamaIndex's default install pulls in OpenAI-specific packages
  (`llama-index-embeddings-openai`, `llama-index-llms-openai`) despite this
  stack being local-first (Ollama + sentence-transformers). Swapping to
  `llama-index-embeddings-huggingface`/`llama-index-llms-ollama` remains
  deferred until an LlamaIndex loader or Ollama LLM call is actually wired in.
- `app` container image must be rebuilt (`make up`, includes `--build`)
  after adding a package to `requirements.txt` — a stale image won't see
  newly frozen dependencies.
- `langchain_community.document_loaders` emits a deprecation warning
  (package being sunset) — still functional, not migrating yet to avoid
  chasing every deprecation individually.
- sentence-transformers HF Hub downloads are unauthenticated by default,
  triggering a rate-limit warning (not an error). Add `HF_TOKEN` to `.env`
  if downloads become slow/limited later.
- Running a script directly (`python src/vector_store.py`) fails with
  `ModuleNotFoundError: No module named 'src'` — the internal
  `from src.document_loader import ...` import needs the project root on
  `sys.path`. Fix: run as a module — `python -m src.vector_store` — from
  the project root.
- Chunk IDs must be derived from a path-independent identifier (filename,
  not full path) — see "Key design decisions" above; found via a real bug
  where the same file indexed from both Docker and host venv paths
  produced duplicate chunks (44 instead of 22) until fixed.