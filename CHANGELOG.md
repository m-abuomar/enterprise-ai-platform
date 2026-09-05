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
- `notes/vector-databases-overview.md` — Chroma/Qdrant/pgvector study notes: architectural comparison (embedded vs client/server vs Postgres extension), when to choose each (1.1.1)
- `qdrant` and `pgvector` added as Docker Compose services with persistent volumes; `QDRANT_*`/`PGVECTOR_*` environment variables added to `.env.example` and the `app` service; `make check-qdrant`/`make check-pgvector` Makefile targets and `scripts/check_qdrant.py`/`scripts/check_pgvector.py` healthchecks; `qdrant-client`/`psycopg2-binary` added to `requirements.txt` (1.1.2)
- `src/vector_store_qdrant.py` and `src/vector_store_pgvector.py` — connect/upsert/query implementations for Qdrant and pgvector, matching `src/vector_store.py`'s interface and deterministic chunk-ID scheme; `src/vector_db_comparison.py` — runner indexing and querying the same document set across all three DBs with timing capture (1.1.3)
- `src/vector_db_adapters.py` — shared `VectorDBAdapter` interface (`ChromaAdapter`/`QdrantAdapter`/`PgvectorAdapter`) with `connect()`/`reset()`/`upsert()`/`query()`; `src/vector_db_comparison.py` refactored to loop over `get_all_adapters()`, save structured results to `notes/vector_db_comparison_results.json`, and handle per-DB errors without aborting the full run (1.1.4)
- `tests/test_vector_store_qdrant.py`, `tests/test_vector_store_pgvector.py`, `tests/test_vector_db_adapters.py` — 28 mocked unit tests covering point-ID/chunk-ID determinism, idempotent upserts, adapter wiring, and connection-failure edge cases; `tests/test_vector_db_comparison_quality.py` — live known-answer retrieval tests across all three DBs, skips gracefully without live services (1.1.5)
- README "Vector Databases Overview" section documenting the Chroma/Qdrant/pgvector comparison setup and usage (1.1.6)

### Changed
- IAM policy for `capstone-admins` narrowed from broad `manage all-resources` to scoped resource-type-family statements (instance-family, virtual-network-family, object-family, volume-family) plus `read all-resources`, following least-privilege review (0.5.4)
- `notes/vector-databases-overview.md` reorganized from a chronological sub-task log into a topic-based doc (Summary, Concepts, Setup, Implementation, Decisions, Test Results, Known Limitations, Status) (1.1.6)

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
- `qdrant-client` 1.19.0 removed `.search()` (deprecated since 1.10+) — updated to `.query_points()`, with the renamed `query=` parameter and results read from `response.points` (1.1.3)
- Comparison timing was misleading on the first run — the embedding model's one-time load cost was absorbed entirely by whichever DB ran first (Chroma), inflating its insert time relative to Qdrant/pgvector — fixed by pre-warming the model before the timed comparison loop (1.1.3)
- Qdrant/pgvector data persisting across `docker compose down`/`up`, combined with global-chunk-index-based chunk IDs, produced stale duplicate entries in comparison results after editing `notes/` content — fixed by adding a `reset()` step to each adapter before every comparison run (1.1.4)

### Known Limitations
- Chroma's default L2 distance metric can rank results differently than Qdrant/pgvector's cosine distance on borderline queries — investigated on a live known-answer query, confirmed as an expected metric-driven difference rather than a bug, documented in `notes/vector-databases-overview.md` and marked `pytest.mark.xfail` in `tests/test_vector_db_comparison_quality.py` (1.1.5)