# Containerization overview (Story 1.7)

Status: Story 1.7 complete (1.7.1 to 1.7.6), 2026-10-22. 1.7.7 (buffer) is optional.
The Outcome section is the result; the sections after it are the working record in the
order the work happened.

## Outcome (Story 1.7 close-out)

Result of 1.7.1 to 1.7.6, checked against files and runs on 2026-10-22. The Summary below
is the 1.7.1 study, written before any change; this section says what happened to it.

- **Chroma persistence:** fixed in 1.7.3. The image persists at `/data` and compose mounted
  the volume at `/chroma/chroma`; the volume is now `chroma-data:/data`. The index survived
  `--force-recreate` and `docker compose down` + `up -d` (1.7.3), and
  `make persistence-check` proves it (1.7.5).
- **Pins:** `chromadb/chroma:1.5.9` (matches the Python client), `qdrant/qdrant:v1.19.1`,
  `pgvector/pgvector:pg16`, `python:3.12.13-slim`, CPU torch 2.13.0.
- **Dependencies:** `requirements.txt` is runtime only (162 packages, no torch or CUDA);
  `requirements-dev.txt` (17), `requirements-notebooks.txt` (91, includes `llama-index-core`)
  and `requirements-lab.txt` (RAGAS extras). `tiktoken` is a runtime dependency. The spaCy
  model stays installed in its own layer because `unstructured` needs it for Markdown.
- **Image size (per image, `docker image ls`):** 10.5GB -> 3.17GB (production) / 3.29GB
  (dev). Content size 3.43GB -> 695MB / 727MB. The `docker system df` figure in the 1.7.3
  results (images 12.4GB -> 5.19GB) is the total for every image on the Docker host, so it
  must not be compared with the per-image numbers.
- **Build speed:** warm source-only rebuild 9s (dev) / 5s (production); a fresh venv with
  `scripts/setup-venv.sh` takes 4m28s. Cold-build timings are under "Build measurements".
- **Runtime:** non-root user `app` (UID/GID from `HOST_UID` / `HOST_GID`, default 1000);
  healthchecks with `service_healthy`; Qdrant and pgvector behind the `dbs` profile; ports
  on 127.0.0.1 (pgvector on 5433); memory limits app 2g, qdrant 1g, chroma 512m,
  pgvector 512m.
- **Tests (1.7.5, original repo):** `make test` 334 passed, 2 xfailed, no warnings, 686.52s;
  `make test-fast` 321 passed, 15 deselected, 130.34s; CI 330 passed, 5 skipped, 1 xfailed,
  145.18s. The 1.7.6 re-run is in the 1.7.6 log.
- **Not done, with reasons:** see "Carried-forward items: final outcomes" below.

## Summary (1.7.1 study findings, before any change)

Story 1.7 turns the dev-oriented Docker setup into a reliable, reproducible
runtime for the RAG app. 1.7.1 produced the reading, a read-only inspection of the
current setup (Dockerfile, compose, Makefile, `.dockerignore`, `requirements.txt`,
`docker` command output), provisional answers to each design question, and a map
from every open item to a sub-task. No code changed.

Headline findings:

- **Chroma persistence:** the volume is mounted at `/chroma/chroma`, but Chroma's
  Docker guide persists data at `/data` and the image declares no volumes. The
  symptom matches: `make down` (`docker compose down`) removes containers, and the
  index disappears afterwards. Still a hypothesis until 1.7.2 reads `/config.yaml`.
- **Image size:** `requirements.txt` pins the CUDA build of torch (15 `nvidia-*`
  packages plus `cuda-*` and `triton`), and compose passes no GPU to the container.
  This is the likely bulk of the 6.82GB pip layer. To be measured in 1.7.2.
- **Dev vs runtime:** the `app` service is a dev container (`target: deps`,
  `sleep infinity`, repo bind-mounted). `requirements.txt` is one full `pip freeze`
  (Jupyter, pytest, ruff, pre-commit, spaCy and more all go into the image). The
  `production` stage has no entrypoint and compose never builds it.
- **Dependencies:** the spaCy model download (`python -m spacy download en_core_web_sm`
  in the `Dockerfile` and `scripts/setup-venv.sh`) *is* needed. No repo code imports spaCy,
  but `unstructured`'s Markdown partitioning needs the model and tries to install it at
  runtime if missing (found in 1.7.2; see the Correction under Lab results).
  `llama-index-core` has nothing requiring it yet is still pinned, although 1.2.7 recorded
  the llama-index dependencies as removed (usage grep pending).
- **Image contents risk:** `infra/oci/` holds `terraform.tfstate`,
  `terraform.tfstate.backup` and `.terraform/`, and `.dockerignore` doesn't exclude
  `infra/`, so `COPY . .` in the `production` stage would copy them into the image.
  (No state file is tracked in git; verified. `infra/azure/` has the same local files.)
- **Startup and health:** `chroma` and `qdrant` have no healthchecks and the app
  waits for them to *start* only; the app's own healthcheck always passes.
- **Drift and exposure:** Chroma and Qdrant images are unpinned (`latest`), and all
  ports are published on all interfaces.

## Concepts

- **Layer caching:** each Dockerfile instruction is a layer. When a layer
  changes, every later layer rebuilds. The install layer must come before the
  source copy, so source edits never invalidate it.
- **Multi-stage builds:** multiple `FROM` stages; copy only what's needed into
  the final stage. `--target` stops at a named stage. BuildKit skips stages the
  target doesn't depend on.
- **Named volume vs bind mount:** only data written to a mounted path survives
  container recreation. Data written elsewhere lives in the container's writable
  layer and is lost when the container is removed (`docker compose down`,
  `--force-recreate`), but survives `stop`/`start`.
- **`docker compose down`:** removes containers and networks; named volumes are
  kept unless `-v` is passed (general Docker behavior; confirm in 1.7.2).
- **Startup order:** Compose waits until a container is *running*, not *ready*.
  `depends_on` with `condition: service_healthy` plus a `healthcheck` waits for
  readiness.
- **Compose profiles:** services can be gated behind a profile so they only start
  when requested (https://docs.docker.com/compose/how-tos/profiles/).
- **`host.docker.internal`:** how containers reach the host (used for Ollama).
- **pip options:** `--retries` (default 5), `--timeout` (default 15s),
  `--no-cache-dir`, `--resume-retries` (default 5, for interrupted downloads).
- **CPU-only torch:** installed from PyTorch's CPU index via `--index-url`.
  Exact command to be taken from the pytorch.org selector (Linux / Pip / Python /
  CPU) in 1.7.2.

## Setup: current state (read-only inspection, 2026-10-12/13)

### Dockerfile (three stages)

| Stage | What it does |
|---|---|
| `base` | `python:3.12.13-slim`, `WORKDIR /app`, `PYTHONPATH=/app/src`, apt installs `curl` and `git` (117MB layer) |
| `deps` | copies `requirements.txt` only, then one `RUN` doing `pip install --no-cache-dir -r requirements.txt && python -m spacy download en_core_web_sm`; `CMD sleep infinity` |
| `production` | `FROM deps`, `COPY . .`, placeholder `CMD` that prints a message (TODO in the file: no long-running service exists yet) |

Observations:
- Layer order is already cache-friendly: `requirements.txt` is copied before the
  install and source is not copied in `deps` (compose bind-mounts it), so source
  edits don't invalidate the pip layer.
- Everything runs as root (no `USER`).
- No `--retries` / `--timeout` / `--resume-retries`, no CPU-only torch, no pip cache mount.
- `git` is installed, but `requirements.txt` has no VCS requirements and `.git`
  is dockerignored, so it is probably unneeded in the image (verify).
- The spaCy model download is a build-time network call. It looks unused in the repo
  code but `unstructured`'s Markdown partitioning needs it (see the Correction under
  Lab results). The same line is at `scripts/setup-venv.sh:11`.

### Compose (`docker-compose.yml` and `docker compose config`)

| Service | Image / build | Ports (all published on all interfaces) | Volume | Healthcheck | Notes |
|---|---|---|---|---|---|
| `app` | build target `deps` | 8000:8000 | repo bind-mounted at `/app` | `python -c "import sys; sys.exit(0)"` (always passes) | `sleep infinity`, `stdin_open`/`tty`, `extra_hosts` for `host.docker.internal`; nothing listens on 8000 |
| `chroma` | `chromadb/chroma:latest` | 8001:8000 | `chroma-data` -> `/chroma/chroma` | none | `container_name: chroma` |
| `pgvector` | `pgvector/pgvector:pg16` | 5432:5432 | `pgvector_data` -> `/var/lib/postgresql/data` | `pg_isready` | the only dependency the app waits on with `service_healthy` |
| `qdrant` | `qdrant/qdrant:latest` | 6333:6333, 6334:6334 | `qdrant_data` -> `/qdrant/storage` | none | unpinned |

- `app` depends on `chroma` and `qdrant` with `service_started` only.
- All services use `restart: unless-stopped`. No memory limits, no GPU devices, no profiles.
- `PGVECTOR_PASSWORD` has no default in compose: it comes from `.env`. The current
  value looks like a placeholder (not recorded here); change it before exposing anything.
- `OLLAMA_HOST` defaults to `http://host.docker.internal:11434`.
- Named volumes: `enterprise-ai-platform_chroma-data`, `_pgvector_data`, `_qdrant_data`
  (the `vscode` volume is unrelated).
- `make up` always starts all four services, including Qdrant and Postgres, which
  are comparison-only (Chroma is the production store) and compete for WSL2 RAM.

### Makefile

- `up` = `docker compose up -d --build`; `down` = `docker compose down` (containers
  removed, volumes kept); `test`, `rag-*`, `check-*`, `reset-db` all run via
  `docker compose exec app ...`, so the stack must be up.
- No `logs`, `ps`, `clean` or `test-fast` targets yet.

