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
  loader/splitter logic. Verified end-to-end on `notes/` as sample data:
  3 docs → 22 chunks → embeddings shape (22, 384).
- **Tests**: `tests/test_document_loader.py` — load/skip behavior, chunk
  size/overlap correctness, and a mocked embedding shape test (via
  pytest's `monkeypatch` fixture, avoids a real model download in CI).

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
  `llama-index-llms-ollama` is deferred to 0.4.4 when actual retrieval code
  is written.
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