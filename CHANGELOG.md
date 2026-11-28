# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Added
- Ruff, pytest, and pre-commit tooling for code quality
- Placeholder `src/main.py` and initial test structure
- `.env.example` template for environment configuration
- README restructured with Overview, Setup, Running Tests, and Project Structure sections
- CHANGELOG stub
- `Dockerfile` and `docker-compose.yml` for a containerized local dev environment
- `.devcontainer/devcontainer.json` for VS Code Dev Containers support, including a `postCreateCommand` to install/refresh dependencies on container creation
- `.vscode/settings.json` — Ruff format-on-save and pytest test discovery configuration
- `.vscode/extensions.json` recommending Python, Docker, and Dev Containers extensions for anyone opening the repo
- `notes/dev-environment.md` documenting the venv-vs-container isolation strategy
- Multi-stage `Dockerfile` (`base` → `deps` → `production`) for lean, cache-efficient builds; local dev targets the `deps` stage
- `.dockerignore` to keep the Docker build context clean
- `Makefile` with `up`, `down`, `shell`, `venv`, `check-ollama`, and `test` shortcuts
- `scripts/setup-venv.sh` — scripted virtual environment fallback path for contributors not using Docker, pinned to `python3.12` to match the container's Python version
- Ollama connectivity from inside the Dev Container: `extra_hosts` mapping (`host.docker.internal`), `curl` added to the base image, `OLLAMA_HOST` environment variable (reads from `.env` if present, falls back to `http://host.docker.internal:11434` otherwise)
- `src/llm_first_call.py` updated to build an explicit `ollama.Client(host=OLLAMA_HOST)` from the environment, replacing the implicit global client that always defaulted to `localhost`
- `scripts/check_ollama.py` healthcheck script for verifying Ollama connectivity from either the container or venv path
- `docs/maintenance.md` documenting Docker cleanup commands (`docker system df`, `container prune`, `image prune`, `builder prune`)
- README Setup section rewritten to cover both supported local dev paths (Docker/Dev Containers, recommended; plain venv, fallback), with links to `notes/dev-environment.md`
- `.github/workflows/dev-env.yml` — CI smoke test workflow: builds and starts the dev container, verifies Python version and key dependencies, runs the full `pytest` suite, and tears down, on every PR and push to `main`
- Confluence "Daily dev workflow" page updated with a Docker maintenance section
- Confluence "VS Code Environment Setup" page updated to reflect the Dev Containers workflow
- `restart: unless-stopped` and a `healthcheck` block added to the `app` service in `docker-compose.yml`, so Docker recovers automatically from an unexpected container crash and `docker compose ps` reports container health status
- `notes/dev-environment.md` updated with a note on container resilience: restart policy is configured and confirmed via `docker inspect`; live crash-simulation testing was inconclusive in this WSL2/Docker Desktop environment, documented as a known limitation rather than a misconfiguration
- "Cross-platform notes" section added to `notes/dev-environment.md`, documenting WSL2-specific behaviors (`host.docker.internal` resolution, git ownership after container-side operations, PID 1 signal delivery, Windows Firewall prompt) for contributors on other platforms
- `scripts/check_env_sync.py` — pre-commit check verifying `.env.example` stays in sync with variables referenced in `docker-compose.yml`, registered as a local `check-env-sync` pre-commit hook
- `src/rag_stack_hello.py` — hello-world smoke check confirming LangChain, LlamaIndex, and sentence-transformers are installed and usable (Story 4, 0.4.1)
- `chromadb` added as a Docker Compose service with a persistent volume, plus `CHROMA_HOST`/`CHROMA_PORT` in `.env.example`; `make check-chroma` Makefile target and `scripts/check_chroma.py` healthcheck (Story 4, 0.4.2)
- `src/document_loader.py` — document loading (LangChain `DirectoryLoader`/`TextLoader`) and chunking (`RecursiveCharacterTextSplitter`, 800/100 defaults), plus `tests/test_document_loader.py` (Story 4, 0.4.3)
- `src/vector_store.py` — Chroma connection, collection management, chunk upsert, and query/retrieval; `src/rag_pipeline_v0.py` tying load → chunk → embed → store → retrieve into one runnable script; `tests/test_vector_store.py` (Story 4, 0.4.4)
- `tests/test_retrieval_quality.py` — known-answer regression test for retrieval quality against `notes/` content (Story 4, 0.4.5)
- OCI Always Free tier account setup and IAM/compartments study notes (0.5.1)
- OCI CLI and Terraform CLI installed and verified, `capstone` OCI profile configured (0.5.2)
- Terraform module under `infra/oci/` provisioning a dedicated OCI compartment, IAM group, and policy (0.5.3)
- Terraform outputs (`compartment_id`, `group_id`, `policy_id`) for the OCI infrastructure module (0.5.4)
- Makefile targets `oci-plan`, `oci-apply`, `oci-output` with fail-fast check for OCI CLI config, plus `help` target and `.DEFAULT_GOAL` (0.5.4)
- `scripts/verify-oci-infra.sh` — known-state verification script for OCI compartment/group/policy (0.5.5)
- README "Cloud Foundations (OCI)" section documenting `infra/oci/` usage (0.5.6)
- `notes/oci-networking.md` — OCI networking study notes: VCN/subnet/gateway/security list concepts, IGW vs NAT vs Service Gateway vs DRG comparison, planned CIDR scheme (0.6.1)
- Hands-on lab notes documenting manual OCI CLI creation/inspection/teardown of VCN, subnet, IGW, route table, and security list, including a dependency-ordering gotcha (IGW deletion blocked while a route table rule still references it) (0.6.2)
- `infra/oci/main.tf` extended with `oci_core_vcn`, `oci_core_internet_gateway`, `oci_core_route_table`, `oci_core_security_list`, and `oci_core_subnet` resources — VCN (10.0.0.0/16) with a public subnet (10.0.1.0/24), SSH-only ingress security list; new `vcn_cidr`/`public_subnet_cidr` variables (0.6.3)
- Terraform outputs `vcn_id`, `public_subnet_id`, `internet_gateway_id`, `public_route_table_id`, `public_security_list_id` for the networking resources (0.6.4)
- `scripts/verify-oci-infra.sh` extended with VCN, subnet, IGW, route table, and security list verification checks (0.6.5)
- README "OCI Networking" section documenting the VCN/subnet/IGW/security list setup (0.6.6)
- `notes/oci-compute.md` — OCI compute study notes: Ampere A1 shape/Always Free limits, boot image decision, SSH key strategy distinct from the IAM signing key, links to Story 0.6 networking (0.7.1)
- Hands-on lab notes and dedicated SSH key pair (`~/.ssh/oci_capstone_compute`) for compute access; manual OCI CLI provisioning, SSH verification, Security List IP-scoping test, and clean teardown of a throwaway instance; `scripts/wait-for-a1-capacity.sh` retry-loop launcher for transient capacity/rate-limit/network errors (0.7.2)
- `infra/oci/main.tf` extended with `oci_core_instance.capstone_compute` and a `data.oci_identity_availability_domains` lookup, wired into the existing `capstone-public-subnet`; new `instance_shape`, `instance_shape_config`, `instance_image_id`, `ssh_public_key_path`, `instance_display_name` variables in `variables.tf` (0.7.3)
- Terraform outputs `instance_id`, `instance_display_name`, `instance_public_ip`, `instance_shape` for the compute instance (0.7.3, 0.7.5)
- Makefile targets `compute-output` and `compute-ssh` (0.7.3)
- `scripts/verify-oci-infra.sh` extended with compute instance state, shape, and public IP verification checks (0.7.5)
- README "Compute (OCI)" section documenting the compute instance setup and shape decision (0.7.6)
- Azure Free Account created and verified; `notes/azure-foundations.md` covering the Microsoft Learn AZ-900 fundamentals path and an OCI↔Azure concept mapping (0.8.1)
- Azure CLI installed and authenticated locally (`az login`); `azurerm` Terraform provider auth verified against a scratch config; auth-strategy decision (Azure CLI auth, Service Principal deferred) documented; Azure CLI added to the Environment tracker (0.8.2)
- Terraform module under `infra/azure/` provisioning a dedicated `azurerm_resource_group` ("capstone-ai-platform-rg", Australia Southeast) (0.8.3)
- Terraform outputs (`resource_group_id`, `resource_group_name`, `resource_group_location`) for the Azure infrastructure module (0.8.4)
- Makefile targets `azure-plan`, `azure-apply`, `azure-output` with fail-fast check for Azure CLI auth (0.8.4)
- `tags` block (`project`, `story`) added to the Azure resource group, to support a genuine drift-detection test (0.8.5)
- `scripts/verify-azure-infra.sh` — known-state verification script for Azure CLI auth, resource group state, location, and tags (0.8.5)
- README "Azure Foundations" section documenting `infra/azure/` usage and OCI↔Azure comparative takeaways (0.8.6)
- `qdrant` (`qdrant/qdrant:latest`, ports 6333/6334) and `pgvector` (`pgvector/pgvector:pg16`, port 5432) added as Docker Compose services alongside existing Chroma, with persistent volumes; `QDRANT_*`/`PGVECTOR_*` env vars in `.env.example`; `make check-qdrant`/`make check-pgvector` Makefile targets and `scripts/check_qdrant.py`/`scripts/check_pgvector.py` healthchecks, mirroring `check_chroma.py`; `qdrant-client`/`psycopg2-binary` added to `requirements.txt` (1.1.2)
- `src/vector_store_qdrant.py` and `src/vector_store_pgvector.py` — connect/upsert/query matching `src/vector_store.py`'s interface and deterministic chunk-ID scheme; `src/vector_db_comparison.py` — comparison runner indexing/querying the same document set across all three vector DBs with timing (1.1.3)
- `src/vector_db_adapters.py` — shared `VectorDBAdapter` interface (`ChromaAdapter`/`QdrantAdapter`/`PgvectorAdapter`) with `connect()`/`reset()`/`upsert()`/`query()`; comparison runner refactored to loop over `get_all_adapters()`; results saved to structured JSON (`notes/vector_db_comparison_results.json`) instead of console-only output; `reset()` added to each adapter for a clean, repeatable benchmark run (1.1.4)
- 28 mocked unit tests (point-ID/chunk-ID determinism, idempotent upserts, correct SQL/API construction, adapter wiring, connection-failure edge cases) across `tests/test_vector_store_qdrant.py`, `tests/test_vector_store_pgvector.py`, `tests/test_vector_db_adapters.py`; live known-answer retrieval test set (2 queries) in `tests/test_vector_db_comparison_quality.py` (1.1.5)
- `notes/vector-databases-overview.md` reorganized into a topic-based design doc (Summary/Concepts/Setup/Implementation/Decisions/Test Results/Known Limitations/Status); README "Vector Databases Overview" section; `docs/portfolio-highlights.md` — new Story 1.1 entry (1.1.6)
- `notebooks/02_embeddings_chunking_exploration.ipynb` comparing Character/Recursive/Token splitters on real content; `nomic-embed-text` pulled via Ollama and confirmed live via `/api/embeddings` (768-dim); `langchain-text-splitters`, `tiktoken`, `ollama` packages installed (1.2.2)
- `src/chunking.py` (core: `Chunk` dataclass, `make_chunk_id` content-hash IDs, `ChunkingStrategy` ABC, `@register_strategy`, `get_chunking_strategy`) + `src/chunking_strategies/` (`recursive.py`, `token.py`) — self-registering plugin pattern (1.2.3)
- `src/embeddings.py` (core: `EmbeddingProvider` ABC, `@register_provider`, `get_embedding_provider`) + `src/embedding_providers/` (`sentence_transformers.py` — 384-dim production default, `ollama.py` — 768-dim comparison option) (1.2.3)
- `src/vector_db_adapters.py` extended with `@register_adapter`/`get_all_adapters`/`get_adapter`; `src/vector_store_adapters/` package (`chroma.py`, `qdrant.py`, `pgvector.py`); `src/reset_vector_db.py` — generic reset CLI for any/all registered adapters (1.2.3)
- Re-chunking on document edit: `get_ids_for_source()`/`delete()` added to every adapter; `reconcile_source_chunks(adapter, source_id, new_chunks)` helper — diffs old vs new chunk IDs per document, deletes orphans, upserts the rest (1.2.4)
- Real Ollama batching: `OllamaEmbeddings.embed()` switched from a looped single-prompt `/api/embeddings` call to the genuine batch endpoint `/api/embed`; fail-fast error handling (embedding call failures wrapped in `RuntimeError` with provider/model/batch-size context); `validate_chunk_size_overlap()` centralized into `ChunkingStrategy`'s base `__init__` (1.2.4)
- New test files with zero prior coverage: `tests/test_chunking.py`, `tests/test_embeddings.py` (includes a dead-config regression test), `tests/test_rag_pipeline_v0.py`; new live integration test `tests/test_reconciliation_live.py`; `collection_name`/`table_name` restored as an optional constructor param on all three vector store adapters, for test isolation; `scripts/measure_1_2_5.py` — one-off measurement script for chunking-strategy retrieval comparison and batching performance (1.2.5)
- `src/settings.py` — `DeploymentSettings` (reads `.env`, secrets/deployment values) and `AppConfig` (reads `config.yml`, tunable defaults: `vector_db`, `chunking.strategy`/`chunk_size`/`chunk_overlap`, `embedding.provider`/`model_name`); `config.yml` — new version-controlled tunables file at repo root (1.2.6)
- `rag_pipeline_v0.py`'s vector DB adapter is now config-selectable via `get_adapter(config.vector_db, embedder)`, reversing Story 1.1's hardcoded-Chroma default (1.2.6)
- Makefile targets `rag-demo`, `compare-dbs`, `reset-db` (with a `DB`-not-set guard clause) (1.2.6)
- `pgvector` healthcheck (`pg_isready`) added to `docker-compose.yml`; `app`'s `depends_on` switched to long-form with `condition: service_healthy` for `pgvector`, closing a container-startup race condition (1.2.6)
- `PGVECTOR_PASSWORD` added to `.github/workflows/dev-env.yml` (job-level `env`), fixing `test_vector_db_comparison_quality.py`'s 2 tests skipping in CI despite passing locally (1.2.6)
- `src/eai/` — the production package, importable directly as `eai.*` (not `src.eai.*`) via `PYTHONPATH=src` rather than a real packaging/`pip install -e .` setup, since this project is a single containerized app, never distributed as an installable library; `PYTHONPATH` set via the Dockerfile's `ENV` for everything that runs in the container, and via `pyproject.toml`'s `[tool.pytest.ini_options] pythonpath = ["src"]` for a plain host-venv `pytest` run (1.2.7)
- `src/eai/scripts/` subpackage consolidating every operational CLI tool — the 4 `check_*.py` healthchecks, `check_env_sync.py`, `measure_1_2_5.py`, `reset_vector_db.py`, `vector_db_comparison.py` — previously scattered across a top-level `scripts/` dir and flat `src/`; all now run via `python -m eai.scripts.<name>` (1.2.7)
- `labs/` (repo root, not under `src/`) holding the Story 2-4 learning scripts (`llm_first_call.py`, `ml_pipeline.py`, `rag_stack_hello.py`) — kept for historical/portfolio value, explicitly not part of the production package (1.2.7)
- Makefile target `measure-1-2-5` for `scripts/measure_1_2_5.py`, which had no target before this Story (1.2.7)
- README "Why `eai`, not `src.eai`" section documenting the `PYTHONPATH` mechanism (1.2.7)
- `notes/rag-v1-ingestion-overview.md` — research notes on multi-format document ingestion: LangChain per-format loaders vs. `unstructured`'s `partition()`, LangChain's `index()`/`RecordManager` API compared against the existing `reconcile_source_chunks()` approach (1.3.1)
- `tests/fixtures/generate_sample_docs.py` — deterministic, pure-Python (`fpdf2`/`python-docx`, no system dependencies) generator for multi-format test fixtures (`architecture.pdf`, `design-notes.docx`, `readme-sample.md`, `existing.txt`); `notebooks/03_multi_format_ingestion_exploration.ipynb` comparing extraction quality/metadata across all four loaders plus Markdown `mode="single"` vs `mode="elements"` (1.3.2)
- `src/eai/document_loader.py` — `DocumentLoader` ABC, `@register_loader` self-registering decorator, `get_loader_for_path()`/`get_supported_extensions()` registry, `UnsupportedFileTypeError`; `src/eai/loaders/` package (`pdf.py`, `docx.py`, `markdown.py`, `text.py`) wrapping `PyPDFLoader`/`Docx2txtLoader`/`UnstructuredMarkdownLoader`/`TextLoader` respectively behind the common `LoadedDocument` shape (1.3.3)
- `IngestionResult` (loaded/skipped-unsupported/errored tracking with a `.summary()` report) — `load_documents()` now returns `tuple[list[LoadedDocument], IngestionResult]` instead of a bare list, and dispatches every file in a directory through its registered format loader (PDF/DOCX/Markdown/TXT) with per-file error isolation, rather than the 1.3.3-era `.md`-only compatibility shim (1.3.4)
- `VectorDBAdapter.get_all_known_sources()` (implemented for Chroma via metadata scan, Qdrant via unfiltered scroll, pgvector via `SELECT DISTINCT`) plus orphan-cleanup wiring in `run_pipeline()` — detects and removes chunks for source files deleted from disk since the last run, closing a gap `reconcile_source_chunks()` alone didn't cover (1.3.4)
- `get_chunking_strategy_from_config(config: AppConfig)` in `src/eai/chunking.py` — config-first convenience wrapper mirroring `get_embedding_provider_from_config()`, closing a symmetry gap where only the embedder had one (1.3.4)
- `tests/test_loaders.py` — mocked unit tests per loader plugin (dispatch correctness, `.content`/`.metadata` mapping, case-insensitive extension matching); `tests/test_ingestion_e2e.py` — live end-to-end multi-format ingestion + retrieval test against a dedicated Chroma test collection (1.3.5)
- `tests/fixtures/sample_docs/corrupted.pdf` (deliberately invalid PDF bytes, for error-isolation testing) and `tests/fixtures/sample_docs/real_world.pdf` (NISTIR 7136, a public-domain NIST Interagency Report, for genuine PDF extraction-quirk testing beyond the synthetic fixture) (1.3.5)
- `tests/test_document_loader.py` extended with unsupported-extension reporting, per-file error isolation, a `source`-metadata normalization regression test (relative vs. absolute `source_dir` parity), and a full-four-format test; `tests/test_rag_pipeline.py` extended with dedicated coverage for the orphan-cleanup deletion path (previously exercised only manually) and the new `strategy`/`adapter` override parameters (1.3.5)
- `strategy`/`adapter` parameters added to `run_pipeline()`, following the same override-if-not-`None` pattern as the existing `embedder` parameter (1.3.6)
- `src/eai/registrations.py` — single module importing all four plugin-registration packages (`chunking_strategies`, `embedding_providers`, `loaders`, `vector_store_adapters`) for their `@register_*` side effects, replacing four separate imports at every entry point (1.3.6)
- `pyproject.toml`'s `[tool.pytest.ini_options]` — `filterwarnings` entry suppressing the known, accurate `langchain-community` sunset deprecation warning (scoped to that one message, not a blanket suppression) (1.3.5)
- RAG v1 retrieval + generation pipeline (`eai/rag_pipeline.py::answer_question()`),
  `eai/llm_providers.py`/`eai/generation_providers/` (Ollama provider), `eai/prompts.py`
