# Remote access to the MCP server (Story 2.6)

## 2.6.1 Study

Labels: [read] seen in a file or in command output, [inferred] follows from code but not tested, [open] not known yet. Nothing here was measured; all measurements belong to 2.6.2.

SDK: mcp 2.3.0 (`pip show mcp`, read 2026-12-19).

## Q1. How --host, MCP_HOST, the compose mapping and the make target interact

- [read] `src/eai/mcp/server/app.py`: `--host` defaults to `127.0.0.1`, `--port` to 3001. Both go to `server.run(transport="streamable-http", host=..., port=...)`. `transport_security` is never passed.
- [read] `Makefile` target `mcp-server`: adds `--host` only when `MCP_HOST` is set. The server is started with `docker compose exec`, so it is not the container's main process and `restart: unless-stopped` does not cover it.
- [read] `docker-compose.yml`: the app service publishes `127.0.0.1:3001:3001` (host side loopback only).
- [read] Makefile comment, from the 2.3.2 lab: a server bound to 127.0.0.1 inside the container got no reply from the host; with `MCP_HOST=0.0.0.0` it answered.
- [inferred] Why: Docker forwards the published port to the container's network address, not to its loopback.

| Server --host | Compose host side | Reachable from | Status |
|---|---|---|---|
| 127.0.0.1 | 127.0.0.1 | nothing outside the container | [read] 2.3.2 lab: no reply |
| 0.0.0.0 | 127.0.0.1 | the host's loopback; other containers on the compose network | host side [read], container side [inferred] |
| 0.0.0.0 | LAN address or 0.0.0.0 | that network, with no authentication and `ask` spending the Cloudflare allowance | [inferred], not tested, not acceptable before the authentication work |

- [open] Reaching the WSL port from a Windows program (not tested).

## Q2. Does the SDK check the Host header

- [read] `mcp/server/lowlevel/server.py` lines 753-760: if `transport_security is None` and `host` is `127.0.0.1`, `localhost` or `::1`, DNS rebinding protection is switched on with allowed Hosts `127.0.0.1:*`, `localhost:*`, `[::1]:*` and allowed Origins `http://127.0.0.1:*`, `http://localhost:*`, `http://[::1]:*`.
- [read] `mcp/server/transport_security.py`: with no settings the protection is off (line 47). With it on, a Host outside the list, or a missing Host, gets 421 "Invalid Host header"; a bad Origin gets 403. A POST without `application/json` gets 400 whether or not the protection is on. Bodies over 4 MiB are limited by default.
- [inferred] `--host 127.0.0.1` (default): protection on. `--host 0.0.0.0`: protection off, any Host accepted. So `MCP_HOST=0.0.0.0`, needed to reach the container port, also removes the Host check.
- [inferred] A client using `ssh -L` sends Host `127.0.0.1:<local port>`, which the allowed list would accept.
- [open] Confirm all of this with real requests (421 in practice, any Host accepted with 0.0.0.0).

## Q3. Client disconnect and the abandoned ask

Observation from 2026-12-11 (single run): after the client gave up (`--ask-timeout 1`), the server finished the whole ask, up to the model call returning 200 OK.

- [read] Modern path, `mcp/server/_streamable_http_modern.py` lines 488-495: `watch_disconnect` waits for `http.disconnect` and cancels the task group's scope, which cancels the handler task.
- [read] `mcp/server/streamable_http_manager.py` lines 187-198: a request goes to the modern path only when it carries an `MCP-Protocol-Version` header whose value is not in `HANDSHAKE_PROTOCOL_VERSIONS`. Everything else takes the 2025-era stateful or stateless path.
- [read] 2025-era path, `mcp/server/streamable_http.py`: it answers a cancelled request with `REQUEST_CANCELLED` (-32800). A grep for disconnect and cancel found no code that cancels the handler on disconnect.
- [read] `src/eai/mcp/server/tools.py` line 110: `run_ask` is a plain `def`. `mcp/server/mcpserver/utilities/func_metadata.py` line 164 runs a sync function with `anyio.to_thread.run_sync(...)`.
- [inferred] `run_ask` therefore runs in a worker thread. Cancelling the handler task does not stop a thread already running, so the model call would still finish. This matches the 2026-12-11 observation but was not tested.
- [open] Which path our client's requests take. Whether a disconnect stops anything.
- Candidate for 2.6.3 (not tried): a server-side time limit around the ask, which does not depend on SDK cancellation. Cancel-on-disconnect alone is unlikely to be enough.

## Q4. A VM service for the server

- [read] The VM stack is `docker-compose.prod.yml`, project `eai-prod`, deployed to `~/eai`, image `eai-app:prod` built from the `production` target.
- [read] Only Chroma runs permanently (`restart: unless-stopped`, `mem_limit: 512m`). The app is profile `cli`, `restart: "no"`, `mem_limit: 700m`, run as one-off containers (`make deploy-query`, `deploy-index`, `deploy-cache-fill`, `deploy-smoke`). The file's header says no ports are published.
- [read] `scripts/vm-bootstrap.sh`: installs Docker, adds a 2 GB swapfile by default, "does not open any ports". Port rules (OCI security list, firewall) were not read.
- [read] No systemd unit of ours and no MCP server on the VM exist today.
- [inferred] The two `mem_limit` values add up to 1212 MB, above the 952 MB RAM. They are limits, not reservations, so this proves nothing about real use. It is the reason for the measurement.
- Candidate A (follows the existing deploy pattern): a new compose service in `docker-compose.prod.yml` running `python -m eai.mcp.server --transport streamable-http --host 0.0.0.0 --offline`, published as `127.0.0.1:3001:3001` on the VM, with `restart: unless-stopped` and a `mem_limit`. Reached only through an SSH tunnel, so no new open port. The server inside the container needs `--host 0.0.0.0`, which switches the Host check off (Q2).
- Candidate B: a systemd unit running `docker compose run`. It adds a second process manager; only worth it if compose cannot do the job.
- [open] Whether `eai-app:prod` contains the MCP server module and its dependencies.
- [open] Topology: the handoff notes record an earlier decision that the VM runs only a proxy forwarding to the laptop because it lacks RAM for the stack. The Story 2.6 text asks for a VM service with a memory measurement. Which one Part 1 means must be settled before 2.6.2.

## Q5. Plan for 2.6.2 (measurements)

Every figure states how it was measured. Single runs are labelled. Unexplained results are recorded as unexplained.

1. Local bind and publish: run the server with `--host 127.0.0.1` and `--host 0.0.0.0` (compose host side unchanged). From the host, from a Windows program reaching the WSL port, and from a second machine, record what answers.
2. Host header: against each `--host` value send one request with `Host: example.test` and one with `Host: 127.0.0.1:3001`; record status and body (expect 421 "Invalid Host header" only with 127.0.0.1).
3. Abandoned ask: repeat the 2026-12-11 test (`--ask-timeout 1`), note which protocol-version header the client sends, and check from the server log whether the ask still runs to the 200 OK.
4. SSH tunnel to a VM, no new open port: `ssh -i ~/.ssh/oci_capstone_compute -N -L 3001:127.0.0.1:3001 ubuntu@<vm-ip>` from the second machine, then `make mcp-ask QUESTION="..." MCP_URL=http://127.0.0.1:3001/mcp`. Record the result, or the differences.
5. VM start-up memory (952 MB): after the topology is settled and the service exists, record `free -m`, `swapon --show` and `docker stats --no-stream` (as in `make deploy-status`) at four points: Chroma only; right after the server starts; after the set-up has finished (start-up took 17 to 47 s in recorded local runs); after one search and after one ask. Add the container's peak from `/sys/fs/cgroup/memory.peak` if the VM uses cgroup v2 (not checked).

