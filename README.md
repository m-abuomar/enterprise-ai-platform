# Enterprise AI Platform

![CI](https://github.com/m-abuomar/enterprise-ai-platform/actions/workflows/dev-env.yml/badge.svg)

## Overview

Capstone project for an AI Transformation Leader learning path — building a
production-style enterprise AI platform from local RAG pipeline through
multi-agent orchestration, secured APIs, observability, and CI/CD deployment
on Oracle Cloud.

## Roadmap

| Stage | Focus | Status |
|---|---|---|
| 1 | Foundations (Python, Git/GitHub, AI/ML fundamentals, local dev env) | ✅ Done |
| 2 | Cloud Foundations (OCI, IAM, Azure) | ✅ Done |
| 3 | Data & RAG Foundations (vector DBs, embeddings, local RAG retrieval + generation) | ✅ Done |
| 4 | Enterprise RAG (hybrid search, reranking, evaluation, containerization) | ✅ Done |
| 5 | MCP (Model Context Protocol servers) | ✅ Done |
| 6 | Multi-Agent Orchestration | 🟡 In progress |
| 7 | Authentication & Security (OAuth2/OIDC, Vault) | ⬜ Not started |
| 8 | API Gateway & Microservices | ⬜ Not started |
| 9 | Monitoring & Observability | ⬜ Not started |
| 10 | CI/CD & DevOps (GitHub Actions, Docker, OKE, Terraform) | ⬜ Not started |
| 11 | Capstone Launch (production deployment, portfolio polish) | ⬜ Not started |

> Stage 3 marked Done on completion of Story 1.4 (retrieval + generation,
> basic evaluation) — confirm against the Plan Tracker if any further Story
> is still scoped under Stage 3 before treating it as fully closed.

## Setup

Two supported paths — pick one:

### Option A: Docker / Dev Containers (recommended)

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/)
   and the VS Code [Dev Containers extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers).