- `doc_type` metadata tagging (`eai/document_loaders.py::infer_doc_type()`) and
  Chroma-only query-time filtering, resolving the corpus self-reference issue open
  since 1.3.5
- CLI: `make rag-query QUESTION="..." [K=] [DOC_TYPE=]`
- `AppConfig`: nested `LLMConfig`/`RetrievalConfig` under `config.yml`'s new `llm:`/
  `retrieval:` sections
- `tests/test_generation_quality.py` — live end-to-end generation tests
- `notes/advanced-chunking-hybrid-search-overview.md` — study notes plus the Story 1.5 outcome
  (1.5.1, 1.5.6); `notebooks/05_advanced_chunking_hybrid_search.ipynb` (1.5.2)
- `SemanticChunkingStrategy` (`eai/chunking_strategies/semantic.py`), BM25 keyword search
  (`eai/keyword_search.py`, `rank_bm25`), and Reciprocal Rank Fusion (`eai/hybrid_retrieval.py`)
  (1.5.2, 1.5.3). Semantic chunking is implemented and tested but not used and not enabled by
  default
- `VectorDBAdapter.get_all_chunks()` — implemented for Chroma; Qdrant and pgvector raise
  `NotImplementedError`, matching their comparison-only scope (1.5.3)
- `RetrievalMode` (`vector` | `keyword` | `hybrid` | `all`) and an independent cross-encoder
  reranker (`eai/reranking.py`), configured via `config.yml`'s `retrieval.mode` and
  `reranker.enabled` (1.5.4)
