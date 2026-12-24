# OCI Deployment Overview (Story 1.8)

## Summary

Story 1.8 put the platform on one Oracle Cloud VM (`VM.Standard.E2.1.Micro`, 952 MB RAM, 2 GB swap, 45 GB disk) and checked it end to end. Chroma and the app run as containers from a production image sent over SSH, and the LLM is Cloudflare Workers AI `@cf/meta/llama-3.2-3b-instruct`, so it is not hosted on the VM.

Retrieval on the VM matches local (hit 1.00, recall 1.00, MRR 0.81). Generation is weaker: 6 pass, 1 fail, 1 xfail, 1 xpass against 7 pass, 0 fail, 2 xfail locally (measured, 3 runs, 0 flaky). After a reboot, Docker, Chroma and swap came back by themselves with the 819-chunk index intact. Only port 22 answered from outside (bash TCP probe, not a full scan).

A full redeployment on a clean second VM was run in 1.8.7, with scripts written during the run; the README alone has not been shown to reproduce it (see the 1.8.7 section). Known limits, how well each is known, and the items carried forward are under Known Limitations.

## Concepts
### Always Free compute (Oracle docs, page last modified 2026-06-12)
- VM.Standard.E2.1.Micro (AMD, x86_64): up to 2 instances, 1/8 OCPU (burstable), 1 GB RAM, up to 50 Mbps internet bandwidth, one availability domain only.
- VM.Standard.A1.Flex (Arm): 2 OCPUs and 12 GB total, flexible across one or two instances. The Oracle Linux Cloud Developer image needs 8 GB on A1.
- Storage: 200 GB combined boot and block volume, 5 backups. The docs give the minimum boot volume as 47 GB in one section and 50 GB in another; check the Console value.
- Outbound data transfer: 10 TB per month.
- Idle reclamation: an instance is idle if, over 7 days, CPU (95th percentile) is below 20% and network is below 20% (memory below 20% applies to A1 only). Idle Always Free instances may be reclaimed.
- "Out of host capacity" is described as temporary; the docs list upgrading to Pay as You Go as an option, with charges only above the Always Free limits.

### Implications that 1.8.2 tested (results under Setup)
- 1 GB RAM and 1/8 OCPU is very small for torch, sentence-transformers, a reranker and Chroma together.
- A mostly idle demo instance fits the idle definition and could be reclaimed.
- E2 is x86_64, so the current image works as built; A1 would need an arm64 build.

### Image delivery options
- Image sizes from 1.7: 3.17 GB (app) and 3.29 GB, built on x86_64 in WSL2.
- Build on the VM: not realistic on 1 GB RAM and 1/8 OCPU. The CPU-torch build took about 19 minutes on the dev machine in 1.7.2.
- OCIR (OCI Container Registry): `docker login <region-key>.ocir.io`, tag, `docker push` from the dev machine, then the same login and `docker pull` on the VM. Oracle's product page says there is no additional charge for the service, only storage at Object Storage (Standard) rates. Not confirmed: whether OCIR storage counts against the 20 GB Always Free Object Storage allotment.
- `docker save | ssh ... docker load`: no registry and no new IAM policy, but the whole tarball is re-sent on every deploy. Measured in 1.8.2: 660 MB gzipped, 4m24s end to end (see Setup). The earlier estimate of 3.2 GB and 8 to 9 minutes ignored compression.

### LLM location
- Ollama's library lists llama3.2 (3B) at about 2.0 GB to download (seen in mirrors of the Ollama README; verify at ollama.com/library/llama3.2). That cannot run on a 1 GB instance, but fits in A1's 12 GB.
- Options: (a) local Ollama on A1.Flex if capacity is obtained, (b) a remote Ollama (e.g. the dev machine) reached over the network, (c) a hosted model added as a new provider under `eai/llm/providers/`, (d) retrieval-only on E2.1.Micro.

### Exposure and networking
- The app has no network endpoint: no `EXPOSE`, dev `CMD` is `sleep infinity`, production `CMD` is a placeholder print. It is used through the CLI (`make rag-query`).
- All published ports in `docker-compose.yml` are bound to `127.0.0.1`: app 8000, Chroma 8001, Qdrant 6333/6334, pgvector 5433. The security list allows SSH/22 only (Story 6).
- Oracle documents that Compute images also ship host firewall rules, so both layers must allow a port before it is reachable. Docker publishes ports through its own iptables rules ahead of ufw (Docker docs, "Packet filtering and firewalls"), so loopback bindings are the control, not ufw.
- The app service reaches Ollama through `host.docker.internal` today; on the VM that setting must point at wherever the LLM runs.

## Setup

### VM baseline (measured 2026-10-26 over SSH, before installing anything)
- `make oci-verify`: instance RUNNING, shape VM.Standard.E2.1.Micro, public IP matches Terraform. The security list allows SSH/22 only.
- OS: Ubuntu 24.04.4 LTS, x86_64. Login user `ubuntu`, using the dedicated key `~/.ssh/oci_capstone_compute`.
- CPU: `nproc` reports 2; load average 0.07. Oracle's docs describe the shape as 1/8 OCPU with burst.
- Memory: 954 MB total, 407 MB used, 546 MB available, 512 MB buff/cache, no swap.
- Disk: 45 GB root filesystem, 41 GB free.
- Uptime: 67 days 21 hours, so it has not been stopped or rebooted in that time.
- Docker: not installed.

### Docker on the VM (2026-10-26)
- Installed from Docker's apt repository: Docker Engine 29.9.2, Compose plugin 5.6.1. `docker` runs without sudo for `ubuntu` after adding the user to the `docker` group.
- Rebooted once to load the pending kernel (6.17.0-1018-oracle to 7.0.0-1013-oracle). The VM accepted SSH again within about 2 minutes and Docker was `active` with no manual action (enabled at boot).
- After the reboot, Docker idle and nothing else running: 952 MB total, 270 MB used, 693 MB buff/cache, 682 MB available, no swap. Disk: 41 GB free of 45 GB.
- The other 42 pending apt updates were deliberately not applied, to keep the baseline stable during the lab.

### Chroma alone on the VM (2026-10-26)
- `chromadb/chroma:1.5.9` run in a throwaway container capped at 512 MB (the image and cap used in `docker-compose.yml`), empty database, port bound to 127.0.0.1.
- Started and listening within 30 seconds. `docker stats`: 51.27 MiB (10% of the cap), 0% CPU, 6 processes.
- Image: 826 MB on disk, 176 MB content. The pull was not timed separately.
- Host after start: 303 MB used, 648 MB available.
- These are idle numbers with no collection; memory with the real index was measured in 1.8.3 (Chroma peak 71 MiB with 819 chunks).

### Swap and image facts (2026-10-26)
- A 2 GB swapfile was created on the VM by hand for the lab (`/swapfile`, not in `/etc/fstab`, so a reboot removes it). Swap sits on the network boot volume, so timings taken while swapping are pessimistic. Whether to make it permanent is a 1.8.3 decision.
- Local images: compose builds the `dev` target (`enterprise-ai-platform-app`, 3.3 GB on disk, 728 MB content). The `production` target is not built by compose and must be built explicitly for the VM.
- The Dockerfile does not download the embedding or reranker models (its grep shows only the torch CPU index and the spaCy model); `HF_HOME=/hf-cache` is a volume, so the models appear to download at first run. To be confirmed on the VM.

