# RAG Stack Overview

## What each library owns
- **LangChain**: chains, prompt templates, orchestration glue between components
- **LlamaIndex**: data ingestion/indexing — Documents, Nodes, Index, Query Engine
- **sentence-transformers**: embedding generation (via Hugging Face models)
- **Chroma**: vector database — stores embeddings, handles similarity search at retrieval time

## How they'll fit together for the capstone
Documents loaded → chunked → embedded (sentence-transformers) → stored in
Chroma → retrieved at query time → assembled into a prompt (LangChain) →
sent to the LLM.

## Vector DB setup (0.4.2)
- Chosen: **Chroma**, run as a Docker Compose service (`chromadb/chroma:latest`)
  with a persistent volume (`chroma-data`), over Qdrant — simpler to run
  locally, first-class LangChain/LlamaIndex integrations, no cluster config
  needed at this stage.
- **Two different addresses for the same service**, depending on where code runs:
  - From inside the `app` container (e.g. `make check-chroma`, pipeline
    scripts run via `make shell`): `chroma:8000` — Docker Compose's internal
    DNS resolves the service name.
  - From the host machine (e.g. venv-path scripts, ad-hoc smoke tests):
    `localhost:8001` — the published container port.
  - `CHROMA_HOST`/`CHROMA_PORT` env vars default to the container-path values
    (`chroma`/`8000`) in `.env.example`; override to `localhost`/`8001` when
    running host-side.
- Persistence confirmed via the `chroma-data` volume — still need to verify
  (0.4.5) that a container restart doesn't lose indexed data.

## Document loading + chunking (0.4.3)
- **Loader**: LangChain's `DirectoryLoader` + `TextLoader`, not LlamaIndex's
  `SimpleDirectoryReader` — `langchain-text-splitters` was already a
  dependency, and `RecursiveCharacterTextSplitter` is the more established
  default for general text/markdown chunking. Revisit if LlamaIndex's
  approach turns out better suited later.
- **Chunk defaults**: 800 chars, 100 overlap — chosen as a reasonable
  middle ground per plan guidance (500-1000 / 50-100); no tuning done yet,
  that's 0.4.5 (Test) territory.
- **Error handling**: empty files, unmatched extensions, and unreadable
  files are all skipped silently rather than raising — a directory with
  mixed content types shouldn't block the whole load. An empty result set
  prints a warning but doesn't raise.
- **Embeddings**: reuses the `sentence-transformers/all-MiniLM-L6-v2` model
  from 0.4.1's hello-world script — model is lazily loaded (not at import
  time) to avoid paying the download/load cost when just testing the
  loader/splitter logic.