- Unit coverage for semantic chunking, keyword search, RRF, reranking, `get_all_chunks()` across
  all three adapters, and candidate resolution across all four retrieval modes; fix-confirmation
  tests for the `oci-compute-shape` generation case (1.5.5)
- `rag_query.py` `--mode` and `--reranker/--no-reranker` overrides, exposed as `make rag-query`'s
  `MODE=` and `RERANK=` options, for comparing retrieval modes and reranking without editing
  `config.yml` (1.5.6)
- `rank_bm25` and `langchain_experimental` added to the CI smoke test's dependency import check (1.5.6)
- `notes/rag-evaluation-overview.md` and `notebooks/06_rag_evaluation.ipynb` — RAG evaluation study, the RAGAS/local-judge lab and its qualification gate (not met, so no LLM judge is adopted), and the harness write-up with baseline and comparison results (1.6.1, 1.6.2, 1.6.6)
- `answer_question()` now also returns the retrieved chunk texts (`contexts`) alongside `answer` and `sources`, so retrieval can be scored (1.6.3)
- `eai/evaluation/` — judge-free RAG evaluation: golden-set loading and validation, keyphrase/abstention/Hit@k/Recall@k/MRR metrics, a runner with pass/fail/xfail/xpass/error statuses, config binding (`evaluate`, `with_overrides`) and result files; `eval/golden_set.yaml` (9 cases) and `config.yml`'s `evaluation:` section (1.6.3)
- `eai.scripts.rag_eval` CLI and `make rag-eval ARGS="..."` — mode/reranker overrides, `--compare`, `--repeats`, `--k`, `--strict`, result JSON under `eval/results/` (git-ignored); committed baseline `eval/baselines/baseline.json`; `llm.keep_alive` setting so a run keeps the model loaded between questions (1.6.4)
- `tests/conftest.py` + `tests/production_guard.py` — a session-wide guard that fails the test run if the production `capstone_docs` collection changes (proved with a probe that added one chunk: 483/98 -> 484/99); `tests/test_import_smoke.py` (every script and every third-party import in `src/` imports); fake-based tests for `reset_vector_db`, `check_env_sync`, `check_chroma`, `check_qdrant`, `check_pgvector`, `check_ollama` and the `rag_query` CLI; metrics edge-case tests; `tests/test_evaluation_live.py` — the golden set end to end against a dedicated collection, skipped without Chroma or Ollama (1.6.5)
- `notes/containerization-overview.md` - Story 1.7 study, lab, decisions, per-sub-task implementation logs, outcome section and the carried-forward table with a final outcome for every item (1.7.1 to 1.7.6)
- Compose profile `dbs` (Qdrant, pgvector) with `make up-dbs`; `make logs`, `make ps`, `make clean`, `make check-mount` (1.7.4)
- Healthchecks for Chroma and Qdrant (a `/proc/net/tcp` listening-socket check, because the images have no curl, wget or python) and for the app (HTTP heartbeat against Chroma); `depends_on` uses `condition: service_healthy` (1.7.4)
- `hf-cache` named volume with `HF_HOME=/hf-cache`, so the embedding and reranker models survive container recreation (1.7.3)
- `requirements-dev.txt` (17 packages) and `requirements-notebooks.txt` (91 packages), split from the old single `pip freeze` (1.7.3)
- `live` pytest marker and `make test-fast` (321 passed, 15 deselected, 130.34s against 11m26s for `make test`); `make persistence-check` (`eai.scripts.persistence_check`) seeds Chroma, recreates its container and verifies the data survived (1.7.5)
- `tests/test_retrieval_eval.py` with a six-document fixture corpus in `tests/fixtures/retrieval_eval/` (Hit@k, Recall@k and MRR with a stub LLM; fails rather than skips when Chroma is unreachable) and a CI step that runs it before the full suite; `tests/test_path_constants.py` (11 tests); an image smoke test that all five plugin registries are populated (1.7.5)
- `HOST_UID` and `HOST_GID` build arguments, documented in `.env.example`, set from `id -u` / `id -g` in CI (1.7.5)
- README "Running in containers" section: services, commands, volumes and troubleshooting for Chroma persistence, a stale bind mount, Ollama reachability, build failures, ports and permissions (1.7.6)
- `make rag-eval` options `--top-k` (chunks retrieved and passed to the generator) and `--candidate-depth` (candidates before fusion or reranking), with matching `top_k` and `candidate_depth` parameters on `with_overrides`; nine tests (1.7.7)
- `notes/package-layout-overview.md` — Story 1.9 inventory, target layout, old-to-new path table, baselines, per-sub-task results, lessons and deferred items (1.9.1 to 1.9.6)
- Characterization tests that pin the exact grounded prompt text, whitespace included, so a change to it must be deliberate (1.9.7)
- `llm.prompt` in `config.yml` and `AppConfig` (`PromptConfig`: `template`, `source_format`, `context_separator`): the grounded prompt text and the per-chunk citation format are now configuration, a documented exception to Story 1.9's no-config-change rule. The defaults reproduce the previous hard-coded prompt exactly (pinned by tests); a template without `{context}` / `{question}` or a source format without `{source}` / `{text}` fails at load. Placeholders are filled in one pass over the template, so chunk text that contains `{question}` is not substituted. Every evaluation results file now records the prompt used (1.9.7)
- `notes/oci-deployment-overview.md` - Story 1.8 study, lab, decisions, test results, known limitations (each tagged measured, single run, estimate, untested or third-party), open questions and the carried-forward table (1.8.1 to 1.8.6)
- `docker-compose.prod.yml`: production stack for the OCI VM. Chroma runs permanently (`restart: unless-stopped`, 512m); the app is a CLI image run as one-off containers (`cli` profile, 700m); no ports are published (1.8.3)
- `scripts/vm-bootstrap.sh`: installs Docker and the Compose plugin, adds the login user to the `docker` group, creates a permanent 2 GB swapfile and the deploy directory; safe to run more than once (1.8.3)
- `make deploy-bootstrap`, `deploy-image`, `deploy-sync`, `deploy-up`, `deploy-index`, `deploy-query`, `deploy-status`, `deploy-down` and `deploy-stack`, which run over SSH with the VM address read from `terraform output` (1.8.3)
- `cloudflare` LLM provider (`eai/llm/providers/cloudflare.py`, Cloudflare Workers AI over `urllib`) and the `EAI_LLM_PROVIDER` / `EAI_LLM_MODEL_NAME` overrides in `AppConfig.load()`; 8 override tests and 15 provider tests, so `make test-fast` went from 339 to 362 passed (1.8.4)
- `eval/baselines/vm-cloudflare-llama32-3b.json`: VM golden-set baseline over 3 runs with `@cf/meta/llama-3.2-3b-instruct` (6 pass, 1 fail, 1 xfail, 1 xpass; hit 1.00, recall 1.00, MRR 0.81) (1.8.4)
- README "Deploying to OCI" section: command table, one-time setup by hand and VM troubleshooting, written from the commands actually run and not yet proven on a clean second VM (1.8.6)
- `scripts/vm-smoke.sh` and `make deploy-smoke`: a health check run over SSH that exits non-zero on failure (1.8.4)
- `scripts/launch-oci-instance.sh`, `scripts/terminate-oci-instance.sh` and `scripts/vm-ip.sh`, with `make vm-launch`, `vm-terminate` and `vm-ip`: launch and terminate extra OCI instances by name and look up a VM's IP by name; the launch script reads the compartment, subnet, availability domain and image from the existing setup, suggests the next free name when one is taken, and reuses the retry loop for "out of capacity". Tested on `VM.Standard.E2.1.Micro`; the A1 path is untested
- `VM_NAME=<name>` for the `deploy-*` targets, so any VM can be targeted without copying its IP; without it the first VM is used as before
- `scripts/vm-env.sh` and `make vm-env`: create `~/eai/.env` from hidden prompts, switch `HF_HUB_OFFLINE` on and off (refusing unless both models are cached) and list key names, without showing secrets
- `scripts/vm-smoke.sh` now also loads the reranker and the embedding provider, so a model missing from the offline cache fails the check
- `eval/baselines/vm2-cloudflare-llama32-3b.json`: golden-set baseline from the second VM over 3 runs, matching the first VM's counts and metrics
- `notes/mcp-overview.md`: MCP protocol fundamentals from the spec revision 2026-07-28 and the Python SDK v2 documentation (stateless requests with `_meta`, `server/discover`, stdio and Streamable HTTP, tools, resources and prompts) (2.1.1)
- `notebooks/07_mcp_fundamentals.ipynb`: lab record of the SDK exercised in a throwaway environment (in-memory, stdio and URL clients, the Inspector, curl against Streamable HTTP); project requirements unchanged (2.1.2)
- `mcp` 2.3.0 and 11 supporting packages pinned in `requirements.txt` (the runtime file), and `test_mcp_sdk_is_importable` in `tests/test_import_smoke.py`; checked with a throwaway container, both images and a fresh venv (2.1.3)
- `labs/mcp_hello_server.py` (tools `add` and `fail`, resource `greeting://{name}`; stdio by default, `--transport streamable-http --port <n>`), `labs/mcp_hello_client.py` (`--mode stdio|url`), `scripts/mcp-inspect.sh` (needs Node 22.19 or newer) and the make targets `mcp-hello-server`, `mcp-hello-client` and `mcp-inspect` (2.1.4)
- Tests of the hello server over real stdio and Streamable HTTP subprocesses, error paths, leftover-process checks that read `/proc`, and tests of `scripts/mcp-inspect.sh` with fake `node`, `npx` and `mcp` commands (2.1.5)
- MCP test files consolidated: shared helpers in `tests/mcp_test_helpers.py`, one set of cases run against the in-memory, stdio and HTTP clients in `tests/test_mcp_hello_shared_cases.py`, raw JSON-RPC tests over stdio (`tests/test_mcp_hello_stdio_raw.py`) and over HTTP (`tests/test_mcp_hello_http_raw.py`, which covers the required `_meta` and the `Mcp-Method` and `Mcp-Name` header checks); 22 MCP tests, and `make test-fast` went from 388 to 385 passed (2.1.6)
- A raw HTTP case for an omitted `Mcp-Name` header (`tests/test_mcp_hello_http_raw.py`) and a smoke test for `labs/mcp_hello_client.py` in stdio mode (`tests/test_mcp_hello_client_script.py`); `make test-fast` went from 385 to 387 passed; the 2.2 tool and resource design and the closed, accepted and deferred open items are in `notes/mcp-overview.md` (2.1.7)
- `eai.mcp_server` (`python -m eai.mcp_server`, `make mcp-server`, version 0.2.0): an MCP server over stdio and streamable HTTP with two tools (`search`, `ask`) and eight `eai://` resources on the Chroma collection; `VectorDBAdapter.count()`, `get_all_sources_info()`, `get_source_info()`, `get_chunks_for_source()` and `get_chunk()` (Chroma only), and `retrieval.max_results` (default 50) (2.2.3, 2.2.4)
- Tests for the MCP server: fakes, the SDK client in memory, and live cases in memory, over stdio and over HTTP on a fixture collection of its own (`tests/mcp_server_fixture.py`), raw HTTP header and `_meta` rules, an unreachable model and an invalid mode; shared helpers in `tests/mcp_test_helpers.py` and `tests/paths.py` (2.2.5, 2.2.6)
- README section "MCP server (Story 2.2)"; `notes/mcp-overview.md` extended with the 2.2.3 to 2.2.6 sections, outcome, known limitations and open questions (2.2.6)
- `make mcp-inspect MCP_INSPECT_SERVER=hello|eai` and `MCP_INSPECT_ARGS`: `scripts/mcp-inspect.sh` takes `hello` (default, as before) or `eai`, which opens the MCP Inspector's web UI on the real server (`python -m eai.mcp_server` in the app container) through `npx`; 6 new tests with a fake `docker` and a fake `npx` (12 in `tests/test_mcp_inspect_script.py`) (2.2.7)
- `MAX_ATTEMPTS` (default 0 = no limit; exit code 3 when the limit stops the script) and overridable retry intervals in `scripts/launch-oci-instance.sh`; `tests/test_launch_oci_instance_script.py` (7 tests with fake terraform and OCI CLI commands) (2.2.7)
- README "Inspect it" under "MCP server (Story 2.2)": the Inspector's web UI and CLI commands, the CLI's `--connect-timeout` and `--protocol-era modern`, and the web UI's fixed 60 s tool-call limit (2.2.7)
- `notes/mcp-overview.md` and `notes/oci-deployment-overview.md`: 2.2.7 sections (the Inspector run, protocol era findings, the VM refresh, the swap-off run, the A1.Flex run and the model comparison), an updated carried-forward table and new known limitations (2.2.7)
- `eai.mcp.client` (`python -m eai.mcp.client`, `make mcp-ask QUESTION='...' [K=] [DOC_TYPE=] [MCP_COLLECTION=<name>] [SHOW_HITS=true] [MCP_URL=<url>]`): a small client that starts the MCP server over stdio, calls `ask` (and `search` with `--show-hits`) and prints the answer and the source names; failures map to exit codes 1 (tool error), 3 (server failed to start or unreachable) and 4 (timeout, unexpected result or any other exception); 29 tests (21 consumer, 8 stdio); built as `eai.mcp_client` (2.3.3)
- `--url` / `MCP_URL`: the client can connect to a server that is already running over streamable HTTP (`eai/mcp/client/streamable_http.py`); every `httpx2.NetworkError` becomes `ServerUnreachable` (exit 3) with the class name in the message, and `main()` prints any other exception as one `Error:` line with exit 4 instead of a traceback; 21 tests (17 for the HTTP transport, 4 for the catch-all) (2.3.4)
- `--host` for the MCP server (default `127.0.0.1`) and `MCP_HOST` in `make mcp-server`; the `app` service publishes `127.0.0.1:3001:3001`. A server bound to `127.0.0.1` inside the container got no reply from the host through that port; bound to `0.0.0.0` it answered (single runs) (2.3.4)
- `tests/ollama_stub.py` (a fake Ollama chat endpoint) with 2 tests, two stub-backed `ask` tests (over stdio and over HTTP) and a real-model `ask` test that skips when Ollama is unreachable or the model is not pulled, all in `tests/test_mcp_server_errors.py` (5 tests, marked `live`); `make test-fast` went from 616 to 645 passed (2.3.4)
- `tests/test_mcp_package_paths.py`: pins the module paths under `eai.mcp`, that the old paths are gone, the folder layout, that `import mcp` reaches the SDK from the project folder and from `src/`, and that `python -m eai.mcp.server --help` runs (15 tests, 16 after 2.3.6) (2.3.5)
- `notes/mcp-overview.md`: the 2.3.3 to 2.3.6 sections (design, results, the table of eight deliberate breaks, the `import mcp` measurement), the Story 2.3 outcome with the remote-access follow-up, updated known limitations and open questions; `notes/capstone-progress-log.md`: the Story 2.3 entry and the CI figures of #147 to #154; README: `make mcp-ask`, `MCP_URL`, `MCP_HOST`, the exit codes and the `eai/mcp` tree (2.3.6)
- `eai.mcp.client.transport`: the client's ways of reaching the server as plugins, in the style of the other plugin domains. `transport/base.py` holds `Connection`, `register_connection`, `get_connection` and `DEFAULT_START_TIMEOUT`; the plugin package `transport/connections/` holds `stdio.py` (`StdioConnection`, registered as `stdio`) and `streamable_http.py` (`HttpConnection`, registered as `http`). `Connection.ask` holds the shared flow (the start-timeout scope, `run_question`, the failure translation); a plugin supplies `open_client()` and `map_leaves()`. `register_connection` raises on a duplicate name (the older registries overwrite silently; making them consistent is a separate follow-up). 16 tests in `tests/test_mcp_client_transport_base.py`; the non-live MCP tests went from 240 to 265 passed and `make test-fast` from 661 to 686 passed (single runs), CI 763 passed, 6 skipped, 1 xfailed (2.3.7, PR #156)

