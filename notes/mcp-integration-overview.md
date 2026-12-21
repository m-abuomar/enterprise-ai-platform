# MCP integration (Story 2.4)

What is true now about connecting a client or a host to the `eai` server. The dated record of what was tried is in `mcp-overview.md` and `capstone-progress-log.md`. Labels: observed (seen in a run), read in code, inferred, not tested. Figures are single runs unless stated.

## Scope
- In scope: the two tools (`search`, `ask`), the eight resources, stdio and streamable HTTP, the client and its exit codes, one host result, known limits.
- Out of scope: remote access and authentication (Story 2.6).

## Setup
- The app container is up (`make up`). The server runs inside it.
- The embedding model and the reranker model load from the `hf-cache` volume (`HF_HOME=/hf-cache`). Both folders must exist in `/hf-cache/hub`: `models--sentence-transformers--all-MiniLM-L6-v2` and `models--cross-encoder--ms-marco-MiniLM-L-6-v2` (observed 2026-12-08).
- First download: on a new machine run `make hf-cache-fill` once while online. It loads both models by name. Run once on the clean clone of 2.4.5 with an empty `hf-cache` volume: 1m29 s, it printed `both models cached` (single run, observed). Not run on a volume that already holds the models, and not run on the VM. Since 2.5.7 it runs `eai.scripts.fill_model_cache`, which takes the names from `config.yml`; the run above used the earlier inline call. The new module ran once on 2026-12-19 on a volume that already held the models: 25.6 s, `both models cached` (single run, observed).
- Filling the index: on a clean clone the index is empty. Locally run `make rag-demo` (it indexes `notes/` and runs a sample query); on the VM run `make deploy-index`. Observed once on a clean clone: 19 files loaded, 1 skipped, 1480 chunks, 1m30 s. Production holds 1367 chunks; the user says it was indexed before notes were added (not checked).
- Set-up of the server (imports plus the embedder) ended 16 to 43 s after the start in the single starts recorded outside the full test run (observed: 16.26 s in a test module, 42.75 s with Goose); three set-ups inside the full test run took 32 to 50 s. Import time alone varied from 7 to 36 s; the cause was not found. The HTTP port opened after 13 to 47 s in runs of different server versions (dated in `mcp-overview.md`), so an open port is not proof that set-up has ended.

## Starting the server
- Command, inside the container: `python -m eai.mcp.server [--transport {stdio,streamable-http}] [--port PORT] [--host HOST] [--setup-wait SECONDS] [--offline]` (observed in `--help`). `--port` and `--host` apply to streamable-http only.
- Make target: `make mcp-server` with `MCP_TRANSPORT`, `MCP_PORT`, `MCP_HOST`, `MCP_OFFLINE=true` and `FORCE=1`.
- HTTP endpoint: `/mcp`, port 3001, published on localhost (from the notes, not re-checked today).
- `--setup-wait SECONDS`: how long a call waits for set-up before it fails. Default 600; 0 fails at once while set-up is running. Negative values, `nan`, `inf` and non-numbers are rejected with exit 2 (observed for `-1`, `nan`, `inf`, `abc`).
- Before set-up ends, the server answers `server/discover` and `tools/list` (observed with Goose over stdio: answered at 2.11 s to 3.24 s while set-up ended at 32.74 s to 40.73 s). A tool call sent during set-up waits and is then answered (observed once: sent at 15.74 s, answered at 33.60 s, 0.9 s after set-up ended).
- A failed set-up is logged once as `cannot start: <Type>: <reason>`, and every call returns that error. Read in code and unit tests; not run against a real failure.
- `--offline` sets `HF_HUB_OFFLINE=1` in the server process only. In 5 alternating runs per setting the embedder loaded in 5.06 to 5.38 s without it and 0.25 to 0.31 s with it, and the log had 32 lines naming huggingface.co without it and 0 with it (observed, one machine). With a model missing from the cache the set-up fails (stated in `--help`; not tested on a real server).
- `make mcp-server MCP_OFFLINE=true` first checks that both model folders exist and stops with the missing folder's name if not (observed with a made-up folder name). `FORCE=1` skips the check. The check tests that the folders exist, not that the downloads finished.
- First-download caveat: with `--offline`, a model missing from the cache is not downloaded, so the set-up fails and every call returns the `cannot start` error (not tested locally; the README says the VM showed a reranker load failing in offline mode with the model uncached). `make hf-cache-fill` fills the volume for every Python process in the app container, not only the MCP server. The VM has its own switch, `make vm-env VM_ACTION=offline-on`, and its own fill step, `make deploy-cache-fill` (2.5.7).
- Stated in the README, not re-run in 2.4.6: in two local runs with both models cached the log showed no Hugging Face requests, the embedder loaded in 0.55 s and 0.34 s, and the reranker loaded offline on the first `ask`, which returned an answer.