### Production image and transfer (2026-10-26)
- Built `eai-app:prod` with `docker build --target production`: 3.17 GB on disk, 696 MB content.
- Secrets check on the built image (`find /app` for `*.tfstate*`, `terraform.tfvars`, `.env`, `*.pem`, `id_*`, and `/app/infra`): nothing found. This covers those patterns only.
- `docker save | gzip` took 52.6 s and produced 660 MB. Sending it over SSH with `gunzip | docker load` on the VM took 4m24s end to end (about 20 Mbit/s). Not separated: upload link vs the VM's CPU.
- An OCIR push would send about the same for a first deploy (696 MB of compressed layers) but only changed layers afterwards; save/load re-sends everything. OCIR needs an IAM statement for repositories, to be checked in 1.8.3.
- Config facts: the app reaches Chroma through `CHROMA_HOST=chroma`, `CHROMA_PORT=8000`; `config.yml` lists the LLM provider as `ollama` only.

### App indexing run on the VM (2026-10-26)
- Ran `python -m eai.rag_pipeline` in `eai-app:prod` (container cap 700 MB) against Chroma (cap 512 MB), with the 2 GB swapfile, an empty `hf-cache` volume and an empty Chroma volume.
- Result: exit 0, not OOM-killed. 17 files loaded, 1 skipped (unsupported), 0 errored, 798 chunks upserted. Wall time 8m35s, against 1m40s for `make rag-demo` in the 1.7.5 clean-clone run (that run had a warm model cache; this one also downloaded the model).
- Container memory (cgroup `memory.peak`, which includes page cache): 525 MiB by the second sample, 562 MiB at the last sample, cap 700 MiB.
- Host: available memory fell to 326 MB at the lowest sample. Swap use rose from 40 MB to about 650 MB during embedding and was 453 MB at the end. The job finished with swap in play; whether it fits with swap off is not tested.
- CPU samples ranged from 1% to 419%. Values above 200% on a 2-vCPU VM look like a sampling artefact and are not relied on.
- First-run model download works from the VM: the embedder (`sentence_transformers`, 384-dim) came from the Hugging Face Hub (unauthenticated-request warning in the log); `hf-cache` was 88 MB afterwards. Setting `HF_TOKEN` would raise the rate limits.
- Not yet measured: the reranker and the generation path.

### Persistence on the VM (2026-10-26)
- `capstone_docs` held 798 chunks (all `notes/` files in the image, meta notes included, so not comparable with the local 98 primary figure). Chroma was removed with `docker rm -f` and recreated on the same `chroma-data` volume; the collection and the 798 count were identical afterwards. The recreated Chroma was up within 26 seconds and the host had 661 MB available.
- This matches the 1.7 fix (volume mounted at `/data`). A reboot-level test was done in 1.8.5 (see Test Results).

### Port exposure test (2026-10-26)
- This replaces the planned "open one test port": the 1.8.1 decision is SSH-only, so the lab verified that nothing else is reachable.
- Two throwaway Chroma containers on the VM: one published on `0.0.0.0:8099`, one on `127.0.0.1:8098`. `ss -tlnp` showed them listening accordingly, and both answered HTTP 200 from the VM itself.
- From the dev machine (a `/dev/tcp` connect with a 6 s timeout): 22 OPEN; 8099 and 8098 closed or filtered. The probe cannot separate closed from filtered.
- 8099 is the real proof: Docker-published ports bypass the host's INPUT chain, so the OCI security list (SSH/22 only) was the layer that blocked it. 8098 would be closed under either layer; only the `ss` line proves the loopback binding.
- Host firewall INPUT on the stock Ubuntu image: policy ACCEPT; accepts RELATED,ESTABLISHED, ICMP, loopback and new TCP on port 22; then REJECT. Nothing was changed on the VM.
- Config facts for the query path: the reranker is `cross-encoder/ms-marco-MiniLM-L-6-v2` (enabled by default, loaded once per process through an `lru_cache`). A comment in `config.yml` says the llama3.2 model needs about 2 GB of RAM when loaded.

### Query path on the VM (2026-10-26)
- Ran `python -m eai.scripts.rag_query --question "How does Docker Compose handle container restarts?"` twice in `eai-app:prod` (container cap 700 MB, host swapfile active), reranker on (config default), each run a fresh container.
- Both runs exited 1 with `ConnectionError: Failed to connect to Ollama`, raised from `answer_from_context` (`rag_pipeline.py` line 324). That call comes after retrieval and reranking in `answer_question`, so both completed. Retrieved chunks were not printed, so retrieval quality was not checked here. Generation is impossible: no Ollama on the VM.
- Run 1 (cold, downloaded the reranker): 224 s, cgroup peak 510 MiB. Run 2 (cache warm): 183 s, cgroup peak 529 MiB. Neither OOM-killed. Each run loads both models in a new process; a long-lived process (the `lru_cache` in `reranking.py`) was not tested. Swap use during the runs was not sampled.
- Peak includes page cache; the indexing run peaked at 562 MiB at its last sample.
- Model cache (176 MB): embedder `sentence-transformers/all-MiniLM-L6-v2` (384-dim), reranker `cross-encoder/ms-marco-MiniLM-L-6-v2`. After the runs the host had 701 MB available and 150 MB swap used.
- `docker-compose.yml` passes `OLLAMA_HOST` (default `http://host.docker.internal:11434`) to the app; the test container was started without it. Whether the ollama client honours it for a remote Ollama is unverified.

### Query path without container swap (2026-10-26)
- Same query, container started with `--memory 700m --memory-swap 700m` (no swap for the container; the host swapfile was still present). Exit 1 with the same Ollama `ConnectionError`, not OOM-killed, 146 s, cgroup peak 629 MiB of 700 MiB, container swap peak 0 MiB (read from `memory.swap.peak`). The peak includes page cache, and the margin to the cap is 71 MiB.
- Host swap was 131 MB before and 154 MB after, not caused by this container. Host memory was not sampled at the moment of the peak.
- Not tested: indexing without swap, a long-lived process, two queries at once, generation.

### 1.8.2 conclusions
- Conditional go for E2.1.Micro for retrieval and reranking. Indexing (8m35s, 798 chunks, with swap in use) and the query path (146 to 224 s per fresh process) complete, Chroma persists across a recreate, and the ports behave as designed.
- Generation cannot run on this shape (no Ollama on the VM; llama3.2 needs about 2 GB). Leading option: a remote Ollama reached over an SSH reverse tunnel, which keeps SSH-only ingress but needs the dev machine on. Untested: the tunnel listens on the VM's loopback, which containers cannot reach by default.
- Each CLI call is a fresh process that loads both models; a long-lived service would pay that once.
- At the end of 1.8.2 the lab containers, volumes, network, swapfile and images were removed from the VM. Docker stays installed.

### A1.Flex retry (2026-10-27, run early; belongs to 1.8.7)
- `scripts/wait-for-a1-capacity.sh` now has the A1 config active: newest Ubuntu 24.04 aarch64 image (2026.09.18), display name `capstone-compute-a1` (the E2 instance keeps `capstone-compute-01`), `OCPUS` and `MEMORY_GB` overridable (defaults 2 and 12). The script launches with the OCI CLI directly, so a created instance would not be in Terraform's state. This script was retired in 1.8.7; `scripts/launch-oci-instance.sh` replaces it (its A1 path is untested).
- Bug fixed: the unknown-error streak was reset to 0 on every pass, so the stop after 3 unrecognised errors in a row could never trigger. It is now reset only after a recognised retryable error.
- Quota check before the run: 2 A1 cores and 12 GB available, 0 used, so the limit was not the blocker.
- Run: 15 attempts over about 2.5 hours (local time 17:38 to 20:10): 7 "Out of capacity", 6 "Rate limited", 1 network error, attempt 15 interrupted by Ctrl+C. No instance was created (`oci compute instance list` shows only the E2). There was a gap of about 1.5 hours between attempts 8 and 9, probably the laptop sleeping (not confirmed).
- Not tested: whether a smaller request (for example 1 OCPU / 6 GB) or a longer retry interval improves the odds.