### `.dockerignore`

- Excludes `.venv`, `.git`, caches, `.env`, `.vscode`, `.devcontainer`, notebook checkpoints.
  `.env` being excluded keeps secrets out of image layers.
- Not excluded: `infra/` and `eval/results/`. Confirmed present locally under
  `infra/oci/`: `.terraform/`, `.terraform.lock.hcl`, `terraform.tfstate` and
  `terraform.tfstate.backup`. Relevant to `COPY . .` in `production`: state files can
  contain sensitive values and `.terraform/` holds large provider binaries. The same
  files exist under `infra/azure/` (`.terraform/`, `.terraform.lock.hcl`,
  `terraform.tfstate`, `terraform.tfstate.backup`).
  Git side (checked 2026-10-13): all four state files are gitignored (OCI via the
  root `.gitignore:227-228`, Azure via `infra/azure/.gitignore:3-4`), `git ls-files infra`
  lists no tfstate and `git status --short infra` is clean, so no state is committed.
  Do not exclude `notes/`: it is the indexed corpus.

### `requirements.txt` (one flat `pip freeze`, ~300 pins)

| Group | Examples (from names; confirm by grep and `pip show <pkg>` Required-by) |
|---|---|
| Runtime (likely) | chromadb, qdrant-client, psycopg2-binary, sentence-transformers, transformers, tokenizers, ollama, langchain-*, unstructured, pypdf, python-docx, docx2txt, Markdown, rank-bm25, nltk, pydantic(-settings), PyYAML, python-dotenv |
| GPU/CUDA (not needed in the container) | torch (CUDA build), 15 `nvidia-*` packages, `cuda-bindings`, `cuda-pathfinder`, `cuda-toolkit`, `triton` |
| Dev/test | pytest, ruff, pre_commit, fpdf2 (fixture generator), debugpy |
| Lab | jupyter, jupyterlab, notebook, ipykernel, ipython, ipywidgets, nbconvert, matplotlib, pandas |
| Unused candidates | `llama-index-core` and `llama-index-instrumentation` (nothing requires `llama-index-core`; usage grep pending) |

- spaCy and its helper packages (spacy, thinc, blis, cymem, preshed, srsly, wasabi,
  weasel, confection, spacy-legacy, spacy-loggers) are installed because
  `unstructured` requires spaCy. They stay unless `unstructured` is dropped or
  replaced; only the model download is removable.
- Pinning torch's CPU build means the CUDA packages must not be in the file that
  `pip install -r` reads, or pip will pull them back in.
- `chromadb==1.5.9` is the full client plus server-side deps. Chroma's Docker guide
  mentions a client-only Python package for a smaller install. Worth checking
  whether the app only ever uses `HttpClient`.
- `requirements.txt` is also read by the host venv script and CI (per Story 3), so
  the split in 1.7.3 must update `scripts/setup-venv.sh` and the workflow too.

### Chroma image

- Digest: `sha256:1e0b73a187a28757c572acba508c46f48c9e8b0acaf5c20e6d95cdedce1acdf6`
  (identical to the Docker Hub `1.5.9` and `latest` tags), created 2026-05-05.
- Declared volumes: **none** (`Volumes=null`).
- Entrypoint `["dumb-init","--","chroma"]`, cmd `["run","/config.yaml"]`.
- So the `chroma-data` mount at `/chroma/chroma` is an explicit choice, not an image default.

### Images and sizes (`docker image ls`, `docker history`)

- `enterprise-ai-platform-app`: 10.5GB disk usage / 3.43GB content size
  (different measures: I read disk usage as unpacked on-disk size and content size
  as compressed blobs; confirm before quoting either).
- Layer sizes (`docker history`, uncompressed): pip install layer **6.82GB**;
  apt layer 117MB; base python image about 134MB.
- `enterprise-ai-platform-test-app` (1.31GB) was a throwaway from an earlier Story;
  removed 2026-10-13 (`docker image rm enterprise-ai-platform-test-app:latest`).
- Other images: `chromadb/chroma:latest` 826MB (176MB content), `pgvector/pgvector:pg16`
  621MB, `qdrant/qdrant:latest` 288MB.

### spaCy check (2026-10-13)

- `grep -RIn spacy . --exclude-dir=.venv --exclude-dir=.git --exclude-dir=notes --exclude=requirements.txt`
  matched only `scripts/setup-venv.sh:11` and `Dockerfile:12`, both the model download.
  No code, test, lab or notebook uses spaCy.
- `pip show spacy` -> `Required-by: unstructured`, so the package stays as a
  transitive dependency.
- `pip show llama-index-core` -> `Required-by:` (empty): nothing depends on it.
- Conclusion (SUPERSEDED in 1.7.2, see the Correction under Lab results): the model
  download looked removable, but `unstructured` needs the model for Markdown files.
  The grep only shows that repo code doesn't use spaCy directly.

## Implementation

See the implementation logs at the end of this file (1.7.3, 1.7.4,
1.7.5).

## Decisions (provisional at 1.7.1; the final outcomes are in the Outcome section)

1. **Chroma image pin:** `chromadb/chroma:1.5.9`.
   - Matches the Python client (`pip show chromadb` -> 1.5.9, and `requirements.txt`).
   - The Docker Hub `1.5.9` tag and `latest` have the same index digest (pushed
     2026-05-05, verified via the Docker Hub API 2026-10-12), and the local
     `latest` image has that same digest, so pinning changes nothing about what runs today.
   - Not a dev tag: `1.5.10.devNNN` tags are nightly builds (dev304 pushed
     2026-09-29, dev321 pushed 2026-10-09). Stronger pin option:
     `chromadb/chroma:1.5.9@sha256:<digest>`.
   - Keep the Python client at 1.5.9 so client and server don't drift.
2. **Chroma persist path (confirmed in 1.7.2):** Chroma's Docker guide mounts data at
   `/data`; our compose mounts `chroma-data` at `/chroma/chroma`, and the image
   declares no volume. If the server writes to `/data`, the index sits in the
   container's writable layer: it survives `stop`/`start` and is lost when
   `make down` removes the container. That matches the observed behavior (after
   `make down`, restore with `make rag-demo`). Chroma's sample config default
   `persist_path` is the relative `./chroma`, so the image's own `/config.yaml`
   is the authority. Verify in 1.7.2.
3. **Image structure (provisional):** base -> `runtime` (runtime requirements, CPU
   torch) -> `dev` (adds dev/test/lab requirements; the compose target, replacing
   `deps`) and `production` (from `runtime`, copies source and `notes/`, real
   entrypoint). Layer order itself is already good; the changes are about install
   size and speed: CPU-only torch, pip retry/timeout flags, keep the spaCy
   model pre-installed, drop `git` if unused, non-root `USER`.
4. **Dependency split (provisional):** `requirements.txt` (runtime, no CUDA/torch
   lines), `requirements-dev.txt` (test/lint/pre-commit), `requirements-lab.txt`
   (exists since 1.6.7; add Jupyter stack). Torch installed in the Dockerfile from
   the CPU index. Keep the spaCy model download, pre-installed at build time as its
   own layer (`unstructured` needs it for Markdown). Remove `llama-index-core` and the
   packages only it needed if a usage grep comes back clean.
   Keep exact `==` pins; verify with a fresh venv and a fresh image build.
5. **Pin Qdrant too:** `qdrant/qdrant:latest` has the same drift risk as Chroma;
   pick the version in 1.7.2/1.7.3 (Docker Hub tag plus digest).
6. **What "production" means (open decision for 1.7.3/1.7.4):** the app has no
   long-running service, so the `production` stage has no real entrypoint. Options:
   (a) `production` becomes a runnable CLI image (entrypoint for the existing
   `eai.scripts` tools) while compose uses `dev`, or (b) wait for an HTTP API in a
   later Story. Leaning (a).
7. **Compose profiles for comparison-only services (option for 1.7.3/1.7.4):**
   gate `qdrant` and `pgvector` behind a profile so a default `make up` starts only
   `app` and `chroma`, saving WSL2 RAM. Needs `depends_on` adjusted (`required: false`
   for the gated services) and CI/`make compare-dbs`/`make test` to enable the
   profile. Decide after measuring memory in 1.7.2.