## The two tools (read in code unless marked run)
- `search(query, k=None, doc_type=None)`: nearest chunks in raw distance order, no reranking, no generation. Each hit has `id`, `source`, `chunk_index`, `doc_type`, `text`, `distance`.
- `ask(question, k=None, doc_type=None)`: answer through the full pipeline (retrieval, rerank when enabled, generation). Result: `answer`, `sources`, `contexts`. Sources follow the pipeline's order and are not deduplicated. Slower: it calls the language model and may load the reranker on the first call. Recorded `ask` times: 49 to 130 s.
- `k`: omitted means `retrieval.top_k` (5 in `config.yml`, observed). The maximum is `retrieval.max_results` (50). `ask` rejects a `k` outside 1 to 50 with `k must be between 1 and 50, got N`. For `search` the adapter rejects it (message not seen).
- `doc_type`: `primary`, `meta`, omitted, or an empty string (whole corpus; the empty string was seen working through Goose). Any other value gives `unknown doc_type '<value>'; use 'primary' or 'meta'` (run: client exit 1). With `doc_type` omitted, `ask` searches the whole corpus and ignores the configured `retrieval.doc_type`.
- Other errors: empty query or question (`... must not be empty`), empty collection (`the collection is empty`). Not run.
- The tool descriptions a host shows are the function docstrings (inferred). They name `primary`, `meta` or omitted and give no number for the `k` maximum, and they do not mention the empty string. In the Goose runs the model sent `k: 30`, `k: 10` and an empty `doc_type`, and gave wrong answers; that is model behaviour.

## The eight resources (run: `--list-resources`)
All have the mime type `application/json`.
- Fixed: `eai://sources`, `eai://chunks`.
- Templates: `eai://sources/type/{doc_type}`, `eai://sources/source/{source}`, `eai://chunks/type/{doc_type}`, `eai://chunks/source/{source}`, `eai://chunks/source/{source}/{chunk_index}`, `eai://chunks/chunk/{chunk_id}`.
- Read through the client with `--read-resource URI`. Not tested: `eai://chunks` through the client on the production collection (about 0.7 MB when VS Code read it, in the 2.4.2 Lab).
- Errors from a resource (stated in the README since 2.2, not re-run in 2.4): an unknown source, chunk id or `doc_type`, or a bad `chunk_index`, gives MCP error -32602; a failing backend gives -32603 with the reason. Resources and the lookups behind them work on Chroma only; the Qdrant and pgvector backends were not run.

## Transports
- stdio: the client or host starts the server itself. Inside Docker the command is `docker compose --project-directory <project folder> exec -T app python -m eai.mcp.server`. `-T` is needed. Without the folder, `docker compose` printed `no configuration file provided` when started from another folder (observed).
- streamable HTTP: `--transport streamable-http --port 3001 --host 0.0.0.0`, endpoint `/mcp`.
- The port opens before set-up ends, so an open port does not mean ready.
- HTTP binds `127.0.0.1` inside the app container by default and the `app` service publishes `127.0.0.1:3001`. A server bound to `127.0.0.1` inside the container got no reply from the host through that port; bound to `0.0.0.0` (`MCP_HOST=0.0.0.0`) it answered (single runs, 2.3.4). The published port stays on the host's loopback either way (stated in the README, not re-run in 2.4.6). Since 2.6.3 the server also passes its own Host and Origin check to the SDK (loopback names only), so the check is on for a 0.0.0.0 bind too; details in `notes/remote-access-overview.md`.
- HTTP mode runs `docker compose exec` without `-T` so that Ctrl+C reaches the server, so it needs a terminal; stdio keeps `-T`. Over stdio, logs go to stderr and nothing else prints to stdout (stated in the README, not re-run in 2.4.6).
- Raw HTTP clients must accept both reply forms. A call that waited for set-up came back as an event stream (`: ping`, `event: message`, `data: {json-rpc}`); a later call came back as plain JSON (observed in one run). Why the SDK chooses between them, and the response `Content-Type`, were not checked.
- Raw HTTP requests need `params._meta` and matching `Mcp-Method` and `Mcp-Name` headers (see `tests/mcp/server/test_mcp_server_http_raw.py`).
- Not tested: `server/discover` over stdio for hosts other than Goose.