### Changed
- IAM policy for `capstone-admins` narrowed from broad `manage all-resources` to scoped resource-type-family statements (instance-family, virtual-network-family, object-family, volume-family) plus `read all-resources`, following least-privilege review (0.5.4)
- `src/vector_store.py`, `vector_store_qdrant.py`, `vector_store_pgvector.py` consolidated directly into their respective adapters (`ChromaAdapter`/`QdrantAdapter`/`PgvectorAdapter`); raw modules deleted (1.2.4)
- `tests/test_vector_store.py`/`_qdrant.py`/`_pgvector.py` consolidated into `tests/test_vector_db_adapters.py`, matching the 1.2.4 production-code consolidation; all test intent (SQL content checks, the qdrant-client 1.19.0 regression comment) preserved (1.2.5)
- `get_embedding_provider_from_env()` renamed to `get_embedding_provider_from_config(config: AppConfig | None = None)`, reading `config.embedding.provider`/`.model_name` from `AppConfig` instead of env vars, across `src/embeddings.py` and every call site (`src/embedding_providers/ollama.py`'s `OLLAMA_HOST`, `vector_store_adapters/chroma.py`/`qdrant.py`/`pgvector.py`'s connection settings, `src/rag_pipeline_v0.py`, `src/vector_db_comparison.py`, `src/reset_vector_db.py`) (1.2.6)
- `.env.example` and local `.env` — `CHUNKING_STRATEGY`/`CHUNK_SIZE`/`CHUNK_OVERLAP` and `EMBEDDING_PROVIDER`/`EMBEDDING_MODEL_NAME` removed, migrated to `config.yml` (1.2.6)
- `Makefile` `help` block reordered to match `.PHONY`/target-definition order exactly, and completed with a missing `venv` line (1.2.6)
- Makefile's `check-ollama`/`check-chroma`/`check-qdrant`/`check-pgvector` targets switched from direct file-path invocation (`python scripts/check_X.py`) to module invocation (`python -m eai.scripts.check_X`); `rag-demo`/`compare-dbs`/`reset-db` updated from `src.X`/`src.rag_pipeline_v0`-style paths to `eai.rag_pipeline_v0`/`eai.scripts.vector_db_comparison`/`eai.scripts.reset_vector_db` (1.2.7)
- `.pre-commit-config.yaml`'s `check-env-sync` hook entry updated from `python3 scripts/check_env_sync.py` to `env PYTHONPATH=src python3 -m eai.scripts.check_env_sync`, following the file's move into `eai/scripts/` (1.2.7)
- `.github/workflows/dev-env.yml`'s "Smoke test — dependencies installed" step expanded from `ollama, pytest` (unchanged since Story 3, never grown through Stories 4/1.1/1.2 despite the dependency surface growing substantially) to also import `yaml, pydantic_settings, chromadb, sentence_transformers, qdrant_client, psycopg2` — every third-party package the app actually imports, so a broken install fails fast at the smoke-test step rather than only surfacing deep into the full `pytest` run (1.2.7)
- `requirements.txt` trimmed of `llama-index`, `llama-index-embeddings-openai`, `llama-index-llms-openai`, `llama-index-workflows`, and `openai` — confirmed via a repo-wide grep that only `llama_index.core.Document` is ever imported (by `labs/rag_stack_hello.py`) and `openai` itself is never imported directly anywhere; `llama-index-core` (and its own transitive dependency `llama-index-instrumentation`) kept (1.2.7)
- README updated throughout for the new `eai`/`eai.scripts`/`labs` module paths; "Extending the Platform", "Embeddings & Chunking", and "RAG Pipeline (v0)" sections revised; Project Structure diagram rewritten (1.2.7)
- `.md` ingestion migrated from raw-text `TextLoader` reading to the `MarkdownLoader` plugin, for consistency with every other supported format (previously a deliberate raw-text special case) (1.3.4)
- `src/eai/rag_pipeline_v0.py` renamed to `src/eai/rag_pipeline.py` (and `tests/test_rag_pipeline_v0.py` → `tests/test_rag_pipeline.py`); `src/eai/scripts/measure_1_2_5.py` renamed to `src/eai/scripts/measure_chunking_and_batching.py` (and its `Makefile` target `measure-1-2-5` → `measure-chunking`) — both names had drifted from what the files actually do, mirroring naming already moved away from Story/Sub-task-number coupling elsewhere in the project (1.3.6)
- `document_loader.py` renamed to `document_loaders.py` (plural) to avoid a naming collision introduced mid-1.3.3 between the old `.txt`-only loader module and the new `DocumentLoader`/`register_loader` architecture (1.3.3)
- `src/eai/chunking.py`'s stale `from src.eai.settings import AppConfig` corrected to `from eai.settings import AppConfig` — the incorrect form had been silently creating two divergent `AppConfig` classes at runtime via an implicit namespace-package fallback, invisible until surfaced while restoring test coverage in 1.3.4 (1.3.4)
- `make rag-query` output cleaned up: command echo suppressed, Hugging Face progress bars and warnings silenced via environment variables, and repeated sources collapsed (`oci-compute.md (x5)`) (1.5.6)
- Production retrieval defaults set to `reranker.enabled: true` with `retrieval.mode: vector`,
  after testing showed reranking alone fixes the Story 1.4 generation failure in every mode
  (1.5.4, 1.5.5)
