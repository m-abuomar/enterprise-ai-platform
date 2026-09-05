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
| 3 | Data & RAG Foundations (vector DBs, embeddings, local RAG) | 🚧 In progress |
| 4 | Enterprise RAG (hybrid search, RAGAS eval, containerization) | ⬜ Not started |
| 5 | MCP (Model Context Protocol servers) | ⬜ Not started |
| 6 | Multi-Agent Orchestration | ⬜ Not started |
| 7 | Authentication & Security (OAuth2/OIDC, Vault) | ⬜ Not started |
| 8 | API Gateway & Microservices | ⬜ Not started |
| 9 | Monitoring & Observability | ⬜ Not started |
| 10 | CI/CD & DevOps (GitHub Actions, Docker, OKE, Terraform) | ⬜ Not started |
| 11 | Capstone Launch (production deployment, portfolio polish) | ⬜ Not started |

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
3. Open the folder in VS Code and accept the **Reopen in Container** prompt
   (or Command Palette → `Dev Containers: Reopen in Container`).
   Dependencies install automatically.
4. Common commands (run from a host terminal, not inside the container):
   `make up`, `make down`, `make shell`, `make check-ollama`, `make check-chroma`,
   `make check-qdrant`, `make check-pgvector`.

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
   pip install -r requirements.txt
```
4. `make check-ollama`, `make check-chroma`, `make check-qdrant`, and
   `make check-pgvector` target the Docker container and won't work on this
   path. With the venv activated, run the healthchecks directly instead:
```bash
   python scripts/check_ollama.py
   # Chroma: override for host-side ports first
   CHROMA_HOST=localhost CHROMA_PORT=8001 python scripts/check_chroma.py
   # Qdrant: override for host-side port
   QDRANT_HOST=localhost python scripts/check_qdrant.py
   # pgvector: override for host-side connection
   PGVECTOR_HOST=localhost python scripts/check_pgvector.py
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
7. This project uses [Ollama](https://ollama.com/) for local LLM inference.
   Ensure it's installed and running, then verify connectivity using the
   command for your path (see steps above).
8. This project uses [Chroma](https://www.trychroma.com/), [Qdrant](https://qdrant.tech/),
   and [pgvector](https://github.com/pgvector/pgvector) as local vector
   databases for hands-on comparison (all three run as Docker Compose
   services). Verify connectivity using the commands for your path (see
   steps above).

For the reasoning behind supporting two isolation strategies, see
[`notes/dev-environment.md`](notes/dev-environment.md).

## Running Tests

Run the full test suite with:
```bash
pytest
```

Tests live under `tests/` and mirror the structure of `src/`.

## RAG Pipeline (v0)

A minimal end-to-end retrieval pipeline: load → chunk → embed → store →
retrieve. No LLM generation wired in yet.

Requires Chroma running (`make up` starts it alongside the app container).

Run it:
```bash
# From inside the container (make shell), or via make:
python -m src.rag_pipeline_v0

# From the host venv path, override the Chroma address first:
CHROMA_HOST=localhost CHROMA_PORT=8001 python -m src.rag_pipeline_v0
```

By default it indexes `notes/` and runs a sample query. See
[`notes/rag-stack-overview.md`](notes/rag-stack-overview.md) for the full
design writeup, known limitations, and testing summary.

## Vector Databases Overview (Chroma, Qdrant, pgvector)

In addition to Chroma (the pipeline's current backing store), Qdrant and
pgvector run locally as Docker Compose services for a hands-on comparison
of the three approaches — embedded/library-style (Chroma), dedicated
server-based (Qdrant), and Postgres-extension-based (pgvector). All three
share a common adapter interface (`src/vector_db_adapters.py`) so they can
be indexed and queried uniformly.

**Usage:**
```bash
make check-qdrant     # verify Qdrant connectivity + read/write
make check-pgvector   # verify pgvector connectivity + read/write

# Run the full comparison (indexes notes/ into all three, times insert/query,
# saves results):
python -m src.vector_db_comparison
```

Comparison results are saved to
[`notes/vector_db_comparison_results.json`](notes/vector_db_comparison_results.json).
Test coverage includes 28 unit tests (mocked) plus live known-answer
retrieval tests across all three DBs — see
[`notes/vector-databases-overview.md`](notes/vector-databases-overview.md)
for the full comparison, architectural notes, decision rationale, and known
limitations (including a documented case where Chroma's default distance
metric ranks a query differently than Qdrant/pgvector's).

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

## Azure Foundations

> **Note:** Azure work is for multi-cloud literacy (AI-901/AZ-305 exam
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
├── src/            # Application source code
├── tests/          # Test suite (mirrors src/ structure)
├── scripts/        # setup-venv.sh, check_ollama.py, check_chroma.py,
│                    # check_qdrant.py, check_pgvector.py,
│                    # verify-oci-infra.sh, verify-azure-infra.sh
├── notes/          # working notes and design decisions
├── infra/          # Terraform IaC (oci/, azure/)
├── .devcontainer/  # Dev Container configuration
├── .env.example    # Environment variable template
├── pyproject.toml  # Ruff + pytest configuration
└── requirements.txt
```