## The client and its exit codes
`python -m eai.mcp.client` takes one of `--question`, `--list-resources`, `--read-resource URI`, and optionally `--k`, `--doc-type`, `--show-hits`, `--url`, and the limits below. Without `--url` it starts the server over stdio. Make target: `make mcp-ask`; the whole path is `make mcp-end-to-end`.

| Limit option | Default (read in code) |
|---|---|
| `--start-timeout` | 150 s (an estimate, from a connect of 26 to 38 s in the 2.3.2 Lab) |
| `--search-timeout` | 60 s |
| `--ask-timeout` | 300 s |
| `--resource-timeout` | 60 s |

| Code | Meaning | Status |
|---|---|---|
| 0 | printed the result | read in code |
| 1 | the tool returned an error (for example an unknown `doc_type`) | run |
| 2 | bad command line (argparse) | run |
| 3 | server did not start, or URL not reachable | unreachable URL run; a failed stdio start not tested |
| 4 | timeout, unexpected result, or any unmapped error | `--ask-timeout 1` run (`ask did not answer within 1 s`); the other two read in code |

Output: the answer goes to stdout and errors to stderr, as one `Error:` line with no traceback. `make` reports any non-zero exit as its own status 2, so run the module directly to see the literal code (stated in the README, not re-run in 2.4.6).

## End-to-end check and resource commands
- `--list-resources` prints a `Resources:` block and a `Resource templates:` block, one `- URI` line each. `--read-resource URI` prints the server's text as it is (JSON here) and adds a final newline only when it is missing. `--k`, `--doc-type` and `--show-hits` belong to `--question` and are rejected with a resource option (exit 2). Over stdio each resource run starts its own server and calls no model; the real-server tests took about 22 s for one run (single runs, fixture collection; stated in the README, not re-run in 2.4.6).
- `make mcp-end-to-end` runs, in order: list the resources, read `eai://sources` and ask a question over stdio (each run starts its own server), then starts one streamable HTTP server in the app container and repeats the three through `MCP_URL`, then stops that server and counts the server processes left. It needs `make up`. `MCP_E2E_ARGS=--skip-ask` leaves out the two runs that call the model.
- Checks (observed in the 2.4.5 breaks): the list output has both headings and `eai://sources`; the read output is a non-empty JSON list whose entries all have a non-empty `source` (`check_sources_json`); the ask output has a line exactly `Sources:`. The answer text is not checked, so a wrong model answer passes. The script exits non-zero if a step fails or a server process is left. It is not part of CI. The pytest side is `tests/mcp/client/test_mcp_client_cli_end_to_end.py` (13 tests, marked `live`, stub model).
- Timing, single runs: 50 s with `--skip-ask` and 218 s with the model calls (2.4.3); 237 s in the clean clone, all 8 steps passed (2.4.5).

## Host result (Goose 1.61.1, stdio, ollama llama3.2, 2026-12-09; single runs)
Summary only; the figures are in `capstone-progress-log.md`. The extension started and `server/discover` was answered during set-up with no fallback `initialize`. With `--offline`, a call sent during set-up was answered 0.9 s after set-up ended. The empty `doc_type` search returned hits. The Lab results for VS Code and LM Studio are in `mcp-overview.md`.

## Known limits
- Set-up ends 16 to 43 s after the start (32 to 50 s inside the full test run); import time varies from 7 to 36 s, cause not found.
- `ask` took 49 to 130 s; the spread is unexplained. Ollama unloads its model after about 5 minutes idle.
- The Inspector's web UI has a 60 s limit (from the earlier notes, not re-checked today).
- The tool descriptions do not state the `k` maximum or the empty `doc_type`; models send odd values (observed with llama3.2).
- Not tested: a failed set-up against a real server, `--setup-wait 0` against a real server, `--offline` with a model missing, the reranker load time with and without `--offline`.
- Remote access and authentication: out of scope (Story 2.6).