## Implementation

### 1.8.3: files and first deployment (2026-10-28)
- `docker-compose.prod.yml` (project name `eai-prod`): Chroma 1.5.9 runs permanently (`restart: unless-stopped`, `mem_limit: 512m`, same healthcheck as the dev file). The `app` service (`eai-app:prod`, profile `cli`, `restart: "no"`, `mem_limit: 700m`) runs as one-off containers, because the production `CMD` only prints a message. No ports are published; the app reaches Chroma by service name. `OLLAMA_HOST` defaults to `host.docker.internal`, to be settled in 1.8.4.
- `scripts/vm-bootstrap.sh`: installs Docker from the apt repository, adds the user to the `docker` group, creates a permanent 2 GB swapfile with an `/etc/fstab` entry, and creates `~/eai`. It can be re-run safely and never reboots, upgrades packages or opens ports. Decision: permanent 2 GB swap (indexing used about 650 MB of swap in the 1.8.2 lab; the query path fit in RAM alone). `vm.swappiness` was not tuned.
- Bootstrap tests: run once with Docker already installed (it created the swapfile); Docker purged with the steps from Docker's uninstall docs and the script run again (install branch ran, swapfile already active); then rebooted: Docker `active`, swap on, `/etc/fstab` entry present, `docker` works without sudo.
- Make targets: `deploy-bootstrap`, `deploy-image`, `deploy-sync`, `deploy-up`, `deploy-index`, `deploy-query`, `deploy-status`, `deploy-down`, `deploy-stack`. The VM address comes from Terraform and can be overridden with `VM_IP=`. `deploy-down` keeps the volumes. `deploy-query` cannot take double quotes in the question. `config.yml` and `notes/` are baked into the image, so changes to either need `deploy-image`.
- First `make deploy-stack` (2026-10-28), on the existing VM (Docker, swap and `~/eai` already present, so not a clean-VM run): the secrets check on the freshly built image printed nothing. Total 5m39s (bootstrap no-op, cached build in 3.8 s, image send, compose copy, Chroma pull and start; step times not separated). Result: Chroma `Up (healthy)`, `8000/tcp` only in the PORTS column, 52.05 MiB of 512 MiB, 0% CPU, empty database. Host 654 MB available, 8 MB swap in use, disk 9.5 GB used (5.7 GB before the deploy), 35 GB free.

### 1.8.3: index and query on the VM (2026-10-28)
- First `make deploy-index`: the SSH session dropped after 10m28s (`client_loop: send disconnect: Broken pipe`, make Error 255) when the laptop went to sleep. Whether the remote container finished is unknown; no leftover app container was listed afterwards. This run created the `hf-cache` volume.
- Second `make deploy-index`: 7m36s, 17 files loaded, 1 skipped (`vector_db_comparison_results.json`, unsupported extension), 0 errored, 819 chunks upserted into `capstone_docs`. The built-in demo query returned `dev-environment.md` first (distance 0.4103). The model cache was probably warm (the first run created the `hf-cache` volume; not checked), so this is not a like-for-like comparison with 8m35s for 798 chunks in 1.8.2.
- `make deploy-query` (the Compose restart-policy question) ran twice, 3m23s and 2m39s wall clock. Both ended with the expected Ollama `ConnectionError` raised from the generation step, because the VM has no LLM yet.
- Measurements after both index runs and both queries: Chroma cgroup `memory.peak` 71 MiB (since the container started, page cache included) and `memory.current` 17 MiB; `docker stats` 8.9 MiB of 512 MiB; `capstone_docs` 819 chunks; host 298 MB used, 653 MB available, swap 144 MB of 2 GB in use; disk 9.6 GB used, 35 GB free. Only `eai-prod-chroma-1` (Up 8 hours, healthy) was listed by `docker ps -a`.
- Gotcha: in `ssh ... 'bash -s' <<EOF`, the lines after `docker compose run -T` never ran (no `free` or `df` output). Most likely `docker compose run` read the rest of the heredoc as its stdin; `< /dev/null` on that line is the expected fix (not tested).
- Backlog for 1.8.7: make long remote commands survive a dropped connection (run detached or in `tmux` on the VM), and use `< /dev/null` on `docker compose run -T` inside heredocs.