2. Clone the repository via SSH (ensure your SSH key is added to your
   GitHub account — see [GitHub's SSH setup guide](https://docs.github.com/en/authentication/connecting-to-github-with-ssh)):
```bash
   git clone git@github.com:m-abuomar/enterprise-ai-platform.git
   cd enterprise-ai-platform
```
   If a working copy of this repository already exists on the same machine, clone into a differently named folder instead (add `eai-clean-clone` after the URL in the clone command, then `cd eai-clean-clone`). Docker Compose takes the project name, and so the volume names, from the folder name, so two clones with the same folder name share their volumes. `docker-compose.yml` also fixes the container name `chroma`, so a second stack cannot be created while the working copy's `chroma` container exists, even stopped: stop the working copy's stack and rename that container first (`docker rename chroma <other name>`), and rename it back afterwards. Never run `docker compose down -v` in the working copy.
3. Open the folder in VS Code and accept the **Reopen in Container** prompt
   (or Command Palette → `Dev Containers: Reopen in Container`).
   Dependencies are already built into the dev image.
4. Common commands (run from a host terminal, not inside the container):
   `make up`, `make down`, `make shell`, `make check-ollama`, `make check-chroma`,
   `make check-qdrant`, `make check-pgvector`, `make rag-demo`, `make rag-query`,
   `make rag-eval`, `make compare-dbs`, `make reset-db DB=chroma`, `make measure-chunking`.
   Container lifecycle, test and troubleshooting commands are in
   [Running in containers](#running-in-containers).

### Option B: Plain virtual environment (no Docker)

1. Clone the repository (see step 2 above).
2. Create and activate a virtual environment (requires Python 3.12):
```bash
   python3.12 -m venv .venv
   source .venv/bin/activate        # macOS/Linux
   # .venv\Scripts\Activate.ps1     # Windows PowerShell
```
   Or use the scripted setup: `make venv` (runs `scripts/setup-venv.sh`).
3. Install dependencies:
```bash
   pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cpu
   pip install -r requirements-notebooks.txt
   python -m spacy download en_core_web_sm
```
   `requirements.txt` is runtime only; `requirements-dev.txt` adds pytest/ruff/pre-commit and
   `requirements-notebooks.txt` adds Jupyter (each includes the one before). `make venv` runs all of this.
4. `make check-ollama`, `make check-chroma`, `make check-qdrant`, and
   `make check-pgvector` target the Docker container and won't work on this
   path. With the venv activated, run the healthchecks directly instead —
   note the `PYTHONPATH=src` prefix, needed on this path since there's no
   container setting it for you (see "Why `eai`, not `src.eai`" below):
```bash
   PYTHONPATH=src python -m eai.scripts.check_ollama
   # Chroma: override for host-side ports first
   PYTHONPATH=src CHROMA_HOST=localhost CHROMA_PORT=8001 python -m eai.scripts.vector_db.check_chroma
   # Qdrant: override for host-side port
   PYTHONPATH=src QDRANT_HOST=localhost python -m eai.scripts.vector_db.check_qdrant
   # pgvector: override for host-side connection
   PYTHONPATH=src PGVECTOR_HOST=localhost python -m eai.scripts.vector_db.check_pgvector
```

### Both paths

5. Copy the environment template and fill in any required values
   (Ollama, Chroma, and pgvector connection details differ by path — see
   comments in the file):
```bash
   cp .env.example .env
```
6. Install pre-commit hooks (enforces linting/formatting on every commit):
```bash
   pre-commit install
```
7. This project uses [Ollama](https://ollama.com/) for local LLM inference —
   both embeddings (optional provider) and RAG generation. Ensure it's
   installed and running, pull the generation model
   (`config.yml`'s `llm.model_name` default is `llama3.2`):
```bash
   ollama pull llama3.2
```
   then verify connectivity using the command for your path (see steps
   above).
8. This project uses [Chroma](https://www.trychroma.com/), [Qdrant](https://qdrant.tech/),
   and [pgvector](https://github.com/pgvector/pgvector) as local vector
   databases for hands-on comparison (all three run as Docker Compose
   services). Verify connectivity using the commands for your path (see
   steps above).

For the reasoning behind supporting two isolation strategies, see
[`notes/dev-environment.md`](notes/dev-environment.md).

## Running in containers

The Docker setup runs the app as a dev container next to the vector stores. Run every `make`
and `git` command below from a host terminal, not inside the container.

| Service | What it is | Starts with |
|---|---|---|
| `app` | dev container (`sleep infinity`, repo bind-mounted at `/app`, non-root user `app`) | `make up` |
| `chroma` | the production vector store (`chromadb/chroma:1.5.9`) | `make up` |
| `qdrant`, `pgvector` | comparison backends for tests and `make compare-dbs` (`dbs` profile) | `make up-dbs` |

All published ports are bound to `127.0.0.1` only (the `app` service's port 3001 is the MCP server over HTTP, see "MCP server (Story 2.2)"); pgvector's host port is `5433` (a Windows
Postgres can already hold `5432`; inside the Compose network the app still uses
`pgvector:5432`). Memory limits: app 2g, qdrant 1g, chroma 512m, pgvector 512m. WSL2 gets
about 6.7GiB of the host's 13.85GB, so the whole stack fits, but a 1GB server does not
(app plus chroma peaked near 770MiB during `make rag-eval`, before the OS or Ollama).

| Command | What it does |
|---|---|
| `make up` / `make up-dbs` | start app + Chroma / start all four services and wait until healthy |
| `make ps` / `make logs [SERVICE=chroma]` | show services and health / follow logs |
| `make shell` | open a shell in the app container |
| `make down` | stop all services (data volumes are kept) |
| `make clean` | remove containers and dangling images (data volumes are kept) |
| `make check-mount` | check that the app container can see the repo (stale bind mount) |
| `make persistence-check` | seed Chroma, recreate its container, verify the data survived |
| `make test` / `make test-fast` | full suite / suite without the Ollama-dependent `live` tests |

Data lives in named volumes: `chroma-data` (mounted at `/data` in the Chroma container) and
`hf-cache` (the Hugging Face model cache, `HF_HOME=/hf-cache`). To wipe everything, including
the models, which download again, run `docker compose --profile dbs down -v`, then `make up`
and `make rag-demo`. Do not run `docker volume prune`.

### Troubleshooting

**The index is empty or `capstone_docs` is `absent`.** The index lives in the `chroma-data`
volume and survives `make down`, `make up` and `--force-recreate`
(`make persistence-check` proves it). It is gone only if the volume was removed (for example
`down -v`) or Chroma never ran `make rag-demo`. Rebuild it with `make rag-demo`. If the
volume is mounted at a different path than the one Chroma writes to, data goes into the
container layer and is lost on recreate; the volume belongs at `/data`.

**`make test` or `make rag-demo` fails with "no such file" or the repo looks empty in the
container.** The bind mount can go stale after a Docker or WSL restart. Run
`make check-mount`; if it fails, recreate only the app:

```bash
docker compose up -d --force-recreate --no-deps app
```

`--no-deps` keeps Chroma from being recreated.

**Ollama is not reachable.** The app reaches Ollama on the host through
`OLLAMA_HOST=http://host.docker.internal:11434` (Compose maps `host.docker.internal` to the
host gateway). Check that Ollama is running on the host, run `make check-ollama`, and
confirm `OLLAMA_HOST` in `.env`. Outside Docker (plain venv) use `http://localhost:11434`;
if `localhost` fails, for example in a Jupyter kernel, use `http://127.0.0.1:11434`.
Without Ollama, `make test-fast` and the retrieval-only check still run.

**The image build fails or is slow.** A pip download can fail with a hash mismatch (seen once
before the build was hardened); the Dockerfile sets pip retry, timeout and resume options and
caches downloads, so run `make build` again. The first build downloads several GB; rebuilds
after a source-only edit take seconds (9s measured), because the dev stage does not copy
source. Torch is installed from the CPU index, which is why the image is about 3GB.

**A port is not available.** Another process holds the host port. Stop it or change the
mapping in `docker-compose.yml`; pgvector already uses `5433` for this reason.

**The app and Chroma are stopped after closing the Dev Container.** Closing it stopped the
`app` and `chroma` containers (both exited with code 137; `devcontainer.json` sets
`shutdownAction: stopCompose`), while Qdrant and pgvector, which belong to the `dbs` profile,
kept running. Nothing is lost, because the data is in named volumes, but `make test` and
`make rag-demo` fail until you run `make up` from a host terminal. On Windows with WSL, leave
the container with **WSL: Open Folder in WSL**; **Dev Containers: Reopen Folder Locally**
opens a Windows (PowerShell) window instead.

**Permission errors writing into the repo from the container.** The container user's UID/GID
default to 1000. If `id -u` on your host is not 1000, set `HOST_UID` and `HOST_GID` in
`.env` and rebuild.

## Running Tests

Run the test suite from the host terminal:
```bash
make test        # everything; the live tests need Ollama
make test-fast   # skips the live tests; no Ollama needed
make smoke       # quick check of the running local stack: index, model, reranker, embedder, agents
```
Both start all four services first. To run one file, use
`docker compose exec app pytest tests/<area>/<file>.py`.

Tests live under `tests/` and follow the folders of `src/eai/`, plugin subfolders included.
A test file is named after the source file it tests (`test_tools.py` for `tools.py`), with a
suffix for a scenario (`test_main_end_to_end.py`), and `test_base.py` covers what a domain's
plugins share. Tests for the modules at the root of `src/eai/` are at the `tests/` root, and
`deploy` and `repo` check files outside `src/`. There is also `support` (`paths.py` with the repo root and the fixtures folder,
`production_guard.py` and `test_production_guard.py`). `conftest.py` and `fixtures/` stay at the
`tests/` root. Some tests
require live services and skip cleanly when unreachable, for example
`tests/retrieval/test_retrieval_quality.py` (Chroma), `tests/rag/test_generation_quality.py`
and `tests/evaluation/test_live.py` (Chroma and Ollama), and `tests/agents/test_search_agent_live.py`
and `test_multi_agent_live.py` (Ollama). CI runs Chroma but not
Ollama, so it does not exercise generation-quality, live-evaluation or live-agent coverage;
only a local run with Ollama running does. `make test` took 17m31s in the latest full
run (904 passed, 1 xfailed, 1 xpassed; single run, Story 2.5.5); on the original repo it
took 11m26s (343 passed, 2 xfailed) and about 20 minutes on a clean clone with cold caches.
`make test-fast` took 88s (805 passed, 101 deselected; 82 to 129 s per run in Story 2.5).
The time is mostly the live
generation tests. See
[`notes/rag-v1-retrieval-generation-overview.md`](notes/rag-v1-retrieval-generation-overview.md)
Known Limitations for detail.

A session-wide guard in `tests/conftest.py` records the production
`capstone_docs` collection's chunk counts before the run and fails the run if
they change, so a test that writes to or resets production data cannot go
unnoticed; tests use their own dedicated collections instead. The header line
`production-data guard: capstone_docs = ...` shows the counts at the start (and
`absent` if the collection does not exist yet). If the index is missing, for
example after `docker compose --profile dbs down -v`, restore it with `make rag-demo`. The operational
scripts have fake-based unit tests, and `tests/repo/test_import_smoke.py` checks
that every script and every third-party import in `src/` still imports.

## Configuration: `.env` vs `config.yml`

Configuration is deliberately split across two files, each covering a
different kind of value:

- **`.env`** (gitignored, never committed) — secrets and deployment-dependent
  values: database hosts/ports/credentials, `OLLAMA_HOST`, `APP_ENV`,
  `LOG_LEVEL`. These vary per environment (host venv vs Dev Container vs a
  future real deployment) and must never be checked into version control.
  Copy `.env.example` to `.env` and fill in real values (see Setup above).
- **`config.yml`** (version-controlled, at the repo root) — tunable
  application defaults with sensible built-in values: chunking strategy/size/
  overlap, embedding provider/model, which vector DB backs the RAG pipeline
  (`vector_db: chroma | qdrant | pgvector`), the LLM provider/model/
  temperature used for generation and the grounded prompt text (`llm:`, including
  `llm.prompt`, `llm.timeout` and `llm.max_tokens`), and retrieval tuning
  (`retrieval.top_k`, `retrieval.doc_type`, `retrieval.mode`) and the optional
  cross-encoder reranker (`reranker.enabled`) — see "RAG Generation" below.
  These are product behavior decisions, not secrets — meant to be reviewed
  and changed deliberately via a pull request, not hidden in an untracked
  `.env` file.

Both are loaded via the `eai/settings/` package: `DeploymentSettings` (reads `.env`)
and `AppConfig` (reads `config.yml`, falling back to built-in defaults if the
file is missing). The entry points (`rag/ingestion.py`,
`eai/scripts/vector_db/compare_vector_dbs.py`, `eai/scripts/vector_db/reset_vector_db.py`,
`eai/scripts/rag/rag_query.py`, etc.) reads through these two classes rather
than calling `os.environ.get()` directly. The `check_*` scripts in `eai/scripts/` are the
exception and read the environment themselves.

The grounded prompt sent to the model is configuration too: `llm.prompt` in `config.yml`
holds the `template`, the `source_format` of each retrieved chunk and the
`context_separator`. The defaults reproduce the original prompt exactly (pinned by
`tests/llm/test_base.py`). The template must contain `{context}` and `{question}`, and
`source_format` must contain `{source}` and `{text}`, or the config fails to load. The
"Cite the source filename" instruction relies on `source_format` showing the filename.
The prompt is part of what `make rag-eval` measures, so re-run the evaluation after
editing it; every results file records the prompt it used.

## Why `eai`, not `src.eai`

The production code lives on disk under `src/eai/`, but it's imported
directly as `eai.*` (e.g. `from eai.chunking.chunk import Chunk`), not
`src.eai.*`. This is done via `PYTHONPATH=src` rather than a real packaging
setup (`pip install -e .`), since this project is a single containerized
app, never actually distributed as an installable library — that's what a
`src/`-layout package's protection is for, and it doesn't apply here.
`PYTHONPATH` is set two ways: `ENV PYTHONPATH=/app/src` in the `Dockerfile`
covers everything that runs inside the container (the app, `make` targets,
`pytest` via `make test`), and `pyproject.toml`'s
`[tool.pytest.ini_options] pythonpath = ["src"]` covers a plain `pytest` run
from the host venv. Any other direct script/module invocation from the host
venv path (not through `make` or `pytest`) needs `PYTHONPATH=src` prefixed
manually — see Option B above.

## Embeddings & Chunking

The document-processing layer behind the RAG pipeline is built from two
independently swappable pieces, both selected via `config.yml`:

- **Chunking strategies** (`eai/chunking/base.py` + `eai/chunking/strategies/`):
  `recursive` (structure-aware, the default) and `token` (splits by token
  count via `tiktoken`, useful for LLM context-window budgeting). A third,
  `semantic` (splits where embedding similarity drops), is implemented and
  tested but not used and not enabled by default: it showed no measured
  benefit on this corpus and depends on the unmaintained
  `langchain-experimental`. Chunk IDs
  are content-hash-derived (`make_chunk_id`), not index-based — re-indexing
  unchanged content produces the same ID (safe, idempotent upsert), while
  editing a document produces new IDs for the changed chunks only.
- **Embedding providers** (`eai/embeddings/base.py` + `eai/embeddings/providers/`):
  `sentence_transformers` (`all-MiniLM-L6-v2`, 384-dim — the production
  default, matching existing Chroma/Qdrant/pgvector collections) and
  `ollama` (`nomic-embed-text`, 768-dim — comparison/experimentation only;
  not compatible with existing collections without a full re-index).

**Re-chunking on document edit**: when a source document changes,
`reconcile_source_chunks()` (`eai/vector_db/reconcile.py`) diffs the old and
new chunk ID sets for that document, deletes the now-orphaned chunks, and
upserts the rest — so editing a document never leaves stale chunks from its
previous version sitting alongside the current ones.

See [`notes/embeddings-chunking-overview.md`](notes/embeddings-chunking-overview.md)
for the full concept writeup, decisions, and test results.

## Extending the Platform: Self-Registering Plugins

Chunking strategies, embedding providers, vector DB adapters, document
loaders, and LLM (generation) providers all follow the same self-registering
plugin pattern: adding a new one never requires editing the core module
that resolves it by name.

To add a new one of any kind:

1. Create a new file in the relevant package (`eai/chunking/strategies/`,
   `eai/embeddings/providers/`, `eai/vector_db/adapters/`, `eai/loaders/formats/`,
   or `eai/llm/providers/`).
2. Implement the interface (`ChunkingStrategy`, `EmbeddingProvider`,
   `VectorDBAdapter`, `DocumentLoader`, or `LLMProvider` respectively).
3. Decorate the class with the matching registration decorator
   (`@CHUNKING_STRATEGIES.register("name")`, `@EMBEDDING_PROVIDERS.register("name")`,
   `@VECTOR_DB_ADAPTERS.register("name")`, `@register_loader`, or
   `@LLM_PROVIDERS.register("name")`).
4. There is no step 4: each registry imports every module in its plugin
   package on the first lookup. Modules whose names start with `_` are skipped.
   A plugin that lives outside these packages registers when you import it.

Once registered, the new strategy/provider/adapter/loader is selectable
purely via `config.yml` (`chunking.strategy`, `embedding.provider`,
`vector_db`, `llm.provider`) or file extension (loaders) — no other code
needs to change. (`rag/ingestion.py` and
`rag/query.py`, along with the operational CLI tools in `eai/scripts/`, stay in
the core package rather than being plugins — they're the things that
*use* the registries above, not implementations registered into them.)

## RAG Pipeline

Full end-to-end pipeline: load → chunk → embed → store → retrieve →
generate. Documents are ingested via a self-registering loader plugin
architecture (`eai/loaders/` + `eai/loaders/formats/`), supporting
four formats:

| Format | Loader |
|---|---|
| `.pdf` | `PyPDFLoader` |
| `.docx` | `Docx2txtLoader` |
| `.md` | `UnstructuredMarkdownLoader` |
| `.txt` | `TextLoader` |

Ingestion is resilient by design: an unsupported extension is skipped
and reported, not fatal; a corrupted or unreadable file is caught and
reported per-file, so one bad document never aborts the whole batch.
Source files deleted from disk have their previously-indexed chunks
automatically cleaned up on the next run (`VectorDBAdapter.get_all_known_sources()`).

Every ingested document is also tagged `doc_type` at load time
(`eai/loaders/doc_type.py::infer_doc_type()`) — process/meta documentation
(`notes/*-overview.md`, `capstone-progress-log.md`) is tagged `"meta"`,
everything else `"primary"`. This exists to keep the platform's own
working notes from polluting retrieval for real questions (see "RAG
Generation" below) without removing them from the index — meta content
stays fully searchable when explicitly requested.

Adding a new format follows the same plugin pattern as chunking
strategies/embedding providers/vector DB adapters/LLM providers — see
"Extending the Platform" above.

### Running the ingestion pipeline

The vector DB adapter, chunking strategy, and embedding provider are all
resolved from `config.yml` (see Configuration above) — `vector_db: chroma`
is the current default, but this is config-selectable, not hardcoded.
`strategy`, `adapter`, and `embedder` can each also be passed directly
to `run_pipeline()` to override config resolution (useful for tests and
one-off scripts).

Requires the configured vector DB running. `make up` starts the app container and Chroma only;
Qdrant and pgvector are in the `dbs` profile and start with `make up-dbs`.

Run it:
```bash
make rag-demo

# Equivalent, run manually:
# From inside the container (make shell), or via make:
python -m eai.rag.ingestion

# From the host venv path, set PYTHONPATH and override the DB address
# first (e.g. for Chroma):
PYTHONPATH=src CHROMA_HOST=localhost CHROMA_PORT=8001 python -m eai.rag.ingestion
```

By default it indexes `notes/` and runs a sample retrieval-only query. See
[`notes/rag-v1-ingestion-overview.md`](notes/rag-v1-ingestion-overview.md)
for the full document-ingestion design writeup, decisions, and known
limitations, [`notes/rag-stack-overview.md`](notes/rag-stack-overview.md)
for the original pipeline design writeup, and
[`notes/embeddings-chunking-overview.md`](notes/embeddings-chunking-overview.md)
for the embeddings/chunking layer's design, decisions, and known
limitations.

## RAG Generation (v1 — retrieval + generation, basic evaluation)

Full retrieve → generate loop, built on the ingestion pipeline above.
Generation runs through a fifth self-registering plugin kind — LLM
providers (`eai/llm/` + `eai/llm/providers/`) — with
Ollama (the default) and Cloudflare Workers AI as providers.

**Usage:**
```bash
make rag-query QUESTION="What compute shape did we provision for the OCI instance?" [K=5] [DOC_TYPE=primary|meta] [MODE=vector|keyword|hybrid|all] [RERANK=true|false]
```

`K`, `DOC_TYPE`, `MODE`, and `RERANK` are optional overrides; without them, they come from
`config.yml`'s `retrieval:` and `reranker:` sections (`top_k: 5`, `doc_type: primary`,
`mode: vector`, `reranker.enabled: true` by default). `doc_type: primary` excludes the platform's own process/meta
notes from generation queries by default — pass `DOC_TYPE=meta` to search
that content explicitly instead. The LLM itself (provider, model,
temperature) comes from `config.yml`'s `llm:` section.

**Hybrid retrieval and reranking (Story 1.5):** retrieval is configured in
`config.yml`, and can be overridden per query with `MODE=`/`RERANK=` (handy for
comparing modes without editing the file):

- `retrieval.mode` — `vector` (default), `keyword` (BM25), `hybrid`
  (BM25 + vector, fused with Reciprocal Rank Fusion), or `all` (every chunk,
  requires the reranker).
- `reranker.enabled` — `true` (default) rescoring retrieved candidates with a
  cross-encoder.

The production default is `reranker.enabled: true` with `mode: vector`.
This resolves the generation limitation found in Story 1.4, where the
model could answer incorrectly even when the right chunk was retrieved
(embedding-distance ordering combined with LLM primacy bias). Reranking
alone fixes it in every mode, including plain vector search. Hybrid search
also fixes it but is a wash on its own (it improves one real query's rank
and worsens another's, a known RRF equal-weighting trade-off), so it is
available but not the default. Keyword and hybrid modes read all chunks via
`VectorDBAdapter.get_all_chunks()`, which is implemented for Chroma only;
Qdrant and pgvector raise `NotImplementedError`. The original failure stays
tracked as a pinned regression marker in `tests/rag/test_generation_quality.py`.
See [`notes/advanced-chunking-hybrid-search-overview.md`](notes/advanced-chunking-hybrid-search-overview.md).

RAGAS was evaluated as an automated evaluation framework and not adopted:
with a small local judge model it failed structured-output parsing on most
metrics, and even with a custom route that fixed the parsing, the judge
barely separated right answers from wrong ones and was unstable between
runs. A judge-free harness is the adopted approach — see "RAG Evaluation"
below.

See [`notes/rag-v1-retrieval-generation-overview.md`](notes/rag-v1-retrieval-generation-overview.md)
for the full design writeup, all decisions (including the ones above,
in more depth), Known Limitations, and test results.

## Agent (Story 3.1)

One Microsoft Agent Framework agent with one tool, a search over the indexed documents. The
model decides what to search for, then answers from the result.

```bash
make up
make agent-ask QUESTION="What compute shape did we provision for the OCI instance?"
```

It uses the provider in `config.yml` (Ollama or Cloudflare) and the same retrieval settings as
`make rag-query`. The `agent:` section sets its model (`model_name`, unset means
`llm.model_name`) and step limit (`max_tool_rounds`). A run whose answer cannot be trusted ends
in an error, for example when the model did not search. `make rag-eval ARGS="--pipeline agent"`
scores its answers on the golden set. The framework choice, tests and measurements are in
`notes/agent-framework-overview.md`.

## Multi-agent graph (Story 3.2)

A planner adds search queries to the question, a retriever runs the project's search for the
question and each of them, and an executor answers from the passages found.

```bash
make up
make multi-agent-ask QUESTION="Git commands leave files owned by root"
```

It uses the same provider, model and retrieval settings as `make agent-ask`, with two model calls
per question. `agent.max_queries` in `config.yml` limits the searches, the question included
(1 to 3); at 1 the planner makes no model call.

`agent.retrieval: mcp` in `config.yml` takes the passages from the MCP server's `search` tool at
`agent.mcp_url` instead of searching directly (`direct`, the default), waiting up to
`agent.mcp_timeout` seconds for each request. Start the server first, in a
second terminal: `make mcp-server MCP_TRANSPORT=streamable-http`. `search` is vector search, so
`retrieval.mode` does not apply; `reranker.enabled` does, and the server reranks. On the VM use
`make deploy-multi-agent-mcp-ask`. An
invalid plan, a failed model request or search, no passages, an empty
answer or one that only names source files end in an error.
`make rag-eval ARGS="--pipeline graph"` scores its answers on the golden set. The design and the
results are in `notes/multi-agent-overview.md`.

## RAG Evaluation (Story 1.6)

A judge-free evaluation harness runs a hand-written golden set through the
real pipeline (`answer_question()`, real Ollama generation) and scores each
case with deterministic metrics, so it needs no judge model and gives the same
verdict for the same answer. Run `make rag-demo` first: the evaluation needs
an indexed collection and stops with a clear message if the index is empty.

**Usage:**
```bash
make rag-eval                                  # production config, one run
make rag-eval ARGS="--compare"                 # every valid mode x reranker combination
make rag-eval ARGS="--pipeline graph"          # the multi-agent graph; "agent" is the single agent
make rag-eval ARGS="--pipeline graph --retrieval mcp"  # passages from the MCP server, which must be running
make rag-eval ARGS="--k 3 --no-output"         # score at a different cutoff, write no file
make rag-eval ARGS="--top-k 3 --no-output"     # retrieve and answer with 3 chunks; the cutoff follows
for n in 3 5 8; do make rag-eval ARGS="--top-k $n --tag topk$n"; done   # one result file per depth (slow)
make rag-eval ARGS="--repeats 3 --strict --output eval/baselines/baseline.json"
```

| Flag | Meaning |
|---|---|
| `--mode`, `--rerank on\|off\|both` | Override `retrieval.mode` / `reranker.enabled` (`--mode` can repeat) |
| `--compare` | Every valid mode x reranker combination (`all` needs the reranker) |
| `--repeats N` | Runs per combination, to measure answer stability (default `evaluation.repeats`) |
| `--k N` | Cutoff for Hit@k / Recall@k / MRR; retrieval still returns `retrieval.top_k` chunks (change that with `--top-k`) |
| `--top-k N` | Chunks retrieval returns and the generator sees (default `retrieval.top_k`); the metrics cutoff follows it unless `--k` is given |
| `--candidate-depth N` | Candidates fetched before fusion or reranking (default `hybrid_search.candidate_depth`) |
| `--dataset PATH` | Another golden set (default `evaluation.dataset`) |
| `--keep-alive V` | Ollama `keep_alive` for the run (default `2m`; `0` unloads after each call) |
| `--output PATH`, `--no-output`, `--tag T` | Result file control (default `eval/results/<timestamp>[-tag].json`, git-ignored) |
| `--strict` | Also exit 1 on a failed case or an unexpected pass, not only on errors |

Exit codes: `0` ok, `1` a pipeline error (or, with `--strict`, a failure or
xpass), `2` the evaluation could not run (empty index, malformed golden set,
bad arguments).

**Golden set** (`eval/golden_set.yaml`, kept outside `notes/` because `notes/`
is indexed). Each case has `id`, `question`, `expected_source` (the file that
holds the answer), `chunk_markers` (text a relevant chunk must contain),
`expected_keyphrases` (every phrase must appear in the answer), and optional
`tags` and `known_failing` (a reason string; the case is expected to fail).
Chunk IDs are content hashes that change with the text, so relevance is keyed by
source file plus marker text instead.

**Metrics.** Generation: keyphrase pass (all phrases present, case and
whitespace-insensitive) and an abstention flag. Retrieval over the chunks the
pipeline actually used: Hit@k (any relevant chunk in the top k), Recall@k
(fraction of markers found in top-k chunks from the expected source) and MRR.
A case is `pass` or `fail` on the keyphrase check; a `known_failing` case is
`xfail` (still failing, as expected) or `xpass` (passing, so the marker is
stale). A pipeline exception is `error` and is never scored; an empty
retrieval aborts the run rather than reporting a zero.

**Baseline** (`eval/baselines/baseline.json`, committed; production config,
3 runs, k=5; re-recorded on 2026-12-16 in Story 2.5.6): 7 pass, 2 xfail, keyphrase 1.00,
Hit@5 1.00, Recall@5 1.00, MRR 0.81, no flaky cases. In a one-run `--compare` (2026-12-24),
reranking matters most: with it `vector`, `hybrid` and `all` pass 7 of 7 scored cases and
`keyword` 6; without it `vector` passes 3, `keyword` 5 and `hybrid` 6. Details, the cutoff sensitivity and the open
questions are in
[`notes/rag-evaluation-overview.md`](notes/rag-evaluation-overview.md).

**Agent baselines** (`eval/baselines/agent.json` and `graph.json`, recorded on 2026-12-30 with
llama3.2, 3 runs, k=5). Agent: 5 pass, 2 fail (`self-attention`, `venv-in-dev-container`), 2 xfail,
keyphrase 0.76, MRR 0.93; `venv-in-dev-container` and `extra-hosts-host-gateway` differed between
runs. Graph: 6 pass, 1 fail (`why-rag-exists`), 1 xfail, 1 xpass, keyphrase 0.86, MRR 0.81, no
flaky cases. Both had Hit@5 and Recall@5 1.00. The graph searches the question first, so at k=5
its retrieval scores cover only that search.

Evaluation currently needs Chroma (`doc_type` filtering and keyword/hybrid
retrieval are Chroma-only).

## Vector Databases Overview (Chroma, Qdrant, pgvector)

In addition to Chroma (the pipeline's current default backing store, via
`config.yml`'s `vector_db` setting), Qdrant and pgvector run locally as
Docker Compose services for a hands-on comparison of the three approaches —
embedded/library-style (Chroma), dedicated server-based (Qdrant), and
Postgres-extension-based (pgvector). `doc_type` filtering (see "RAG
Generation" above) is Chroma-only — Qdrant and pgvector raise
`NotImplementedError` if a filtered query is attempted against them,
since both are comparison-only, not production backing stores.

**Usage:**
```bash
make check-qdrant     # verify Qdrant connectivity + read/write
make check-pgvector   # verify pgvector connectivity + read/write
make compare-dbs      # compare retrieval across all three DBs, regardless of config.yml's vector_db choice
make reset-db DB=chroma   # reset one DB (chroma|qdrant|pgvector) or DB=all
```

See [`notes/vector-databases-overview.md`](notes/vector-databases-overview.md)
for the full comparison, architectural notes, and decision rationale.

## Cloud Foundations (OCI)

Infrastructure-as-code for OCI cloud resources lives under `infra/oci/`,
provisioning a dedicated compartment, IAM group, and scoped policy for
this project.

**Prerequisites:**
- An OCI Always Free tier account (region: ap-sydney-1)
- API signing key configured via `oci setup config` (profile: `capstone`)
- Terraform CLI installed

**Usage:**
```bash
make oci-plan     # preview infrastructure changes
make oci-apply    # apply infrastructure changes
make oci-output   # show compartment/group/policy IDs
make oci-verify   # run known-state verification checks
```

See `notes/cloud-foundations-overview.md` for design decisions, IAM
concepts, and testing details.

### OCI Networking

- VCN (10.0.0.0/16) with a public subnet (10.0.1.0/24) in the
  `capstone-ai-platform` compartment
- Internet Gateway + route table for outbound/inbound internet access
- Security list scoped to SSH (22) inbound only, all egress
- Private subnet + NAT Gateway deferred until a genuine backend-role
  instance is provisioned (e.g. a reverse-proxy tier) — see
  `notes/oci-compute.md` for the specific revisit trigger
- See `notes/oci-networking.md` for design details and verification steps

### Compute (OCI)

- A single Always Free compute instance (`capstone-compute-01`) in the
  `capstone-public-subnet`, managed via `oci_core_instance` in
  `infra/oci/main.tf`
- Shape: **VM.Standard.A1.Flex (Ampere) was the original target**, but
  Always Free A1 capacity proved unavailable throughout Story 0.7 — the
  instance runs on **VM.Standard.E2.1.Micro** instead, a deliberate final
  decision rather than a temporary workaround. Shape, image, and SSH key
  are all Terraform variables, so switching to A1 later (if capacity
  conditions change) is a config change, not a rewrite
- Boot image: Canonical Ubuntu 24.04
- SSH access via a dedicated key pair (separate from the IAM API signing
  key used for OCI CLI/Terraform auth) — see `notes/oci-compute.md`

**Usage:**
```bash
make compute-output   # show instance ID, name, public IP, shape
make compute-ssh      # SSH into the compute instance
```

See `notes/oci-compute.md` for the full design writeup, decisions,
gotchas encountered, and testing summary.

## Deploying to OCI

This section deploys the production image to the Always Free VM from Cloud Foundations (OCI). It is written from the commands actually run in Story 1.8. Story 1.8.7 repeated the deployment on a second, freshly launched VM. The deploy-stack, index, smoke-check and eval steps were run there as written below; `vm-env` and the extended smoke check were tested on that VM, but `vm-env init` was run there only as the one-off command it wraps, not through the script.

The VM runs Chroma and the MCP server (compose service `mcp`) as permanent containers. The rest of the app is a CLI image, so each other command starts a one-off container that exits. The only published port is the MCP server's `127.0.0.1:3001` on the VM's loopback, so the only ways in are SSH (port 22) and an SSH tunnel to that loopback port. The server has no authentication yet: do not open the port to a network. The LLM is Cloudflare Workers AI, not the VM.

To ask the VM's MCP server from your laptop, open a tunnel in one terminal (Ctrl+C closes it) and run the client in another. Local port 3021 is used because the local app container already publishes 3001:

```
ssh -N -i ~/.ssh/oci_capstone_compute -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 3021:127.0.0.1:3001 ubuntu@$(make -s vm-ip)
PYTHONPATH=src python -m eai.mcp.client --question "..." --url http://127.0.0.1:3021/mcp
```

`make deploy-mcp-ask QUESTION='...'` asks it from your laptop without a tunnel. `make mcp-ask` runs inside the app container, so it cannot reach a tunnel on the host. For a run from another VM, see "2.6.4 Build results" in `notes/remote-access-overview.md`.

Run every `make` command below from a host terminal at the repo root. By default the `deploy-*` targets act on the Terraform-managed first VM: `VM_IP` is read from `terraform output` in `infra/oci`, so the Terraform state must be present. To act on another VM, add `VM_NAME=<instance name>`; the IP is looked up from OCI and never needs to be copied. `VM_IP=<ip>` still overrides both.

| Command | What it does |
|---|---|
| `make deploy-bootstrap` | installs Docker and the Compose plugin, adds the login user to the `docker` group (applies from the next SSH login), creates a permanent 2 GB swapfile and `~/eai`; safe to repeat |
| `make deploy-image` | builds the production image, sends it over SSH (about 660 MB; 2m14s to 10m32s measured) and then runs `docker image prune -f` on the VM, because each send otherwise leaves the previous image behind (about 3 GB when few layers are shared) |
| `make deploy-sync` | copies `docker-compose.prod.yml` to `~/eai`; never touches `.env` |
| `make deploy-up` | runs `deploy-sync`, then starts Chroma and waits until it is healthy |
| `make deploy-mcp-up` | runs `deploy-sync`, then starts the MCP server (and Chroma if it is not running); returns once the server is healthy, which means set-up has finished (it took about 70 s in three measured starts). A clean VM first needs the image (`deploy-image`), `~/eai/.env` (`vm-env`), the model cache (`deploy-cache-fill`, because the server always starts with `--offline`) and the index (`deploy-index`) |
| `make deploy-mcp-down` | stops the MCP server; Chroma keeps running. Do not stop or restart it while an ask is running: the client gets `Server disconnected without sending a response` |
| `make deploy-index` | indexes the documents in the foreground (about 8 minutes measured) |
| `make deploy-cache-fill` | downloads both models into the `hf-cache` volume on the VM, using the names in `config.yml`; needs internet and `HF_HUB_OFFLINE` unset, so run it before `offline-on` |
| `make deploy-rag-query QUESTION='...'` | asks one question through the plain query; the question must not contain quotes (the same for the three below) |
| `make deploy-agent-ask QUESTION='...'` | asks the single agent |
| `make deploy-multi-agent-ask QUESTION='...'` | asks the planner, retriever and executor |
| `make deploy-mcp-ask QUESTION='...'` | asks the running MCP server (`deploy-mcp-up` first); no tunnel needed; the server cuts an ask off after 240 s by default |
| `make deploy-status` | shows containers, memory, swap and disk |
| `make deploy-smoke` | runs `scripts/vm-smoke.sh` (Chroma, `.env`, index, LLM call, reranker and embedding models load, the agents build, memory, and the MCP server if it has been started) and exits non-zero on failure |
| `make deploy-down` | stops the stack and keeps the data volumes |
| `make deploy-stack` | runs `deploy-bootstrap`, `deploy-image` and `deploy-up`; it does not create `.env` and does not index |
| `make vm-launch VM_NAME=<name> [VM_SHAPE=<shape>]` | launches one more instance (default shape `VM.Standard.E2.1.Micro`) in the same subnet and availability domain as the first VM, retrying on "out of capacity" until `MAX_ATTEMPTS=<n>` attempts have failed (default 0 = until Ctrl+C; exit code 3 when the limit stops it), and prints the new IP; refuses a name already in use and suggests the next free one |
| `make vm-terminate VM_NAME=<name>` | terminates one extra instance and deletes its boot volume after you type its name; refuses the Terraform-managed first VM |
| `make vm-ip [VM_NAME=<name>]` | prints the public IP of a running instance (the first VM without a name) |
| `make vm-env VM_ACTION=init\|offline-on\|offline-off\|keys [VM_NAME=<name>]` | manages `~/eai/.env` on the VM without showing secrets: `init` prompts for the Cloudflare account ID and token (hidden) and refuses if `.env` exists; `offline-on` adds `HF_HUB_OFFLINE=1` and refuses unless both models are cached; `offline-off` removes it; `keys` prints key names only |

Order for a new VM: `make vm-launch VM_NAME=<name>` (only for a VM other than the first), `make deploy-stack VM_NAME=<name>`, `make vm-env VM_ACTION=init VM_NAME=<name>` (one-time setup, next part), `make deploy-index VM_NAME=<name>`, `make deploy-cache-fill VM_NAME=<name>` while offline mode is still off, `make vm-env VM_ACTION=offline-on VM_NAME=<name>`, then `make deploy-smoke VM_NAME=<name>`. For the first VM, leave out `VM_NAME`.

`config.yml` and `notes/` are baked into the image, so a change to either needs `make deploy-image` before it reaches the VM.

### One-time setup on the VM

The Cloudflare token is created by hand; everything else below uses `make` targets. Run `make deploy-stack` first, then do these in order. Add `VM_NAME=<name>` to every `make` command for a VM other than the first.

**1. Create a Cloudflare API token and find your account ID.** In the Cloudflare dashboard open [Workers AI](https://dash.cloudflare.com/?to=/:account/ai/workers-ai), select **Use REST API**, select **Create a Workers AI API Token**, review the prefilled information, select **Create API Token**, then **Copy API Token**. Copy the **Account ID** shown under **Get Account ID** on the same page. These clicks are taken from Cloudflare's [Workers AI REST API quick-start](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) as it read on 1 November 2026, not recorded from the Story 1.8 run. Keep the token out of notes, PRs and Jira.

**2. Write `~/eai/.env`.** Run `make vm-env VM_ACTION=init` (with `VM_NAME=<name>` if needed). It asks for the account ID and the token at hidden prompts and writes four keys with mode 600: `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `EAI_LLM_PROVIDER=cloudflare` and `EAI_LLM_MODEL_NAME=@cf/ibm-granite/granite-4.0-h-micro`. It refuses if `.env` already exists. `make vm-env VM_ACTION=keys` prints the key names only. `make deploy-sync` never overwrites this file, and Compose reads it because every command runs from `~/eai`.

**3. Index, fill the model cache, then switch to offline mode.** Run `make deploy-index` with `HF_HUB_OFFLINE` unset, so the models download into the `hf-cache` volume (7m39s on the second VM, cold). Then run `make deploy-cache-fill` while offline mode is still off: it loads the embedding model and the reranker with the names in `config.yml`, so both are in `hf-cache`. Only then run `make vm-env VM_ACTION=offline-on`, which adds `HF_HUB_OFFLINE=1` and refuses unless both models are in `hf-cache` (`FORCE=1` overrides). Offline mode cannot download models, so setting it earlier makes model loads fail.

What was observed on the second VM: right after indexing, with offline mode on, a query failed loading the reranker model (`cross-encoder/ms-marco-MiniLM-L-6-v2`); after one query with offline mode off, the same query passed and both models were in `hf-cache`. The cache was not listed before that query, so whether indexing alone caches the reranker was not checked. `make deploy-smoke` now loads both models, so it fails in this situation.

`make deploy-cache-fill` (2.5.7) was run once on each VM, with offline mode switched off first and on again after. On the first VM it printed `both models cached` in 2m8s (whether the cache already held the models was not checked). On the second VM the `hub` and `xet` folders of the `hf-cache` volume were moved aside first; the run took 3m25s and left a new `hub` folder with both models, the same size (176 MB) as the old one, and `offline-on` and `make deploy-smoke` then passed. Single runs. Not tested: a VM with a brand-new volume.

**Eval on the VM (optional).** Create the results folder once, owned by the container user (uid 1000; the login user is uid 1001, so `sudo` is needed):

```bash
mkdir -p ~/eai/results && sudo chown 1000:1000 ~/eai/results
```

Then run the eval detached from `~/eai`, mounting that folder over the image's `eval/results`:

```bash
nohup docker compose -f docker-compose.prod.yml --profile cli run --rm -T -v "$HOME/eai/results:/app/eval/results" app python -m eai.scripts.rag.rag_eval --repeats 3 --tag <label> < /dev/null > eval.log 2>&1 &
```

It writes `~/eai/results/<timestamp>-<label>.json`. The 3-run golden set took about 9 minutes on the second VM (Cloudflare Llama 3.2 3B) and matched the first VM's baseline: 6 pass, 1 fail (`git-files-owned-by-root`), 1 xfail, 1 xpass, keyphrase 0.86, hit 1.00, recall 1.00, MRR 0.81, 0 flaky. `eval/golden_set.yaml` is baked into the image; `--dataset` also accepts a path under the mounted folder. Cloudflare retired that model, and the default is now `@cf/ibm-granite/granite-4.0-h-micro`: 5 pass, 2 fail, 1 xfail, 1 xpass, keyphrase 0.71, hit 1.00, recall 1.00, MRR 0.81, 0 flaky (`eval/baselines/vm-cloudflare-granite40-h-micro.json`, 3 runs on the first VM). To keep a result as a baseline, copy it to `eval/baselines/` with `scp`, and check the file for IPs, OCIDs and account IDs before committing.

### Troubleshooting the VM

**SSH drops during `make deploy-index`.** The target runs in the foreground, so a dropped connection ends the run. Run it detached on the VM instead: SSH to the VM and `cd ~/eai` (for a VM other than the first, `ssh -i ~/.ssh/oci_capstone_compute ubuntu@"$(./scripts/vm-ip.sh <name>)"`). This command was derived from the Makefile and the Compose file and then run once on the second VM, where it produced the same output as the foreground run:

```bash
nohup docker compose -f docker-compose.prod.yml --profile cli run --rm -T app python -m eai.rag.ingestion < /dev/null > index.log 2>&1 &
tail -f index.log
```

On the second VM the detached run took about 31 to 33 minutes (started 06:20:51 UTC; the container was gone between the 06:51:55 and 06:54:13 checks), against 7m39s for the foreground run. `index.log` held only the container start-up lines at the 06:36 check and was last written at 06:42:31, about 21m40s in; the container kept running, with disk I/O still rising, until after 06:51:55. The collection stayed at 886 chunks after the second run. The cause of the longer run was not found. Differences from the foreground run were offline mode on, output redirected to a file, swap in use (765 MB at one check) and an index that already held the chunks. Check progress with `docker stats --no-stream` on the VM, not with the log.

**Where the logs are.** Chroma's log is `docker logs eai-prod-chroma-1`. One-off app containers are started with `--rm`, so they leave no log afterwards; capture the output to a file as above.

**A script piped over `ssh ... bash -s` stops early.** `docker compose run` reads stdin and swallows the rest of the script. Add `< /dev/null` to every `docker compose run` inside the script (`scripts/vm-smoke.sh` does this).

**Queries fail with HTTP 429 from Cloudflare.** The free plan allows 10,000 Neurons a day and returns 429 (error 3036) when it is used up. That error is the only signal. Wait for the daily allowance to reset.

**An index run fails part way.** In the simulated disk-full test the run ended with exit 1 and a compaction error that did not mention disk space, and the index held 600 of 819 chunks. Check `df -h /` with `make deploy-status`. Re-running `make deploy-index` restored deleted chunks in a local test on a throwaway collection; what a real failed run leaves behind was not tested.

**The VM stops answering after indexing with swap off.** Do not turn swap off on this VM type. In the one run, memory used rose from 490 to 916 MB in about a minute, SSH timed out, and a soft reset took about 17 minutes. The permanent 2 GB swap comes back from `/etc/fstab` after a reboot (`oci compute instance action --action SOFTRESET`, or `RESET` if the guest does not respond).

**`make deploy-image` fails with `error getting credentials`.** Seen once, on the local machine, while fetching `docker/dockerfile:1`. `docker pull` of the same image worked straight afterwards and the build then succeeded. The cause was not found; if it returns, restart Docker Desktop. It did not appear during the second VM's `make deploy-stack`. If `docker` prints the WSL integration warning, turn on the distro under Docker Desktop, Settings, Resources, WSL Integration, then Apply & Restart.

**The image send is slow.** Three sends took 4m24s, 5m39s and 10m32s for about 660 MB. The cause of the slower runs was not found. A full `make deploy-stack` on the second VM took 16m43s (the steps were not timed separately).

**`make deploy-smoke` prints `FAIL reranker model` or `FAIL embedding model`.** The message is an `OSError` about huggingface.co: offline mode is on and that model is not in `hf-cache`. On the second VM the same error from a query was cleared by running `make vm-env VM_ACTION=offline-off`, one `make deploy-rag-query`, then `make vm-env VM_ACTION=offline-on`.

**`make deploy-smoke` prints `FAIL collection ...`.** The line now ends with the start of the error message; for a collection that does not exist it read `NotFoundError: Collection [...] does not exist` (the bare `ValueError` seen in 1.8.5 was not reproduced). If the message is not enough, run `make deploy-status` and check the Chroma log (`docker logs eai-prod-chroma-1`).

## MCP hello server (Story 2.1)

For Stage 5 (MCP), Story 2.1 built a small hello MCP server and client to learn the protocol and the Python SDK (`mcp` 2.3.0, spec revision 2026-07-28) before the real server in Story 2.2. They are learning scripts in `labs/`, not part of the production package.

- **Server:** `labs/mcp/hello/server.py` has two tools (`add`, and `fail`, which always raises) and one resource template (`greeting://{name}`). It runs over stdio by default, or over Streamable HTTP with `--transport streamable-http --port <n>`.
- **Client:** `labs/mcp/hello/client.py` calls the server with `--mode stdio` (it starts its own server) or `--mode url`.
- **Make targets** (run in the host venv; host port 3001 is also published by the `app` service for `make mcp-server`, so the hello server and the real server over HTTP cannot run together): `make mcp-hello-server` (HTTP on 127.0.0.1:3001, Ctrl+C stops it), `make mcp-hello-client [MCP_MODE=stdio|url]` (`url` needs the server running) and `make mcp-inspect` (the MCP Inspector on the hello server, which needs Node 22.19 or newer; `make mcp-inspect MCP_INSPECT_SERVER=eai` opens the real server, see "MCP server (Story 2.2)").
- **Tests:** they run with `make test-fast` and cover the server in memory, over stdio and over HTTP, plus raw JSON-RPC over stdio and HTTP, the Inspector script and a smoke test of the hello client in stdio mode.

Protocol notes, observations and open questions are in `notes/mcp-overview.md`.

## MCP server (Story 2.2)

`eai.mcp.server` exposes the RAG index to any MCP host (spec revision 2026-07-28, Python SDK `mcp` 2.3.0, server version 1.0.0). It uses the same Chroma collection and config as `make rag-query`. Details, measurements and limits are in `notes/mcp-overview.md`.

**Full reference.** One document covers the setup, the two tools, the eight resources, both transports, the client and its exit codes, the host result and the known limits: [notes/mcp-integration-overview.md](notes/mcp-integration-overview.md).

**Run it** (host terminal, app container up):
```bash
make mcp-server                                            # stdio (default)
make mcp-server MCP_TRANSPORT=streamable-http MCP_PORT=3001   # streamable HTTP, endpoint /mcp
make mcp-server MCP_TRANSPORT=streamable-http MCP_HOST=0.0.0.0   # streamable HTTP, reachable from the host terminal
```
Set-up (imports and the embedder) ended 16 to 43 s after the start in the single starts recorded outside the full test run. It runs in a background thread: the server answers `server/discover` before it has finished (seen with Goose over stdio), a tool or resource call that arrives earlier waits for it, up to `--setup-wait SECONDS` (default 600), and a failed set-up is logged as `cannot start: <Type>: <reason>` and returned by every call. HTTP mode needs a terminal (no `-T`); to reach the server from the host terminal use `MCP_HOST=0.0.0.0`. Details, limits and the HTTP bind behaviour: `notes/mcp-integration-overview.md`. The server keeps its Host and Origin check on for any bind (loopback names only: another Host gets 421, another Origin 403). `ask` and `search` each run one at a time (`--ask-max-running`, `--search-max-running`); more wait in arrival order (`--ask-max-waiting`, default 3; `--search-max-waiting`, default 10) and a further one is refused. Each is cut off after `--ask-time-limit` or `--search-time-limit SECONDS` (default 240), waiting included; the model call itself is bounded by `llm.timeout` in `config.yml` (default 120). On the VM, `--ready-file` makes the `mcp` healthcheck wait for a successful set-up. See `notes/remote-access-overview.md`. The MCP Inspector is covered under "Inspect it" below.

Offline mode: `--offline` (`make mcp-server MCP_OFFLINE=true`) loads the embedder and the reranker from the `hf-cache` volume and never downloads them; it checks first that both model folders exist (`python -m eai.scripts.fill_model_cache --check`, names from `config.yml`; `FORCE=1` skips the check). With a model missing from the cache the set-up fails. On a new machine run `make hf-cache-fill` once while online. The VM showed a reranker load failing in offline mode with the model uncached (see the VM section); the VM has its own switch (`make vm-env VM_ACTION=offline-on`) and its own fill step, `make deploy-cache-fill` (see the VM section). Figures and caveats: `notes/mcp-integration-overview.md`.

| Tool | Inputs | Returns |
|---|---|---|
| `search` | `query`; optional `k`, `doc_type`, `rerank` | one entry per chunk: `id`, `source`, `chunk_index`, `doc_type`, `text`, `distance`, in the reranker's order when `reranker.enabled` or `rerank` is true, else in raw distance order |
| `ask` | `question`; optional `k`, `doc_type` | `answer`, `sources`, `contexts` from the RAG pipeline (reranked when enabled in config; slow: 49 to 130 s in the runs recorded) |

`doc_type` is `primary`, `meta` or omitted (whole corpus); an empty string counts as omitted (tools only; the resource URIs are unchanged); `k` is 1 to `retrieval.max_results` (default 50). Mode and reranker stay in `config.yml`.

Resources (JSON): `eai://sources`, `eai://sources/type/{doc_type}`, `eai://sources/source/{source}`, `eai://chunks`, `eai://chunks/type/{doc_type}`, `eai://chunks/source/{source}`, `eai://chunks/source/{source}/{chunk_index}` and `eai://chunks/chunk/{chunk_id}`. `eai://chunks` returns every chunk in one reply, with no pagination; the size grows with the chunk count (460 KB for 886 chunks, measured in 2.2.2; about 0.7 MB printed for the production collection in 2.4.3, a rough reading, not a measurement).

Errors: tool failures come back as an error result with a readable message (empty collection, unknown `doc_type`, `k` out of range, unreachable model). An unknown source, chunk id, `doc_type` or a bad `chunk_index` gives MCP error -32602; a failing backend gives -32603 with the reason. Resources and the lookups behind them are Chroma-only.

**Inspect it** (needs Node 22.19 or newer and the app container up with `make up`):
```bash
make mcp-inspect MCP_INSPECT_SERVER=eai    # the Inspector's web UI on this server; Ctrl+C stops it
```
It prints a session URL with a token: do not share it. In the web UI the server connected in under a minute and `search` and the resources worked, but the UI stops a tool call at 60 s and offers no setting for it, so `ask` (about 80 s or more) times out there. For `ask` and for one-off requests use the Inspector's CLI mode. It needs `--connect-timeout`, because the server starts slower than the CLI's 15 s default, and the method goes after the server command:
```bash
npx -y @modelcontextprotocol/inspector --cli --protocol-era modern --connect-timeout 120000 \
  docker compose exec -T app python -m eai.mcp.server --method tools/list
npx -y @modelcontextprotocol/inspector --cli --protocol-era modern --connect-timeout 120000 \
  docker compose exec -T app python -m eai.mcp.server --method tools/call --tool-name search \
  --tool-arg query="docker restart policy" --tool-arg doc_type=primary
```
`--protocol-era modern` makes the CLI send 2026-07-28 requests; without it the CLI uses the older handshake, and the server answered both in the runs recorded (stdio only). The Inspector is a reference client, not a host.

**Ask through a client** (Story 2.3). `eai.mcp.client` starts the server over stdio, or with `--url` connects to one that is already running over streamable HTTP, lists the tools, calls `ask` (and `search` with `--show-hits`) and prints the answer and the source names:
```bash
make mcp-ask QUESTION='your question' [K=5] [DOC_TYPE=primary|meta] [SHOW_HITS=true]
make mcp-ask QUESTION='your question' MCP_URL=http://127.0.0.1:3001/mcp   # a server that is already running
```
Each run over stdio starts its own server (set-up took 16 to 43 s in the single starts recorded, outside the full test run) and `ask` calls the model, so `make mcp-ask` took 124 s and 233 s over stdio and 61 s through `MCP_URL` in the single runs recorded. `MCP_COLLECTION=<name>` points the server it starts at another Chroma collection and has no effect with `MCP_URL`. The command runs inside the app container, so `127.0.0.1` in `MCP_URL` is the container's own loopback and the server must be running there, in another terminal (`make mcp-server MCP_TRANSPORT=streamable-http`). To call the module directly: `docker compose exec -T app python -m eai.mcp.client --question "..." [--k N] [--doc-type T] [--show-hits] [--url URL]`, with `--start-timeout`, `--search-timeout` and `--ask-timeout` for the limits (defaults 150, 60 and 300 s).

**Read resources through the client** (Story 2.4). The same client can list the server's resources and read one, so a clean checkout needs no Node.js (the Inspector) to see them:
```bash
make mcp-resources                                    # the resource URIs and URI templates
make mcp-resources RESOURCE_URI=eai://sources         # the text the server returns for one URI
make mcp-resources RESOURCE_URI=eai://sources MCP_URL=http://127.0.0.1:3001/mcp   # a server that is already running
```
`--list-resources` prints the resource URIs and the URI templates, one `- URI` line each; `--read-resource URI` prints the server's text as it is (JSON for these resources). Over stdio each run starts its own server and calls no model. `--k`, `--doc-type` and `--show-hits` belong to `--question` and are rejected with a resource option (exit `2`); `--resource-timeout` limits each resource call (default 60 s, an estimate). To call the module directly: `docker compose exec -T app python -m eai.mcp.client --list-resources` or `--read-resource URI`, with `--url URL` for a running server.

**Check it end to end** (Story 2.4). `make mcp-end-to-end` runs the list, read and ask commands above over stdio, then the same three through a streamable HTTP server it starts and stops in the app container, and counts the server processes left. It needs `make up`; `make mcp-end-to-end MCP_E2E_ARGS=--skip-ask` leaves out the two runs that call the model. It exits non-zero if a step fails or a server process is left, and is not part of CI. The checks are light (the answer text is not checked); what each one requires and the timings are in `notes/mcp-integration-overview.md`. The pytest side is `tests/mcp/client/test_main_end_to_end.py` (13 tests, marked `live`, with a stub model).

Exit codes: `0` success; `1` the server returned a tool error or rejected a resource URI (its message is printed); `2` bad arguments; `3` the server failed to start or closed the connection (its stderr is shown) or, with `--url`, could not be reached; `4` a timeout, an unexpected result or any other exception (one `Error:` line, no traceback). `make` reports any non-zero exit as its own status 2, so run the module directly to see the literal code. The answer goes to stdout and errors to stderr.

To reach the server on a VM, start it there with `make deploy-mcp-up` and connect through an SSH tunnel (see the VM section). It has no authentication, so it is published only on the VM's loopback. Authentication in front of it is planned (Part 2 of Story 2.6).

Tests (all under `tests/`; `make test-fast` skips the `live` ones):

| Area | Files (under `tests/mcp/`) |
|---|---|
| Tool and resource logic with fakes | `server/test_tools.py`, `server/test_ask.py`, `server/test_resources.py`, `server/test_failures.py` |
| Registration and results through the SDK client (in memory) | `server/test_registration.py`, `server/test_surface.py`, `server/test_package.py` |
| Real server: same cases in memory, stdio and HTTP (`live`) | `server/test_shared_cases.py` |
| Real server: raw HTTP requests and header rules (`live`) | `server/test_http_raw.py` |
| Real server: unreachable model, invalid mode, and `ask` over stdio and over HTTP with a stub model or the real model (`live`) | `server/test_errors.py` |
| The Ollama stub for the `ask` tests | `support/test_ollama_stub.py` (the stub is `support/ollama_stub.py`) |
| The client: consumer, connection base class and registry, stdio, streamable HTTP, command line | `client/test_consumer.py`, `client/transport/test_base.py`, `client/transport/connections/test_stdio.py`, `client/transport/connections/test_streamable_http.py`, `client/test_main.py`, `client/test_consumer_resources.py`, `client/test_main_resources.py` |
| The client against the real server: resources through both connections, and the command line end to end (`live`) | `client/test_resources_real.py`, `client/test_main_end_to_end.py` |
| Module paths and `import mcp` | `test_mcp_package_paths.py` |
| Shared fixture and helpers | `server/mcp_server_fixture.py`, `support/mcp_test_helpers.py`, `server/real_server_helpers.py`, `hello/hello_helpers.py`, `support/response_decoding.py`, `support/ollama_stub.py`, `../support/paths.py` (shared with the other areas) |

Not covered by tests: any real MCP host (Goose, VS Code and LM Studio were tried by hand; see `notes/mcp-integration-overview.md`), the Qdrant and pgvector backends, and reaching the server on a VM through an SSH tunnel (checked by hand, see `notes/remote-access-overview.md`).

## Azure Foundations

> **Note:** Azure work is for multi-cloud literacy (AZ-900/AI-102 exam
> prep) and comparative learning only. The capstone's actual deployment
> target is Oracle Cloud Infrastructure — see "Cloud Foundations (OCI)"
> and "Compute (OCI)" above.

Completed the Microsoft Learn AZ-900 fundamentals path and built a
small, throwaway Terraform-managed Azure footprint to compare against
the OCI-based production architecture.

**Account:** Azure Free Account, subscription-level access via personal
Azure CLI auth (no Service Principal — no automation/CI-CD use case in
this learning-only scope).

**Infrastructure (`infra/azure/`):** a single `azurerm_resource_group`
("capstone-ai-platform-rg", Australia Southeast) — analog to OCI's
`capstone-ai-platform` compartment. Managed via the same
plan/apply/output Terraform workflow as the OCI module, with matching
Makefile targets and a verification script.

**Usage:**
```bash
make azure-plan     # preview infrastructure changes
make azure-apply    # apply infrastructure changes
make azure-output   # show resource group ID/name/location
./scripts/verify-azure-infra.sh   # run known-state verification checks
```

**Key comparative takeaways:**
- OCI compartments ↔ Azure Resource Groups/Subscriptions
- OCI IAM Policies ↔ Azure Entra ID + RBAC
- OCI Availability Domains ↔ Azure Availability Zones
- Both ecosystems support the same "start functional, harden later" IaC
  pattern — OCI's IAM policy went broad→scoped (0.5.3→0.5.4); Azure
  intentionally stayed at personal-auth scope since there's no
  multi-identity use case here

See `notes/azure-foundations.md` for the full concept writeup,
decisions, gotchas, and testing summary.

## Project Structure

```
enterprise-ai-platform/
├── src/
│   └── eai/                    # production package — import as `eai.*`, see
│       │                       # "Why eai, not src.eai" above
│       ├── agents/
│       │   ├── common.py           # AgentError, output limit, retrieval and client for both agents
│       │   ├── search_agent.py     # the single agent with a search tool
│       │   ├── multi_agent.py      # planner, retriever and executor graph
│       │   └── clients/            # base.py (registry), providers/ (ollama.py, cloudflare.py)
│       ├── settings/           # package; import from `eai.settings`
│       │   ├── deployment.py       # DeploymentSettings (.env)
│       │   ├── sections.py         # the nine section models
│       │   ├── app_config.py       # AppConfig (config.yml), DEFAULT_CONFIG_PATH
│       │   └── overrides.py        # apply_config_overrides
│       ├── vector_db/
│       │   ├── base.py             # VectorDBAdapter interface, registry
│       │   ├── reconcile.py        # reconcile_source_chunks()
│       │   ├── connect.py          # build and connect the configured adapter, for the ask commands
│       │   └── adapters/           # chroma.py, qdrant.py, pgvector.py
│       ├── loaders/
│       │   ├── base.py             # DocumentLoader ABC, registry, load_document()
│       │   ├── document.py         # LoadedDocument
│       │   ├── folder.py           # load_documents()
│       │   ├── result.py           # IngestionResult
│       │   ├── doc_type.py         # infer_doc_type()
│       │   └── formats/            # pdf.py, docx.py, markdown.py, text.py
│       ├── chunking/
│       │   ├── base.py             # ChunkingStrategy ABC, registry
│       │   ├── chunk.py            # Chunk dataclass (with from_text()), make_chunk_id()
│       │   └── strategies/         # recursive.py, token.py, semantic.py (dormant)
│       ├── embeddings/
│       │   ├── base.py             # EmbeddingProvider ABC, registry
│       │   └── providers/          # sentence_transformers.py, ollama.py
│       ├── llm/
│       │   ├── base.py             # LLMProvider ABC (generate, answer_from_context), registry, get_llm_provider_from_config()
│       │   ├── prompt.py           # build_grounded_prompt(), format_context()
│       │   ├── answer_check.py     # rejects an empty answer or one that only names files
│       │   └── providers/          # ollama.py, cloudflare.py
│       ├── retrieval/
│       │   ├── keyword.py          # BM25 keyword retrieval
│       │   ├── hybrid.py           # Reciprocal Rank Fusion, RetrievalMode candidate resolution
│       │   └── reranking.py        # cross-encoder reranker
│       ├── evaluation/             # golden set, metrics, runner, results (Story 1.6), pipelines.py (plain, agent, graph)
│       ├── mcp/
│       │   ├── server/             # MCP server (Story 2.2): app.py, context.py, tools.py, resources.py, failures.py
│       │   └── client/             # MCP client (Story 2.3): consumer.py (the call sequence), __main__.py (the command line)
│       │       └── transport/            # how the client reaches the server (2.3.7)
│       │           ├── base.py           # Connection base class, registry (MCP_CONNECTIONS, get_connection)
│       │           └── connections/      # stdio.py (StdioConnection), streamable_http.py (HttpConnection)
│       ├── registry.py             # Registry helper behind the seven registries (one `register` name)
│       ├── repo_paths.py           # find_repo_root, REPO_ROOT, NOTES_DIR
│       ├── text.py                 # one_line() for error messages
│       ├── rag/
│       │   ├── ingestion.py    # run_pipeline(): load -> chunk -> embed -> store -> retrieve
│       │   └── query.py        # answer_question(): retrieve -> rerank -> generate
│       └── scripts/            # operational CLI tools, run via `python -m eai.scripts.<name>`
│           ├── check_ollama.py
│           ├── check_env_sync.py   # pre-commit hook: .env.example <-> docker-compose.yml sync
│           ├── fill_model_cache.py # download the models; --check reports missing folders
│           ├── measure_chunking_and_batching.py  # one-off chunking-strategy/batching measurement script
│           ├── setup_errors.py     # one-line errors for setup failures of the ask commands
│           ├── smoke_checks.py     # the checks of make smoke and of the VM smoke test
│           ├── agents/             # agent_ask.py, multi_agent_ask.py, check_agents.py
│           ├── rag/                # rag_query.py, rag_eval.py
│           └── vector_db/          # check_chroma.py, check_qdrant.py, check_pgvector.py,
│                                   # check_persistence.py, reset_vector_db.py, compare_vector_dbs.py
├── eval/                       # golden_set.yaml, baselines/ (committed), results/ (git-ignored)
├── labs/                       # Story 2-4 and 2.1 learning scripts — historical/portfolio value,
│                                # not part of the production package
│   ├── llm_first_call.py, ml_pipeline.py, rag_stack_hello.py
│   ├── agents/                 # Story 3.1: agent memory and response time measurement
│   └── mcp/                    # the MCP labs (Story 2.1 onward): hello/, client/ and server/
│                                # (see "MCP hello server")
├── notebooks/                   # exploratory, cell-by-cell work — numeric-prefixed
│   │                             # (e.g. 05_advanced_chunking_hybrid_search.ipynb), committed to git
├── tests/                      # Test suite (mirrors src/eai/'s structure); conftest.py holds
│                               # the production-data guard
│   ├── support/                 # shared helpers: paths.py, production_guard.py (and its test)
│   ├── test_*.py                # tests for the modules at the root of src/eai/
│   └── fixtures/                # sample_docs/ + generate_sample_docs.py (multi-format test fixtures),
│                            # retrieval_eval/ (small corpus for the retrieval-only CI check)
├── scripts/                    # bash-only infra scripts (not part of the Python package)
│   ├── setup-venv.sh, verify-oci-infra.sh, verify-azure-infra.sh,
│   │   launch-oci-instance.sh, terminate-oci-instance.sh,
│   │   vm-bootstrap.sh, vm-smoke.sh, vm-ip.sh, vm-env.sh, mcp-inspect.sh
├── notes/                      # working notes and design decisions
├── infra/                      # Terraform IaC (oci/, azure/)
├── .devcontainer/              # Dev Container configuration
├── Dockerfile                  # stages: base, runtime-deps, dev (compose target), production
├── docker-compose.yml          # app, chroma; qdrant + pgvector in the `dbs` profile
├── .dockerignore               # keeps infra/, eval/results and other bulk out of the build
├── Makefile                    # `make help` lists every target
├── .github/workflows/dev-env.yml   # CI: build, ruff, retrieval-only check, full test suite, production image
├── .env.example                # Environment variable template (secrets/deployment)
├── config.yml                  # Tunable application defaults (version-controlled)
├── pyproject.toml              # Ruff + pytest configuration (incl. pythonpath = ["src"])
├── requirements.txt            # Runtime dependencies (pinned; no torch/CUDA, see Dockerfile)
├── requirements-dev.txt        # + pytest, ruff, pre-commit (includes requirements.txt)
├── requirements-notebooks.txt  # + Jupyter and notebook libraries (includes requirements-dev.txt)
└── requirements-lab.txt        # RAGAS lab extras (separate venv)
```
