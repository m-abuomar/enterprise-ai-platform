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
| 1 | Foundations (Python, Git/GitHub, AI/ML fundamentals, local dev env) | 🚧 In progress |
| 2 | Cloud Foundations (OCI, IAM, Azure) | 🚧 In progress |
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
   `make up`, `make down`, `make shell`, `make check-ollama`, `make check-chroma`.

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
4. `make check-ollama` and `make check-chroma` target the Docker container
   and won't work on this path. With the venv activated, run the
   healthchecks directly instead:
```bash
   python scripts/check_ollama.py
   # Chroma: override for host-side ports first
   CHROMA_HOST=localhost CHROMA_PORT=8001 python scripts/check_chroma.py
```

### Both paths

5. Copy the environment template and fill in any required values
   (Ollama and Chroma hosts differ by path — see comments in the file):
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
8. This project uses [Chroma](https://www.trychroma.com/) as the local
   vector database (runs as a Docker Compose service). Verify connectivity
   using the command for your path (see steps above).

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
├── src/            # Application source code
├── tests/          # Test suite (mirrors src/ structure)
├── scripts/        # setup-venv.sh, check_ollama.py, check_chroma.py,
│                    # verify-oci-infra.sh, verify-azure-infra.sh
├── notes/          # working notes and design decisions
├── infra/          # Terraform IaC (oci/, azure/)
├── .devcontainer/  # Dev Container configuration
├── .env.example    # Environment variable template
├── pyproject.toml  # Ruff + pytest configuration
└── requirements.txt
```