- **Tests**: `tests/test_document_loader.py` — load/skip behavior, chunk
  size/overlap correctness, and a mocked embedding shape test (via
  pytest's `monkeypatch` fixture, avoids a real model download in CI).

## Vector storage + retrieval (0.4.4)
- **`src/vector_store.py`**: owns all Chroma interaction — connecting
  (`get_client`), collection management (`get_or_create_collection`),
  indexing (`upsert_chunks`), and retrieval (`query`). Imports
  `get_embedding_model()` from `document_loader.py` rather than
  re-instantiating, so indexing and querying always share one embedding
  model — using different models for the two would silently break
  similarity search.
- **`src/rag_pipeline_v0.py`**: ties `document_loader.py` +
  `vector_store.py` together into one runnable end-to-end script (load →
  chunk → embed → store → retrieve). No LLM generation yet.
- **Metadata schema**: each chunk stores `source` (filename) and
  `chunk_index` alongside its embedding — enables tracing a retrieved
  chunk back to its origin file.
- **Idempotency / upsert strategy**: chunk IDs are deterministic, derived
  from `sha256(filename)[:12]_{chunk_index}` — re-indexing the same file
  overwrites existing entries instead of duplicating them.
  - **Bug found + fixed during 0.4.4 edge-case testing**: the ID was
    originally derived from the full source *path* (e.g.
    `/app/notes/foo.md` vs `/home/user/.../notes/foo.md`) rather than just
    the filename. Since the same file resolves to a different absolute
    path depending on whether it's indexed from inside the Docker
    container or from the host venv, this caused genuine duplicates
    (44 chunks instead of 22) when the pipeline was run once from each
    path. Fixed by normalizing to `os.path.basename(source)` before
    hashing. **Trade-off accepted**: two different source directories
    containing a same-named file (e.g. two different `notes.md`) would
    now collide and overwrite each other — acceptable for the current
    single-source-directory setup, revisit if multiple source directories
    are introduced later.
- **Edge cases tested** (0.4.4 step 5):
  - Empty collection query → returns empty lists gracefully, no error.
  - `k` larger than available chunks → returns all available chunks
    (capped), no error.
  - Re-indexing idempotency → confirmed stable (22 → 22) across repeated
    runs *and* across host/container paths, after the path-normalization
    fix above.
- **Tests**: `tests/test_vector_store.py` — chunk ID determinism/
  uniqueness, upsert call shape, idempotent IDs, query construction — all
  mocked (no live Chroma or model needed), fast and CI-safe.

## Testing + debugging (0.4.5)
- **Chunking quality**: verified against synthetic edge-case docs — a
  very-short file produced exactly 1 chunk (no unnecessary splitting);
  a file with a code block and a markdown table kept both fully intact
  within a single chunk, with the boundary landing cleanly at a header
  rather than mid-block. 800/100 defaults hold up well for this kind of
  content.
- **Retrieval accuracy**: built an 8-query known-answer test set spanning
  all three notes/ files. 7/8 hit the correct chunk at rank 1 with strong
  distances (0.57–0.94). One consistent miss: "Why was Chroma chosen over
  Qdrant?" (dist ~1.23) — the chunk containing that decision mixes it with
  unrelated reference detail (host/port addressing, env var defaults) in
  the same 800-char span, diluting the embedding. **Accepted as a known
  limitation** rather than fixed — chunk-size/splitter tuning deferred
  until the corpus is larger and gives a better signal on whether this
  generalizes.
- **Stale index gotcha found**: the vector index does NOT auto-refresh
  when source files change — editing notes/rag-stack-overview.md content
  didn't update already-indexed chunks until the pipeline was explicitly
  re-run. Not a bug, but a real operational gotcha: always re-run
  `rag_pipeline_v0.py` after editing indexed source content before
  testing retrieval against it.
- **Vector DB layer**: confirmed idempotent upserts hold under a real
  (non-mocked) run, including as source files grow (chunk count rose
  22 → 27 as rag-stack-overview.md gained content, without duplication).
  Confirmed **persistence survives a container restart**
  (`docker compose restart chroma`) — the `chroma-data` volume genuinely
  persists, closing the item that had been open since 0.4.2.
- **Performance**: indexing 27 chunks took ~8.4s total, but ~6.8s of that
  is one-time embedding model load (network + weights); actual per-chunk
  indexing is ~53ms/chunk — no performance concern at this scale.
- **Tests**: `tests/test_retrieval_quality.py` — turns 6 of the 8
  known-answer queries into a live regression test (requires a running
  Chroma instance; skips gracefully if unreachable). The 2 excluded
  queries: the Qdrant one (known weak spot, not asserted) and the
  duplication-bug one (too coupled to a specific point-in-time chunk
  state to be a stable regression check).

## Gotchas found
- LangChain v1.x is a major restructure from the 0.x API most tutorials are
  written against: `langchain` is now a thin package (mostly
  agents/orchestration); concrete building blocks like `PromptTemplate` moved
  to `langchain_core`, with some legacy pieces further split into
  `langchain-classic`. Expect more import-path mismatches when following
  older guides.
- Chroma's Python client has its own **default embedding function** (auto-
  downloads a MiniLM ONNX model, ~79MB, on first use) that's separate from
  the `sentence-transformers` model used explicitly elsewhere in the
  pipeline. Fine for ad-hoc smoke tests, but the pipeline code must pass
  embeddings explicitly (or set a matching embedding function) so retrieval
  isn't silently mixing two different embedding spaces.
- LlamaIndex's default install pulls in OpenAI-specific packages
  (`llama-index-embeddings-openai`, `llama-index-llms-openai`) even though
  this stack is local-first (Ollama + sentence-transformers). Decision on
  whether to swap these for `llama-index-embeddings-huggingface` /
  `llama-index-llms-ollama` remains deferred — not needed yet since neither
  LlamaIndex loader nor an OpenAI/Ollama LLM call has been wired in.
- `app` container image must be rebuilt (`make up`, which includes
  `--build`) after adding a new package to `requirements.txt` — a plain
  `docker compose exec` against a stale image won't see newly frozen
  dependencies (`ModuleNotFoundError` on chromadb was the symptom).
- `langchain_community.document_loaders` (DirectoryLoader, TextLoader) emits
  a deprecation warning — the package is being sunset in favor of standalone
  integration packages. Still functional as of langchain-community 0.4.2;
  not migrating yet to avoid chasing every deprecation individually. Revisit
  if/when it's actually removed, or in a future consolidated migration pass.
- sentence-transformers model downloads from HF Hub are unauthenticated by
  default, which triggers a rate-limit warning (not an error). Not an issue
  at current usage; add HF_TOKEN to .env if downloads become slow/limited
  later.
- Running a script directly (`python src/vector_store.py`) fails with
  `ModuleNotFoundError: No module named 'src'` because the internal
  `from src.document_loader import ...` import needs the project root on
  `sys.path`, not the script's own directory. Fix: run as a module instead
  — `python -m src.vector_store` — from the project root (works both in
  the venv and inside the container).
- Chunk IDs must be derived from a path-independent identifier (filename,
  not full path) — see "Bug found + fixed" above.