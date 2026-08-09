# RAG Stack Overview

## What each library owns
- **LangChain**: chains, prompt templates, orchestration glue between components
- **LlamaIndex**: data ingestion/indexing — Documents, Nodes, Index, Query Engine# RAG Stack Overview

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
  `llama-index-llms-ollama` is deferred to 0.4.3/0.4.4 when the actual
  embedding/retrieval code is written.
- `app` container image must be rebuilt (`make up`, which includes
  `--build`) after adding a new package to `requirements.txt` — a plain
  `docker compose exec` against a stale image won't see newly frozen
  dependencies (`ModuleNotFoundError` on chromadb was the symptom).
- **sentence-transformers**: embedding generation (via Hugging Face models)

## How they'll fit together for the capstone
Documents loaded → chunked → embedded (sentence-transformers) → stored in a
vector DB → retrieved at query time → assembled into a prompt (LangChain) →
sent to the LLM.

## Gotchas found
- (fill in as you hit them — e.g. version mismatches, model download size/time)