## Open items for 2.6.2 and later

- Which second machine is used, and whether it has the SSH key and the client.
- The OCI security list and firewall rules (not read).
- Part 2 (authentication in front) waits for the security stage.

## 2.6.2 Lab results: items 1 and 2

Measured 2026-12-20. All figures are single runs unless stated. Lab script: labs/mcp/mcp_http_host_lab.py, run in one-off containers with `docker compose run --rm --no-deps -p <publish> app python labs/mcp/mcp_http_host_lab.py --host <bind> --port 3001`. docker-compose.yml and src/ were not changed. SDK mcp 2.3.0.

### Conditions
- WSL kernel 6.18.58.1-microsoft-standard-WSL2, networking mode `nat` (no networkingMode line in .wslconfig), WSL address 172.18.199.135.
- Docker Desktop, server 29.10.1.
- Laptop Wi-Fi address 192.168.0.9 (172.18.192.1 is the WSL virtual adapter).
- Same-host client: curl in WSL to 127.0.0.1. Windows client: curl.exe in PowerShell to 127.0.0.1. Second device: a phone on the same Wi-Fi, Chrome, opening http://192.168.0.9:<port>/mcp.
- No Windows firewall change was made. The firewall was not tested directly for rows 1 to 3.

### Item 1: bind and publish combinations