### 1.8.4: LLM provider on the VM (2026-10-28 to 2026-10-29)
- Choice: Cloudflare Workers AI, `@cf/meta/llama-3.2-3b-instruct`; Groq was the fallback. Cloudflare's docs give 10,000 Neurons per day on the free plan and return a 429 (error 3036) when it is used up, so it stops instead of billing; its data page says customer content is not used to train models and is stored only if a storage product (R2, KV, Vectorize) is used alongside. Groq's free-tier figures (30 requests per minute, 1,000 per day, 8,000 tokens per minute for `openai/gpt-oss-120b`) came from third-party summaries of its limits page; Groq says the exact limits are on the logged-in Limits page, and whether the Free tier needs a card was not stated.
- Unresolved: one blog says Llama 3.1 8B was shut down in May 2026, while Cloudflare's quick-start still uses it. Not checked further; avoided by using 3.2 3B.
- Test calls with curl on the free account: the bare `prompt` form ignored "reply with the single word OK" and wrote a long answer (7 prompt, 168 completion tokens, 5.15 Neurons); the `messages` form returned `OK` (41 prompt, 2 completion, 0.25 Neurons). The API names the served model `@cf/meta/llama-3.2-3b-instruct-v2`. The provider uses the `messages` form and reads `result.choices[0].message.content`.
- Cost estimate: about 10 Neurons per RAG query, so roughly 900 queries a day on the free allocation (estimate: assumes about 1,300 input and 150 output tokens per query, not measured).
- Override (83a8b6f): `EAI_LLM_PROVIDER` and `EAI_LLM_MODEL_NAME` are applied in `AppConfig.load()`, read at call time; blank counts as unset. The VM can use a different provider than the laptop without editing the baked-in `config.yml`. Result files record the effective values (the VM result JSON says `cloudflare` and the model name). 8 tests.
- Provider `eai/llm/providers/cloudflare.py` (ff5d5c1): standard-library `urllib` (no new dependency); `max_tokens` default 512 (my choice, Cloudflare's own default was not checked); `keep_alive` accepted and ignored; HTTP 429, other HTTP errors and network failures raise a readable error that never contains the token; credentials come from the constructor or from `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN` via `DeploymentSettings`. `API_BASE` is a constant, not configurable, because the bearer token is sent to it. 15 tests with the HTTP layer faked. `make test-fast`: 362 passed, 15 deselected (347 before the provider tests).
- Compose: `docker-compose.prod.yml` passes the four variables with empty defaults (fc0fdb5) and `HF_HUB_OFFLINE` (18c8c8e). `.env.example` is unchanged on purpose: `check_env_sync` compares only `docker-compose.yml` with `.env.example`.
- VM `.env` (`~/eai/.env`, mode 600, five keys: the two credentials, the two overrides and `HF_HUB_OFFLINE=1`): written from the laptop over ssh stdin, values never printed. `deploy-sync` copies only the compose file, so a redeploy cannot overwrite it.
- `HF_HUB_OFFLINE=1` removed the `HF_TOKEN` warning with the same answer, because the models are already in the `hf-cache` volume. It only works once the cache exists, so it is a VM setting, not a compose default. Query time with it was not recorded.
- `scripts/vm-smoke.sh` and `make deploy-smoke` (1b3916b): Chroma healthy, image present, `.env` mode 600 and four keys set (names only), collection count above 0, one 16-token LLM call, memory available above 200 MB (my threshold); exits non-zero on any failure. Healthy run: `SMOKE PASSED` in 20.8s, 819 chunks, 680 MB available. With a nonexistent collection: `SMOKE FAILED`, exit 1, and the LLM check still ran.
- First end-to-end query on the VM (Cloudflare): 2m42s. The answer for the Compose restart-policy question cited `dev-environment.md` but misstated `unless-stopped` (it said the container will not be restarted unless stopped explicitly).
- Golden-set eval on the VM (`--repeats 3`, result in `eval/baselines/vm-cloudflare-llama32-3b.json`, commit 9466f9f): 6 pass, 1 fail, 1 xfail, 1 xpass, 0 flaky across 3 repeats; keyphrase 0.86, Hit@5 1.00, Recall@5 1.00, MRR 0.81. The local baseline (1.9.5, llama3.2): 7 pass, 0 fail, 2 xfail, MRR 0.81. Retrieval is identical, as expected (it does not depend on the LLM). Generation differs on two cases: `git-files-owned-by-root` fails deterministically (the answer names root but never `chown`, although the retrieved chunk contains `chown`) and `extra-hosts-host-gateway` passes unexpectedly (its `known_failing` reason is specific to llama3.2). The golden set was left unchanged on purpose: editing keywords or reasons would change what both baselines measured. Per-provider expectations are a 1.8.5 question. A single run took 5m09s; the 3-repeat run about 10 minutes (result-file timestamp 12:03:26 to log end 12:13:52 UTC; the log's first line was cut off).
- Persistence on the prod compose (2026-10-29): `--force-recreate` gave a new container (ID changed, creation time changed), the same volume `eai-prod_chroma-data` at `/data`, and 819 chunks before and after, with `make deploy-smoke` passing both times. This covers recreating the container only; a VM reboot and a full `down` are 1.8.5.
- Image transfer timings for the same roughly 660 MB compressed image: 4m24s (1.8.2, send plus load), 5m39s (1.8.3, the whole `deploy-stack` including the Chroma pull), 10m32s (1.8.4, `deploy-image`). `docker save` sends the whole image every time, which does not explain why the third run took about twice as long; the link speed was not measured, so the cause is unknown. OCIR (changed layers only) stays the provisional answer for repeat deploys, still unverified: the IAM policy, and whether its storage counts against the 20 GB Always Free allowance.
- Gotcha: one `make deploy-image` failed in 14s with `error getting credentials - err: exit status 1` while fetching `docker/dockerfile:1`. `docker pull` of the same image worked straight afterwards and the build then succeeded. Cause not found (`credsStore` is `desktop.exe`, the helper is present). If it returns, restart Docker Desktop.
- Gotcha: the results folder on the VM is owned by uid 1000 (`opc`), because the container runs as uid 1000 and `ubuntu` is uid 1001. `ubuntu` can read and copy files out, but deleting needs `sudo`.
- Gotcha confirmed: `< /dev/null` on `docker compose run -T` stops it swallowing the rest of a script piped over `ssh ... bash -s` (the smoke script relies on it).
- Not done: OCIR, a documented set of log commands over SSH, per-provider golden-set expectations, an upgrade path if the free allocation is used up (the provider's 429 error is the only signal).

## Decisions
| Question | Options | Provisional choice | Reason | Confirmed in |
|---|---|---|---|---|
| Shape | E2.1.Micro (have it) vs A1.Flex (12 GB, never had capacity) | E2.1.Micro, conditional go for retrieval and reranking; the A1 retry stays optional (1.8.7) | Indexing and query completed in RAM-capped containers; see 1.8.2 conclusions | 1.8.2 (done) |
| LLM location | Local on A1, remote Ollama, hosted provider, retrieval-only | Hosted: Cloudflare Workers AI `@cf/meta/llama-3.2-3b-instruct` through the `cloudflare` provider; Groq is the fallback | Free plan stops at 10,000 Neurons per day instead of billing; no training on customer content per Cloudflare's docs; the laptop Ollama tunnel was never tested | 1.8.4 (done) |
| Image delivery | Build on VM, OCIR, save/load over SSH | save/load over SSH (`make deploy-image`) is the method in use: 4m24s, 5m39s and 10m32s for about 660 MB (the third run is unexplained); OCIR not adopted, optional in 1.8.7 | OCIR sends only changed layers after the first push; IAM statement and storage allowance still to check | 1.8.3 (chosen), OCIR check in 1.8.7 |
| Exposure | Public endpoint, SSH tunnel, SSH-only CLI | SSH-only CLI; no new ingress; keep every port on 127.0.0.1 | No endpoint exists; loopback bindings already in place | 1.8.5 (done: bash TCP probe from outside, only port 22 answered; not a full scan) |
| Placeholder DB password | Replace now, defer | Do not start the `dbs` profile on the VM; if it is ever started, set a real `PGVECTOR_PASSWORD` in the VM `.env` before the first start | pgvector is comparison-only; new volume reads the password on first creation | 1.8.3 |
| `production` entrypoint | Runnable CLI image, HTTP API | Runnable CLI image run over SSH; HTTP API stays a later story | An API is out of scope for this Story | 1.8.3 |
| Client-only Chroma | Adopt, keep full `chromadb` | Keep full package | About 150MB of 3.17GB (estimate from 1.7.7) | not needed |
| Chroma memory limit | 512m (current), 256m | Keep 512m for now | Measured peak 71 MiB with 819 chunks indexed. The limit is a cap, not a reservation, so a lower value only changes where an OOM kill lands if Chroma grows; failure modes were checked in 1.8.5 (see Test Results) and host memory exhaustion is untested | 1.8.5 |

## Test Results
### 1.8.5: VM verification (2026-10-29 to 2026-10-31, Sydney time; timestamps marked UTC are UTC)
- Reboot (`sudo reboot`, exit 0): the VM answered SSH again about a minute later (30s sleep plus a 29.9s wait loop; an estimate, not a precise measurement). Docker `active`, Chroma `healthy` without a manual start (restart policy `unless-stopped`, Docker enabled at boot), `/swapfile` on (swap used reset to 0). `make deploy-smoke` before and after: `SMOKE PASSED`, 819 chunks both times, 641 and 648 MB available.
- Chroma stopped, first version of the smoke check: it reported `FAIL chroma container: unhealthy`, but the app container's `depends_on` started Chroma, so every later check passed and Chroma was running afterwards. A query on the VM therefore heals a stopped Chroma at the cost of the startup wait (seen in the smoke run's own container; not observed with a plain query). Make reported Error 1 and the shell exit code was 2.
- Fix (5637d83): `--no-deps` on the smoke check's `docker compose run`. Two runs in a row against a stopped Chroma both failed (`FAIL chroma container: unhealthy`, `FAIL collection ... : ValueError`; the LLM check still passed) and Chroma stayed `Exited (0)`. `make deploy-up` restored it, 819 chunks. The `ValueError` text does not say what went wrong; printing the message is a backlog item.
- Exposure: from the laptop only port 22 answered; 80, 443, 8000, 8001, 11434 and 111 were closed or filtered (a bash TCP probe cannot tell the two apart; not a full port scan). On the VM `ss -tln` showed 22 and 111 (IPv4 and IPv6) and loopback DNS stubs; no Docker-published port.
- Memory kill: the query path in a throwaway container with `--memory=256m --memory-swap=256m` ended `exit=137 oomkilled=true` after 1m54.6s with no output. Chroma and the VM were unaffected: the next `make deploy-smoke` passed (819 chunks, 659 MB available). This tests the per-container cap, not host memory exhaustion. The 256 MB cap was chosen to force a kill, so it does not validate the 700 MB limit in the prod compose file, and the failure is silent for the user (no output, exit 137). The 1.8.2 query-path peaks were 510 to 629 MiB.

- Disk full (simulated): a throwaway Chroma 1.5.9 with `--tmpfs /data:size=5m` and a 256 MB cap, and the indexing job from the prod image (700 MB cap, HF offline) pointed at it; prod Chroma and the real disk were not involved. The job ran 23:46:47 to 23:53:34 UTC (6m47s from the log timestamps) and ended `exit=1`. 17 files loaded, 0 errored, then `adapter.upsert` raised a Chroma `InternalError: Error in compaction: Failed to apply logs to the metadata segment`. The message does not mention disk space. The data folder was at 96% (4.8M of 5.0M) while the job was still running.
- A failed indexing run leaves a partial index: the throwaway held 600 chunks (a full index is 819) and nothing was rolled back. Whether re-running completes it was not tested here (chunk IDs are content hashes, so an upsert should add the rest, per 1.2). Caveat: a RAM-backed 5 MB folder is not a full real disk and could fail differently; the VM disk is 22% used (9.7 GB of 45 GB). After clean-up `make deploy-smoke` passed (819 chunks, 683 MB available).
- Not tested: host memory exhaustion (the two container limits add up to 1,212 MB on 952 MB of RAM, so the kernel's OOM killer could pick any victim) and indexing with swap off on the host. Chroma peaked at 71 MiB (1.8.3), so the app container with its model files is the realistic risk.
- Provider comparison: see the 1.8.4 section above (retrieval identical to the local baseline, generation differs on two cases, golden set left unchanged on purpose).

- Clean-VM rebuild: not run in 1.8.5. Decision: moved to 1.8.7 as a full redeployment on a second VM, so the current VM stays untouched. Before provisioning, check what Always Free allows (instance count, capacity); not checked here.
- Hand-made steps the rebuild must turn into documented commands: creating the Cloudflare API token in the dashboard and writing `~/eai/.env` (two credentials, the two overrides, mode 600); creating `~/eai/results` and `chown 1000:1000` on it; setting `HF_HUB_OFFLINE=1` only after the first index run has filled the `hf-cache` volume (offline mode cannot download models); the first-run image send (10m32s last time).
- Not run in 1.8.5: the optional `rpcbind` check (port 111 listens on the VM but was closed from outside) and indexing with host swap off. Nothing was changed on the VM for either.

(1.8.5 closed; the clean-VM rebuild moves to 1.8.7.)

### 1.8.7: second VM (2026-10-31 to 2026-11-01, Sydney time; UTC where marked)

Everything here was run on a second VM, `capstone-compute-02`, launched with the new scripts. It was not a redeployment from the README alone: the launch scripts, the `VM_NAME` lookup and `vm-env` were written during the run, and `.env` was written with the one-off command that `vm-env init` now wraps.

**What Always Free allows (Oracle's page, last modified 2026-06-12, read 2026-10-31).**

- Up to two `VM.Standard.E2.1.Micro` instances, which can only be created in one availability domain. Ampere A1 is 2 OCPUs and 12 GB in total.
- 200 GB of block volume in total, shared by boot and block volumes. The page gives the minimum boot volume as 47 GB in one section and 50 GB in another, so it is inconsistent.
- An instance counts as idle if, over 7 days, CPU at the 95th percentile is under 20% and network is under 20% (and memory under 20%, for A1 shapes only). The section as read does not mention paid accounts, so the third-party claim about Pay as You Go stays unconfirmed. The page says an upgrade is charged only for usage above the Always Free limits.
- The page describes out-of-capacity errors as a temporary lack of Always Free shapes in the home region, so a second micro VM is not guaranteed.

**Launch and terminate scripts (measured).**

- `scripts/launch-oci-instance.sh` launched `capstone-compute-02` on attempt 1 both times (before and after terminating it). Rerunning with a name already in use refused and suggested the next free name, for the first VM's name and for `-02`.
- `scripts/terminate-oci-instance.sh` refused the first VM before any prompt. Its first run on `-02` failed because `--wait-for-state` on `terminate` takes work-request states (`SUCCEEDED`), not `TERMINATED`; the CLI rejected it before sending anything. After the fix the instance and its boot volume both showed TERMINATED, and only the first VM's boot volume was AVAILABLE.
- Not exercised: the launch script's A1 path, and its retry loop (attempt 1 succeeded every time, so out-of-capacity handling did not run).

**Deployment on the clean VM (measured, single runs).**

- Ubuntu 24.04.4, x86_64, 954 MB RAM, 45 GB disk with 43 GB free before anything was installed.
- `make deploy-stack` took 16m43s in total (steps not timed separately). Chroma was healthy at 51.8 MiB of its 512 MiB. The Docker `error getting credentials` message did not appear in the log (0 matches).
- `.env` was written from hidden prompts: mode 600, four keys. `HF_HUB_OFFLINE=1` was added after indexing.
- Foreground `make deploy-index`, cold, offline mode off: 7m39s; 17 files loaded, 1 skipped, 886 chunks.
- The first smoke check passed in 15.9s (before the model checks existed); the LLM call returned `OK`.

**Offline mode and the reranker (observed).** With offline mode on, right after indexing, a query failed loading the reranker `cross-encoder/ms-marco-MiniLM-L-6-v2` (an `OSError` saying huggingface.co could not be reached and the files were not in the cache). With offline mode removed, the same query passed (2m44s); with it on again, it passed (2m07s). `hf-cache` then held the reranker and the embedding model `sentence-transformers/all-MiniLM-L6-v2`. The cache was not listed before the online query, so "indexing does not cache the reranker" is a hypothesis, not a finding. The smoke check had passed because it did not load models. It now loads the reranker and builds the embedding provider: it passes on the second VM (58s, then 1m05s; 614 and 600 MB available) and fails with exit 1 when a model name that is not cached is supplied through `SMOKE_RERANKER` or `SMOKE_EMBEDDING`.

**Eval on the VM (measured).**

- The results folder recipe worked: `mkdir -p ~/eai/results`, `sudo chown 1000:1000` on it, and `-v "$HOME/eai/results:/app/eval/results"` on the `run` command. The container user is `app` (uid 1000). The first VM's original mount could not be recovered: its shell history had no matching lines.
- A one-case run through `--dataset` passed in 2m14s.
- The full 3-run golden set, run detached, took about 9 minutes (started 06:00:47 UTC, result file written 06:09:58 UTC): 6 pass, 1 fail (`git-files-owned-by-root`), 1 xfail, 1 xpass, keyphrase 0.86, hit 1.00, recall 1.00, MRR 0.81, 0 flaky. These are the same counts and metrics as the first VM. Saved as `eval/baselines/vm2-cloudflare-llama32-3b.json`.

**Detached indexing (measured, one run).** The README's detached command, run against an index that already held 886 chunks, took about 31 to 33 minutes (started 06:20:51 UTC; the container was gone between the 06:51:55 and 06:54:13 checks), against 7m39s for the foreground run. The log held only start-up lines at 06:36 and was last written at 06:42:31. The container kept running, with rising disk I/O, until after 06:51:55. The collection was still 886 chunks. Swap use was 764 MB at one check. The cause of the longer run was not found.

## 2.2.7: open items from Story 1.8 (2026-11-14 to 2026-11-17)
Run on the two micro VMs and on the laptop, from branch `test/2.2.7-inspector-and-open-items`. Single runs unless stated. No paid resources were used.

### Oracle's documentation (page read 2026-11-15, last modified 2026-06-12)
- The idle rule is unchanged: over 7 days, CPU at the 95th percentile under 20% and network under 20% (memory under 20% as well for the A1 shapes only), and idle Always Free instances may be reclaimed.
- This section does not say whether a Pay as You Go account is exempt. The page says the Always Free resources exist on paid accounts too and that an upgrade is charged only for use above the limits. The claim that paying prevents reclamation comes from third-party pages and forum posts (one quoting an Oracle email) and stays **third-party**. No upgrade was tried, and the CPU and network use of the two VMs was not measured, so whether either VM meets the idle rule is unknown.
- The page lists the Always Free object-store allowance (20 GB for free-only accounts, 10 GB per tier for paid ones) but does not mention the container registry, so whether registry use counts against it is still unanswered, and its IAM statement was not checked. Decision: the registry is not adopted. Sending the image with `docker save` and `docker load` stays, and `make deploy-image` now prunes (below).
- Decision (2026-11-15): the second VM is kept running. It costs nothing and nothing depends on it; the risk is reclamation, and rebuilding it took 16m43s for the stack plus the index and the credentials file.

### Refresh of both VMs
- Image sends took 4m24.97s (second VM) and 4m23.3s (first VM); two later sends to the first VM took 2m13.98s and 2m15.75s with the build cached (why they were faster was not found). The image is 3.23 GB on disk and 709 MB of content.
- Foreground index with offline mode on: second VM 8m34.96s, 1116 chunks upserted and 21 orphaned chunks cleaned; first VM 9m28.96s, 1116 upserted and 22 cleaned. The smoke check passed on both (1116 chunks; 593 and 712 MB available). The first VM's first smoke run dropped because the laptop slept; the rerun passed.
- The detached index run of 31 to 33 minutes (1.8.7): foreground runs with offline mode on and an index that already held the chunks took 8.5 to 9.5 minutes, so neither is the cause. Still different and not isolated: the detached run's output redirect, `nohup`, and swap in use (765 MB at one check).
- Each `make deploy-image` left the previous image untagged on the VM (3.17 GB each: two on the first VM, one on the second), and disk use read 13 GB of 45 GB on both. They were removed by ID (9.8 GB and 9.3 GB afterwards; smoke checks passed). `make deploy-image` now ends with `docker image prune -f` over SSH. Tested once on the first VM: it removed the previous image with the same name and two layers and reclaimed 22.12 MB, because the images shared most layers. Removing an older image that shares few layers, and the second VM, were not tested.

### Readable errors and recovery
- The smoke check's collection line now prints the first 120 characters of the error. With a collection name that does not exist, on the first VM, it printed `NotFoundError: Collection [no_such_collection] does not exist` and the run ended `SMOKE FAILED`. The bare `ValueError` seen in 1.8.5 was not reproduced (the class differed; not investigated). The disk-full hint was not done: the message comes from Chroma and the app prints it as it is, and a hint needs the cause, which `make deploy-status` shows through `df`. Deferred.
- Partial-index recovery, locally, on a throwaway collection (the production collection was only read: 1112 chunks, 98 primary, before and after). A full index gave 1116 chunks from 18 sources in 50.7 s. Deleting all 273 chunks of six sources and running the pipeline again restored the same 1116 ids in 42.5 s; deleting 11 chunks of one source did the same in 41.6 s; a third run on a complete index changed nothing. Not tested: what a real failed run leaves behind, and the orphan-cleanup path. The throwaway index held 1116 chunks and production 1112; why was not checked.

### Indexing with host swap off
- On the second VM, swap was turned off and the index job run detached. The sampler logged host memory used rising from 490 to 916 MB and available memory falling from 463 to 37 MB between 09:20:25 and 09:21:26 UTC (7 samples), and then nothing; the job never wrote its end record. SSH then failed with a banner-exchange timeout. A soft reset sent at 20:43 (Sydney time) left the instance in the stopping state until at least 20:58; at 21:03 it was running, SSH answered, Chroma had been up 3 minutes and swap was active again from the fstab entry. The index was intact (1116 chunks, smoke check passed). On that image the SSH daemon had an OOM score adjustment of -1000, and the 700 MB container limit did not protect the host (used memory reached 916 MB).
- Not found: whether the kernel killed anything (no kernel log lines were captured), and why the reset took about 17 minutes.
- Conclusion: do not index without swap on this VM type. The permanent 2 GB swap from 1.8.3 stays.

### A1.Flex launch
- The launch script gained `MAX_ATTEMPTS` (default 0 = no limit; otherwise it stops with exit code 3 after that many failed attempts) and overridable retry intervals. 7 tests use fake terraform and cloud-CLI commands. A deliberate break (`-ge` instead of `-gt`) failed the limit-of-three test; the limit-of-one test did not fail, because both stop after one launch.
- Bounded run with 1 OCPU, 6 GB and the newest Ubuntu 24.04 aarch64 image, 5 attempts: 3 rate-limited and 2 out of capacity, then the limit stopped it, and a listing afterwards showed no new instance. It took 11m45s in total, and the attempts started 2m50s, 2m42s, 2m14s and 2m13s apart although the script waited 30 or 60 s, so each launch call took about 1.5 to 2 minutes (cause not found). The earlier run with 2 OCPUs and 12 GB (15 attempts, 2026-10-27) also found nothing, so a smaller request improving the odds is not supported (two runs). Not exercised: a successful A1 launch, and terminating one.

### Cloudflare models on the golden set
- Two more text models were run on the second VM, detached, 3 repeats each, through the `EAI_LLM_MODEL_NAME` override. Each model ID was first checked with one 16-token call through the smoke check; the IDs come from third-party pricing pages, because Cloudflare's own page could not be fetched.

| Model | pass | fail | xfail | xpass | keyphrase | hit / recall | MRR | flaky |
|---|---|---|---|---|---|---|---|---|
| Llama 3.2 3B (the VM default) | 6 | 1 | 1 | 1 | 0.86 | 1.00 / 1.00 | 0.81 | 0 |
| Llama 3.1 8B fp8 | 4 | 3 | 1 | 1 | 0.63 | 1.00 / 1.00 | 0.79 | 3 |
| Llama 3.3 70B fp8-fast | 5 | 2 | 1 | 1 | 0.71 | 1.00 / 1.00 | 0.81 | 0 |

- Neither larger model beats the 3B on this set. The 3B fails one case; the 70B fails that case and one more, and the 8B two more. Why was not investigated: the check matches literal key phrases, so it may be wording, but the answers were not read. The 8B's MRR of 0.79 against 0.81 is unexplained, because retrieval does not depend on the model. Runs took about 13 minutes (8B) and 10 minutes (70B), against about 9 for the 3B. No HTTP 429 or other error appeared in the log tails.
- The cost estimate for one 3-repeat run (27 calls) uses the earlier unmeasured assumption of about 1,300 input and 150 output tokens per query and the Neuron prices from third-party pages: about 290 Neurons for the 3B, 590 for the 8B and 1,750 for the 70B, against 10,000 a day. Actual use was not read from the dashboard.
- Decision: the VM default stays the 3B and the golden set is unchanged. The result files stay on the second VM and are not committed.

### A local model on the VM, and more swap (considered, not done)
- Considered 2026-11-16 at the user's request: a larger swap file and the local Ollama model on the VM instead of Cloudflare. Not done. The VM has about 950 MB of RAM and a small CPU share, the earlier notes put the local model at roughly 2 GB loaded, and swap sits on the network boot volume, so generation would read most of the weights from disk for every token (not measured; a guess is minutes per answer). The swap-off run above shows how this VM behaves when memory runs out. The VM's Cloudflare model is the same family and size as the local one, so the switch would change the serving and not the model; whether that explains the golden-set gap (6 pass and 1 fail against 7 and 0 locally) was not tested.
- Options left for a later Story: a longer unbounded A1.Flex retry (12 GB would fit the model; speed on 2 Arm cores unknown), an SSH reverse tunnel to the laptop's Ollama (untested; needs the laptop on, and containers cannot reach the VM's loopback by default), or staying on Cloudflare.

## 2.5.6: scripts/vm-env.sh

Written in 2.5.6 from reading `scripts/vm-env.sh` (48 lines); the script was not run for this note. `make vm-env VM_ACTION=<action> [VM_NAME=<name>]` calls `scripts/vm-env.sh <action> [vm-name]`. It manages `~/eai/.env` on a VM over SSH without printing secret values. With no VM name it acts on the Terraform-managed first VM (the address comes from `scripts/vm-ip.sh`). `VM_USER` (default `ubuntu`) and `VM_KEY` (default: a key file in `~/.ssh`) can be set in the environment.

- **init**: refuses if `~/eai/.env` exists. Otherwise it asks for the Cloudflare account ID and the API token at hidden prompts and writes four keys with mode 600 (`umask 077`): `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `EAI_LLM_PROVIDER=cloudflare` and `EAI_LLM_MODEL_NAME=@cf/meta/llama-3.2-3b-instruct`. It prints only `ls -l` and `wc -l` of the file.
- **keys**: prints the key names only (`cut -d= -f1`), never the values.
- **offline-on**: unless `FORCE=1`, checks in the `eai-prod_hf-cache` volume on the VM that both model folders exist (the embedder `all-MiniLM-L6-v2` and the reranker `ms-marco-MiniLM-L-6-v2`) and refuses with a message if one is missing. Then it appends `HF_HUB_OFFLINE=1` to `.env`, or prints "already on".
- **offline-off**: deletes the `HF_HUB_OFFLINE` line and prints "offline off", whether or not the line was there.

Things to know (read from the code, not tested in 2.5.6):
- The model list (`MODELS` in the script) is a second copy of `HF_MODELS` in the Makefile. The comments in both files say to keep them in step, and nothing checks it. It must also match `reranker.model_name` in `config.yml` and the embedding model of the index.
- The script has no `set -e`; failures are handled by explicit checks.
- `init` was tested in 1.8.7 only through its refusal path (see 1.8.7 under Test Results); this note does not record a test of the other actions.
- Open: there is no VM version of `make hf-cache-fill`. It was moved from 2.4.7 to Story 2.5 and no sub-task has it yet. Today the cache is filled by running `make deploy-index` online before `offline-on` (README, VM section, step 3). Done in 2.5.7: `make deploy-cache-fill` (README, VM section, step 3).

## Known Limitations

Each item is tagged by how well it is known: **measured** (observed directly), **single run**, **estimate**, **untested**, or **third-party** (not checked against the vendor's own documentation).

### Generation quality, cost and speed

- **Generation quality on the VM is lower than local (measured, 3 runs, 0 flaky).** With Cloudflare `@cf/meta/llama-3.2-3b-instruct` the golden set gives 6 pass, 1 fail, 1 xfail, 1 xpass, against 7 pass, 0 fail, 2 xfail locally. Retrieval is identical (hit 1.00, recall 1.00, MRR 0.81). The failing case (`git-files-owned-by-root`) answers the problem but never uses the word `chown`. Source: `eval/baselines/vm-cloudflare-llama32-3b.json`. The golden set was deliberately left unchanged.
- **One ad-hoc query got a wrong answer (single run).** It is not part of the golden set.
- **Free allocation is 10,000 Neurons a day, then HTTP 429 (per Cloudflare's documentation).** About 900 queries a day is an **estimate** from assumed token counts, not a measurement.
- **Latency is 2m36s to 2m52s per query (measured).** Each query starts a fresh process, so this includes start-up.
- **Indexing took 8m35s for 798 chunks (cold) and 7m36s for 819 chunks (warm) (measured, one run each).**

### Reliability and failure modes

- **A failed indexing run leaves a partial index (measured in the simulated disk-full test: 600 of 819 chunks).** The run ended with exit 1 and a compaction error that never mentions disk space.
- **Host memory exhaustion is untested.** The container limits add up to 1,212 MB on a host with 952 MB of RAM, backed by 2 GB of swap.
- **The 256 MB kill test (exit 137) proved the per-container cap works, not the 700 MB limit set for the app container.**
- **The smoke check prints no message when it fails with a `ValueError` (measured).**

### Security and setup

- **Only port 22 answers from outside (measured with a bash TCP probe, not a full port scan).** `rpcbind` listens on port 111 on the host; the probe did not show it answering from outside, but it was not a full scan.
- **The setup is partly hand-made.** The Cloudflare token, `~/eai/.env`, the ownership of the results folder (container uid 1000, VM user uid 1001) and `HF_HUB_OFFLINE=1` (set only after the first online run) are all done by hand. Scripting or documenting them was done in 1.8.7 (README steps, `make vm-env`, results recipe); `vm-env init` was tested only through its refusal path.
- **Two VMs exist (the second was launched in 1.8.7), each with its own index; nothing was set up to switch between them.**
- **A model missing from the offline cache fails only when a model is loaded (measured on the second VM).** The smoke check now loads the reranker and builds the embedding provider, so it catches this; before that it passed while a real query failed.
- **The detached indexing run took about 31 to 33 minutes against 7m39s in the foreground (single run).** The cause was not found; see the 1.8.7 section for what differed.
- **The second VM was launched with scripts written during the run, so the README alone has not been shown to reproduce the deployment.** The launch script's A1 path and its retry loop were not exercised.
- **The claim that Pay as You Go accounts avoid idle reclamation is third-party (not checked against Oracle's documentation).**
- **Image sends took 4m24s, 5m39s and 10m32s for about 660 MB (measured).** The cause of the slower third run was not found.

### Added in 2.2.7
- **Each image send leaves the previous image on the VM** (about 3 GB when few layers are shared); `make deploy-image` now prunes, tested once on the first VM. **Measured, single run.**
- **Indexing with swap off stalls this VM type**: memory ran out within about a minute and the VM needed a reboot, which took about 17 minutes after a soft reset. The cause of the slow reset was not found. **Measured, single run.**
- **Larger Cloudflare models did not beat the 3B on the golden set** (8B fp8 and 70B fp8-fast, 3 repeats each); the reasons were not investigated. **Measured, one run each.**
- **A1.Flex capacity was not found in two bounded or interrupted runs** (5 and 15 attempts, 1 and 2 OCPUs); each launch call took 1.5 to 2 minutes for an unknown reason. **Single run.**
- **The smoke check now prints the collection error, but the disk-full hint was not added**; the compaction error still does not mention disk space. **Single run.**
- **Idle reclamation for these VMs is unmeasured**, and the Pay as You Go exemption is third-party. **Untested.**

### Carried forward

| Item | Where |
|---|---|
| Full redeployment on a second VM using only documented commands | Done in 1.8.7 with scripts added during the run; the README alone is not yet shown to work (see the 1.8.7 section) |
| Check what Always Free allows for a second VM (instance count, capacity) | Done in 1.8.7 from Oracle's page |
| Script or document the Cloudflare token and `~/eai/.env` setup, the results folder `chown`, and `HF_HUB_OFFLINE` timing | Done in 1.8.7: README steps, `make vm-env`, results recipe (`vm-env init` was tested only through its refusal path) |
| OCIR as an image path (IAM statement, storage allowance) | Closed in 2.2.7 as not adopted; the allowance question is unanswered because Oracle's page does not mention the registry (see the 2.2.7 section) |
| Idle reclamation and Pay as You Go check from Oracle's own documentation | Done in 2.2.7: the rule is unchanged, the Pay as You Go exemption stays third-party, and the VMs' own use was not measured |
| A1.Flex retry (smaller request or longer interval) | Two runs found no capacity (15 attempts at 2 OCPUs, 5 at 1 OCPU); the launch script now has MAX_ATTEMPTS; a successful launch was not seen |
| Readable errors (smoke check `ValueError`, disk-full hint in the compaction error) | The smoke check now prints the error (done); the disk-full hint is deferred |
| Partial-index recovery, and indexing with host swap off | Recovery shown on a throwaway collection; indexing with swap off stalled the VM and is not to be repeated |
| Second VM keep or terminate | Kept running (decided 2026-11-15) |
| Foreground `deploy-index` rerun with offline mode on (also bears on the 31 to 33 minute detached run) | Done in 2.2.7: 8m35s and 9m29s, so offline mode is not the cause; the cause of the detached run is still unknown |
| Refresh both VMs (image and index) | Done in 2.2.7: both indexes at 1116 chunks and both smoke checks passed |
| Bounded A1.Flex launch test | Done in 2.2.7: 5 attempts, no capacity, no instance created |
| Cloudflare model comparison on the golden set (measurement only) | Done in 2.2.7: two larger models did not beat the 3B (measurement only) |
| Isolate which notes edit flipped the primacy-bias xpass | Deferred with a reason: the xpassing test is identified, the bisect was not done (about 10 minutes per run and the marker is not strict) |
| Per-provider golden-set expectations | Later |
| Placeholder database password and HTTP API without auth | Auth and security Story |

## Open Questions

Answered from the Story 1.8 results, or marked as carried forward.

- **Does the full stack fit in 1 GB RAM on VM.Standard.E2.1.Micro?** Yes for indexing and querying in RAM-capped containers with 2 GB swap (measured: 819 chunks indexed, Chroma peak 71 MiB). Host memory exhaustion is untested; the container limits add up to 1,212 MB on 952 MB RAM.
- **Where does the LLM run?** On Cloudflare Workers AI (`@cf/meta/llama-3.2-3b-instruct`) through the `cloudflare` provider, not on the VM. Groq is the fallback. Settled in 1.8.4.
- **How does the image reach the VM?** Saved, compressed and loaded over SSH with `make deploy-image`: about 660 MB, 4m24s to 10m32s over three runs. OCIR is not adopted; checking it is deferred to 2.2.7.
- **x86_64 (E2) vs arm64 (A1): any wheel or image problems?** Not answered. The VM in use is x86_64, and arm64 only matters if A1.Flex is pursued. Carried forward (deferred to 2.2.7).
- **Would a mostly idle demo be reclaimed under the 7-day idle rule, and is a Pay as You Go upgrade worth it?** Partly answered. Oracle's own page (read 2026-10-31) gives the rule: an instance is idle if, over 7 days, CPU at the 95th percentile is under 20% and network is under 20% (memory under 20% as well for A1 shapes only). Whether a Pay as You Go account avoids reclamation is not stated in the section as read, and the third-party claim stays unconfirmed. Not tested against this VM's actual usage.
- **Is retrying A1.Flex (12 GB) worth it, on the free account or after a PAYG upgrade?** Not answered. 15 earlier attempts found no capacity. Carried forward: retry with a smaller request or a longer interval (deferred to 2.2.7). No paid resources are planned.
- **How is the app exposed, and who can reach it?** It is not exposed. It is an SSH-only CLI with no new ingress, and every port stays on 127.0.0.1. From outside, only port 22 answered in a bash TCP probe (not a full scan). Settled in 1.8.5.
- **Placeholder DB password, `production` entrypoint, client-only Chroma: needed for deployment?** No. The `dbs` profile is not started on the VM, and a real `PGVECTOR_PASSWORD` is set first if it ever is. The `production` entrypoint runs as a CLI image over SSH, and the HTTP API stays a later story. Client-only Chroma is not adopted (see Decisions). The placeholder password and unauthenticated HTTP API go to the auth and security Story.

## Status

1.8.1 to 1.8.6 are done and merged (study, lab, build, build, test, review).

1.8.7 (rest/buffer) is closed (decided in 2.1.7). Done: the Always Free check, launch, terminate and IP-lookup scripts with `make` targets, a clean deployment on a second VM (stack, index, smoke check, eval matching the first VM), `make vm-env`, a smoke check that loads both models, README, CHANGELOG and notes updates, retiring `scripts/wait-for-a1-capacity.sh`. Not done, deferred to 2.2.7: the A1.Flex retry, the OCIR check, readable errors and partial-index recovery (see the carried-forward table). 2.2.7 (Rest) closed the items deferred from Story 1.8 that could be done without paid resources, and recorded the rest with a reason (see the 2.2.7 section and Added in 2.2.7).

## 2.6.7: the VM model was replaced

On 2026-12-24 `make deploy-smoke` failed its LLM check: Workers AI returned HTTP 410, `@cf/meta/llama-3.2-3b-instruct` was deprecated on 2026-11-20. The other checks passed.

Golden set on the first VM, 3 repeats each, through the `EAI_LLM_MODEL_NAME` override. Hit, recall (1.00) and MRR (0.81) were the same in all three.

| Model | pass | fail | xfail | xpass | keyphrase | flaky |
|---|---|---|---|---|---|---|
| `@cf/ibm-granite/granite-4.0-h-micro` | 5 | 2 | 1 | 1 | 0.71 | 0 |
| `@cf/meta/llama-3.1-8b-instruct-fp8-fast` | 5 | 2 | 1 | 1 | 0.71 | 0 |
| `@cf/google/gemma-4-26b-a4b-it` | 4 | 3 | 1 | 1 | 0.62 | 1 |

- Chosen: Granite micro. It ties the 8B and has the lower listed price.
- Granite's two failures, answers read for the first run: `self-attention` is right but does not say `far apart`; `git-files-owned-by-root` gives a way to prevent the problem but not the `chown` fix.
- Gemma's failed answers in the first run included one cut off and one empty. The cause was not checked.
- An Ollama model on this VM was not reconsidered: see "A local model on the VM, and more swap".
