# Dev Environment Notes

## venv vs container isolation

This project supports two isolation strategies:

- **Docker Compose + Dev Containers (primary/recommended):** the container
  itself provides isolation. Do NOT create a venv inside the container —
  it's redundant since dependencies are installed directly into the
  container's Python via `pip install -r requirements.txt` at build time.

- **Plain venv (no Docker):** for contributors not using Docker, create a
  local `.venv` at the repo root and install `requirements.txt` into it as
  usual. This keeps the two paths independent and avoids stale interactions
  (e.g. accidentally launching an integration terminal with a
  host-.venv active while also attached to the container).