| # | Bind in container | Publish | Same host (WSL) | Windows program | Phone (Wi-Fi) |
|---|---|---|---|---|---|
| 1 | 127.0.0.1 | 127.0.0.1:3002 | reset (curl exit 56) | empty reply (curl exit 52) | not reached (Chrome: site can't be reached) |
| 2 | 0.0.0.0 | 127.0.0.1:3003 | reached (400 in server log, curl exit 0) | reached (http_code 400) | not reached (Chrome: site can't be reached) |
| 3 | 127.0.0.1 | 0.0.0.0:3004 | reset (curl exit 56) | empty reply (curl exit 52) | connected, no data (ERR_EMPTY_RESPONSE) |
| 4 | 0.0.0.0 | 0.0.0.0:3005 | reached (400 in server log, curl exit 0) | reached (http_code 400) | reached (JSON-RPC error, Missing session ID) |

- For the same-host rows 2 and 4 the 400 comes from the server log; the http_code line of curl was not captured.
- The bind inside the container decides whether anything answers. The publish address decides whether the phone can connect at all: 127.0.0.1 gave "can't be reached" (rows 1 and 2), 0.0.0.0 gave a connection (rows 3 and 4).
- Only 127.0.0.1 and 0.0.0.0 were tested as bind addresses.

Unexplained: on rows 1 and 3 (same container setup) the WSL client got `Connection reset by peer` (exit 56) while the Windows client got `Empty reply from server` (exit 52). The cause was not tested.

### Item 2: Host header

Request sent from inside the container (`docker exec` into a container named hostlab, Python urllib to 127.0.0.1:3001/mcp, Host header set by hand). urllib sends no Accept header, so a request that passes the Host check gets 406 "Not Acceptable". The 400 seen with curl and the browser is a different rejection. Both mean the Host check let the request through.

| Bind | Host 127.0.0.1:3001 | Host example.com |
|---|---|---|
| 127.0.0.1 | 406 (server answered) | 421 "Invalid Host header" |
| 0.0.0.0 | 406 (server answered) | 406 (server answered) |

This confirms the Q2 code reading by measurement. Not tested: localhost:* and [::1]:* as bind values, and any foreign Host other than example.com.

### Item 3: abandoned ask and client disconnect

Measured 2026-12-20. All figures are single runs. The client was always `python -m eai.mcp.client --question "What is the capstone project?" --url <url> --ask-timeout 1` run in the app container; it exited with code 4 each time. The question text differs from the 2026-12-11 run.

**3a. Real server, repeat of the 2026-12-11 test.** Server: `make mcp-server MCP_TRANSPORT=streamable-http MCP_HOST=0.0.0.0`, url http://127.0.0.1:3001/mcp.
- Run 1 (the ask arrived while set-up was still running; the server log had no timestamps): the client exited 4 at 07:54:22. The server log then went through the Chroma query, an embedder batch, the reranker load and two reranker batches, and ended with `POST http://host.docker.internal:11434/api/chat "HTTP/1.1 200 OK"`. The reply text was not seen.
- Run 2 (server ready; each server log line stamped with the host `date` in a pipe): set-up ended 08:01:33.088, the client started 08:01:54.387, its two POSTs were answered at 08:01:55.39, and the client command had returned by 08:01:56.579. The cold reranker load ran from about 08:01:56 to 08:02:05. The model call returned 200 OK at 08:02:48.216, at least 51.6 s after the client command returned. The model request start is not logged; counted from the end of the reranker batches (about 08:02:07, inferred) the call took roughly 40 s. The reply text was not seen. The cold reranker load is included; a warm run was not measured.
- The wall-clock figures in 3a have no monotonic cross-check (see the clock note below).

**3b. Which protocol path serves the ask.**
- Captured against a fake listener on 127.0.0.1:3010 that answered `{}` to every request: the first POST was `server/discover` (245 bytes) with `mcp-protocol-version: 2026-07-28` and `mcp-method: server/discover`; the second was `initialize` (152 bytes, protocolVersion 2025-11-25) with no protocol-version header. These are the two POSTs that notes/repository-review-overview.md did not trace. The client exited 4 with `MCPError: Failed to parse JSON response`.
- Read in code, SDK mcp 2.3.0: in mcp_types/version.py HANDSHAKE_PROTOCOL_VERSIONS holds 2024-11-05, 2025-03-26, 2025-06-18 and 2025-11-25, and MODERN_PROTOCOL_VERSIONS holds 2026-07-28. In streamable_http_manager.py (lines 185 to 205) a request with a header value outside the handshake set goes to handle_modern_request; everything else goes to the 2025 paths. In _streamable_http_modern.py (lines 488 to 495) watch_disconnect cancels the task group on http.disconnect.
- The protocol-version header on the `ask` request itself was not captured; the fake listener never got that far. That the ask used 2026-07-28 is inferred from the cancel in 3c; it was measured later in 3d.

**3c. Lab: does a disconnect cancel the handler.** labs/mcp/mcp_disconnect_lab.py registers a stand-in `ask` tool that only waits 20 s and logs. Run in the app container: `docker compose exec app python labs/mcp/mcp_disconnect_lab.py --mode <async|sync> --port 3011`, with the real client against http://127.0.0.1:3011/mcp. Lab log lines are in UTC (the host is UTC+11).
- async tool: started 21:22:03.221, `CANCELLED after 1.00 s` at 21:22:04.223. It never reached 20 s.
- sync tool (a plain def, run in a worker thread as run_ask is): not stopped. The ticks ran to 20/20 and `finished after 20.01 s` (monotonic) was logged about 21.9 s after the client command returned (21:33:46.404). A plain def cannot log a cancel, so whether the handler task was cancelled is not known; only that the work went on.
- Both tools are stand-ins. The real run_ask was not run under the lab; 3a shows what it does.

**Clock note (unexplained).** In the sync run the ticks are 1 s apart except between tick 14 (21:33:59.273) and tick 15 (21:34:03.322), a gap of 4.05 s. The same run's monotonic timer says 20.01 s in total while the logged wall-clock times span 23.05 s, so the wall clock stepped forward by about 3 s and the work did not pause. The cause was not tested (a WSL clock sync is a candidate).

**Outcome.** The server does not stop an abandoned ask: seen on the real server on 2026-12-11 and twice on 2026-12-20, and on the sync stand-in. A disconnect does cancel an async handler (stand-in), but not work running in a thread. Cancelling the handler on disconnect, one of the candidate fixes in Q3, would therefore not stop a plain-def run_ask by itself (shown on the stand-in; a fix would need testing on run_ask). A server-side time limit is the other candidate. Neither was tried.

### Item 4a: SSH tunnel from the laptop to the VM, no new open port

Measured 2026-12-20. All figures are single runs. Client: the laptop (the machine that also runs the local stack), over the internet to the Terraform-managed VM (952 MB RAM, kernel 7.0.0-1013-oracle). The VM address is not written here. A stand-in listener was used, not the MCP server: item 4b (the real server through the tunnel) is not done, because no MCP server exists on the VM (Q4).

Method: one SSH session opened the tunnel and ran the listener on the VM.
`ssh -t -i ~/.ssh/oci_capstone_compute -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -L 3021:127.0.0.1:3001 ubuntu@<vm-ip> 'cd "$(mktemp -d)" && echo tunnel-test > index.txt && exec python3 -m http.server 3001 --bind 127.0.0.1'`
The local end is port 3021, not 3001, because the compose app container already publishes 127.0.0.1:3001 on the laptop.

| Check | Result |
|---|---|
| `curl -sS -m 5 http://127.0.0.1:3021/index.txt` on the laptop, through the tunnel | body `tunnel-test`, http_code 200, curl exit 0 |
| The listener's own log on the VM | one request, `GET /index.txt` 200, from 127.0.0.1, 21:47:09 (VM clock, UTC) |
| `curl -sS -m 5 http://<vm-ip>:3001/` on the laptop, direct | timed out after 5000 ms, http_code 000, curl exit 28 |
| `ss -ltn` on the VM, filtered for 3001, during the test | LISTEN on 127.0.0.1:3001 only |
| the same `ss` after Ctrl+C | nothing on 3001 |

Port reach test from the laptop, nothing opened or changed on the VM: `timeout 5 bash -c "</dev/tcp/<vm-ip>/<port>"`.

| Port | Exit | On the VM at the time |
|---|---|---|
| 22 | 0 (answered) | sshd on all interfaces |
| 111 | 124 (no answer in 5 s) | listening on all interfaces (an OS service, not ours) |
| 3001 | 124 (no answer in 5 s) | nothing listening |

VM seen before the test (one snapshot, not the item 5 baseline): `ss -ltn` showed 22 and 111 on all interfaces and 53 on loopback only; `docker ps` showed only eai-prod-chroma-1 (up 7 weeks, healthy, port 8000/tcp not published); `free -m` showed 952 MB total, 288 used, 663 available, swap 2047 total and 155 used; `~/eai` held docker-compose.prod.yml, disk-test.log, eval-first.log, eval-full.log and results.

What this shows:
- The tunnel reached a service bound to the VM's loopback, and the VM needed only the SSH port that was already open. The only request the listener logged came from 127.0.0.1 on the VM, which is how a tunnelled connection arrives.
- Inferred, not tested: port 111 listens on all interfaces on the VM but gave no answer from the laptop, so something in front of it filters it (the OCI security list or a firewall on the VM). Which layer is not identified. The 3001 timeout fits the same filtering, but a port with nothing listening could not show it alone.
- The direct 3001 test cannot tell a loopback bind from a filter, because the listener was on loopback.

Not tested: the real MCP server through the tunnel (item 4b), a long-lived tunnel, a client other than the laptop, a listener on 0.0.0.0 on the VM. Not read: the OCI security list and the VM's firewall rules.

### Item 3d: the protocol-version header on the real `ask` request (measured)

Measured 2026-12-20, single run. The real server was started with `make mcp-server MCP_TRANSPORT=streamable-http` (bind 127.0.0.1) and was ready before the client started. The proxy lab (labs/mcp/mcp_http_proxy_lab.py) ran in the app container on 127.0.0.1:3002 forwarding to 3001, and the real client ran through it with no `--ask-timeout`: `python -m eai.mcp.client --question "What is the capstone project?" --url http://127.0.0.1:3002/mcp`. Proxy log times are UTC.
- Three POSTs, all with `mcp-protocol-version: 2026-07-28`: `server/discover` (245 bytes), `tools/list` (240 bytes) and `tools/call` (310 bytes, `mcp-name: ask`, arguments only `{"question": "What is the capstone project?"}`). No `initialize` was sent.
- So the `ask` request takes the modern path (measured). This replaces the inference in 3b and 3c.
- The reply to the `ask` came after 59.88 s (02:58:45 to 02:59:52): status 200, `content-type: text/event-stream`, 5191 bytes, beginning with three `: ping` comment lines before the `message` event. The server was fresh, so the cold reranker load is included; the time was not split between retrieval, rerank and the model call. The proxy reads each reply in full, so when the pings were sent is not known, and the ping interval value was not read.
- Read in the SDK code (_streamable_http_modern.py): the pings exist so that a proxy's idle-read timeout cannot close the stream, and on this path a closed stream cancels the handler. A proxy in front of the server therefore has to allow a long response and must not buffer it.
- The client exited 0. The answer said the context does not state what the capstone project is, with three sources. The answer quality was not evaluated.

### Item 3e: processes left behind in the app container

Observed 2026-12-20, found when a new `make mcp-server MCP_TRANSPORT=streamable-http` failed with `[Errno 98] address already in use` on 127.0.0.1:3001.
- PID 23002, `python -m eai.mcp.server --transport streamable-http --port 3001 --host 0.0.0.0`, was the server from the timestamped run of 3a, started with `make mcp-server MCP_TRANSPORT=streamable-http MCP_HOST=0.0.0.0` through a pipe that stamped each line with `date`. Whether Ctrl+C was pressed on it is not recorded.
- PID 23154, `python -`, was the only other Python process, and port 3010 was in LISTEN state. This matches the fake capture listener of 3b, started with `docker compose exec -T app python -` and a heredoc. The link between the PID and the socket is inferred from the process form and the port number.
- Both were stopped with `kill` (SIGTERM) and were gone afterwards; nothing was listening on 3001 or 3010.
- A later server started without a pipe and without `-T` stopped cleanly on Ctrl+C (`stopped by Ctrl+C`, `Finished server process`) and left nothing behind. The cause of the earlier survivals was not tested; the Makefile comment already records that servers started with `-T` kept running after Ctrl+C in 2.3.4.

### Item 4b: the real client through the SSH tunnel (measured)

Measured 2026-12-20, single run.
- Server on the VM: image eai-app:prod (built 2026-12-19 01:18 UTC, 3,234,962,475 bytes; it contains eai.mcp.server and mcp 2.3.0, its entrypoint is empty and its cmd is a placeholder message). Started from ~/eai as a one-off detached run, with docker-compose.prod.yml unchanged: `docker compose -f docker-compose.prod.yml --profile cli run -d --no-deps --name eai-mcp-lab -p 127.0.0.1:3001:3001 app python -m eai.mcp.server --transport streamable-http --host 0.0.0.0 --offline`.
- Tunnel, from the laptop: `ssh -N -i ~/.ssh/oci_capstone_compute -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 3021:127.0.0.1:3001 ubuntu@<vm-ip>`.
- Client: the real client on the host, `PYTHONPATH=src python -m eai.mcp.client --question "What is the capstone project?" --url http://127.0.0.1:3021/mcp`. The host venv has Python 3.12.13, mcp 2.3.0, anyio 4.14.2, httpx 0.28.1 and pydantic 2.13.4; httpx, httpx-sse 0.4.3 and httpx2 2.16.0 are the same versions in the host venv and in the app container.
- `make mcp-ask` was not used: its Makefile comment says the client runs inside the app container, where 127.0.0.1 is the container's own loopback, so it could not reach a tunnel on the laptop's loopback (read from the comment, not run).

Results:
- On the VM, `ss -ltn` filtered for 3001 showed `127.0.0.1:3001` only, although the server inside the container was bound to 0.0.0.0.
- `curl` through the tunnel to http://127.0.0.1:3021/mcp: http_code 400, body `Missing session ID` (the server answered).
- The real client printed the answer and three sources (cloud-foundations-overview.md, capstone-progress-log.md, azure-foundations.md) and exited 0. Wall clock 07:52:55.226 to 07:53:25.036 UTC, 29.81 s, no monotonic cross-check; it includes the client's start-up on the laptop and it was the first ask on a fresh server (cold reranker load). The answer text is the same as the raw ask on the VM in item 5 (reading 5); `temperature: 0.0` in config.yml may explain it, untested.
- Reach test from the laptop with this server running, `timeout 5 bash -c "</dev/tcp/<vm-ip>/<port>"`: port 22 exit 0, port 3001 exit 124. The published port is on the VM's loopback, so this cannot tell a loopback publish from a filter in front of the VM (see item 4a for port 111).
- Server set-up on the VM, second start (log has no timestamps): imports 71.10 s, collection_check 2.01 s, embedder 6.29 s, adapter_connect 1.12 s, llm_provider 0.00 s, about 80.5 s in all. The first start took about 65.9 s (item 5), and local runs took 10.8 to 22.3 s for imports. The second start was slower than the first, so a cold file cache does not explain it; the cause is not known.
- With the bind at 0.0.0.0 the Host check is off (item 2), so the Host header `127.0.0.1:3021` is not what keeps the server private; SSH and the loopback publish are. Nothing asks who is calling once a client is through. That is Part 2.
- The provider on the VM is inferred, not read: scripts/vm-env.sh writes EAI_LLM_PROVIDER=cloudflare and the model `@cf/meta/llama-3.2-3b-instruct`, and the .env values were masked. Each ask on the VM made one call to the Cloudflare account.

### Item 5: start-up memory of the server on the 952 MB VM

How measured: labs/mcp/vm_memory_reading.sh, run on the laptop, reads over SSH and changes nothing on the VM. Each reading records `free -m`, `swapon --show`, `docker stats --no-stream`, and in the server container `memory.current`, `memory.peak`, `memory.swap.current` and `memory.events` from /sys/fs/cgroup, plus `State.OOMKilled`. The VM uses cgroup v2 (`stat -fc %T /sys/fs/cgroup` printed cgroup2fs); kernel 7.0.0-1013-oracle, 952 MB RAM, a 2 GB swapfile. Each reading is one snapshot, and the cgroup lines are two reads (current and swap), not atomic. Values below are MiB, converted from bytes.
- Server 1: `docker compose -f docker-compose.prod.yml --profile cli run -d --no-deps --name eai-mcp-lab app python -m eai.mcp.server --transport streamable-http --offline` (default bind 127.0.0.1, no published port), started 03:19:38.402 UTC. Requests went in by `docker exec -i eai-mcp-lab python - <tool> "<question>"` with labs/mcp/mcp_raw_call_lab.py on stdin, a stdlib script that sends a hand-built tools/call request with the headers and body shape of the proxy log in 3d. Its request size was 310 bytes, the size seen for the real `ask` request. It was used so that a client's own imports would not count in the container's cgroup. The search used the question "What is the capstone project?": status 200, application/json, 6287 bytes, 3.96 s (monotonic). The ask used the same question: status 200, text/event-stream, 4913 bytes, 25.20 s (monotonic; 05:06:17.534 to 05:06:43.716 by `date`).
- Server 2 is the one of item 4b (bind 0.0.0.0, published on the VM's loopback), started 07:49:21.913, with one ask from the real client through the tunnel and no search.
- The limit: docker-compose.prod.yml gives the app `mem_limit: 700m`. In the container that is `memory.max` 734,003,200 and `memory.swap.max` 734,003,200 (Docker memswap 1,468,006,400), so RAM and swap are capped separately and together could reach 1400 MiB. `memory.events` showed max 0 and oom_kill 0 in every reading.

| Reading | Taken (UTC) | Since start | VM used / available | VM swap | Lab current | Lab swap | Lab peak | docker stats (lab) |
|---|---|---|---|---|---|---|---|---|
| 1 Chroma only | 03:12:02 | no server | 289 / 662 | 154.2 | n/a | n/a | n/a | n/a |
| 2 right after start (server 1) | 03:19:41 | 2.6 s | 305 / 646 | 154.2 | 98.0 | 0 | 101.3 | 48.41 |
| 3 after set-up | 03:21:23 | 105.45 s | 441 / 510 | 441.5 | 324.4 | 280.0 | 493.9 | 198.6 |
| 4 after one search | 03:27:52 | 494.4 s | 326 / 625 | 554.8 | 277.0 | 387.2 | 493.9 | 168.7 |
| 5 after one ask | 05:06:44 | 107.1 min | 324 / 627 | 560.0 | 307.0 | 389.0 | 493.9 | 181.6 |
| 6 server 1 removed | 05:10:22 | n/a | 277 / 674 | 167.7 | n/a | n/a | n/a | n/a |
| 7 server 2 after one ask | 07:57:23 | 482.0 s | 337 / 614 | 574.1 | 295.8 | 400.2 | 476.3 | 109.2 |
| 8 server 2 removed | 08:00:13 | n/a | 270 / 682 | 169.2 | n/a | n/a | n/a | n/a |

(VM used and available are from `free -m`. The removal time of server 1 was not recorded; server 2 was removed at 08:00:10.393, taking 1.6 s, and reading 8 followed 1 s later.)

What the readings show:
- The server started and ran under the 700m limit in both runs, with no OOM kill. The peak in RAM was 493.9 MiB (server 1) and 476.3 MiB (server 2).
- Server 1's peak went from 101.3 MiB (reading 2) to 493.9 MiB (reading 3), both before any request, and stayed at 517,849,088 bytes through the search and the ask. Server 2's peak (499,429,376 bytes) was not exactly the same as server 1's. When within set-up the peak occurred is not known, and server 2 had no reading between set-up and its ask.
- After set-up the server held about 604 MiB between RAM and swap (324.4 plus 280.0); at readings 5 and 7 the total was 696.0 MiB both times, from two reads. Of that, about 389 to 400 MiB was in swap with RAM at about 300 MiB, although the container never reached its limit. This fits the VM as a whole running short of RAM and not the cgroup limit; the swappiness and the VM's memory counters were not read, so the cause is inferred.
- The VM's swap rose from 154.2 MiB to 560.0 and 574.1 MiB with a server running, and fell to 167.7 and 169.2 MiB within seconds of a removal. The drop (392.3 and 404.9 MiB) is close to the container's own swap (389.0 and 400.2 MiB); per-process swap was not read.
- The VM's available RAM stayed between 510 and 646 MiB while a server ran.
- `--offline` held: the Hugging Face line counts in the server log were 0 of 22 lines after set-up, 0 of 33 after the ask (server 1), and 0 of 34 after the ask (server 2).
- Set-up on the VM took about 65.9 s (server 1: imports 60.55, collection_check 1.59, embedder 2.90, adapter_connect 0.85 s) and about 80.5 s (server 2), against 17 to 47 s in the recorded local runs.

Unexplained, recorded as such:
- `sock_throttled` in memory.events: 0, 2, 7, 7 on server 1 (readings 2 to 5) and 4 on server 2 (reading 7). Not looked up.
- The slow imports on the VM (60.55 s and 71.10 s against 10.8 to 22.3 s locally), and that the second start was slower.
- `docker stats` and `memory.current` differ for the same container (for example 198.6 and 324.4 MiB at reading 3). That fits page cache being counted by the cgroup and not by `docker stats`, but memory.stat was not read.
- The swap stays 13.5 and 15.0 MiB above the baseline of reading 1 after the two removals. Chroma's own use also moved (2.8, 8.7, 18.6, 9.4, 17.6, 10.1 and 11.6 MiB across the readings) and was not separated from the rest.
- The first server's peak (517,849,088 bytes) and the second's (499,429,376 bytes) differ.

Not tested: the proxy variant of the Part 1 topology (the VM running only a proxy to the laptop); a repeat of set-up with a warm cache under controlled conditions; more than one request at a time; a search on server 2; memory.stat, swappiness and per-process swap; an ask through a client other than the stdlib script on the VM.

### Part 1 topology: what the measurements give for the decision (the decision is open)

- Server on the VM: measured above. It runs under the existing 700m limit only by keeping about 390 to 400 MiB in swap alongside Chroma on this 952 MB VM, with a start-up of 66 to 81 s and every ask going out to Cloudflare. Two runs, no OOM kill, no heavier load.
- Proxy on the VM forwarding to the laptop: not measured. The tunnel of items 4a and 4b needs no process of ours on the VM beyond the sshd that was already running; a proxy process was not tested, and neither was how the VM would reach a laptop behind NAT.

Decision (confirmed 2026-12-22): the server runs on the VM as a compose service, not as a proxy to the laptop. It was built in 2.6.4.

## 2.6.3 Build results (Part 1 in code)

Branch `build/2.6.3-remote-access-part-1`. Every figure is a single run in the app container unless it says otherwise.

### Item 1: the Host and Origin check on a 0.0.0.0 bind

- [read] SDK mcp 2.3.0: `TransportSecuritySettings` (`mcp/server/transport_security.py`) has `enable_dns_rebinding_protection`, `allowed_hosts` and `allowed_origins`; `MCPServer.run` accepts `transport_security` (`mcp/server/mcpserver/server.py`). With no settings the middleware does not check (transport_security.py line 48). The auto-enable for 127.0.0.1, localhost and ::1 that the 2.6.1 notes cite from `lowlevel/server.py` lines 753-760 is right for the streamable-http path; the same-looking block in `mcpserver/server.py` (lines 1164-1167) is inside `sse_app`.
- [decided] `app.py` passes `transport_security()` to `server.run`: protection on, `ALLOWED_HOSTS` = `127.0.0.1:*`, `localhost:*`, `[::1]:*`, and `ALLOWED_ORIGINS` = the same three with `http://`. Fixed lists, no flag and no `config.yml` setting. Why: the VM service is to be published on `127.0.0.1` only and reached through an SSH tunnel, so loopback names are the only legitimate ones; a flag is extra surface until a real hostname needs one.
- [measured] `tests/mcp/server/test_mcp_server_host_check.py`: the real server as a child process with `--host 0.0.0.0`, requests from inside the container, Host or Origin set by hand. Before the change: 1 passed, 2 failed (a foreign Host got 200 instead of 421, a foreign Origin 200 instead of 403), 31.97 s. After: 3 passed, 26.36 s. The test that sends Host `127.0.0.1:<port>` passes both before and after by design; it guards against a list that is too strict.
- [read] `127.0.0.1:*` allows any port, so a Host with a port other than the server's is also accepted.
- Not tested: `[::1]`, a real SSH tunnel client against the new check (the test sends the Host a tunnel client would send), upper-case names, a trailing dot.

### Item 2: the abandoned ask

- [read] A thread cannot be stopped from outside, `run_ask` runs in one, and the tools were plain `def`. So the server can answer the client at a time limit or at a disconnect and refuse a second ask until the first thread has ended; it cannot stop the work.
- [read] anyio's `to_thread.run_sync` releases its `CapacityLimiter` slot when the waiting task is cancelled (`async with limiter` wraps the `CancelScope`, `_backends/_asyncio.py` around line 2603; the lines between were not read), so a limiter of 1 would not cap abandoned threads. [decided] `AskLimiter` (`src/eai/mcp/server/ask_limit.py`) keeps its own flag, set before the thread starts and cleared by the thread itself in a `finally`.
- [decided] `ask` is an `async def` that runs `run_ask` through `AskLimiter.run`, inside `anyio.fail_after(limit)` with `abandon_on_cancel=True`; the flag is `--ask-time-limit SECONDS`.
- [chosen, not measured] 240 s default: above the longest ask time known (51.6 s in 2.6.2, which is not a total) and under the client's own ask timeout of 300 s (`DEFAULT_ASK_TIMEOUT`, `consumer.py` line 30), so the client sees the server's error.
- [decided] A second ask while one is running is refused with an error and does not wait. Why: the thread holding the guard is usually abandoned work that runs until the provider timeout (up to 120 s by default), a waiting call holds a connection on a 952 MB VM, and the expected use is one person through a tunnel. The user kept the refusal on 2026-12-21; waiting inside the same limit is a lead for 2.6.7.
- [decided] `llm.timeout` (default 120, `LLMConfig` and `config.yml`) is passed to both providers, so the thread behind an abandoned ask ends by itself. [read] Before this the Ollama client had no timeout, and the Cloudflare provider had 60 s as the `urlopen` timeout, which limits each blocking socket operation and not the whole call. [chosen, not measured] 120.
- [measured] Unit tests (`test_mcp_server_ask_limit.py`: no server, a fake pipeline blocking on a `threading.Event`): 5 passed in 2.15 s. A cancelled call returned in under 2 s while the guard stayed busy, and the guard cleared when the thread ended. They failed before only because the class did not exist.
- [measured] End-to-end (`test_mcp_server_ask_limit_end_to_end.py`): the real server with `--ask-time-limit 1`, a model stub holding each answer for 8 s, over HTTP. The client got an error containing "took longer than 1 s" in under 6 s (the test asserts only the bound, not the elapsed time), the stub received the request afterwards, and a second ask was refused and never reached the stub. 1 passed in 55.92 s. With the limiter call replaced by a direct `run_ask` for one run, the test failed at the `isError` assertion (1 failed in 67.06 s); `app.py` was then restored from the commit.
- Not tested: a real stalled Ollama call cut by `llm.timeout` (the provider tests check only that the value reaches the client constructor); a real ask time on the VM; the first ask on a cold server, where the set-up wait (66 to 81 s on the VM in 2.6.2) counts against the limit; a call cancelled while it waits for a free slot in anyio's thread pool (40 by default), after which the guard would stay busy.

### Checks

- `make test-fast` after the wiring: 840 passed, 104 deselected in 122.49 s. An earlier run, before the registration tests were updated, gave 823 passed and 3 failed: two registration tests that compare the exact arguments of `server.run`, which now include `transport_security` (my miss: I had run only the new files), and `test_scan_sees_a_process_whose_command_line_names_the_hello_server`, which passed alone and in the next fast run and was not explained.
- Full run (`make test`, app container, Ollama reachable): 944 passed, 1 xfailed, 1 xpassed in 1553.93 s. Baseline: 915 passed, 6 skipped, 1 xfailed in 582.21 s. The six real-model tests, skipped on CI because the runner has no Ollama, ran locally this time: 944 + 1 xpassed = 945 = 915 + 6 + 24 new tests (arithmetic, not otherwise checked). The extra time is probably those model calls: two files with the real model took 299.34 s in a rerun (10 passed, 1 xfailed, 1 xpassed); not measured further.
- The xpassed test is `test_known_answer_generation[oci-compute-shape-generation-primacy-bias]` in `tests/rag/test_generation_quality.py`, marked xfail for a llama3.2 limitation, so it depends on the model's output. It was not compared against the branch before 2.6.3; recorded as an observation, not as a regression or a fix.
- [measured] CI on PR #183 (no Ollama): 939 passed, 6 skipped, 1 xfailed in 761.30 s, as predicted (single run). The six skips are the real-model tests.
- ruff check and format check pass on 245 files: 240 plus 5 new Python files.

### Leads for 2.6.7 (from 2.6.3)

- A second ask that waits for the guard inside the same time limit instead of being refused (needs the thread to wake an async waiter, and a rule for two waiters). The user kept the refusal on 2026-12-21.
- `search` under abandoned or concurrent load: not measured; add a limit only if a measurement shows it is needed.
- The lead "reorganize scripts/mcp/* under subfolders (client, server, hello)" means `labs/mcp` (the user corrected it on 2026-12-21); `scripts/mcp` does not exist, and the package is `src/eai/mcp`.
- `llm.timeout` against a real stalled call; the 240 s and 120 s defaults against measured ask times on the VM.
- An `--allowed-host` flag, only when a real hostname needs one.
- The thread-pool edge of `AskLimiter` (a stuck guard), the single failure of the hello scan test, and the xpass above.
- `CHANGELOG.md` was not touched in 2.6.3: the 2.6 entries go in at 2.6.6 (Review), maybe 2.6.7 (user, 2026-12-21).

## 2.6.4 Build results (VM service)

Measured 2026-12-21 and 2026-12-22 (UTC timestamps in the VM logs). Every figure is a single run unless stated. VM 1 is capstone-compute-01 (the Terraform-managed one), VM 2 is capstone-compute-02; both VM.Standard.E2.1.Micro, 952 MB.

Merged as PR #184 (CI 950 passed, 6 skipped, 1 xfailed in 681.40 s).

### What was built
- Service `mcp` in `docker-compose.prod.yml`: image `eai-app:prod`, no profile (so `up` and `down` manage it), `restart: unless-stopped`, `mem_limit: 700m`, published only as `127.0.0.1:3001:3001`, same environment and volume as `app` through YAML anchors, waits for a healthy Chroma. `tests/deploy/test_compose_prod_mcp_service.py` parses the file (11 tests; 9 failed with KeyError before the service existed, 11 passed after).
- `make deploy-mcp-up` (runs `deploy-sync`, then `up -d mcp`, no `--wait`) and `make deploy-mcp-down` (`stop mcp`). `deploy-up` stays Chroma-only.
- Decisions: `mem_limit` 700m because it is the only value measured (see below); `--ask-time-limit` (240 s) and `llm.timeout` (120 s) left at their defaults, since the measured ask times are far below them. Neither was tested against a real stall.

### Code on the VM
- `make deploy-image` from this branch: 2m18.052 s to VM 1 and 2m19.853 s to VM 2 (`time` on the laptop). On VM 1 the image shows `--ask-time-limit` with default 240 in `--help`, and `config.yml` line 21 has `timeout: 120` (read with `docker run`, not run as a service).

### Start-up and the healthcheck (VM 1, three cold starts)
- First start, polled every 5 to 6 s: at the first poll (21:57:16) port 3001 was listening and the container was `healthy`; the `setup llm_provider` log line appeared between 21:58:02 and 21:58:08. Logged set-up steps added up to 71.50 s; the two later starts gave 73.28 s and 70.48 s. I did not poll before the port opened, so how long it took to open is unknown.
- So `healthy` means the port accepts connections, not that set-up has finished: for about a minute a client can connect and its first ask waits for the set-up. `--wait` is therefore not used. `start_period` was lowered from 30s to 5s because the check passed on the first poll. After the change `make deploy-mcp-up` recreated the container (fourth cold start, single run, container started 2026-12-22 06:07:38 UTC): `docker inspect` showed `start_period_ns=5s` and `restarts=0`; polled every 5 to 6 s, health was `starting` until 06:07:52 and `healthy` at 06:07:58, so the check passed within 20 s of the start (when the port opened is unknown, the check runs every 10 s); the `setup llm_provider` line appeared between 06:08:59 and 06:09:05, 81 to 87 s after the container started (the logged set-up steps were not read). One ask through the laptop tunnel afterwards took 1m14.484 s (`time`, correct 512m answer); when the client started relative to the end of set-up was not recorded, so it is not counted as a warm or a cold sample.
- A healthcheck that proves readiness was not found: a log line cannot be read from inside the container, and an HTTP request would not show whether set-up is done (not tried).

### Memory (VM 1, cgroup v2, `memory.peak` and `memory.swap.peak`; 1 MiB = 1,048,576 bytes)
- Run A (start-up and two asks, no restart): RAM peak 532,930,560 bytes (508.2 MiB), swap peak 445,190,144 bytes (424.6 MiB), `oom` 0, `oom_kill` 0, `sock_throttled` 0 (non-zero in 2.6.2, unexplained, so this difference is unexplained too).
- Run B (restart, then one ask): before the ask 468,262,912 bytes (446.6 MiB) RAM and 76,468,224 bytes (72.9 MiB) swap; after the ask 522,993,664 bytes (498.8 MiB) and 428,347,392 bytes (408.5 MiB); `oom` and `oom_kill` 0. Start-up alone barely uses swap; the ask drives it.
- With the 2.6.2 peaks (493.9 and 476.3 MiB) that is four runs under 700m with no OOM kill, about 190 MiB of RAM headroom at the highest. The limit caps RAM and swap separately.
- Point readings, not peaks: after set-up (22:00:43 UTC) the server container showed 177.4 MiB in `docker stats` and VM swap was 458.4 MiB; after the first ask 147.8 MiB and 585.9 MiB. VM swap with only Chroma was 166.1 MiB before the start.

### Ask times (client `time`, so they include connect and Python start-up)
- Warm, laptop through the tunnel: 29.18 s (answer was a retrieval miss on that question's wording) and 31.27 s (correct answer, 512m).
- Cold, about 9 s after the process started: 1m44.105 s (correct answer). The client was started a few seconds after `docker restart` returned, so process start to answer is about 113 s.
- 38.09 s after a restart; whether set-up had finished is unknown, so it is not counted as a warm sample.
- The longest measured ask is 104.1 s against the 240 s limit; the defaults were kept, not proven.

### A stop during an ask
- A restart was issued while an ask was running; the client reported `RemoteProtocolError: Server disconnected without sending a response` after 14.7 s. The server log shows `Shutting down` at 22:13:33, the `Batches` output continuing afterwards, and the new container starting at 22:13:45. `restarts=0`, `oomkilled=false`, `exit=0`.
- Inferred, not confirmed: the process was killed when Docker's 10 s stop timeout ran out. The order of the commands was not recorded exactly. An earlier guess that connecting just after a restart fails was not supported: a client connecting 9 s after a start got an answer.
- Do not stop or restart the server during an ask (also true for `deploy-mcp-down`).

### deploy-smoke with the server up
- `SMOKE PASSED` in 81.25 s (`time`), server idle. Host available memory 700 MB and swap 666 MiB after the one-off container exited; the peak while it ran was not captured. After the run the server and Chroma had `restarts=0` and `oomkilled=false`.

### The path from a second machine
- VM 2 reaches port 22 on VM 1 (`/dev/tcp` check). Agent forwarding (`ssh -A`) was used so the private key is not copied to VM 2; a local `ssh-agent` had to be started first (`eval "$(ssh-agent -s)"; ssh-add ~/.ssh/oci_capstone_compute`).
- The block that ran, from the laptop (client in the `eai-app:prod` container with host networking, so it can reach the tunnel on VM 2's loopback):
  `ssh -A -i ~/.ssh/oci_capstone_compute -o IdentitiesOnly=yes ubuntu@<vm2-ip> "ssh -f -N -o ExitOnForwardFailure=yes -L 3021:127.0.0.1:3001 ubuntu@<vm1-ip> && sleep 2 && time docker run --rm --network host eai-app:prod python -m eai.mcp.client --question '...' --url http://127.0.0.1:3021/mcp; pkill -f 'ssh -f -N.*3021'"`
- Result: the correct 512m answer in 37.14 s (`time` on VM 2, warm server). The trailing `echo` did not print: `pkill -f` matched its own remote shell. The tunnel was gone afterwards (no `ssh -N` process, nothing on 3021). A safer pattern such as `pkill -f '[s]sh -f -N.*3021'` was not tried.
- `make mcp-ask` runs inside the app container, so it cannot reach a tunnel; the host client or a host-network container is needed.

### Not done
- The OCI security list and VM firewall were not read; only 22 answered from outside in 2.6.2.
- `deploy-query` or an ask running beside the server (only an idle server during smoke), and the memory peak while smoke runs.
- The `mcp` service with a second client at once (not measured).

### Leads for 2.6.7 (from 2.6.4)
- Stop and restart during an ask: the 10 s grace period; `stop_grace_period` or a drain, as a design change.
- A readiness check that proves set-up is done.
- Memory with a one-off container (`deploy-query`, smoke) beside the server; the peak during smoke; `docker stats` against `memory.peak`.
- Add the cgroup memory lines to `deploy-status` (optional).
- The `pkill` pattern for the second-machine block, or a control-socket tunnel closed with `ssh -O exit`.
- `.PHONY` in the Makefile may lack some older `deploy-*` targets (only the four seen in grep were checked).

## 2.6.5 Test results (Part 1)

Branch `test/2.6.5-remote-access-part1`. Measured 2026-12-22. Every figure is a single run. Merged as PR #185 (CI 957 passed, 6 skipped, 1 xfailed in 782.25 s).

### Test coverage
- 2.6.3 behaviours (Host and Origin check, ask time limit and one ask at a time, `llm.timeout`) and the 2.6.4 compose service already had tests; none were added for them.
- New: `tests/deploy/test_makefile_mcp_targets.py` (7 tests) for `deploy-mcp-up` and `deploy-mcp-down`. It reads the Makefile as text because the app container has no `make`. 7 passed in 1.46 s. With the Makefile broken on purpose (`deploy-sync` dropped, `--wait` added, the service name removed from `stop`, both names removed from `.PHONY` and from `help`) 7 failed; the Makefile was then restored.

### Checks against the baselines
- `make test-fast` (local): 859 passed, 105 deselected in 136.97 s. Baseline: 852 passed, 105 deselected in 156.22 s.
- `ruff check` and `ruff format --check`: clean, 247 files (246 before).
- Full suite: left to CI (baseline 950 passed, 6 skipped, 1 xfailed in 681.40 s); not run locally in 2.6.5.

### Second machine
- Laptop, through the SSH tunnel in the README, host client, started 2026-12-22T09:23:17Z: the answer was 512m with sources oci-deployment-overview.md and containerization-overview.md, 33.778 s (`time`, includes client start-up). The `mcp` container had been up and healthy for about 3 hours.
- The run from VM 2 was not repeated; see "2.6.4 Build results".

## 2.6.6 Review results (Part 1)

Branch `review/2.6.6-remote-access-part1`, 2026-12-22. The diffs of the 27 files changed by Story 2.6 (`7c65ba3..da949c7`) were reviewed. No file was renamed or deleted, so there were no moved paths to search for. No functional fault was found in the code diffs. Merged as PR #186 (CI 957 passed, 6 skipped, 1 xfailed in 752.71 s).

| # | Finding | Outcome |
|---|---|---|
| F1 | Compose memory comment older than the 2.6.4 figures | fixed |
| F2 | README did not say what `deploy-mcp-up` needs on a clean VM | fixed |
| F3 | Two lab scripts said they were not merged | fixed |
| F4 | These notes were titled as the 2.6.1 study only | fixed |
| F5 | The Part 1 topology decision was not recorded | fixed |
| F6 | The Makefile test did not use the shared `REPO_ROOT` | fixed |
| F7 | No CHANGELOG entry for Story 2.6 | fixed |
| F8 | No portfolio section for Story 2.6 | fixed |
| F9 | `vm_memory_reading.sh` reads only the lab container | deferred to 2.6.7 (`deploy-status`) |
| F10 | README still said access from a VM was not supported | fixed |
| F11 | Server version not bumped for the 2.6.3 behaviour | deferred to 2.6.7 |
| F12 | Some open leads were not in the lead lists | fixed (list below) |

Checks, all single runs:
- `make test-fast`: 859 passed, 105 deselected in 95.77 s (136.97 s in 2.6.5; time difference not explained).
- Full suite (`make test`, Ollama running): 962 passed, 1 xfailed, 1 xpassed in 1237.65 s. The last local run (2.6.3) was 944 passed, 1 xfailed, 1 xpassed in 1553.93 s: the 18 more are the compose (11) and Makefile (7) tests; the time difference is not explained.
- `ruff check` and `ruff format --check`: clean, 247 files.
- Golden set (`make rag-eval`, 1 run per case): 7 pass, 0 fail, 2 xfail, MRR 0.81, hit and recall 1.00, as the baseline.
- `capstone_docs` after re-indexing: 1836 total / 98 primary, the same before and after the full suite.

## Leads for 2.6.7 (combined list, from the 2.6.6 review)

- VM service: stop or restart during an ask (10 s grace period); a readiness check that proves set-up is done; memory with a one-off container beside the server; a second client at once; the OCI security list and VM firewall (not read).
- Ask limit: a second ask that waits instead of being refused; `search` under concurrent load; `llm.timeout` against a real stall; the `AskLimiter` thread-pool edge.
- Tests: the model-dependent xpass; the single failure of the hello scan test.
- Measurements: slow set-up on the VM; left-behind processes; the proxy topology (not measured).
- `deploy-status`: add the cgroup memory lines for the `mcp` service (`labs/mcp/vm_memory_reading.sh` reads only the lab container `eai-mcp-lab`).
- Older: duplicated cache folder names; the private `_load_cross_encoder` import; split `src/eai/rag/pipeline.py`; the unused "overwrite" option; the "for v1" wording; a `--compare` re-run; the analysis tools line; the settings package; VM index refresh.
- From the user: subfolders for `labs/mcp`; dynamic registrations; clean the renamed cache paths on the VM; bump the patch version in `src/eai/mcp/server/__init__.py`.

## 2.6.7 results

- MCP server version 1.0.0: merged as PR #187 (CI 957 passed, 6 skipped, 1 xfailed in 809.40 s).
- `make deploy-status` shows the `mcp` cgroup memory (2026-12-23, single reading): current about 161 MiB, peak 501 MiB, swap 439 MiB, no OOM kill. The first recipe failed on the VM (a second `cd eai`), so each Compose call now runs in a subshell.
- `deploy-status` memory lines: merged as PR #188 (CI 958 passed, 6 skipped, 1 xfailed in 482.07 s).
- Small cleanups: merged as PR #189 (CI 960 passed, 6 skipped, 1 xfailed in 384.59 s).
- Unused registry `overwrite` option removed: merged as PR #190 (CI 959 passed, 6 skipped, 1 xfailed in 459.39 s).
- Plugins load on the first lookup: merged as PR #191 (CI 966 passed, 6 skipped, 1 xfailed in 520.23 s). All five families load in 8.06 s, was 9.46 s (median of 3).
- `from_config` renamed to `config_runner`: merged as PR #192 (CI 966 passed, 6 skipped, 1 xfailed in 620.77 s).
- `rag/pipeline.py` split into `ingestion` and `query`: merged as PR #193 (CI 966 passed, 6 skipped, 1 xfailed in 528.62 s).

### MCP lab files: old and new names (2.6.7)

The labs moved from `labs/mcp/` into subfolders and were renamed. Earlier notes use the old names.

| Old file (was in `labs/mcp/`) | New path under `labs/mcp/` |
|---|---|
| `mcp_hello_server.py` | `hello/server.py` |
| `mcp_hello_client.py` | `hello/client.py` |
| `mcp_client_lab.py` | `client/use_server_tools.py` |
| `mcp_client_lab_modes.py` | `client/connect_modes.py` |
| `mcp_client_lab_stub.py` | `client/ask_with_stub.py` |
| `mcp_client_lab_tools.py` | `client/llm_tool_choice.py` |
| `mcp_http_client_lab.py` | `client/http_from_host.py` |
| `mcp_raw_call_lab.py` | `client/raw_tool_call.py` |
| `mcp_server_prototype.py` | `server/prototype.py` |
| `mcp_prototype_errors.py` | `server/prototype_errors.py` |
| `mcp_prototype_probe.py` | `server/prototype_probe.py` |
| `mcp_disconnect_lab.py` | `server/disconnect_cancel.py` |
| `mcp_http_host_lab.py` | `server/http_bind_address.py` |
| `mcp_http_proxy_lab.py` | `server/http_logging_proxy.py` |
| `mcp_stdio_spy_lab.py` | `server/stdio_logging_spy.py` |
| `mcp_backends_lab.py` | `server/vector_backends.py` |
- MCP labs grouped into subfolders and renamed: merged as PR #194 (CI 966 passed, 6 skipped, 1 xfailed in 549.54 s).
- Lead for a later story (not 2.6.7): rename, merge or split test files so they are consistent, for example across the plugin families.
- Model cache check reads the names from `config.yml`: merged as PR #195 (CI 972 passed, 6 skipped, 1 xfailed in 375.25 s).
- VM model changed to Granite micro: merged as PR #196 (CI 972 passed, 6 skipped, 1 xfailed in 375.45 s).
- Readiness check: `--ready-file` is written after a successful set-up and the `mcp` healthcheck requires it and the listening port; `start_period` is 180 s. Deploy the image before the compose file, because an older image rejects the flag.
- Readiness check: merged as PR #197 (CI 977 passed, 6 skipped, 1 xfailed in 501.09 s).
- A second `ask` now waits inside the same time limit and a third is refused, which replaces the 2026-12-21 choice to refuse the second.
- The `AskLimiter` thread-pool edge is fixed: reproduced with the pool set to 1 thread, the guard stayed busy before the change.
- Queued ask: merged as PR #198 (CI 981 passed, 6 skipped, 1 xfailed in 446.44 s).
- The wait is now a queue in arrival order (`--ask-max-waiting`, default 3), woken by an event instead of polled; queue length, wait and run time are logged. Waiting counts against the 240 s limit, so a late place in the queue can give up before it starts. A restart drops the queue.
- `AskLimiter` became `CallLimiter` in `call_limit.py`: it runs any function, allows `max_running` places and guards `search` too (1 running, 10 waiting, 240 s). The numbers are chosen, not measured. Behaviour change: up to 40 searches could run at once before.
- Tools are plain functions under `@limited` (`limited_by` in `call_limit.py`): the function name picks its limits from `TOOL_LIMITS` in `app.py`, or `DEFAULT_LIMITS`; the `--<tool>-*` flags come from the same table.
- The call limiter and FIFO queue: merged as PR #199 (CI 1001 passed, 6 skipped, 1 xfailed in 537.55 s).
- Scripts: `eai.scripts` now has `rag/` (`rag_eval`, `rag_query`) and `vector_db/` (`check_chroma`, `check_qdrant`, `check_pgvector`, `check_persistence` was `persistence_check`, `reset_vector_db`, `compare_vector_dbs` was `vector_db_comparison`). `check_ollama`, `check_env_sync`, `fill_model_cache` and `measure_chunking_and_batching` stay at the top. The VM needs the new image for `deploy-query`.
- Scripts layout: merged as PR #200 (CI 1001 passed, 6 skipped, 1 xfailed in 412.24 s).
- Tests: one file for each source module or plugin, `test_base.py` for shared behaviour, fakes shared by a folder in `<folder>_helpers.py`. Earlier entries here name the old files.
- Tests layout: merged as PR #201 (CI 1001 passed, 6 skipped, 1 xfailed in 495.72 s).
- Close-out docs: merged as PR #202 (CI 1001 passed, 6 skipped, 1 xfailed in 443.97 s).

### VM 1 checks (2.6.7, single runs)

- Index refresh after the registry and pipeline changes: 13m41s, 21 files, 0 errored, 1848 chunks upserted, 42 orphaned.
- One `ask` through the tunnel answered in 56 s, from a testing note rather than the source document (L5 below).
- Golden set, 3 repeats, Cloudflare models (pass/fail/xfail/xpass, keyphrase): Llama 3.2 3B (retired) 6/1/1/1, 0.86; Granite micro 5/2/1/1, 0.71; Llama 3.1 8B fp8-fast 5/2/1/1, 0.71; Gemma 4 4/3/1/1, 0.62, 1 flaky. Hit@5 and Recall@5 1.00 and MRR 0.81 for all four.
- Final redeploy (image of PR #201 main, then the compose file): `mcp` healthy within 4 minutes; `deploy-smoke` passed with 1848 chunks; `deploy-query` ran under its new module path. `memory.peak` 492 MiB of 700 MiB, swap 217 MiB, no OOM kill.

## 2.6.7 open items and outcomes

| ID | Item | Outcome | Reason or record |
|---|---|---|---|
| C1 | An old line about extra code-analysis tools | dropped | no tool was named; ruff runs |
| C2 | Redeploy the second VM | not done | it only runs Chroma |
| A1 | A restart of `mcp` cuts off a running `ask` | accepted | documented |
| A2 | `llm.timeout` not tested on a real stall | accepted | the limit is in place |
| A3 | `AskLimiter` could stay busy after a cancel while queued for a thread | fixed | reproduced first; PR #198 |
| A4 | A `known_failing` test sometimes passes | accepted | depends on the model's wording |
| A5 | The hello scan test failed once | accepted | single occurrence |
| A6 | The proxy topology was not measured | accepted | the server runs on the VM |
| A7 | Notebooks and MCP labs not re-run after the renames | closed | their `eai` imports resolve and `client/use_server_tools.py` ran to the end; notebooks not executed |
| S1 | OCI security list and VM firewall not reviewed | deferred | security stage |
| S2 | No authentication on `mcp` | deferred | security stage; SSH tunnel until then |
| P1 | Memory peak with a one-off container beside `mcp` | deferred | performance stage |
| P2 | A second client, or many calls at once | deferred | performance stage; calls are now limited and queued |
| P3 | Slow set-up on the VM | deferred | performance stage |
| P4 | Left-over processes in the app container | deferred | performance stage |
| P5 | Local Chroma was OOM-killed once at 512 MB during a full test run | deferred | performance stage |
| L1 | A second `ask` waits instead of being refused | done | PRs #198 and #199 |
| L2 | Readiness check that proves set-up finished | done | PR #197 |
| L3 | Consistent test files | done | PR #201 |
| L4 | Consistent script names and subfolders | done | PR #200 |
| L5 | `ask` answered from a note about testing | deferred | later story on retrieval quality |

The older leads are closed by PRs #187 to #196, and the `--compare` re-run is recorded in `notes/rag-evaluation-overview.md`.
