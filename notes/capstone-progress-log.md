# Capstone Progress Log — AI Transformation Leader Plan

> Archived dump of Claude's memory file for this project, generated on 2026-09-05.
> This is the full Story-by-Story history (Stories 1–8, plus Story 1.1 under the
> new Phase/Sprint numbering). Intended as a durable reference to keep in the repo
> (e.g. `notes/capstone-progress-log.md`) so this detail survives independently of
> chat memory.

- Project folder is ~/projects/enterprise-ai-platform
- GitHub repo is m-abuomar/enterprise-ai-platform, cloned via SSH (git@github.com:m-abuomar/enterprise-ai-platform.git) — HTTPS clone fails since GitHub removed password auth
- Following a 12-stage "AI transformation leader" plan: (1) Foundations - Python/Git/AI fundamentals, (2) Cloud Foundations - OCI/Azure, (3) Data & RAG Foundations, (4) Enterprise RAG, (5) MCP, (6) Multi-Agent Orchestration, (7) Authentication & Security, (8) API Gateway & Microservices, (9) Monitoring & Observability, (10) CI/CD & DevOps, (11) AI-103 Certification (formerly AI-102, retired 30 Jun 2026), (12) AZ-305 + Capstone Launch
- Plan also uses a separate Phase/Sprint/Story structure layered on top of the above: Phase 0 = Foundations, Phase 1 = "Enterprise RAG Foundation". Sprint 4 (within Phase 1) contains Story 1.1 (Vector databases overview — Chroma, Qdrant, pgvector — install locally) and Story 1.2 (Embeddings & chunking strategies) — this is distinct from the old flat "Story 1-8 / 0.X.Y sub-task" numbering used for Stories 1-8 above
- Progress is running faster than the original Week/Day plan, so Stories/Sub-tasks dropped Week/Day labels in favor of relative per-parent numbering; each Story has 7 sub-tasks (#6 = Review, #7 = Buffer/Rest), matching the Excel tracker baseline

## Story 1 (Foundations setup) — completed
- Day 1: WSL2 + Ubuntu set up, Python3/pip/venv installed, Git installed and configured, SSH key added to GitHub, capstone repo created with first commit, Docker Desktop installed with WSL integration, VS Code + WSL extension connected
- Day 2: git feature-branch workflow + Python project scaffolding
- Day 3: added Ruff, pytest, pre-commit tooling (skipped Black — Ruff's formatter is Black-compatible); added src/main.py placeholder + first passing test
- Day 4: added .env.example, restructured README, added CHANGELOG.md (Keep a Changelog format)
- Day 5: verified full reproducibility from a clean clone
- Day 6: fixed SSH clone gap in README/Confluence, reviewed commit history (clean), upgraded Python 3.10 → 3.12.13, verified Docker Desktop
- Day 7: rest/buffer day
- Confluence set up: landing page "AI Transformation Leader Plan", "VS Code Environment Setup", "Daily Dev Workflow", "Plan Tracker" (embeds Excel tracker); Jira issues macro kept since a Jira project exists
- Environment tracker (Section A) end state: Python 3.12.13 (Done), Git+GitHub (Done), VS Code extensions (partial — has Python/Pylance/Ruff/Error Lens/Copilot, missing Docker/Jupyter/GitLens), Docker Desktop (Done), Python venv (Done); Ollama, Node.js LTS, core AI libraries, local vector database were not-started at this point (Ollama completed in Story 2 below)

## Story 2 (ML/LLM fundamentals) — completed
1. Study — Core concepts: watched all 10 chapters of 3Blue1Brown's neural network series, read Jay Alammar's "The Illustrated Transformer", completed Hugging Face LLM Course chapter 1 (earned certificate)
2. Lab — Hands-on with scikit-learn: built notebooks/01_sklearn_supervised_vs_unsupervised.ipynb (DecisionTreeClassifier + KMeans on Iris, compared clusters vs actual species labels); decided to commit notebooks to git as exercise records rather than gitignoring them
3. Build — End-to-end pipeline: added src/ml_pipeline.py (load/split/train/evaluate) + tests/test_ml_pipeline.py
4. Build, continued — First local LLM interaction: installed Ollama on WSL/Ubuntu (needed `sudo apt-get install zstd` first), ran llama3.1 locally, added src/llm_first_call.py using the ollama Python library with docstring on inference-only vs training-from-scratch
5. Test — Evaluate and tune: added Random Forest comparison to ml_pipeline.py, added temperature comparison (0.0/0.7/1.5) to llm_first_call.py; fixed a batch of unresolvable exact-pinned dependencies in requirements.txt (contourpy, ipython, matplotlib, numpy, pandas, rpds-py, scikit-learn all had nonexistent/future pinned versions) by loosening == to >= and re-freezing from a clean venv — worth remembering as a recurring fresh-venv gotcha
6. Review — Consolidate learning: wrote notes/ml-fundamentals.md (supervised vs unsupervised, transformer basics, local LLM inference vs classical ML); AI-900 content had not started yet at this point, so no Microsoft Learn Tracker update was needed
7. Buffer/Rest — no fixed content

All sub-tasks committed via feature branches, PR'd, merged into main, with full post-merge cleanup (delete local + remote branch, `git fetch --prune`, verify clean with `git branch -a`) each time. All 7 project tests passing (pipeline: 6 tests, LLM call: mocked tests) as of end of Story 2, plus the notebook.

## Story 3 (local dev environment: Docker, VS Code, virtual envs, Ollama) — COMPLETE

All 7 sub-tasks done (0.3.1 Study through 0.3.6 Review; 0.3.7 Rest has no fixed deliverable). End state of the repo after this Story:

**Environment now supports two interchangeable local dev paths:**
- **Path A — Docker / Dev Containers (recommended):** multi-stage `Dockerfile` (`base` → `deps` → `production`, base pinned to `python:3.12.13-slim`), `docker-compose.yml` targets the `deps` stage for local dev with a live bind mount, `.devcontainer/devcontainer.json` (postCreateCommand installs deps, auto-installs Python+Ruff extensions), `restart: unless-stopped` + healthcheck on the `app` service. Common commands via `Makefile`: `make up`, `down`, `shell`, `test`, `check-ollama` — all run from the **host** terminal, never from inside the container's own terminal.
- **Path B — plain venv (no Docker):** `scripts/setup-venv.sh` (`make venv`), pinned to `python3.12` explicitly (not bare `python3`, which can resolve to an older system default) so both paths stay on the same Python version.
- Isolation-strategy rationale documented in `notes/dev-environment.md` (also covers Ollama connectivity, container resilience findings, and WSL2 cross-platform notes).

**Ollama integration:** runs as a systemd service on the host; container reaches it via `extra_hosts: host.docker.internal:host-gateway` + `OLLAMA_HOST=${OLLAMA_HOST:-http://host.docker.internal:11434}` in `docker-compose.yml`. `src/llm_first_call.py` builds an explicit `ollama.Client(host=OLLAMA_HOST)` (module-level `_client`) instead of relying on the library's implicit global client. `scripts/check_ollama.py` + `make check-ollama` healthcheck (Docker path only — venv path runs the script directly).

**CI:** `.github/workflows/dev-env.yml` — builds the container, smoke-tests Python version + key deps, runs full `pytest` suite, tears down; triggers on every PR/push to `main`. Verified it genuinely catches breakage (deliberately broke `src/main.py` with a syntax error and confirmed a red X).

**Pre-commit hooks:** Ruff (lint+format) + local `check-env-sync` hook (`scripts/check_env_sync.py`) verifying `.env.example` documents every `${VAR}` referenced in `docker-compose.yml`.

**Docs:** README Setup section covers both paths; `docs/maintenance.md` covers Docker disk cleanup; `CHANGELOG.md` fully backfilled; CI status badge added to README top. **Documentation strategy going forward: repo (`notes/`, `docs/`, README) is the single source of truth, not Confluence** — "VS Code env setup" Confluence page replaced with a pointer to the repo; "Daily dev workflow" Confluence page kept live (its git-workflow content isn't duplicated in the repo) and updated with CI-check/pre-commit/git-ownership notes.

## Environment tracker (Section A — Local Environment) — status as of Story 8
Done: Python 3.11+ (have 3.12.13), Git+GitHub, VS Code extensions (Python, Pylance, Ruff, Error Lens, Copilot, Docker, Jupyter, GitLens — all installed), Docker Desktop, Ollama, Python venv, core AI libraries (langchain/llama-index/transformers/sentence-transformers), local vector database (Chroma, Qdrant), PostgreSQL+pgvector via Docker (flipped Done in 1.1.2), Azure CLI, OCI CLI, Terraform CLI.
Not Started: Node.js LTS.

## Story 4 (Data & RAG Foundations) — COMPLETE
Sub-tasks 0.4.1–0.4.7 (of 7) complete for "Open-source AI stack intro (LangChain, LlamaIndex, HF) — first script":
- 0.4.1 Study — src/rag_stack_hello.py (LangChain PromptTemplate, LlamaIndex Document, sentence-transformers embedding smoke checks)
- 0.4.2 Lab — Chroma added as Docker Compose service (persistent volume), host port 8001 / container-internal chroma:8000; `make check-chroma` healthcheck added; requirements.txt/.env.example/README updated
- 0.4.3 Build — src/document_loader.py (LangChain DirectoryLoader+TextLoader+RecursiveCharacterTextSplitter, 800/100 chunk defaults, lazy-loaded sentence-transformers embedding); tests/test_document_loader.py (6 tests, one mocked via monkeypatch); verified end-to-end on notes/ (3 docs → 22 chunks → embeddings shape (22,384))
- 0.4.4 Build, continued — src/vector_store.py (Chroma connect/upsert/query, deterministic idempotent chunk IDs) + src/rag_pipeline_v0.py (full load→chunk→embed→store→retrieve loop); tests/test_vector_store.py (7 mocked tests); found+fixed a real bug where chunk IDs hashed the full source path, causing duplicates when the same file was indexed from both Docker container and host venv paths (different absolute paths) — fixed by hashing just the filename; verified stable at 22 chunks across repeated runs and both paths
- 0.4.5 Test — built an 8-query known-answer retrieval test set across notes/ content, 7/8 hit correctly (one accepted known limitation: a Chroma-vs-Qdrant decision chunk mixes decision+reference detail, diluting the embedding — deferred, not fixed); found a real operational gotcha (vector index doesn't auto-refresh on source file edits, must re-run pipeline); confirmed Chroma persistence survives container restart; confirmed idempotent upserts hold on real runs as source files grow (22→27 chunks, no duplication); tests/test_retrieval_quality.py added (6 live regression queries, skips gracefully without Chroma); CHANGELOG.md backfilled for 0.4.1–0.4.5
- Environment tracker (Section A) rows 8 (core AI libraries) and 9 (local vector database) flipped to Done; row 10 (PostgreSQL+pgvector) marked N/A at the time — later flipped to Done in 1.1.2 once pgvector was actually installed
- Design decisions and gotchas logged in notes/rag-stack-overview.md (updated each sub-task)
- 0.4.6 Review — reorganized notes/rag-stack-overview.md into a coherent design doc (pipeline architecture, key decisions, testing summary, known limitations); code consistency review across the three src/ files (no changes needed); README got a "RAG Pipeline (v0)" section; CHANGELOG.md backfilled for full 0.4.1–0.4.6 arc
- "Open-source AI stack intro — first script" arc (0.4.1–0.4.6) COMPLETE: working end-to-end RAG loop (load→chunk→embed→store→retrieve), 13 mocked unit tests + 6 live retrieval-quality regression tests, documented design decisions/limitations in notes/rag-stack-overview.md. No LLM generation wired in yet.
- 0.4.7 Rest — buffer, no fixed deliverable, marked complete

## Story 5 (0.5 — Cloud Foundations: OCI/Azure) — COMPLETE
- Note: OCI Always Free Ampere A1 compute limits reduced to 2 OCPUs / 12 GB memory (down from 4/24) — relevant when compute provisioning is planned in a later sub-task/Story; single modest instance likely, not a multi-VM split
- 0.5.1 Study — Oracle Cloud Always Free account setup, IAM, compartments (reading docs / tutorial). Later noted (during 1.1 tracker review): this was reading/docs only, not a sat exam — OCI Foundations Associate cert status stays "Not Pursuing" with a note that this content was covered here.
- 0.5.2 Lab — DONE. OCI CLI + Terraform CLI installed and verified. OCI profile name: "capstone" (in ~/.oci/config alongside DEFAULT); key files at ~/.oci/oci_api_key.pem (private) and ~/.oci/oci_api_key_public.pem (public); region ap-sydney-1; Terraform v1.15.8.
- 0.5.3 Build — DONE. infra/oci/ Terraform module created (provider.tf, variables.tf, main.tf, outputs pending); terraform.tfvars holds tenancy_ocid (gitignored). Applied successfully: compartment "capstone-ai-platform" (ACTIVE), group "capstone-admins", policy "capstone-admins-policy" (initially broad "manage all-resources" scoped to the compartment — narrowed to least-privilege in 0.5.4).
- 0.5.4 Build, continued — DONE. outputs.tf added and applied (compartment_id, group_id, policy_id confirmed via `terraform output`). Makefile targets added: oci-plan/oci-apply/oci-output (fail-fast check for ~/.oci/config) plus a help target listing all targets, .DEFAULT_GOAL set to help. Policy hardened from broad "manage all-resources" to scoped statements (manage instance-family/virtual-network-family/object-family/volume-family + read all-resources), all within the capstone compartment. Idempotency verified — `make oci-plan` shows 0 changes after apply.
- 0.5.5 Test — DONE. scripts/verify-oci-infra.sh added (compartment/group/policy known-state checks, all pass). Fail-fast wrapper verified. Drift detection verified (manual Console edit correctly detected and reverted via plan/apply). Known limitation: policy correctness test was run as tenancy admin, so scoped policy restrictions weren't actually exercised — accepted gap, not fixed with a dedicated non-admin test user.
- 0.5.6 Review — DONE. notes/cloud-foundations-overview.md confirmed well-organized. terraform fmt/validate run across infra/oci/ (fixed a formatting inconsistency). README "Cloud Foundations (OCI)" section added. CHANGELOG.md backfilled for 0.5.1–0.5.6. docs/portfolio-highlights.md created with first capstone milestone entry (OCI IaC foundations).

## Story 6 (0.6 — OCI networking: VCN, subnets, security lists) — COMPLETE
- 0.6.1 Study — notes/oci-networking.md created (VCN/subnet/gateway/security list concepts, IGW vs NAT vs Service GW vs DRG comparison, planned CIDR scheme).
- 0.6.2 Lab — Manual CLI walkthrough (VCN/subnet/IGW/route table/security list create+inspect+teardown), throwaway resources. Found real gotcha: IGW delete fails with 409 Conflict if route table still references it — must clear route rules first.
- 0.6.3 Build — infra/oci/main.tf extended: oci_core_vcn (10.0.0.0/16), oci_core_internet_gateway, oci_core_route_table (0.0.0.0/0 -> IGW), oci_core_security_list (SSH/22 ingress only, all egress), oci_core_subnet (10.0.1.0/24, public). New variables vcn_cidr/public_subnet_cidr. Public-subnet-only scope; private subnet + NAT deferred.
- 0.6.4 Build, continued — outputs.tf added (vcn_id, public_subnet_id, internet_gateway_id, public_route_table_id, public_security_list_id). Idempotency verified. Security list SSH ingress kept at 0.0.0.0/0 (no compute instance yet to scope to).
- 0.6.5 Test — scripts/verify-oci-infra.sh extended (sections 4-8) to check VCN, subnet, IGW, route table, security list state. Drift detection confirmed. Connectivity testing (SSH/outbound) deferred — no compute instance yet.
- 0.6.6 Review — terraform fmt/validate clean. README "OCI Networking" section added. CHANGELOG.md backfilled for 0.6.1-0.6.6. docs/portfolio-highlights.md milestone entry added.

**Story 0.6 summary:** Built via infra/oci/main.tf: oci_core_vcn (10.0.0.0/16, "capstone-vcn"), oci_core_subnet (10.0.1.0/24 public, "capstone-public-subnet"), oci_core_internet_gateway ("capstone-igw"), oci_core_route_table (0.0.0.0/0 -> IGW, "capstone-public-rt"), oci_core_security_list (SSH/22 ingress only, all egress, "capstone-public-sl"). Scope: public subnet only — private subnet + NAT Gateway deferred until compute is provisioned. Security list SSH ingress left at 0.0.0.0/0.

## Story 7 (0.7 — OCI compute: Ampere A1 instance + SSH access) — COMPLETE

All sub-tasks done (0.7.1 Study through 0.7.6 Review; 0.7.4 was a no-op — build scope fully covered in 0.7.3; 0.7.7 rest has no fixed deliverable).

**Final outcome:** the Story's original target shape (VM.Standard.A1.Flex, Ampere/ARM, 2 OCPU/12GB) proved unavailable under Always Free capacity limits in ap-sydney-1 throughout the entire Story. **Final decision: not pursuing A1 further.** The compute instance (`capstone-compute-01`) is Terraform-managed on **VM.Standard.E2.1.Micro** (x86, 1 OCPU/1GB, AMD EPYC) instead — a deliberate accepted outcome. Terraform stays structurally ready for A1 (variables/shape_config in place, commented out).

**What was built:** `oci_core_instance.capstone_compute` wired into the existing `capstone-public-subnet`, plus `data.oci_identity_availability_domains` lookup. New variables: `instance_shape`, `instance_shape_config`, `instance_image_id`, `ssh_public_key_path`, `instance_display_name`. New outputs: `instance_id`, `instance_display_name`, `instance_public_ip`, `instance_shape`. Dedicated SSH key pair (`~/.ssh/oci_capstone_compute`, ed25519), separate from the IAM API signing key. Boot image: Canonical Ubuntu 24.04 (login user `ubuntu`). Makefile targets `compute-output`/`compute-ssh` added.

**Real gotchas found and resolved:**
- OCI Console image picker wouldn't retain Ubuntu selection — worked around via OCI CLI provisioning instead.
- A1.Flex hit persistent "Out of host capacity" — built `scripts/wait-for-a1-capacity.sh`, a retry-loop launcher with distinct backoffs for capacity/rate-limit/network-timeout failures.
- Terraform provider quirk: `source_details` block needs `source_id`, not `image_id`.
- `terraform output` only accepts zero or one output name per call — Makefile targets call it once per value.
- `instance_display_name` wasn't originally exposed as a Terraform output — added during 0.7.5 testing.

**Decisions:** Security List SSH ingress stays at `0.0.0.0/0` (IP-scoping tested and reverted — dynamic ISP IP risked self-lockout); Shielded Instance unavailable for Ubuntu aarch64 + A1.Flex + ap-sydney-1; private subnet/NAT Gateway deferred with explicit revisit trigger (a genuine second backend-role instance); multi-instance/multi-tier split deferred (capacity too tight, Docker Compose already gives logical separation).

**Testing:** `scripts/verify-oci-infra.sh` extended with 3 compute checks — all 11 checks pass. Idempotency and drift detection confirmed.

**Review:** `notes/oci-compute.md` reorganized into a topic-based design doc. README "Compute (OCI)" section added. CHANGELOG.md backfilled. docs/portfolio-highlights.md milestone entry added, framed around the A1-capacity trade-off.

**Always Free capacity reference:** up to 2x VM.Standard.E2.1.Micro (1 OCPU/1GB each, reliable capacity) + up to 2 OCPU/12GB total in A1.Flex (capacity-constrained) — 200GB total Always Free block storage caps total instances at 4 regardless of shape mix.

## Story 8 (0.8 — Azure Foundations) — COMPLETE
- 0.8.1 Study — Azure fundamentals tour (AZ-900 concepts) + free account setup. OCI↔Azure concept mapping documented in notes/azure-foundations.md.
- 0.8.2 Lab — Azure CLI install+auth, Terraform `azurerm` provider auth check, auth-strategy decision (CLI auth chosen, SP deferred to CI/CD phase).
- 0.8.3 Build — infra/azure/ module (provider.tf/variables.tf/main.tf), azurerm_resource_group "capstone-ai-platform-rg" (australiasoutheast). RBAC scaffolding intentionally skipped — personal CLI auth (Owner role), no Service Principal use case in this learning-only scope.
- 0.8.4 Build, continued — outputs.tf added (resource_group_id/name/location). Makefile targets azure-plan/azure-apply/azure-output added, fail-fast via `az account show`.
- 0.8.5 Test — scripts/verify-azure-infra.sh created (4 checks: CLI auth, RG provisioning state, location, tags). Tags block added to main.tf as the mutable drift-test target (RG name is immutable in Azure). Drift detection confirmed.
- 0.8.6 Review — notes/azure-foundations.md reorganized into topic-based doc. terraform fmt/validate clean. README "Azure Foundations" section added. CHANGELOG.md backfilled. docs/portfolio-highlights.md — new Story 0.8 entry. Plan tracker Excel: AZ-900 row flipped Not Started → Complete.

**Final state:** infra/azure/ Terraform module provisions one tagged azurerm_resource_group "capstone-ai-platform-rg" (australiasoutheast) via personal CLI auth (Owner role, no Service Principal). Makefile targets azure-plan/azure-apply/azure-output; scripts/verify-azure-infra.sh (4 checks). Explicitly scoped as comparative/learning only — OCI remains the sole deployment target.

## Story 1.1 (Vector databases overview — Chroma, Qdrant, pgvector — install locally) — COMPLETE

First Story under the new Phase 1/Sprint 4 numbering. All 6 sub-tasks done.

- 1.1.1 Study — Read Chroma/Qdrant/pgvector official docs + GitHub repos, watched a comparison video, read a benchmarked 2026 comparison article. notes/vector-databases-overview.md created with per-DB skeleton.
- 1.1.2 Lab — Added `qdrant` (qdrant/qdrant:latest, ports 6333/6334) and `pgvector` (pgvector/pgvector:pg16, port 5432) as Docker Compose services alongside existing Chroma, with persistent volumes. `QDRANT_*`/`PGVECTOR_*` env vars added. `make check-qdrant`/`make check-pgvector` Makefile targets + healthchecks (mirroring `check_chroma.py`). `qdrant-client`/`psycopg2-binary` added to requirements.txt. Idempotency confirmed across a full `docker compose down`/`up` cycle. Gotcha: Docker Desktop's WSL integration needed re-enabling.
- 1.1.3 Build — `src/vector_store_qdrant.py` and `src/vector_store_pgvector.py` — connect/upsert/query matching `src/vector_store.py`'s interface and deterministic chunk-ID scheme. Qdrant point IDs needed hashing to a stable int (`_stable_point_id`, since Qdrant requires int/UUID). `src/vector_db_comparison.py` — runner indexing/querying the same document set across all three DBs with timing. Found and fixed: qdrant-client 1.19.0 removed `.search()` in favor of `.query_points()`; Chroma's insert timing was inflated by absorbing the one-time embedding-model load cost — fixed by pre-warming the model. Confirmed idempotency; all three return consistent top-3 results (Qdrant/pgvector distances match exactly under cosine; Chroma's L2-based distances differ in scale but match in ranking).
- 1.1.4 Build, continued — `src/vector_db_adapters.py` — shared `VectorDBAdapter` interface (`ChromaAdapter`/`QdrantAdapter`/`PgvectorAdapter`) with `connect()`/`reset()`/`upsert()`/`query()`; comparison runner refactored to loop over `get_all_adapters()`, saves structured JSON to `notes/vector_db_comparison_results.json`, catches per-adapter errors without aborting. Found and fixed a real bug: chunk IDs are derived from global chunk-list index, which shifts whenever notes/ content changes; combined with Qdrant/pgvector persisting data across restarts, this left stale duplicate chunks — fixed by adding `reset()` before every comparison run, scoped to the comparison script only (production `vector_store.py` keeps incremental upserts).
- 1.1.5 Test — Added 28 mocked unit tests covering point-ID/chunk-ID determinism, idempotent upserts, correct SQL/API construction, adapter wiring, and connection-failure edge cases. Added live known-answer retrieval tests (2 queries): query 1 passed on all three DBs; query 2 passed on Qdrant/pgvector but Chroma returned a different, topically-related-but-less-precise document — confirmed as a genuine L2-vs-cosine metric ranking difference, documented and marked `pytest.mark.xfail` so CI stays green while the finding stays visible.
- 1.1.6 Review — `notes/vector-databases-overview.md` reorganized into a topic-based doc (Summary/Concepts/Setup/Implementation/Decisions/Test Results/Known Limitations/Status). Code consistency check — no changes needed. CHANGELOG.md backfilled. README expanded; also fixed stale Roadmap status (Stages 1–2 → Done) and a stale AI-900/AI-102 reference (→ AI-901/AZ-305). docs/portfolio-highlights.md — new Story 1.1 entry.

**Story 1.1 summary:** Chroma (active RAG backing store), Qdrant, and pgvector all run locally via Docker Compose and share a common `VectorDBAdapter` interface. Comparison runner: `python -m src.vector_db_comparison`, results in `notes/vector_db_comparison_results.json`. Chroma remains the production pipeline's backing store; Qdrant/pgvector are available for comparison only. Known limitation carried forward: chunk IDs are global-index-based, not content-hash-based — mitigated by `reset()`-before-upsert in the comparison script only, not fixed at the root.

**Certification tracker note:** AI-900 and AI-102 both retired 30 Jun 2026, replaced by AI-901 and AI-103 respectively, both in beta as of Sept 2026 with TBD pricing. Renamed across Certification Tracker, Microsoft Learn Tracker, Budget Tracker, 52-Week Planner (Weeks 43–47), and README. OCI Foundations Associate confirmed read-only (not a sat exam) — status stays "Not Pursuing" with a note.

## Workflow patterns established (apply going forward)
- Daily Dev Workflow (Confluence page) covers the full VS Code GUI branch→commit→push→PR→cleanup flow with terminal fallbacks for each step
- Jupyter notebooks are committed to git as records of lab exercises (not gitignored)
- New Python packages: install into the project .venv, then `pip freeze > requirements.txt`; watch for stale/future exact pins breaking install on a fresh clone — loosen with `sed -i 's/==/>=/g' requirements.txt` and re-freeze if needed
- `notes/` folder is for personal learning notes; `docs/` folder is for user-facing project documentation; README.md/CHANGELOG.md stay at repo root
- Local venv activation: always `deactivate` before activating a different project's venv
- WSL locale warning (`setlocale: LC_ALL: cannot change locale`) during commits is a harmless, ignorable WSL quirk
- **Run git operations from the host terminal, never from inside a Dev Container** — the container runs as root, leaving `.git/` files root-owned on the WSL2 bind-mounted filesystem, blocking later host-side git commands. Fix: `sudo chown -R $(whoami):$(whoami) .git`.
- Ruff's `--fix` (via pre-commit) silently removes unused imports (F401) — a syntax error is a more reliable way to force a real CI failure through for testing.
- Container's PID 1 does not respond to default `SIGTERM`/`kill` reliably in WSL2/Docker Desktop — prefer `docker inspect`-level config verification over live crash simulation for a dev-only container.
- Double-check exact recipe/command content after copy-pasting into Makefiles or config files.
- Branch naming convention: `<type>/<story>.<subtask>-<short-description>` — `study/`, `lab/`, `build/`, `test/`, `review/`, `fix/`. Commit messages keep the sub-task ID (e.g. `1.1.3: implement Qdrant and pgvector...`); PR titles match branch names. Fixes found while still working a sub-task's branch go in that same branch.
- LangChain 1.x moved concrete building blocks like `PromptTemplate` out of the thin top-level `langchain` package into `langchain_core` (and further into `langchain-classic` for some legacy pieces) — expect import-path mismatches following older LangChain guides.
- Docker Desktop's WSL integration can silently get disabled — if `docker` reports "command not found" in a working WSL setup, check Docker Desktop Settings → Resources → WSL Integration before assuming a reinstall is needed.
