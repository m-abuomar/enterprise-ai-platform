# Remote access to the MCP server: study (Story 2.6.1)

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
