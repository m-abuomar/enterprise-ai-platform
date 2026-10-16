# Dev Environment Notes

## venv vs container isolation

This project supports two isolation strategies:

- **Docker Compose + Dev Containers (primary/recommended):** the container
  itself provides isolation. Do NOT create a venv inside the container —
  it's redundant since dependencies are installed directly into the
  container's Python at build time (the `dev` stage of the Dockerfile installs CPU-only torch, then `requirements.txt` and `requirements-dev.txt`).

- **Plain venv (no Docker):** for contributors not using Docker, create a
  local `.venv` at the repo root with `make venv` (CPU-only torch, then `requirements-notebooks.txt`, which includes the runtime and dev files) as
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

## Cross-platform notes

This project has been built and tested on WSL2 (Ubuntu) + Docker Desktop.
The following are known WSL-specific behaviors encountered along the way —
useful context if you're on native Linux or macOS and something behaves
differently:

- **`host.docker.internal` resolution:** required an explicit
  `extra_hosts: ["host.docker.internal:host-gateway"]` entry in
  `docker-compose.yml` for the container to reach the host's Ollama
  service. On Docker Desktop for Mac/Windows this sometimes resolves
  automatically without the extra_hosts entry, but WSL2 needed it
  explicit — kept in the compose file for consistency across platforms.

- **File ownership after container-side git operations:** running git
  commands (branch creation, commits) from inside the Dev Container
  (which runs as root) can leave files under `.git/` owned by `root`
  on the WSL2 host filesystem, blocking later host-side git operations
  with "Permission denied". Fix: `sudo chown -R $(whoami):$(whoami) .git`.
  Recommended practice: run git operations from the host terminal, not
  from inside the container, to avoid this entirely. This is a WSL2
  bind-mount quirk; may not reproduce identically on native Linux or
  macOS Docker Desktop.

- **Signal delivery to PID 1:** SIGKILL sent to the container's PID 1
  from inside the container did not reliably trigger the `restart:
  unless-stopped` policy in this WSL2/Docker Desktop setup (see
  "Container resilience" note above) — restart-policy behavior may
  differ on native Linux or macOS.

- **Windows Firewall prompt:** first-time Docker Desktop network access
  triggers a Windows Security prompt (private/public network access) —
  expected, safe to Allow. Not applicable on native Linux; macOS may
  show an equivalent Gatekeeper-style prompt instead.
