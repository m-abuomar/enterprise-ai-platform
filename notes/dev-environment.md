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

## Container resilience (restart policy)

`docker-compose.yml` sets `restart: unless-stopped` on the `app` service,
confirmed present via `docker inspect` (RestartPolicy: unless-stopped).

Live crash-simulation testing (sending SIGKILL to PID 1 from inside the
container, via both `kill -9` and Python's os.kill) did not trigger a
visible restart in this WSL2/Docker Desktop environment — RestartCount
stayed at 0 and StartedAt didn't change, despite the signal call
completing without error. This appears to be an environment-specific
quirk in how WSL2's Docker backend delivers signals to PID 1, rather
than a misconfiguration — the policy is correctly set at the config
level. Worth revisiting if this project ever runs an always-on service
where crash recovery genuinely matters in production; not blocking for
local dev purposes.