- The `oci-compute-shape-generation-primacy-bias` `xfail` pinned to its exact original failing
  configuration so it remains a true regression marker (1.5.5)
- `tests/test_retrieval_quality.py` and `tests/test_generation_quality.py` now assert a non-empty document load right after `load_documents("notes")`, so a wrong working directory fails with a clear message instead of indexing nothing (1.5.7)
- `rag_query.py` resolves its overrides through `with_overrides()` (validated like config values) and `main(argv, *, config=None)`; `reset_vector_db.py`, `check_env_sync.py` (anchored on the repo root, returns an exit code) and `check_ollama.py` (returns an exit code instead of calling `sys.exit()`, reads `OLLAMA_HOST` at call time) now have testable entry points (1.6.5)
- `requirements.txt`: removed `ragas` and the 18 packages only it needed (`langchain`, `langgraph*`, `instructor`, `openai`, `datasets`, `pyarrow` and others), since Story 1.6 decided against RAGAS LLM metrics; this also removes the `langchain-community` pin conflict between `ragas` (needs `<0.4.2`) and `langchain-experimental` (needs `>=0.4.2`). `requirements-lab.txt` records the extra packages needed to re-run `notebooks/04` and `notebooks/06` in a separate venv, and both notebooks carry a note saying so (1.6.7)
- Chroma volume mounted at `/data` (was `/chroma/chroma`) and images pinned: `chromadb/chroma:1.5.9`, `qdrant/qdrant:v1.19.1` (1.7.3)
- `Dockerfile` rewritten as `base` -> `runtime-deps` -> `dev` (the compose target) and `production`, with CPU-only torch 2.13.0, pip retry/timeout/resume settings and cache mounts, the spaCy model in its own layer, no `git`, and a non-root user `app`. Per-image size 10.5GB -> 3.17GB (production) / 3.29GB (dev); content size 3.43GB -> 695MB / 727MB (1.7.3, 1.7.4)
- `requirements.txt` is runtime only (162 packages; no torch, CUDA or triton; `tiktoken` added); `llama-index-core` moved to `requirements-notebooks.txt`; `scripts/setup-venv.sh` installs CPU torch first and then `requirements-notebooks.txt` (1.7.3)
- `.dockerignore` excludes `infra` and `eval/results` (build context 414MB -> 5.3MB) (1.7.3)
- Published ports bound to `127.0.0.1` (pgvector on host port 5433), memory limits from measured peaks (app 2g, qdrant 1g, chroma 512m, pgvector 512m); `make down` and `make clean` use `--profile dbs`; `make test`, `check-qdrant`, `check-pgvector` and `compare-dbs` depend on `up-dbs` (1.7.4)
- `rag_eval` prints a clear message when Chroma is unreachable, and the production-data guard reports `absent - run make rag-demo to create it` (1.7.4)
- `eval/golden_set.yaml`: `extra-hosts-host-gateway` marked `known_failing` with its confirmed cause (the model never writes the literal `host-gateway` although retrieval ranks the right chunk first); known-failing cases are excluded from the pooled averages, so the baseline mrr reads 0.81 (1.7.5)
- README: Option A, Running Tests (timings, `make test` / `make test-fast`) and Project Structure updated for the container setup (1.7.6)
- `run_pipeline` in `eai.rag_pipeline` split into `_reconcile_documents`, `_remove_deleted_sources`, `_print_ingestion_summary` and `_print_query_results`; behaviour and printed output unchanged (checked by diffing `make rag-demo` output before and after) (1.7.7)
- `retrieval.top_k` and `hybrid_search.candidate_depth` now reject values below 1, like `evaluation.k` and `evaluation.repeats` (1.7.7)
- `.devcontainer/devcontainer.json`: removed `postCreateCommand`, which repeated the dev requirements install the image already does at build time (1.7.7)
- README: `--top-k` and `--candidate-depth` in the evaluation flags, and a troubleshooting entry for the Dev Container stopping the app and Chroma (1.7.7)
- Package layout regrouped (Story 1.9), behaviour unchanged (moves, renames and import updates only; no logic or config changes). Each plugin domain is now `<domain>/base.py` plus a plugin subpackage, and every domain package `__init__.py` is empty so the plugin subpackage holds the registration imports. Old -> new:
  - `eai.vector_db_adapters` -> `eai.vector_db.base`; `eai.vector_store_adapters` -> `eai.vector_db.adapters` (1.9.2)
  - `eai.document_loaders` -> `eai.loaders.base`; `eai.loaders` (docx, markdown, pdf, text) -> `eai.loaders.formats` (1.9.3)
  - `eai.chunking` -> `eai.chunking.base`; `eai.chunking_strategies` -> `eai.chunking.strategies` (1.9.3)
  - `eai.embeddings` -> `eai.embeddings.base`; `eai.embedding_providers` -> `eai.embeddings.providers` (1.9.3)
  - `eai.llm_providers` -> `eai.llm.base`; `eai.generation_providers` -> `eai.llm.providers` (1.9.3)
  - `eai.hybrid_retrieval` -> `eai.retrieval.hybrid`; `eai.keyword_search` -> `eai.retrieval.keyword`; `eai.reranking` -> `eai.retrieval.reranking`; `eai.prompts` -> `eai.llm.prompts` (1.9.4)
  - `settings`, `registrations` and `rag_pipeline` stay at the top level, so `python -m eai.rag_pipeline`, the `python -m eai.scripts.*` Make targets, `config.yml` and the Docker files are unchanged
