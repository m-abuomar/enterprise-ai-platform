# Enterprise AI Platform

## Overview

Capstone project for an AI Transformation Leader learning path — building a
production-style enterprise AI platform from local RAG pipeline through
multi-agent orchestration, secured APIs, observability, and CI/CD deployment
on Oracle Cloud.

## Roadmap

| Stage | Focus | Status |
|---|---|---|
| 1 | Foundations (Python, Git/GitHub, AI/ML fundamentals, local dev env) | 🚧 In progress |
| 2 | Cloud Foundations (OCI, IAM, Azure) | ⬜ Not started |
| 3 | Data & RAG Foundations (vector DBs, embeddings, local RAG) | ⬜ Not started |
| 4 | Enterprise RAG (hybrid search, RAGAS eval, containerization) | ⬜ Not started |
| 5 | MCP (Model Context Protocol servers) | ⬜ Not started |
| 6 | Multi-Agent Orchestration | ⬜ Not started |
| 7 | Authentication & Security (OAuth2/OIDC, Vault) | ⬜ Not started |
| 8 | API Gateway & Microservices | ⬜ Not started |
| 9 | Monitoring & Observability | ⬜ Not started |
| 10 | CI/CD & DevOps (GitHub Actions, Docker, OKE, Terraform) | ⬜ Not started |
| 11 | Capstone Launch (production deployment, portfolio polish) | ⬜ Not started |

## Setup

1. Clone the repository via SSH (ensure your SSH key is added to your
   GitHub account — see [GitHub's SSH setup guide](https://docs.github.com/en/authentication/connecting-to-github-with-ssh)):
```bash
   git clone git@github.com:m-abuomar/enterprise-ai-platform.git
   cd enterprise-ai-platform
```

2. Create and activate a virtual environment:
```bash
   python3 -m venv .venv
   source .venv/bin/activate        # macOS/Linux
   # .venv\Scripts\Activate.ps1     # Windows PowerShell
```

3. Install dependencies:
```bash
   pip install -r requirements.txt
```

4. Copy the environment template and fill in any required values:
```bash
   cp .env.example .env
```

5. Install pre-commit hooks (enforces linting/formatting on every commit):
```bash
   pre-commit install
```

## Running Tests

Run the full test suite with:
```bash
pytest
```

Tests live under `tests/` and mirror the structure of `src/`.

## Project Structure

```
enterprise-ai-platform/
├── src/            # Application source code
├── tests/          # Test suite (mirrors src/ structure)
├── .env.example    # Environment variable template
├── pyproject.toml  # Ruff + pytest configuration
└── requirements.txt
```