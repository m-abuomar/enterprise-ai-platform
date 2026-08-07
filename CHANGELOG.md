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
- `restart: unless-stopped` and a `healthcheck` block added to the `app`
  service in `docker-compose.yml`, so Docker recovers automatically from
  an unexpected container crash and `docker compose ps` reports container
  health status
- `notes/dev-environment.md` updated with a note on container resilience:
  restart policy is configured and confirmed via `docker inspect`; live
  crash-simulation testing was inconclusive in this WSL2/Docker Desktop
  environment, documented as a known limitation rather than a
  misconfiguration

### Fixed
- README clone instructions updated to use SSH — HTTPS clone fails with
  GitHub's password authentication removal
- `.env.example` was committed empty — added actual template content
- `deps` build stage had no explicit `CMD`, silently inheriting the base image's default (Python REPL) instead of the intended idle behavior for local dev — added explicit `CMD ["sleep", "infinity"]`
- `python.defaultInterpreterPath` pointed to a container-only path, breaking VS Code when opened on the host before attaching to the Dev Container — removed, since container attach already auto-detects the correct interpreter
- Dev Container was missing `git`, causing a "Git not found" error and broken Source Control panel integration — added `git` to the base image alongside `curl`
- `make check-ollama` called a bare `python` on the host, failing outside an activated venv or without Docker context — now routes through `docker compose exec app` for the Docker path; venv-path usage documented separately in the README
- `tests/test_llm_first_call.py` was mocking the global `ollama.chat`, which stopped being intercepted once the code moved to a module-level `_client` — tests were silently making real, slow, non-deterministic calls to Ollama instead of using the mock. Fixed by patching `_client.chat` instead
- `.github/workflows/dev-env.yml` was initially committed under `.devcontainer/` by mist# Changelog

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
- `test` target added to the `Makefile` for convenient local test runs (`docker compose exec app pytest`)
- `restart: unless-stopped` and a `healthcheck` block added to the `app` service in `docker-compose.yml`, so Docker recovers automatically from an unexpected container crash and `docker compose ps` reports container health status
- "Cross-platform notes" section added to `notes/dev-environment.md`, documenting WSL2-specific behaviors (`host.docker.internal` resolution, git ownership after container-side operations, PID 1 signal delivery, Windows Firewall prompt) for contributors on other platforms
- `scripts/check_env_sync.py` — pre-commit check verifying `.env.example` stays in sync with variables referenced in `docker-compose.yml`, registered as a local `check-env-sync` pre-commit hook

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
- `Makefile`'s `test` target had silently lost `pytest` from its recipe line, causing `make test` to fail with an argument error — correctedake, where GitHub Actions doesn't discover it — moved to the repo root
- `docker-compose.yml`'s `test` target lost `pytest` from its recipe line — see prior entry (already covered)