8. **Deployment topology (decided 2026-10-12):** the cloud (OCI) instance runs only
   a proxy that forwards requests to the laptop, because the cloud instance has
   too little RAM for the stack.
   - Proxy, tunnel, auth/TLS and an HTTP API are a separate later Story, not 1.7.
     The app is currently CLI-driven, so there is nothing for a proxy to forward to yet.
   - 1.7 keeps the door open: add a health endpoint/healthcheck, publish ports on
     `127.0.0.1` only, and replace the placeholder DB password in `.env`.
   - Preferred shape if two micro instances are used: one public edge (proxy and
     tunnel endpoint) and one private ops node (health checks, metrics); not two
     load-balanced proxies, since both would forward to the same single laptop.
   - The laptop is the single point of failure (sleep, power, WSL2 RAM of about
     6.7GiB rather than the host's 13.85GB).

## Open-item map

| Open item | Source | Sub-task |
|---|---|---|
| Chroma data lost on container recreate (`make down`) | Story 1.6 | 1.7.2 verify, 1.7.3 fix, 1.7.5 test |
| Pin the Chroma image tag (1.5.9) | Story 1.6 | 1.7.3 |
| Slow, fragile image build (CPU torch, retries) | Story 1.6 | 1.7.2 measure, 1.7.3 fix |
| Runtime vs dev/lab dependency split (incl. CUDA lines out of runtime file) | Story 1.6 | 1.7.3 |
| Friendlier `rag_eval` connection errors; clearer `capstone_docs` guard message | Story 1.6 | 1.7.4 |
| `live` marker and `make test-fast`; retrieval-only CI check; path-constant audit | Story 1.6 | 1.7.5 |
| `--top-k` override and candidate-depth sweep | Story 1.6 | 1.7.7 (optional) |
| Pin the Qdrant image tag | 1.7.1 | 1.7.2 pick version, 1.7.3 apply |
| Keep the spaCy model pre-installed (own layer, no runtime auto-install); consider pinning the model | 1.7.2 | 1.7.3 |
| Check `llama-index-core` usage; remove if unused | 1.7.1 | 1.7.2 verify, 1.7.3 remove |
| Drop `git` from the image if unneeded; non-root `USER` | 1.7.1 | 1.7.3 |
| Real healthchecks for `chroma`/`qdrant`; replace no-op `app` healthcheck; `service_healthy` | 1.7.1 | 1.7.4 |
| Ports on all interfaces; placeholder DB password in `.env` | 1.7.1 | 1.7.4 |
| `production` stage has no entrypoint | 1.7.1 | 1.7.3/1.7.4 |
| Profiles for Qdrant/pgvector (RAM) | 1.7.1 | 1.7.2 measure, 1.7.4 decide |
| `.dockerignore` gaps (`infra/` incl. tfstate, `eval/results/`) | 1.7.1 | 1.7.3 |
| Makefile lifecycle targets (`logs`, `ps`, `clean`, `test-fast`) | 1.7.1 | 1.7.4 / 1.7.5 |
| Client-only Chroma package instead of full `chromadb` | 1.7.1 | 1.7.2 check, 1.7.3 decide |

## Carried-forward items: final outcomes (1.7.6)

Every item from the Story 1.6 list and the open-item map above, marked done, deferred
(with a reason) or moved. Checked against the repo on 2026-10-22; rows changed in 1.7.7 say so.

| Item | Outcome | Evidence or reason |
|---|---|---|
| Chroma data lost on container recreate | Done (1.7.3) | volume at /data; `make persistence-check` (1.7.5) |
| Pin the Chroma image tag | Done (1.7.3) | chromadb/chroma:1.5.9 |
| Pin the Qdrant image tag | Done (1.7.3) | qdrant/qdrant:v1.19.1 |
| Slow, fragile image build | Done (1.7.3) | CPU torch, pip retry/timeout variables, pip cache mounts |
| Runtime vs dev/lab dependency split | Done (1.7.3) | four requirements files |
| llama-index-core usage | Moved, not removed (1.7.3) | now in requirements-notebooks.txt; only labs/rag_stack_hello.py uses it |
| spaCy model pre-installed in its own layer | Done (1.7.3) | still required by unstructured for Markdown |
| Drop git from the image; non-root USER | Done (1.7.3, 1.7.4) | user app; ids from HOST_UID/HOST_GID since 1.7.5 |
| .dockerignore gaps | Done (1.7.3) | infra and eval/results excluded; build context 414MB -> 5.3MB |
| Healthchecks and service_healthy | Done (1.7.4) | /proc/net/tcp checks for chroma and qdrant, HTTP check in the app |
| Ports on all interfaces | Done (1.7.4) | all published ports on 127.0.0.1 |
| Compose profiles for Qdrant/pgvector | Done (1.7.4) | `dbs` profile; `make up-dbs` |
| Makefile lifecycle targets | Done (1.7.4, 1.7.5) | logs, ps, clean, check-mount, test-fast, persistence-check |
| Friendlier rag_eval connection errors | Done | message says to run `make up` (rag_eval.py; tested in tests/test_rag_eval_cli.py); checked in the code 2026-10-22 |
| Clearer guard message when capstone_docs is absent | Done | tests/production_guard.py prints `absent - run make rag-demo to create it`; checked in the code 2026-10-22 |
| `live` marker and `make test-fast` | Done (1.7.5) | 321 passed, 15 deselected, 130.34s |
| Retrieval-only evaluation check in CI | Done (1.7.5) | tests/test_retrieval_eval.py; CI step runs it before the full suite |
| Path-constant audit | Done (1.7.5) | tests/test_path_constants.py, 11 passed |
| `--top-k` override and candidate-depth sweep | Done (1.7.7), sweep not run | `--top-k` and `--candidate-depth` added to rag_eval (commit c2d4824) with `ge=1` validation and 9 tests; a sweep is a shell loop with `--tag`; each run needs Ollama and takes minutes, and Hit@k and Recall@k were already 1.00 at k=3 and k=5 |
| Placeholder DB password | Deferred | `.env.example` and `.env` still have PGVECTOR_PASSWORD=changeme; ports are localhost-only; change it in the auth/security stage. Changing POSTGRES_PASSWORD alone will not change an existing volume's password (Postgres reads it only when the data directory is first created), so the change needs ALTER ROLE or a volume reset |
| `production` stage has no entrypoint | Deferred | placeholder CMD in the Dockerfile; needs a long-running service or HTTP API (later story) |
| Client-only Chroma package instead of full `chromadb` | Evaluated, not adopted (1.7.7) | the code only uses `chromadb.HttpClient`, so it is feasible; the full package pulls in onnxruntime (58MB) and kubernetes (83MB) (`du` in the image), an upper bound of about 150MB of 3.17GB; estimated, no image built; not worth a second Chroma package to keep in step with the 1.5.9 server |
| `git-files-owned-by-root` failures in 1.7.4 runs | Deferred | unexplained; it passed every 1.7.5 run with the original prompt |
| Make the live test tolerant of wording changes | Deferred | the test still matches literal key phrases; `known_failing` was used instead |
| Chroma ONNX model cache outside any volume | Not reproducible (1.7.7) | `/home/app/.cache` does not exist in the app container after a full `make test`; the adapter passes its own embeddings on upsert and query, so Chroma's default model is not used; the cause of the 1.7.4 observation was not identified |
| Clean clone re-run after the golden-case fix | Done (1.7.7) | 343 passed, 2 xfailed on a clone of 687f69a; see the 1.7.7 verification results |
| Cold build timing (`build --no-cache app`) | Done (1.7.7), with caveats | 44m07s on the retry: build steps about 6 min, layer export 36.6 min; the first attempt failed on a pip hash mismatch; pip download cache was warm |
| `postCreateCommand` in .devcontainer | Done (1.7.7) | removed (commit 3d97552): the `dev` stage installs requirements-dev.txt at build time and the command only printed "Requirement already satisfied"; after reopening in the container, `pytest` and `ruff 0.16.0` work |
| Refactor review: `run_pipeline` | Done (1.7.7) | split into four helpers (commit 08d99a8); `make rag-demo` output identical before and after |
| Split the two largest test files | Declined (1.7.7) | both are sectioned with strict name prefixes and mirror `src/eai/` modules; 1.2.5 merged the adapter tests on purpose; a split would need a shared helper module (each file defines its own `FakeEmbedder`) |
| Plugin packages as `<domain>/base.py` plus a plugin subpackage; group the flat top-level modules | Deferred to its own change | each current name appears in 10 to 26 files, including notes and notebooks (see the 1.7.7 log); needs one domain per commit and an old-to-new path table |

## Open questions for 1.7.2 (answered in 1.7.2; see Lab results)

- Does the image's `/config.yaml` set `persist_path` to `/data`?
  (`docker cp chroma:/config.yaml ./chroma-config.yaml`)
- What is in the 6.82GB pip layer? (`du -sh` over site-packages inside the image;
  confirm the nvidia/CUDA packages dominate.)
- How much does CPU-only torch cut build time and image size? Is the CPU index
  carrying torch 2.13.0?
- Do `--retries`, `--timeout` and `--resume-retries` prevent the corrupted-download failure?
- Is a pip cache mount (`RUN --mount=type=cache`) worth it?
- Does the Chroma image contain a tool (curl or python) usable in a healthcheck?
  The heartbeat endpoint is `/api/v2/heartbeat` per Chroma's guide.
- Is `llama-index-core` used anywhere? (`grep -RIn llama_index` over `src tests labs notebooks scripts`)
- Memory use per service (`docker stats`), to decide on profiles.
- Does the app use anything beyond `chromadb.HttpClient`?

## Test results

Story 1.7.5 results are below; details, root causes and commands are in the 1.7.5
implementation log at the end of this file. The 1.7.4 verification results are in the 1.7.4
implementation log.

| Check | Result |
|---|---|
| `make test` (original repo) | 334 passed, 2 xfailed, no warnings, 686.52s (11m26s) |
| `make test-fast` | 321 passed, 15 deselected, 130.34s (about 5x faster than `make test`) |
| Persistence check | PASS: 609 chunks (the stale index at that time), id hash identical before and after, healthy in 7.9s |
| Clean clone: `make up` | 15.3s (warm layer cache, not a cold build) |
| Clean clone: `make rag-demo` | 1m40s (634 chunks, includes the embedding model download) |
| Clean clone: `make test` | 333 passed, 1 failed, 2 xfailed, 20m02s (cold cache) |
| Clean clone (1.7.7): `make up` / `make rag-demo` | 17.6s / 1m41s (715 chunks, top hit `dev-environment.md` at 0.4103) |
| Clean clone (1.7.7): `make test` | 343 passed, 2 xfailed, 17m20s (wall 19m40s), empty volumes |
| `make test` (1.7.7, main repo) | 343 passed, 2 xfailed, 867.74s (14m27s) |
| Retrieval-only check | 10 cases, k=5: hit_rate, mean_recall, mrr all 1.000; 4 passed |
| `make rag-eval` (1 run) | pass 7, fail 0, xfail 2, kp 1.00, hit 1.00, recall 1.00, mrr 0.81 |
| CI | 330 passed, 5 skipped, 1 xfailed, no warnings, 145.18s |
| `make test` (1.7.6, docs-only branch) | 334 passed, 2 xfailed, no warnings, 778.68s (12m58s), real 14m18s |

The chunk counts differ between rows because `capstone_docs` was measured at different index
states, not because the tests differ: 607 to 609 in 1.7.3 and 1.7.4, 634 after `make
rag-demo` refreshed it in 1.7.5 (the refresh re-chunked `dev-environment.md`). Test
collections are separate (622 chunks in 1.7.4). Pass counts differ by environment: local runs
include the Ollama-dependent live tests; CI has no Ollama and skips 5 of them.

## Known limitations

- Laptop is the single point of failure for the planned cloud-proxy topology.
- The live golden-set test (`tests/test_evaluation_live.py`) is sensitive to the model's wording:
  it matches literal key phrases. In 1.7.5 the `extra-hosts-host-gateway` failure was traced
  to wording (the answer never writes `host-gateway`) and the case is marked `known_failing`.
  Why `git-files-owned-by-root` failed in some 1.7.4 runs is still not explained.
- The dev container user defaults to UID/GID 1000. As of 1.7.5 the ids come from `HOST_UID` and
  `HOST_GID` (compose build args, documented in `.env.example`); on a host where `id -u` or
  `id -g` differs from 1000, set them in `.env` and rebuild.
- Inspected in 1.7.6: `scripts/setup-venv.sh` (CPU torch, then
  requirements-notebooks.txt, then the spaCy model) and `.devcontainer/devcontainer.json`
  (its `postCreateCommand` repeated the dev requirements install the image already does;
  removed in 1.7.7). `config.yml` was not re-read; `.env` was only checked for the
  password line.
- Links not fetched during 1.7.1: Docker Hub and GHCR image pages (JS-rendered),
  Microsoft WSL config docs, Chroma GitHub releases page (GitHub API request was blocked).
- The pgvector Postgres password is still the placeholder `changeme` (`.env.example` and the
  local `.env`). All ports are bound to 127.0.0.1, so it is not reachable from outside the
  host; change it before any network exposure (auth/security stage).
- The `production` stage still ends in a placeholder `CMD`; there is no long-running service
  to run yet.
- Closing the Dev Container stops the app and Chroma containers (`shutdownAction: stopCompose`,
  both exited with code 137, observed 2026-10-23); run `make up` afterwards. The data is kept in
  the volumes.
- `--top-k` and `--candidate-depth` exist (1.7.7) but no sweep results are recorded: Hit@k and
  Recall@k were already 1.00 at k=3 and k=5 on the 9-case set.
- Client-only Chroma was judged by estimate only (about 150MB of the 3.17GB image); no image
  was built.

## References (verified live 2026-10-12 unless noted)

- Chroma Docker guide: https://docs.trychroma.com/guides/deploy/docker
- Chroma sample config: https://github.com/chroma-core/chroma/blob/main/rust/frontend/sample_configs/single_node_full.yaml
- Docker multi-stage: https://docs.docker.com/build/building/multi-stage/
- Docker build cache: https://docs.docker.com/build/cache/
- Compose startup order: https://docs.docker.com/compose/how-tos/startup-order/
- Dockerfile reference: https://docs.docker.com/reference/dockerfile/
- pip general options: https://pip.pypa.io/en/stable/cli/pip/
- pip install: https://pip.pypa.io/en/stable/cli/pip_install/
- PyTorch Start Locally (interactive selector): https://pytorch.org/get-started/locally/
- Confirmed present in Docker's sidebar but not individually fetched: cache invalidation,
  optimize cache usage, best practices, build context, volumes, bind mounts, resource
  constraints, WSL best practices, networking how-tos, service profiles
  (https://docs.docker.com/compose/how-tos/profiles/), `docker compose down`, pip caching.

## Status

1.7.1 to 1.7.6 complete and merged (1.7.5: PR #116, 1.7.6: PR #117, CI green). 1.7.7
(buffer) is complete and verified on branch `build/1.7.7-open-items-and-refactor`: see the 1.7.7
implementation log at the end of this file for what was done, evaluated and declined.
## Lab results (1.7.2)

### Chroma persistence (2026-10-13)
- Image `/config.yaml` (via `docker cp chroma:/config.yaml`): `persist_path: "/data"`.
- `docker diff chroma`: `chroma.sqlite3` and all index segment folders were added under
  `/data` in the container layer; `/chroma` and `/chroma/chroma` exist only as empty mount points.
- Named volume `enterprise-ai-platform_chroma-data` (mounted at `/chroma/chroma`) was empty
  (4.0K, created Sep 11): it has never held data.
- Cause confirmed: the index lives in the container's writable layer, so removing the
  container (`make down`, `--force-recreate`) deletes it.
- Baseline before the test: `capstone_docs` total=516 primary=98. After recreating chroma,
  the collection was absent (`NotFoundError`).
- Prototype: lab-only override (`labs/containerization/compose.persist-test.yml`) mounting a
  named volume at `/data`. After `make rag-demo` (15 files loaded, 1 skipped, 573 chunks):
  total=573 primary=98. After `--force-recreate chroma`: 573/98. After `docker compose down`
  then `up -d`: 573/98.
- Total moved from 516 to 573 because the old index predated the 1.7.1 notes file; the
  re-ingest also indexes `notes/containerization-overview.md` (meta). Primary unchanged at 98.
- Fix for 1.7.3: mount the named volume at `/data` (replace `/chroma/chroma`). The existing
  empty `chroma-data` volume can be reused. Nothing to migrate; run `make rag-demo` once
  after the change.

### Pins (2026-10-13)
| Image | Tag to pin | Index digest | Notes |
|---|---|---|---|
| chromadb/chroma | 1.5.9 | sha256:1e0b73a187a28757c572acba508c46f48c9e8b0acaf5c20e6d95cdedce1acdf6 | same as `latest`; matches Python client 1.5.9 |
| qdrant/qdrant | v1.19.1 | sha256:12364fe851b9f17356fc88189fc06d1b521262e04659ec7345975b00c9246a10 | same as `latest` (pushed 2026-09-03); server 1.19.1 vs client 1.19.0 (same minor) |
| pgvector/pgvector | pg16 | sha256:ccc6e83d6e35e931dc7c5def2022729d5a6c370318d099181995567ff1fb4d6b | floating major-version tag; digest recorded, accepted for now |
| python (base) | 3.12.13-slim | sha256:646fb0bca3dd3ea1bcc6feb72c17ed16eed6e10cffc732fcc1478bd3e7f02d7b | already pinned to a patch version |
- Digests were read from local `docker image inspect` (RepoDigests); the Chroma and Qdrant
  ones were also confirmed against the Docker Hub tag endpoints.
- Pinning Chroma and Qdrant changes nothing about what currently runs.

### Hugging Face model cache (found during the persistence test)
- After `docker compose down`, the next `make rag-demo` re-downloaded the embedding model
  (`model.safetensors`, about 91MB). Earlier runs on the same container used the cached copy.
- Cause: the Hugging Face cache lives inside the `app` container, so recreating the
  container discards it. The reranker model likely behaves the same way (not yet confirmed).
- Impact: slow first run after every container recreate, and no offline operation (relevant
  to the planned cloud-proxy topology).
- Fix to plan in 1.7.3/1.7.4: a named volume for the Hugging Face cache directory
  (confirm the exact cache path in the container first).
- Confirmed (2026-10-13): `HF_HOME` is unset and `HOME=/root`, so the cache is
  `/root/.cache/huggingface` (88MB). It holds only
  `models--sentence-transformers--all-MiniLM-L6-v2` (the embedding model, 384-dim).
- No cross-encoder (reranker) model is cached right now: it has not been loaded since the
  container was recreated (`make rag-demo` doesn't use it). It downloads on the first
  `rag-query`/`rag-eval` and is lost again on the next recreate.
- Plan for 1.7.3: set `HF_HOME` to an explicit path (for example `/hf-cache`) and mount a
  named volume there, instead of relying on `/root/.cache`, so it keeps working when the
  container runs as a non-root user.

  
### Build measurements (2026-10-13/14)
Times depend on network and disk speed, so compare ratios, not absolute times. Scratch
Dockerfiles are in `labs/containerization/`. Cold builds used `docker builder prune -af`
and `--no-cache`.

| Variant | Cold build | Rebuild after requirements change | Disk usage | Content size | Layers |
|---|---|---|---|---|---|
| Baseline (current Dockerfile, CUDA torch) | 43m30s | not measured | 10.5GB | 3.43GB | pip layer 6.82GB |
| V1: CPU-only torch (`--index-url .../whl/cpu`) | 19m01s | 17m19s | 3.97GB | 887MB | torch 920MB + other deps 1.91GB |
| V2: CPU torch + pip env vars + pip cache mount, no git, spaCy model kept | 18m26s* | 7m18s | 3.81GB | 840MB | torch 920MB + other deps 1.88GB; apt 13.5MB |

- The baseline build reproduces the existing app image exactly (10.5GB / 3.43GB / 6.82GB layer).
- Baseline torch is `2.13.0+cu130`; `torch.cuda.is_available()` is False in the container
  (no GPU is passed through). V1 torch is `2.13.0+cpu`.
- Baseline site-packages: nvidia 2.7GB, torch 1.2GB, triton 691MB (CUDA-only parts about 3.4GB).
  Next largest: llvmlite 173MB, spacy 129MB, transformers 109MB, scipy 109MB, kubernetes 83MB.
- V1 vs baseline: cold build -56%, disk usage -62%, content size -74%.
  `requirements.cpu.txt` drops 20 lines (torch, triton, 15 `nvidia-*`, 3 `cuda-*`).
- Tests (`tests/test_loaders.py`, `tests/test_document_loader.py`): 24 passed on the baseline
  (app container) and 24 passed on V1.
- BuildKit step times from the build logs: baseline pip install 1184s, export/unpack 1367s
  (unpack alone 510s). V1 export/unpack 490s (232s unpack). Exporting the image is about half
  the build time, so reducing image size cuts cost twice (download and export).
- V1 rebuild after a requirements change took 17m19s: the torch layer was reused (cold-to-rebuild
  gap about 1m45s) but every other package was downloaded again, because there is no pip cache
  mount. Candidate fix: V2.

### Correction (1.7.2): the spaCy model IS required
- Variant 2 (first attempt) dropped `python -m spacy download en_core_web_sm`. Running
  `tests/test_document_loader.py` in that image as a non-root user failed 4 tests, all
  involving `.md` files: `unstructured`'s Markdown partitioning tried to install
  `en_core_web_sm` at runtime and hit `Permission denied` on `site-packages`. PDF, DOCX and
  text loading were unaffected (20 passed, 4 failed).
- A root run of `partition_md` succeeded only because it auto-installed the model at
  runtime (needs internet; the install is lost when the container is removed).
- The earlier conclusion "spaCy model unused" (from `grep -R spacy src tests` and Story
  1.3.2) was wrong: no repo code imports spaCy, but an installed dependency uses it. A grep
  for direct use is not evidence that a dependency doesn't need something.
- Decision: keep the model download, pre-installed at build time as its own Dockerfile
  layer after the requirements layer, and keep the line in `scripts/setup-venv.sh`. A
  non-root runtime user cannot install it later, and offline or cloud use cannot download it.
- Possible later improvement (not in 1.7): pin the model wheel, or avoid `unstructured` for
  Markdown.
- Variant 2 first-attempt numbers (before the model was restored): cold build 18m26s,
  3.78GB disk usage, 827MB content size, pip layer 1.88GB, apt layer 13.5MB (git removed;
  it was 117MB with git), `no-git` confirmed, torch `2.13.0+cpu`. Largest remaining
  packages: torch 750MB, llvmlite 173MB, spacy 129MB, transformers 109MB, scipy 109MB,
  kubernetes 83MB.
- *V2 cold time was measured before the spaCy model layer was restored; the model layer added
  under a minute (cached rebuild total 30s). Final V2 image: 3.81GB disk, 840MB content;
  24 tests passed as a non-root user; `import en_core_web_sm` works.
- V2 vs baseline: cold build -58%, disk usage -64%, content size -75%. V2 vs V1:
  requirements-change rebuild -58% (17m19s -> 7m18s), thanks to the pip cache mount.
- Recommended combination for 1.7.3: CPU-only torch from the PyTorch CPU index (version pinned
  to 2.13.0), pip retry/timeout/resume env vars, pip cache mount, no `git`, spaCy model
  pre-installed as its own layer, runtime requirements without torch/CUDA/triton lines.
  Next size reduction (1.7.3): move Jupyter, pytest, ruff, pre-commit and other dev/lab
  packages out of the runtime requirements (the non-torch layer is still 1.88GB).

  
### Healthcheck tooling and memory (2026-10-15)
- `chroma` image: has `sh`, but no `curl`, `python3` or `wget`. `qdrant` image: has `sh`, but no
  `curl`, `wget` or `bash`. A compose healthcheck inside either container cannot use HTTP clients.
- Endpoints respond from the host: Chroma `GET /api/v2/heartbeat` -> 200 (port 8001), Qdrant
  `GET /readyz` -> 200 (port 6333).
- Options for 1.7.4: (1) a tool-free `CMD-SHELL` check that reads `/proc/net/tcp` for the listening
  port (tested in this lab); (2) an app-side wait script (the app image has python) that does the
  HTTP heartbeat/readyz check, used by `make up`; (3) a sidecar. Likely (1) plus (2).
- Idle memory (docker stats): chroma 22.7MiB, app 11.8MiB, pgvector 52.9MiB, qdrant 245.6MiB
  (about 333MiB total). WSL2 `free -m`: total 6853, used 2435, available 4155, swap used 568.
- With qdrant and pgvector stopped: chroma 21.9MiB, app 10.6MiB; `free -m` used 2348, available
  4255 (about 90-100MB less system memory in use, about 300MiB less in docker stats).
- Decision 7 (compose profiles for qdrant/pgvector) is downgraded to an optional tidy-up: it saves
  about 300MiB of 6.7GiB. The real memory pressure is model loading in the app container and
  Ollama on the host; these readings are idle only, not under load.

- Tool-free port check (tested in this lab): reading `/proc/net/tcp` and `/proc/net/tcp6` for a
  listening socket (state 0A) works in both images. chroma port 8000 (hex 1F40) -> LISTENING;
  chroma port 8001 (hex 1F41, unused) -> NOT-LISTENING (negative control); qdrant port 6333
  (hex 18BD) -> LISTENING. It proves the port is open, not that the service is ready.

### llama-index usage (2026-10-15)
- `grep -RIn llama_index src tests labs notebooks scripts` matched only
  `labs/rag_stack_hello.py` (Story 4 smoke-check script: `from llama_index.core import Document`).
  Nothing in `src/`, `tests/`, `notebooks/` or `scripts/` uses it.
- Decision: `llama-index-core` (and the packages only it needs) belongs in
  `requirements-lab.txt`, not in the runtime requirements. This replaces the earlier idea of
  removing it outright.

### .dockerignore context test (2026-10-15)
- `COPY . /ctx` with the current `.dockerignore`: 414MB, of which `infra/` is 409MB
  (Terraform `.terraform/` provider binaries plus state files).
- With `infra` and `eval/results` added (lab file
  `labs/containerization/Dockerfile.ctx.dockerignore`): 5.3MB (-98.7%). `notes/` (260KB)
  stays because it is the indexed corpus.
- Fix for 1.7.3: add `infra` and `eval/results` to `.dockerignore`. This also keeps
  Terraform state out of any image built with `COPY . .`.

## Lab conclusions and updated plan for 1.7.3/1.7.4 (from 1.7.2)

1. **Chroma:** change the volume mount from `/chroma/chroma` to `/data` (reuse the existing empty
   `chroma-data` volume); pin `chromadb/chroma:1.5.9`; run `make rag-demo` once afterwards.
   Add a persistence regression test in 1.7.5 (recreate the container, count must not change).
2. **Other pins:** `qdrant/qdrant:v1.19.1`; keep `pgvector/pgvector:pg16` (digest recorded);
   base image already `python:3.12.13-slim`.
3. **Dockerfile:** CPU-only torch (version pinned to 2.13.0, from the PyTorch CPU index), pip
   retry/timeout/resume env vars, pip cache mount, no `git`, spaCy model pre-installed as its
   own layer. A non-root `USER` needs the model pre-installed and a writable `HF_HOME`.
4. **Requirements split:** runtime `requirements.txt` without torch/CUDA/triton lines;
   `requirements-dev.txt` for pytest, ruff, pre-commit; `requirements-lab.txt` for Jupyter and
   `llama-index-core` (only `labs/rag_stack_hello.py` uses it). Update `scripts/setup-venv.sh`
   and the CI workflow to match.
5. **Hugging Face cache:** set `HF_HOME` explicitly and mount a named volume, so the embedding
   and reranker models survive container recreation.
6. **`.dockerignore`:** add `infra` and `eval/results`.
7. **Healthchecks (1.7.4):** tool-free `/proc/net/tcp` check inside chroma/qdrant plus an
   app-side HTTP wait; replace the app's no-op healthcheck; `service_healthy` dependencies.
8. **Compose profiles** for qdrant/pgvector: optional tidy-up only (about 300MiB of 6.7GiB).
9. **Lesson:** a grep of repo code is not evidence that an installed dependency does not need
   something (the spaCy model). Test as a non-root user, and don't rely on runtime
   auto-install fallbacks that hide a missing dependency.


### Stale bind mount incident (2026-10-15)
- After the containers had run through a restart, `/app` inside the `app` container was empty
  (`ls /app` printed nothing) although the repo files existed on the host, so
  `docker compose exec app python labs/containerization/chroma_count.py` failed with
  "No such file or directory".
- Likely cause: a stale bind mount after a Docker/WSL restart (not confirmed).
- Fix used: `docker compose up -d --force-recreate --no-deps app`. `--no-deps` matters:
  without it Compose can recreate chroma/qdrant/pgvector too, and with today's compose
  that would wipe the Chroma index.
- For 1.7.4: add an "app mount is populated" check to the Makefile and dev workflow notes.


## Implementation log (1.7.3)
- `e99c3df`: `docker-compose.yml` chroma volume is now `chroma-data:/data` (was `/chroma/chroma`);
  images pinned to `chromadb/chroma:1.5.9` and `qdrant/qdrant:v1.19.1`. Verified on the real
  compose: `capstone_docs` total=607 primary=98 after re-ingest, unchanged after
  `--force-recreate chroma` and after `docker compose down` + `up -d`. The qdrant (5.6MB) and
  pgvector (65MB) volumes already held data.
- `42ff74d`: `.dockerignore` adds `infra` and `eval/results`. `COPY . /ctx` context 414MB -> 5.3MB,
  checked against the real `.dockerignore` via a Dockerfile read from stdin.
- `4fbfb62`: `HF_HOME=/hf-cache` plus named volume `hf-cache` on the app service. The first
  `make rag-demo` downloaded the embedding model (cache 88MB); after `--force-recreate --no-deps
  app` no download occurred.
- The `Check .env.example sync with docker-compose.yml` hook passed on each compose change.


### Requirements split and Dockerfile rewrite (1.7.3, 2026-10-16)
- `requirements.txt` is now runtime only (162 packages; no torch, CUDA or triton). New
  `requirements-dev.txt` (17 packages: pytest, ruff, pre-commit, fpdf2, python-docx and their
  dependencies; starts with `-r requirements.txt`) and `requirements-notebooks.txt` (91 packages:
  Jupyter, pandas, matplotlib, langchain-ollama, llama-index-core and more; starts with
  `-r requirements-dev.txt`). `requirements-lab.txt` (the ragas extras) is unchanged apart from its
  install header. `exceptiongroup` and `tomli` (Python < 3.11 only) were dropped.
- The split was computed from installed package metadata (transitive closure of root packages,
  including extras such as `httpx[http2]` and `uvicorn[standard]`). The first version of the
  script ignored extras and left 15 packages unclassified; it was fixed before use.
- `Dockerfile` stages: `base` -> `runtime-deps` (CPU torch 2.13.0 from the PyTorch CPU index,
  runtime requirements, spaCy model; pip cache mounts and retry/timeout/resume env vars) -> `dev`
  (adds requirements-dev; the compose target, replacing `deps`) and `production` (runtime only,
  `COPY . .`, placeholder CMD). `git` is no longer installed.
- Throwaway-build checks: production image 3.17GB disk / 695MB content, dev image 3.29GB / 727MB
  (baseline 10.5GB / 3.43GB). `pytest` is absent from the runtime image, all four document
  formats load there as a non-root user, and the dev image passes the 24 loader tests and the CI
  smoke import.
- Dependency missed by the split: `tiktoken` (imported lazily by langchain's `TokenTextSplitter`)
  had landed in the notebooks file, and `test_get_chunking_strategy_returns_token` failed with
  `ImportError`. It now lives in the runtime file and the suite is back to 315 passed, 2 xfailed
  (the 1.6.5 baseline). Lesson: lazily imported packages are invisible to import greps and to
  dependency metadata, so the full test suite is the real check. 1.7.5 should add a
  runtime-image smoke test that exercises every plugin.
- `docker compose build app` with nothing changed: 7s; after the tiktoken requirement change: 4m10s.
  The `dev` stage does not copy source, so source-only edits never invalidate any layer.
- Fresh venv check (`scripts/setup-venv.sh` in an empty directory): 4m28s, `pip check` clean,
  torch 2.13.0+cpu, spaCy model installed, imports OK.
- Full suite: 315 passed, 2 xfailed in 9m03s. The production-data guard read 609 total / 98 primary.


### 1.7.3 verification results (2026-10-17)
- CI (Dev Environment workflow, cold runner): build step 2m08s (previous run 3m10s), test step
  3m38s (previous 2m53s), total 5m46s vs 6m03s. Identical results: 311 passed, 5 skipped,
  1 xfailed (the runner has no Ollama, so live tests skip; the production-data guard reads
  `capstone_docs = absent` on the fresh CI database). The differences are within run-to-run
  variation; GitHub runners download fast, so the CUDA saving shows little in CI. The saving is
  local: image size and slow-network builds.
- Warm rebuild after a source-only edit: `docker compose build app` 9s (the dev stage does not
  copy source); `--target production` 5s (only the `COPY . .` layer re-runs).
- `docker system df` after the change: images 5.19GB (was 12.4GB), build cache 5.96GB
  (5.71GB reclaimable), volumes 2.33GB (including the new `hf-cache`).
- Follow-ups: CI `pytest -rs --durations=15` (list skip reasons and slowest tests) in 1.7.5;
  BuildKit layer cache for GitHub Actions (Stage 10).
## Implementation log (1.7.4)

### Healthchecks and dependencies (2026-10-18)
- chroma and qdrant have no curl, wget or python, so their check reads `/proc/net/tcp` and `/proc/net/tcp6` in plain `sh` for a listening socket (state 0A) on the service port (chroma 8000 = hex 1F40, qdrant 6333 = hex 18BD). Interval 10s, retries 10, start period 5s.
- The app check is a Python HTTP call to Chroma's `/api/v2/heartbeat`. Verified it can fail: with qdrant stopped, the app went `unhealthy` within 100s (checked before the profiles change below), and recovered when qdrant came back.
- `depends_on` uses `condition: service_healthy` for chroma, qdrant and pgvector (qdrant and pgvector are `required: false`, see profiles).

### Production topology: Compose profiles (2026-10-18)
- Production vector store is Chroma only. `keyword`, `hybrid` and `all` retrieval modes need `get_all_chunks()`, which only the Chroma adapter has. Qdrant and pgvector are comparison backends for tests and evals.
- qdrant and pgvector are in the `dbs` profile. `make up` starts app + chroma; `make up-dbs` starts everything and waits for healthy. `make test`, `check-qdrant`, `check-pgvector` and `compare-dbs` depend on `up-dbs`; `make down` and `make clean` use `--profile dbs`; CI starts with `--profile dbs`.
- Verified: default stack is app + chroma, both healthy; `make up-dbs` brings all four back healthy.

### Ports bound to localhost (2026-10-18)
- Every published port is bound to `127.0.0.1`. A plain `"8001:8000"` publishes on all interfaces, and Chroma and Qdrant have no authentication here. Containers still reach each other over the Compose network by service name, so nothing inside the project changed.
- pgvector's host port is `5433`, not 5432: a Windows Postgres already listens on `0.0.0.0:5432`, and Docker failed with "ports are not available: exposing port TCP 127.0.0.1:5432". The app and tests still use `pgvector:5432` inside the network.

### Memory limits (2026-10-19)
- Measured peaks (`docker stats`, sampled every 2s): `rag-query` hybrid + reranker: app 671MiB, qdrant 515MiB, pgvector 43MiB, chroma 26MiB. `rag-eval`: app 713MiB, qdrant 387MiB, pgvector 58MiB, chroma 57MiB.
- Limits (`mem_limit`): app 2g, qdrant 1g, chroma 512m, pgvector 512m. No out-of-memory kills during `rag-eval` or the full test run.
- A 1GB server does not fit the stack: app + chroma peaked at about 770MiB during `rag-eval`, before counting the OS or Ollama.

### Non-root app user (2026-10-19)
- `base` creates user `app` (UID/GID 1000, matching the default WSL2 user, so files written into the bind-mounted repo belong to the host user). `USER app` is set at the end of `dev` and `production`; production copies with `COPY --chown`. `HF_HOME=/hf-cache` is set in the image.
- One-time fix for the existing `hf-cache` volume: `docker compose run --rm --no-deps --user root app chown -R 1000:1000 /hf-cache`. Old root-owned `__pycache__` files in the repo were fixed with a `chown` run as root inside the container.
- Verified: `id` shows `uid=1000(app)` in dev and in the production image; writes to `/app` and `/hf-cache` work; Chroma and the two CLI test files pass (30 passed).
- If the host UID is not 1000, writes into the bind mount fail; a UID build argument is not implemented. (Superseded in 1.7.5: `HOST_UID` and `HOST_GID` build arguments, see the 1.7.5 log.)
- Chroma's default ONNX model downloads to `/home/app/.cache`, outside any volume, so it is fetched again when the app container is recreated (not changed in 1.7.4).

### Makefile targets (2026-10-19)
- `make logs [SERVICE=...]`, `make ps`, `make clean` (removes containers and dangling images, keeps all data volumes), `make check-mount` (the app container can see the repo; prints the recreate command when the bind mount is stale).
- The app container's log is empty by design: its only process is `sleep infinity`, and `docker compose exec` output goes to the terminal. It gets a log once a long-running service exists.

### Verification results (2026-10-19)
- Full suite under the final setup (non-root, memory limits, localhost ports): 317 passed, 1 failed, 2 xfailed.
- The failure is the live golden-set test (`tests/test_evaluation_live.py`). The failing case varies between runs: `git-files-owned-by-root` in three pytest runs (also as root, and on a freshly rebuilt test collection), `extra-hosts-host-gateway` in the latest pytest run and in a plain Python run of the same evaluation. For `extra-hosts-host-gateway` retrieval hit 1.0 and the answer left out the literal phrase `host-gateway`.
- `make rag-eval` on `capstone_docs` passed 8 of 8 (1 xfail) before and after the rebuild. The test collections hold 622 chunks and `capstone_docs` holds 609.
- Cause not established. The container changes do not alter the model's answers, and the test passed once before the image rebuild (318 passed, 1 xfailed, 1 xpassed on 2026-10-18). Follow-up for 1.7.5: investigate and make the live test tolerant of wording changes.
- Host check (2026-10-19): Ollama server 0.32.5; `llama3.2:latest` (digest a80c4f17acd5) was last
  modified 2026-09-22, so the model did not change between the passing and failing runs. The
  Ollama server version at the time of the passing run is unknown.

## Implementation log (1.7.5)

### Fast feedback: the `live` marker and `make test-fast`
- Tests that need a running Ollama carry the `live` marker. `make test-fast` runs
  `pytest -m "not live"` and `make test` runs everything; both depend on `make up-dbs`.
- First measurement (commit 72b2c42): fast 305 passed, 15 deselected in 86.18s; full suite
  1 failed, 317 passed, 2 xfailed in 831.77s.
- Without Ollama (`OLLAMA_HOST` pointed at a closed port) the fast suite passed, 305 passed and
  15 deselected in 105.74s:
  `docker compose exec -e OLLAMA_HOST=http://127.0.0.1:9 app pytest -m "not live"`
- Final tree (336 tests: the 320 from before this story plus 16 added here): `make test-fast`
  321 passed, 15 deselected in 130.34s; `make test` 334 passed, 2 xfailed in 686.52s (11m26s,
  real 11m52.509s), no warnings.

### Image smoke test
- `test_registrations_populate_all_five_swap_points` imports the package in a fresh
  interpreter and checks that all five registries are non-empty. The smoke file: 4 passed in
  58.97s. The "four"/"five" docstring in `registrations.py` was corrected.

### Persistence check
- `make persistence-check` (`src/eai/scripts/persistence_check.py`) seeds Chroma, recreates
  the container with `--force-recreate --no-deps --wait`, and verifies the data again.
- Result: PASS. `capstone_docs` held 609 chunks with ids hash `3231b985c98e` before and after;
  Chroma was healthy again in 7.9s. (The index holds 634 chunks after the later refresh.)
- The production-data guard was checked inside the container: a control run exits 0; a probe
  that adds one chunk exits 1 with the guard message; counts were restored afterwards (609
  total / 98 primary at the time).

### Path-constant audit
- `tests/test_path_constants.py`: 11 passed in 51.62s inside the container, where the repo
  root resolves to `/app`.

### Retrieval-only evaluation check and CI
- `tests/test_retrieval_eval.py` indexes a small fixture corpus (6 documents, 10 cases, in
  `tests/fixtures/retrieval_eval/`) into the dedicated collection
  `retrieval_eval_fixture_test`, runs the real retrieval path (`answer_question`, production
  config) with a stub LLM, and scores Hit@k, Recall@k and MRR with the same metrics as
  `make rag-eval`. It needs Chroma and the embedding model but not Ollama, and it fails
  (never skips) when Chroma is unreachable.
- Floors in the test: `MIN_MEAN_RECALL` 1.0, `MIN_MRR` 0.8. Result: 10 cases, k=5: hit_rate,
  mean_recall and mrr all 1.000; 4 passed (68.41s locally, 16-17s in CI).
- CI runs it before the full suite, in the step "Retrieval-only evaluation check (no LLM)":
  `docker compose exec -T app pytest tests/test_retrieval_eval.py -v -s`
- It is a wiring and regression gate on a tiny corpus, not a benchmark. Quality on the real
  corpus stays with `make rag-eval`.

### Clean-clone verification
- Clone in `~/eai-clean-clone` at b829c95, `.env` copied from `.env.example`, fresh volumes
  and network.
- `make up`: 15.261s real, chroma and app healthy. The Docker layer cache was warm, so this is
  not a cold build time (a `docker compose build --no-cache app` timing was not taken).
- `make rag-demo`: 1m40.349s including the embedding model download into the fresh
  `hf-cache`; 15 files loaded, 1 skipped (`notes/vector_db_comparison_results.json`,
  unsupported), 634 chunks upserted, top hit `dev-environment.md` (distance 0.4103).
- `make test`: 1 failed, 333 passed, 2 xfailed in 1202.65s (20m02s), wall 20m58s. Slower than
  the original repo because the model cache and volumes started empty. The count checks out:
  320 tests before the branch plus 16 new (1 smoke, 11 path audit, 4 retrieval eval).
- `tests/test_evaluation_live.py` alone: 1 failed in 349.45s. The per-case evaluation with
  3 repeats took 5m57.847s real: pass 7, fail 1, xfail 1, kp 0.88, hit 1.00, recall 1.00,
  mrr 0.83, flaky 0, identical in all 3 repeats.
- The clone was not re-run after the fix below; the green full run is in the original repo.

### Root cause of the live golden-set failure (2026-10-21)
- Failing case: `extra-hosts-host-gateway` (expected key phrases `host.docker.internal` and
  `host-gateway`). It is not a retrieval problem: hit 1.0, recall 1.0, and the chunk with the
  literal entry from `dev-environment.md` ranks first. llama3.2 answers correctly but
  paraphrases it as "an explicit extra_hosts entry" and never writes `host-gateway`.
- Why the original repo did not show it: its `capstone_docs` index was stale (609 chunks).
  After `make rag-demo` refreshed it to 634 chunks (which re-chunked `dev-environment.md`),
  the case failed 3 of 3 runs there too, with the original prompt. The re-chunking is the
  likely cause and was not isolated further.
- Misread to avoid: pytest truncates the middle of its assertion report, and the `metrics=`
  shown at the end belongs to the last case (`python-version-local-dev`), not the failing
  one. This caused a wrong "retrieval missed" claim. For per-case figures use:
  `make rag-eval ARGS="--repeats 3 --no-output"`
- Prompt experiments (each run on the 634-chunk index with 3 repeats). None was kept;
  the prompt template (`build_grounded_prompt`) is unchanged.
  - Original prompt: pass 7, fail 1, kp 0.88 (`extra-hosts-host-gateway` fails).
  - "Quote them exactly as written": pass 6, fail 2, kp 0.75. It fixed the case, but the
    answers shrank to a bare command or one sentence, so `git-files-owned-by-root` lost
    `root` and `why-rag-exists` lost `request time`.
  - "Answer in complete sentences ... include it exactly as written": pass 4, fail 4, kp 0.58,
    flaky 2. `git-files-owned-by-root` and `self-attention` failed in every repeat;
    `extra-hosts-host-gateway` and `why-rag-exists` flipped between repeats.
  - A one-run-per-case check had passed the second wording on all three cases, so one run per
    case is too small a sample for a change to generation.
- Decision: `extra-hosts-host-gateway` is `known_failing` in `eval/golden_set.yaml`, with the
  reason inline (commit 6924d18). Relaxing its key phrases would also have turned the run
  green, but it would weaken what the case checks. Known-failing cases are excluded from the
  pooled averages, so mrr reads 0.81 instead of 0.83 and this case no longer counts toward
  the retrieval means; the runner reports xpass if the model ever passes it.
- Result: `make rag-eval` (1 run): pass 7, fail 0, xfail 2, xpass 0, error 0, kp 1.00,
  hit 1.00, recall 1.00, mrr 0.81. `make test`: 334 passed, 2 xfailed in 686.52s (11m26s),
  real 11m52.509s, no warnings.
- Still open: the 1.7.4 failures of `git-files-owned-by-root` are unexplained; with the
  original prompt it passed every 1.7.5 run. The 1.7.4 follow-up "make the live test tolerant
  of wording changes" was not done: the test still matches literal key phrases.

### CI: UID/GID build arguments (2026-10-21)
- Problem: CI runs as the runner user (UID 1001) while the container user was fixed at 1000,
  so pytest could not create `/app/.pytest_cache` in the bind-mounted checkout
  (`PytestCacheWarning: ... Permission denied`). The 1.7.4 CI baseline already had this one
  warning (314 passed, 5 skipped, 1 xfailed, 1 warning in 195.77s); the new CI step printed it
  a second time.
- Fix (commit 6b7d967): the Dockerfile already had `ARG UID=1000` and `ARG GID=1000`. Compose
  now passes `UID: ${HOST_UID:-1000}` and `GID: ${HOST_GID:-1000}` as build args;
  `.env.example` documents `HOST_UID` and `HOST_GID` (the env-sync hook requires every
  `${VAR}` in compose to appear there); a new first step in the workflow writes
  `HOST_UID=$(id -u)` and `HOST_GID=$(id -g)` into `$GITHUB_ENV`. The names avoid plain `UID`,
  which bash treats as a read-only variable that is not exported to compose.
- Local builds are unchanged: with nothing set the args resolve to 1000, every layer stayed
  cached, and `docker compose exec app id` shows `uid=1000(app) gid=1000(app)`. On a host
  where `id -u` is not 1000, set `HOST_UID` and `HOST_GID` in `.env` and rebuild.
- CI after the fix: no warnings. Retrieval-only check 4 passed in 17.00s; full suite 330
  passed, 5 skipped, 1 xfailed in 145.18s (before the fix on the branch: same counts, 1
  warning, 204.56s). The 5 skips are the Ollama-dependent live tests; CI has no Ollama.

### Commands added in 1.7.5
- `make persistence-check`: seed Chroma, recreate the container, verify the data survived.
- `make test-fast`: all tests except the `live` ones (no Ollama needed).
- `docker compose exec app pytest tests/test_retrieval_eval.py`: the retrieval-only check,
  also run in CI.
- `HOST_UID` and `HOST_GID` in `.env`: match the container user to the host user.
- Per-case evaluation figures: `make rag-eval ARGS="--repeats 3 --no-output"`. Without
  `--no-output` the run writes `eval/results/<timestamp>.json` into the repo (it does not
  show up in `git status`).
- After editing the notes, run `make rag-demo` before evaluating: `capstone_docs` only changes
  when ingestion runs, and a stale index made the evaluation look better than a fresh clone.

## Implementation log (1.7.6)

Documentation close-out. No code changed; the only files touched are Markdown.

### What changed (2026-10-22)
- `notes/containerization-overview.md`: header and Status, a new Outcome section, the
  carried-forward table (final outcome for every item), figure labels in Test results,
  Known limitations cleaned up (resolved items removed, open ones added).
- `README.md`: new "Running in containers" section with troubleshooting; Option A, Running
  Tests and Project Structure updated.
- `CHANGELOG.md`, `docs/portfolio-highlights.md`, `notes/capstone-progress-log.md`: Story 1.7
  entries; the 13.85GB figure corrected in the portfolio highlights, the progress log and
  `notes/rag-v1-retrieval-generation-overview.md` (two places).

### Claims checked against files, not against earlier summaries
- Dockerfile: stages `base`, `runtime-deps`, `dev`, `production`; the `production` stage still
  ends in a placeholder `CMD` (so "production entrypoint" is deferred, not done).
- Requirements: `llama-index-core` is in `requirements-notebooks.txt`, not removed;
  `chromadb==1.5.9` is still the full package (client-only Chroma was never evaluated).
- `scripts/setup-venv.sh` installs CPU torch, then `requirements-notebooks.txt`, then the spaCy
  model; `.devcontainer/devcontainer.json` still runs `pip install -r requirements-dev.txt`
  after create (redundant with the image, left as is, not run here).
- `.env.example` and `.env` still hold `PGVECTOR_PASSWORD=changeme`.
- The `rag_eval` connection-error message and the `capstone_docs` absent message are in the code
  (`rag_eval.py`, `tests/production_guard.py`) with tests; `rag_eval` has no `--top-k` option.

### Errors found and corrected
- README said `make down -v` removes volumes. The `down` target takes no arguments; the command
  is `docker compose --profile dbs down -v`.
- README said "Dependencies install automatically" for the Dev Container. The packages are
  built into the image.
- The 13.85GB figure was used as the memory ceiling that ruled out 7B models. It is the host's
  RAM; WSL2 gets about 6.7GiB.
- The 1.7.4 log said a UID build argument was not implemented; 1.7.5 added `HOST_UID` and
  `HOST_GID` (a pointer was added instead of rewriting the dated entry).
- The Test results table mixed chunk counts from different index states (607, 609, 622, 634,
  660, 676); each is now labelled by what it measured. Image sizes are per image
  (`docker image ls`) or host-wide (`docker system df`), and the two are not comparable.

### Verification results (branch review/1.7.6-story-close-out-docs)
- `ruff check .`: all checks passed. `ruff format --check .`: 127 files already formatted.
  `PYTHONPATH=src python -m eai.scripts.check_env_sync`: in sync.
- `make test`: 336 collected, 334 passed, 2 xfailed, no warnings, 778.68s (12m58s), real
  14m18.245s. The guard header read `capstone_docs = 676 total / 98 primary` (660 at the 1.7.5
  merge; `make rag-demo` after the notes edits re-chunked `containerization-overview.md`, a meta
  file, so the primary count is unchanged).
- This run was about 92s slower than the 1.7.5 run (686.52s) with no code change; treated as
  run-to-run variation and not investigated.

### Not done in 1.7.6
- No clean-clone re-run and no cold `build --no-cache` timing (both optional, see the table).
- The Dev Container flow itself (Reopen in Container) was not exercised.

### Plan for 1.7.7
- Refactor review first, as an inventory only: folder and file layout, oversized modules, long
  functions, duplicated and dead code, ranked by risk and effort.
- Then only the top items, one small PR each, with the 1.7.5 baselines as the guard: 334
  passed and 2 xfailed, `make rag-eval` pass 7, fail 0, xfail 2 with hit, recall 1.00 and mrr
  0.81, and `capstone_docs` primary count 98.
- Optional: `--top-k` override and candidate-depth sweep, client-only Chroma check.

## Implementation log (1.7.7)

Buffer sub-task: open items from earlier sub-tasks plus a small refactor. One branch
(`build/1.7.7-open-items-and-refactor`), one commit per verified step (the 1.7.6 plan above
said one PR per item; the one-branch-per-sub-task convention won).

### `--top-k` and `--candidate-depth` for `rag_eval` (commit c2d4824)
- `apply_config_overrides()` could not change retrieval depth, so `--k` only moved the scoring window
  and generation always used `retrieval.top_k`. It now takes `top_k` and `candidate_depth`,
  and `rag_eval` has `--top-k` and `--candidate-depth` (positive integers). Unless `--k` is
  given, the metrics cutoff follows `--top-k`.
- `RetrievalConfig.top_k` and `HybridSearchConfig.candidate_depth` had no validation, so a
  direct `apply_config_overrides(top_k=0)` was accepted and would silently retrieve nothing. Both now
  use `Field(ge=1)`, like `evaluation.k`. Found when a test assumed the validation existed.
- Tests: 9 added (5 cases in `tests/test_evaluation_config.py`, 4 in `tests/test_rag_eval_cli.py`).
  Targeted run: 38 passed. `make test-fast`: 330 passed, 15 deselected, 107.38s (345 tests).
- No sweep was run. A sweep is a shell loop:
  `for n in 3 5 8; do make rag-eval ARGS="--top-k $n --tag topk$n"; done`. Each run needs
  Ollama and takes minutes, and Hit@k and Recall@k were already 1.00 at k=3 and k=5 on the
  9-case set, so it is unlikely to separate the depths.

### Split of `run_pipeline` (commit 08d99a8)
- `run_pipeline` (107 lines, 26 of them docstring) now calls four module-level helpers:
  `_reconcile_documents`, `_remove_deleted_sources`, `_print_ingestion_summary` and
  `_print_query_results`. The signature, docstring, printed text and return value are
  unchanged. The helpers stay in `eai.rag_pipeline`, so tests that patch `get_adapter`,
  `reconcile_source_chunks`, `load_documents` and the config loaders keep working.
- Checks: `tests/test_rag_pipeline.py` 17 passed; the stdout of `python -m eai.rag_pipeline`
  is identical before and after (empty `diff`). A stub-based comparison outside the repo, on
  five scenarios (empty corpus, normal run, orphaned chunks, deleted sources including one
  with no ids, explicit overrides), gave identical output, return value and adapter calls.

### Dev Container check and `postCreateCommand` (commit 3d97552)
- In the container, `pip install -r requirements-dev.txt` (what `postCreateCommand` ran)
  printed only "Requirement already satisfied": the `dev` stage installs it at build time. The
  command was removed; after reopening, `pytest tests/test_prompts.py` passed and
  `ruff --version` printed 0.16.0.
- Finding: closing the Dev Container stopped the app and Chroma containers (both
  `Exited (137)`; `shutdownAction: stopCompose`) while Qdrant and pgvector (`dbs` profile) kept
  running. `make up` brought them back, the app container was recreated, and `capstone_docs`
  stayed at 697 total / 98 primary. Documented in the README troubleshooting.
- On Windows with WSL, "Dev Containers: Reopen Folder Locally" opens a Windows (PowerShell)
  window; "WSL: Open Folder in WSL" returns to the Ubuntu window.

### Evaluated and not changed
- Client-only Chroma: the code only uses `chromadb.HttpClient`, so a client-only package would
  work in principle. The full package pulls in onnxruntime (58MB) and kubernetes (83MB) in the
  image (`du`), an upper bound of about 150MB of the 3.17GB image. This is an estimate; no
  image was built. Not adopted: a second Chroma package to keep in step with the 1.5.9 server
  for about 5%.
- ONNX cache: `/home/app/.cache` does not exist in the app container after a full `make test`.
  The adapter passes its own embeddings on upsert (`embed()`) and query (`query_embeddings=`),
  so Chroma's default model is not used. The 1.7.4 observation is not reproducible; its cause
  was not identified. Removed from Known limitations.
- Test files: `tests/test_vector_db.py` (666 lines) and `tests/test_rag_pipeline.py`
  (541 lines) were not split. Both are sectioned with strict name prefixes and mirror
  `src/eai/` modules, 1.2.5 merged the adapter tests on purpose, and a split would need a
  shared helper module (each file defines its own `FakeEmbedder`).
- Plugin package layout: the target is `<domain>/base.py` plus a plugin subpackage (for example
  `vector_db/adapters/`). Not done here. Files that mention each current name (including notes
  and notebooks): document_loaders 26, vector_db_adapters 25, chunking_strategies 21,
  vector_store_adapters 18, llm_providers 17, embedding_providers 17, eai.loaders 13,
  generation_providers 10. It needs its own change: one domain per commit, the full suite
  after each, and an old-to-new path table. Grouping the 17 flat top-level modules into
  subpackages belongs to the same change.

### Still deferred
- The placeholder pgvector password, the `production` entrypoint, a wording-tolerant live test
  and the unexplained `git-files-owned-by-root` failures: unchanged, reasons in the table above.
  Note for the password: changing `POSTGRES_PASSWORD` alone does not change an existing volume's
  password, so the change needs `ALTER ROLE` or a volume reset.

### Verification results (1.7.7, 2026-10-23)
- `ruff check .`: all checks passed. `ruff format --check .`: 127 files already formatted.
  `check_env_sync`: in sync.
- `make test` (main repo): 345 collected (336 before 1.7.7, plus 9 new), 343 passed, 2
  xfailed, 867.74s (14m27s). Guard header: `capstone_docs = 715 total / 98 primary` (697 at
  the start of 1.7.7; `make rag-demo` after the notes edits re-chunked meta files, so the
  primary count is unchanged). About 89s slower than the 1.7.6 run (778.68s) with 9 more
  tests and no live ones among them; treated as run-to-run variation, not investigated.
- `make rag-eval ARGS="--no-output"`: pass 7, fail 0, xfail 2, kp 1.00, hit 1.00, recall
  1.00, mrr 0.81, flaky 0; same as the 1.7.5 baseline.
- Clean clone of commit 687f69a in `~/eai-clean-clone`, `.env` copied from `.env.example`,
  fresh volumes, the main stack stopped first (the fixed `chroma` container name and the
  localhost ports would clash).
- Cold build, first attempt: `docker compose build --no-cache app` failed after 6m46s in
  `pip install -r requirements.txt`: pip reported a sha256 mismatch for one download (the log
  names it "unknown package"). `requirements.txt` has no pinned hashes and was not changed in
  this branch; the likely cause is one corrupted download. The cause was not identified.
- Cold build, retry: succeeded, 44m07s real, no hash error. Steps: apt 14.0s, torch 86.3s,
  requirements 220.6s, spaCy model 13.8s, dev requirements 23.9s (about 6 min). Exporting
  layers took 2195.7s (36.6 min) and unpacking 80.5s. The pip download cache mount was warm
  from the first attempt, so this is cold image layers, not a fully cold build. The cause of
  the slow export was not identified (slow disk writes under WSL are a guess, not verified).
  The older cold figures in this file used `docker builder prune -af`, so they are not
  comparable.
- Clone, `make up`: 17.6s (cached image). `make rag-demo`: 1m41s including the model download;
  15 files loaded, 1 skipped, 715 chunks upserted, top hit `dev-environment.md` at 0.4103,
  identical to the main repo.
- Clone, `make test`: 345 collected, 343 passed, 2 xfailed, 1040.87s (17m20s), real 19m40s.
  Slower than the main repo because `hf-cache` and `chroma-data` started empty.
- Afterwards the clone's stack was removed with `docker compose --profile dbs down` (no `-v`,
  no prune) and the main stack was brought back with `make up`. The clone folder and its image
  were left in place.