- `tests/test_vector_db_adapters.py` renamed `tests/test_vector_db.py` and `tests/test_llm_providers.py` renamed `tests/test_llm.py` (1.9.2, 1.9.3)
- README Project Structure, plugin how-to paths and the notes that describe the layout updated for the new packages (1.9.6)
- `llm/prompts.py` merged into `llm/base.py`: `build_grounded_prompt` is now the private helper `_build_grounded_prompt`, called by the new `LLMProvider.answer_from_context(question, documents, metadatas)`, which `answer_question` uses instead of building the prompt and calling `generate` itself; `tests/test_prompts.py` folded into `tests/test_llm.py` (1.9.7)
- `LLMProvider.answer_from_context()` takes the prompt settings, and `answer_question` passes `config.llm.prompt`; `AppConfig.load()` reads `config.yml` as UTF-8 so the em dash in the prompt cannot be mangled (1.9.7)
- `scripts/wait-for-a1-capacity.sh` now targets the A1 configuration with the Ubuntu 24.04 aarch64 image dated 2026.09.18 and an instance named `capstone-compute-a1` (1.8.7)
- `scripts/wait-for-a1-capacity.sh` removed: `scripts/launch-oci-instance.sh` has the same retry loop with the instance name and shape as parameters. The A1 path through the new script has not been run
- `make deploy-image` now ends with `docker image prune -f` on the VM: each send left the previous image behind (about 3 GB when few layers are shared). Tested once on the first VM; it removed one image and two layers (22.12 MB) (2.2.7)
- `scripts/vm-smoke.sh` prints the first 120 characters of the error when it cannot read the collection, as the model checks already did; with a collection that does not exist it read `NotFoundError: Collection [...] does not exist` (2.2.7)
- The comment above the `mcp-server` Makefile target no longer calls streamable HTTP untested (it is tested inside the container; port 3001 is not published) (2.2.7)
- MCP packages regrouped (Story 2.3, sub-tasks 2.3.5 and 2.3.6), behaviour unchanged (moves, renames and import updates only). Old -> new:
  - `eai.mcp_server` -> `eai.mcp.server`; `eai.mcp_client` -> `eai.mcp.client`; only a docstring `__init__.py` sits directly under `eai/mcp/` (2.3.5)
  - `eai.mcp.server.server` -> `eai.mcp.server.app`; the test alias `server_module` became `app_module` (2.3.6)
  - `python -m eai.mcp_server` -> `python -m eai.mcp.server` and `python -m eai.mcp_client` -> `python -m eai.mcp.client` in the Makefile, the README, `scripts/mcp-inspect.sh`, the labs scripts and the tests; the process-scan marker is `-m eai.mcp.server` and the logger name is `eai.mcp.server`
  - test file names (`test_mcp_server_*`, `test_mcp_client_*`, `mcp_server_fixture.py`) and the labs file names were kept; `notes/`, this file and `docs/` keep the old names in their history
- `make mcp-server` in HTTP mode runs `docker compose exec` without `-T`, so Ctrl+C reaches the server (with `-T` a server process stayed running after Ctrl+C in two runs, cause not observed); the command needs a terminal, and stdio keeps `-T` (2.3.4)
- MCP client entry points named after their transport (2.3.6): `ask_through_server` -> `ask_through_stdio` and `ask_through_streamable_http` -> `ask_through_http` (the module stays `streamable_http.py`); the `main()` keywords `runner` and `url_runner` -> `stdio_runner` and `http_runner`; the CLI test helpers `fake_runner` and `fake_url_runner` -> `fake_stdio_runner` and `fake_http_runner`
- Test helpers (2.3.6): `leaf_exceptions` removed from `tests/mcp_test_helpers.py` (the tests and the lab scripts use `exception_leaves` from `eai.mcp.client.consumer`); the shared cases and the unreachable-model test use `fixture_server_params`; `tests/test_mcp_client_cli_unexpected.py` merged into `tests/test_mcp_client_cli.py`
- MCP client transports moved into the plugin package (2.3.7, PR #156), behaviour unchanged. Old -> new:
  - `eai.mcp.client.stdio` -> `eai.mcp.client.transport.connections.stdio`; `eai.mcp.client.streamable_http` -> `eai.mcp.client.transport.connections.streamable_http`
  - `ask_through_stdio(question, params=...)` -> `StdioConnection(params=...).ask(question)`; `ask_through_http(question, url)` -> `HttpConnection(url).ask(question)`
  - `translate_failure` in the two modules -> `Connection.translate_failure` (stdio keeps the captured stderr on the instance as `stderr_text`); `DEFAULT_START_TIMEOUT` -> `eai.mcp.client.transport.base`
  - `main(argv, stdio_runner, http_runner)` -> `main(argv, connection_getter=get_connection)`; `--url` still means http, there is no `--transport` option
  - tests: `test_mcp_client_stdio.py` and `test_mcp_client_streamable_http.py` call the connections (the file names were kept); the CLI tests use one fake connection getter instead of two fake runners; `tests/test_mcp_package_paths.py` lists the new modules and the two old module paths as gone
  - `notes/`, this file and `docs/` keep the old names in their history

### Fixed
- README clone instructions updated to use SSH — HTTPS clone fails with
  GitHub's password authentication removal
- `.env.example` was committed empty — added actual template content
- `deps` build stage had no explicit `CMD`, silently inheriting the base image's default (Python REPL) instead of the intended idle behavior for local dev — added explicit `CMD ["sleep", "infinity"]`
- `python.defaultInterpreterPath` pointed to a container-only path, breaking VS Code when opened on the host before attaching to the Dev Container — removed, since container attach already auto-detects the correct interpreter
- Dev Container was missing `git`, causing a "Git not found" error and broken Source Control panel integration — added `git` to the base image alongside `curl`
- `make check-ollama` called a bare `python` on the host, failing outside an activated venv or without Docker context — now routes through `docker compose exec app` for the Docker path; venv-path usage documented separately in the README
- `tests/test_llm_first_call.py` was mocking the global `ollama.chat`, which stopped being intercepted once the code moved to a module-level `_client` — tests were silently making real, slow, non-deterministic calls to Ollama instead of using the mock. Fixed by patching `_client.chat` instead
- `.github/workflows/dev-env.yml` was initially committed under `.devcontainer/` by mistake, where GitHub Actions doesn't discover it — moved to the repo root
- Base Docker image pinned from `python:3.12-slim` to `python:3.12.13-slim` for build reproducibility
- `Makefile`'s `test` target had silently lost `pytest` from its recipe line, causing `make test` to fail with an argument error — corrected
- LangChain 1.x moved `PromptTemplate` out of `langchain.prompts` into `langchain_core.prompts` — updated import (Story 4, 0.4.1)
- Chunk IDs in `vector_store.py` were derived from the full source file path rather than just the filename, causing duplicate chunks when the same file was indexed from both the Docker container and host venv paths (different absolute paths resolve to different IDs). Fixed by hashing the filename only (Story 4, 0.4.4)
- Terraform `oci_core_instance` resource used `image_id` in the `source_details` block, which the provider rejects — corrected to `source_id` (0.7.3)
- `compute-output` Makefile target passed multiple names to a single `terraform output` call, which only accepts zero or one — split into individual `terraform output -raw` calls per value (0.7.3)
- Azure CLI's `az login` browser auto-open fails in WSL via `gio` ("Operation not supported") — documented workaround of pasting the login URL manually, relying on WSL2's shared localhost networking for the OAuth loopback redirect (0.8.2)
- `az login --use-device-code` blocked by Microsoft Entra Security Defaults (`AADSTS530035`) — resolved by using standard browser-based login instead of disabling tenant-level security defaults (0.8.2)
- qdrant-client 1.19.0 removed `.search()` in favor of `.query_points()` (also renamed `query_vector=` to `query=`; response shape moved results under `response.points`) — updated accordingly (1.1.3)
- Chroma's insert timing was inflated by absorbing the one-time sentence-transformers model load cost, since it ran first in the comparison loop — fixed by pre-warming the model once before the timed loop (1.1.3)
- Stale duplicate chunks: chunk IDs were derived from each chunk's global index in the full chunk list, which shifted whenever `notes/` content changed; combined with Qdrant/pgvector persisting data across container restarts, old chunks stuck around alongside new ones — fixed by adding `reset()` before every comparison run, scoped to the comparison script only (production `vector_store.py` kept incremental upserts) (1.1.4)
- Stale README Roadmap table (Stages 1–2 still marked in-progress) and stale AI-900/AI-102 certification references — updated to AI-901/AZ-305 (1.1.6)
- `CharacterTextSplitter` found to produce oversized chunks (no fallback separator) — informed Recursive as the eventual default chunking strategy (1.2.2)
- Jupyter kernels outside the Dev Container failed to resolve `localhost` for Ollama even when the CLI worked fine from the terminal — documented workaround (use `127.0.0.1` explicitly) (1.2.2)
- Dead-config bug: `EMBEDDING_MODEL_NAME` was read regardless of `EMBEDDING_PROVIDER`, defaulting to a `sentence_transformers`-only value at every call site — `EMBEDDING_PROVIDER=ollama` would've silently tried the wrong model. Fixed with a centralized resolution function and a per-provider default-model table (1.2.4)
- 1.2.4's adapter consolidation had silently hardcoded every adapter to the production collection/table name, removing the test isolation that existed pre-1.2.3 — restored `collection_name`/`table_name` as an optional constructor parameter on all three adapters (1.2.5)
- A test-authoring bug (unconfigured `MagicMock` return value in a `reconcile_source_chunks` test — the production code was correct throughout); an unrelated `sentence_transformers` deprecation warning (`get_sentence_embedding_dimension()` renamed to `get_embedding_dimension()`); a test filename typo (`test_chuncking.py` → `test_chunking.py`) (1.2.5)
- `tests/test_embeddings.py` was assumed already migrated to the config-based API by a prior handoff document, but still referenced the removed `get_embedding_provider_from_env` — rewritten and verified passing (1.2.6)
- `tests/test_rag_pipeline_v0.py`, `tests/test_reconciliation_live.py`, `tests/test_retrieval_quality.py`, `tests/test_vector_db_comparison_quality.py`, and `scripts/measure_1_2_5.py` all still referenced the removed `get_embedding_provider_from_env` after the config migration — updated to `get_embedding_provider_from_config()`; full suite verified at 100 passed, 1 xfailed, 0 errors (1.2.6)
- `src/embedding_providers/sentence_transformers.py`'s docstring still described provider selection as env-var-based (`EMBEDDING_PROVIDER`) after the migration to `config.yml` — corrected (1.2.6)
- Type-hint inconsistency: `QdrantAdapter`/`PgvectorAdapter`'s `embedder` constructor parameter was untyped while `ChromaAdapter`'s was typed `EmbeddingProvider` — added the missing type hint and import to both, for consistency (1.2.6)
- GitHub Actions CI had no `PGVECTOR_PASSWORD` set, so the `pgvector` container failed Postgres's empty-password initialization requirement, causing `test_vector_db_comparison_quality.py`'s 2 tests to skip in CI despite passing locally in the Dev Container (1.2.6)
- `docker-compose.yml`'s `pgvector` service had no healthcheck, so `app`'s `depends_on` only waited for the container process to start rather than for Postgres's own init sequence to finish — a startup race condition; added a `pg_isready` healthcheck (1.2.6)
- Dockerfile's `production` stage `CMD` referenced `src/main.py`, deleted as part of this Story's source reorg (a dead Story 1 placeholder — nothing depended on it) — replaced with an explicit TODO placeholder, since no real long-running production service exists yet (see Story 4+ in the roadmap) (1.2.7)
- `src/main.py` and `tests/test_main.py` deleted (unused Story 1 placeholder); `tests/test_llm_first_call.py` and `tests/test_ml_pipeline.py` deleted (test the `labs/` scripts, not the product) (1.2.7)
- `PyPDFLoader` doc link used in 1.3.1 research had moved off `docs.langchain.com` entirely in a docs-site restructure (and two `python.langchain.com/docs/how_to/*` conceptual guides had been removed outright, redirecting to a generic overview) — corrected to working equivalents, all links re-verified live (1.3.1)
- fpdf2's core fonts (Latin-1 only) raised `FPDFUnicodeEncodingException` on an em dash in synthetic PDF fixture content — fixed by using a plain hyphen in fixture text (1.3.2)
- Unresolvable `en_core_web_sm==3.8.0` pin (a spaCy model package, not a normal PyPI distribution) broke the CI Docker build despite passing locally, where it happened to already be present in the venv from an unrelated earlier install; confirmed unused via repo-wide grep and removed outright (1.3.2)
- `rag_pipeline_v0.py` broke after `document_loader.py`'s rewrite silently dropped the `load_documents()` directory-walker it depended on — restored via a scoped compatibility shim; also fixed a stale module path, a `Path(__file__).parent` depth bug from the 1.2.7 file relocation, and a stale Docker image masking an already-correct `PYTHONPATH` Dockerfile change (1.3.3)
- A fully implemented and manually-verified 1.3.4 round of work (multi-format ingestion, orphan cleanup) was discovered, a session later, to have never actually been committed — `git log` showed only 1.3.3 commits despite repeated `make test`/`make rag-demo` confirmation. Rebuilt and re-verified; adopted "commit immediately after each verified step" as a standing practice going forward (1.3.4)
- Source metadata (`LoadedDocument.metadata["source"]`) was left as each loader's literal, invocation-dependent path string, causing `get_all_known_sources()`-based orphan detection to treat every previously-indexed file as deleted the first time `source_dir` was passed in a different relative/absolute form than a prior run — no content was actually lost (re-ingestion happened in the same pass), but the mechanism was genuinely data-loss-shaped. Fixed by normalizing `source` to the bare filename at load time, verified stable across repeated runs (1.3.4)
- `oci-compute-shape` known-answer test case (Chroma L2 ranking limitation, documented since 1.1.5) resolved after the `.md` → `MarkdownLoader` migration changed `oci-compute.md`'s chunk boundaries — confirmed across 4+ runs, `xfail` marker removed (1.3.4) — then reopened one round later for an unrelated reason: `notes/rag-v1-ingestion-overview.md` itself, part of the same indexed corpus, grew detailed content about this very limitation and began out-ranking the actual answer document — a distinct "corpus self-reference pollution" finding, not a regression of the original issue; `xfail` restored with an updated reason (1.3.5)
- `src/eai/scripts/vector_db_comparison.py` and `src/eai/scripts/measure_chunking_and_batching.py` (plus, earlier, `src/eai/rag_pipeline.py`) were each independently missing the `eai.loaders` registration import, causing every file to silently report as "unsupported extension" rather than a clear failure; `vector_db_comparison.py` also had two separate `Path(__file__).parent`-count errors (its `notes_dir` and its `RESULTS_PATH` constant) left over from the 1.2.7 reorg. Both scripts now assert a non-empty document count immediately after loading, so a similar regression fails loudly instead of silently producing empty output (1.3.6)
- `rag_pipeline.py`'s chunking call was silently dropping all document-level metadata
  (not just `doc_type`) before it ever reached stored chunks
- `tests/test_retrieval_quality.py`'s indexed-adapter fixture had the same omission
- `tests/test_document_loader.py` was missing a plugin-registration import, only
  passing via full-suite execution-order side effects
- The Story 1.4 generation limitation (the model answering "A1.Flex" instead of "E2.1.Micro"
  despite correct retrieval, from embedding-distance ordering plus model primacy bias) is
  resolved by reranking; hybrid search also fixes it but is a wash on its own (1.5.3, 1.5.4)
- `DEFAULT_CONFIG_PATH` in `eai/settings.py` pointed at `src/config.yml` instead of the repo-root
  `config.yml` (a `Path(__file__).parent` depth error left over from the 1.2.7 reorg), so
  `AppConfig.load()` silently fell back to built-in defaults and ignored `config.yml` entirely.
  Invisible until `reranker.enabled` (the one value that differs from its default) failed to take
  effect in `make rag-query`; fixed, with regression tests in `tests/test_settings_config_path.py`
  (1.5.6)
- BM25's tokenizer collapsed dotted compound strings such as `VM.Standard.E2.1.Micro` into a
  single token, so a bare `E2.1.Micro` query never matched (1.5.2)
- `mode`'s parameter default silently shadowed `config.retrieval.mode`, leaving the config
  setting dead; caught by CI (1.5.4)
- A stale test mock survived a config restructure and crashed with `NotADirectoryError`;
  caught by CI (1.5.4)
- `tests/test_vector_db_comparison_quality.py` was missing an `eai.loaders` import (same class
  as a 1.4.5 finding). This was the real cause of an earlier unexpected xpass, which earlier
  notes had wrongly attributed to the 1.1.5 Chroma-vs-Qdrant `xfail` (1.5.5)
- `tests/test_vector_db_comparison_quality.py` reset and rebuilt the production collection (from chunks without `doc_type` metadata), so `make test` left `capstone_docs` with no `primary` chunks and every later answer became "the context does not contain it"; it now uses dedicated collections and tables, and the 1.6.5 guard fails any test run that changes production data (found 1.6.2, fixed 1.6.2/1.6.5)
- `tests/test_generation_quality.py` had been replaced by a near-copy of the retrieval tests (commit `aea6071`) and was restored; `tests/test_ingestion_e2e.py` failed when run alone because it never imported `eai.loaders`; the cross-encoder reranker was reloaded on every `rerank()` call and is now cached (found in 1.6.2)
- The `python-version-local-dev` golden case's `known_failing` reason said the `doc_type=primary` filter "probably excludes" its only source; confirmed instead: `infer_doc_type()` tags `capstone-progress-log.md` as `meta`, so it is excluded by design (1.6.6)
- The Chroma index was lost whenever the container was removed: the image persists at `/data` but the volume was mounted at `/chroma/chroma`, so data sat in the container layer. Verified with `docker compose down` + `up -d` and `--force-recreate`, and covered by `make persistence-check` (1.7.2, 1.7.3, 1.7.5)
- `tiktoken` (imported lazily by `TokenTextSplitter`) was missed by the requirements split and failed one chunking test with an `ImportError`; it is now a runtime requirement (1.7.3)
- CI printed a `PytestCacheWarning` because the runner user (UID 1001) could not write into the checkout as the container user (UID 1000); the container user now comes from `HOST_UID` / `HOST_GID` (1.7.5)
- The README told readers to use `make down -v`, which is not a valid way to remove volumes; it now gives `docker compose --profile dbs down -v` (1.7.6)
- The 13.85GB figure was repeated as the memory ceiling that ruled out 7B models; that is the host's RAM, and WSL2 only gets about 6.7GiB. Corrected in the progress log, the portfolio highlights and the RAG v1 retrieval notes (1.7.6)
- Test collections `evaluation_live_test`, `generation_quality_test` and `retrieval_quality_test` are now reset before indexing, so chunks from older versions of the notes no longer accumulate (the live collection held 781 chunks against 735 expected, the generation one 858 against 770) (1.9.7)
- `make deploy-smoke` started the services it was meant to check, so a stopped Chroma was not caught; it now runs the app with `--no-deps` and the stopped-Chroma case fails the check (1.8.5)
- Four stale cross-references in `notes/oci-deployment-overview.md` and the image-transfer timing note corrected, and the Decisions rows for image delivery, exposure and the Chroma memory limit brought up to date (1.8.6)
- `scripts/wait-for-a1-capacity.sh` reset its unknown-error streak on every pass, so the stop after 3 unrecognised errors in a row never triggered (1.8.7)
- The README told you to switch to offline mode right after indexing; on a freshly deployed VM a query then failed loading the reranker model until one query had run with offline mode off. The README now documents that order
- Four consumer tests asserted only an exception class, an exit code and a fragment of the message, so a wrong tool name passed them. A deliberate break failed 16 of 21 consumer tests with 4 wrong passes; the tests now assert the full error text, and the same break fails 20 of 21 (2.3.5)
- A search for the dotted old module name missed `from eai import mcp_server`, and one test file failed at collection; the rename script now counts every form per file and refuses on a mismatch (32 of 32 counts matched) (2.3.5)
- README and notes lines that said the compose file publishes only ports 8000 and 8001, that `main()` takes no host argument and that `ask` over a transport is not in the suite were out of date and are corrected (2.3.6)

### Known Issues
- `SemanticChunkingStrategy` depends on `langchain-experimental`, which is sunset/unmaintained.
  The strategy is kept (implemented and tested) but not used and not enabled by default; its
  `DeprecationWarning` is suppressed only at its single import site
- The pgvector password is still the placeholder `changeme` in `.env.example` and `.env`; ports are bound to `127.0.0.1` only. To change before any network exposure (auth/security stage)
- The `production` Docker stage still ends in a placeholder `CMD`; there is no long-running service yet
- `tests/test_evaluation_live.py` matches literal key phrases, so it is sensitive to the model's wording; `git-files-owned-by-root` failures seen in some 1.7.4 runs are unexplained
- The golden set is small (9 cases, 8 scored) and Hit@k/Recall@k are already 1.00 at k=3 and k=5, so it cannot tell retrieval changes apart at those cutoffs; the keyphrase check is surface-level and wording-sensitive; evaluation is Chroma-only; the full test suite takes about 20 minutes
- A new note under `notes/` that is tagged `primary` can change the model's wording and fail the live golden-set test (seen with a layout note in 1.9.1: 4 of 4 runs); name process and planning notes `*-overview.md` so `infer_doc_type()` tags them `meta`
- On the VM, generation with `@cf/meta/llama-3.2-3b-instruct` is weaker than local: 6 pass, 1 fail, 1 xfail, 1 xpass against 7 pass, 0 fail, 2 xfail. The failing case (`git-files-owned-by-root`) answers the problem but never uses the word `chown`. Retrieval is identical (1.8.4)
- The Cloudflare free plan allows 10,000 Neurons a day and then returns HTTP 429 (error 3036); that error is the only signal that the allowance is used up (1.8.4)
- A failed indexing run leaves a partial index (600 of 819 chunks in the simulated disk-full test) and the compaction error does not mention disk space; recovery was not tested (1.8.5)
- Host memory exhaustion on the VM is untested: the container limits add up to 1,212 MB on 952 MB of RAM, and the 256 MB kill test proved the per-container cap, not the 700 MB app limit (1.8.5)
- The generation-quality test that pins the unassisted weakness with the reranker off (the `primacy-bias` case in `tests/test_generation_quality.py`) now XPASSes: the full suite was 375 passed, 1 xfailed, 1 xpassed, against 375 passed and 2 xfailed at 1.8.6. Three runs of that test file passed it; with the `notes/` folder from before the 1.8.7 branch it XFAILed in 3 of 3 runs. Which notes edit changed it was not isolated. The xfail is not strict, so the suite passes either way.
- Indexing on the 952 MB VM with host swap off stalls the machine: in one run memory ran out within about a minute, SSH timed out, and a soft reset took about 17 minutes. Keep the permanent swap; the cause of the slow reset was not found (2.2.7)
- The MCP Inspector's web UI stops a tool call at 60 s and has no setting for it, so `ask` (81 s or more) only completes in its CLI mode; the CLI needs `--connect-timeout` for this server's start-up (2.2.7)
- A1.Flex capacity was not found in two runs (15 attempts at 2 OCPUs, 5 at 1 OCPU), so the launch script's success path on that shape and terminating such an instance were never exercised (2.2.7)
- The MCP server has no authentication. It answers from inside the container and, when bound to `0.0.0.0` inside the container, from the host's loopback; reaching it from other machines or from a VM is a planned follow-up story, not built (2.3.4, 2.3.6)
- `import mcp` resolves to `eai/mcp` instead of the SDK for a script started from inside `src/eai/` (single run); nothing in the repository starts from there (2.3.5)
- No real MCP host has been used, only the Inspector and the in-repo client. The real-model `ask` test skips without Ollama, and which hosts speak revision 2026-07-28 and what limits they apply is still unknown (2.3.2, 2.3.4)
