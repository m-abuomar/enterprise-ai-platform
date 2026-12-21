# MCP protocol fundamentals (Story 2.1)

## Summary
- The Model Context Protocol (MCP) lets an application expose tools, resources and prompts to any MCP host through one JSON-RPC based protocol.
- Current stable spec revision: 2026-07-28. It is stateless: there is no `initialize` handshake and no protocol-level session. Every request carries its protocol version and client capabilities in `_meta`.
- Official Python SDK: the v2 line (`pip install "mcp[cli]"` installs 2.x). Its docs state Python 3.11 or newer.
- 2.1.1 is study only: nothing was installed and no code changed.

## Concepts

### Requests and discovery
- Each request carries `_meta` keys: `io.modelcontextprotocol/protocolVersion`, `io.modelcontextprotocol/clientCapabilities`, and optionally `io.modelcontextprotocol/clientInfo`.
- `server/discover` is mandatory for servers. It returns supported versions, capabilities, optional instructions, and the server identity (in the result `_meta`). Clients may call it first but do not have to.
- A version the server does not support returns `UnsupportedProtocolVersionError` (code -32022). The range -32020 to -32099 is reserved for the spec.
- A missing resource now returns -32602 (Invalid Params); it was -32002.
- Every result carries `resultType`: `complete`, or `input_required` for a multi round-trip request.
- List and read results carry `ttlMs` and `cacheScope` so clients can cache.

### Transports
- stdio: the host starts the server as a subprocess. Stdout carries the protocol, so logs must go to stderr.
- Streamable HTTP: no `Mcp-Session-Id`, an `Mcp-Method` header on POST requests, and no stream resumability.
- HTTP+SSE is deprecated.

### Primitives
- Tool: an action the model can invoke, possibly with side effects.
- Resource: data addressed by a URI, provided to the model as context.
- Prompt: a reusable, parameterised template that a user or application selects.

### Other changes in this revision
- Multi round-trip requests replace server-initiated requests.
- Change notifications are opt-in through `subscriptions/listen`.
- Roots, Sampling and Logging are deprecated and are not used in this project.

### Old versus new
| Topic | 2025-11-25 | 2026-07-28 |
|---|---|---|
| Start of a connection | `initialize` handshake | none; `_meta` on each request |
| Sessions | `Mcp-Session-Id` | removed |
| Resource not found | -32002 | -32602 |
| Server-initiated requests | separate requests | multi round-trip pattern |
| Stream resumability | `Last-Event-ID` | removed |

### Message flow for a tool call
1. The client sends `tools/list` with the version and capabilities in `_meta`.
2. The server replies with `resultType: complete`, the tools (name, description, input schema) and cache hints.
3. The client sends `tools/call` with the tool name and arguments.
4. The server replies with the tool result.

## Lab results (2.1.2)
Full record: notebooks/07_mcp_fundamentals.ipynb (observed 2026-11-03, throwaway environment, project requirements unchanged).

- Environment: Python 3.12.13, mcp 2.3.0 (SDK v2) in a throwaway venv, Node v24.22.2 (installed with nvm because Node was missing), uv 0.13.7, MCP Inspector 2.13.0.
- Dependency check: in a clean venv, `pip check` passed. A dry-run install into the project venv resolved without conflicts, would add 10 packages (cryptography, httpcore2, httpx2, mcp, mcp-types, pyjwt, python-multipart, sse-starlette, starlette, truststore) and would not change any package already installed.
- Inspector over stdio (`mcp dev`): the first message carried protocolVersion 2025-11-25 and the server replied with that version and its capabilities, which is the old handshake style. The server accepted it.
- Streamable HTTP with curl, version 2026-07-28: `server/discover` returned 200 with resultType complete, supportedVersions [2026-07-28], ttlMs 0, cacheScope private and listChanged true for tools, resources and prompts; `tools/call` on `add` returned 200 with isError false and structuredContent {"result": 3}; a request for version 2099-01-01 returned HTTP 400 with error -32022. No session header was present in the responses.
- SDK Client in memory, over stdio and over a URL gave identical results for five calls (list tools, add, fail, read a resource, read an unknown resource).
- A tool that raises returns isError true with a generic message; the detail stays in the server log. An unknown resource returns error -32602. A resource template accepted an empty value. serverInfo.version was empty.
- `mcp run` has no port option (only `--transport`). The port is set in the file with `mcp.run(transport="streamable-http", port=...)`; the default is 8000.
- In this environment port 8000 is used by the app container and 8001 by the Chroma container; the lab server used 3001.
- The Inspector needed Node 22.19 or newer. With no OS keychain in WSL it stored its secrets in an unencrypted file under the home directory.
- Answered from the 2.1.1 questions: the SDK reports a failing tool as an error result (see above); Node is now available in WSL; `pip check` passed in a clean venv and a dry-run into the project venv showed no conflicts.

## Dependency (2.1.3)
- Pinned in requirements.txt (the runtime file): mcp 2.3.0 plus 11 packages: mcp-types 2.3.0, starlette 1.10.0, cffi 2.1.0, pycparser 3.0, cryptography 50.0.2, httpcore2 2.16.0, httpx2 2.16.0, PyJWT 2.15.1, python-multipart 0.0.33, sse-starlette 3.6.0, truststore 0.10.5. The file is ordered by whole line, case-insensitively, and the new lines sit in place.
- cffi and pycparser use the same versions as requirements-notebooks.txt; a dry run of the notebooks file reported no conflict.
- Plain `mcp` is enough for the runtime image: dry runs for `mcp` and `mcp[cli]` listed the same 12 packages, because the extra's dependencies were already pinned. The `mcp` command file exists in the production image; `mcp dev` and `mcp run` were not run there.
- Checks that passed: throwaway container install (pip check, import); dev image rebuilt (SDK 2.3.0, pip check, imports); production image built under a temporary tag (SDK 2.3.0, pip check, imports); fresh venv from requirements-notebooks.txt (286 s, pip check, imports); host venv updated from the same file (pip check).
- Image size, `docker image ls`: dev 3.3GB to 3.33GB, production 3.17GB to 3.2GB. `docker image inspect` size: production 695,883,299 to 703,379,506 bytes (+7,496,207, about 1.1%). The two measures differ; what the inspect figure counts was not checked.
- Tests: make test-fast 363 passed, 15 deselected (362 before, plus the new test_mcp_sdk_is_importable in tests/test_import_smoke.py). make rag-eval unchanged: 7 pass, 0 fail, 2 xfail, 0 xpass, hit and recall 1.00, MRR 0.81, 0 flaky. The index held 886 chunks, 98 primary, before and after.
- One image build failed once at the spaCy model download and passed on the retry; the error text was not captured and the cause was not isolated. GitHub answered with a 200 afterwards.
- A first fresh-venv attempt ran in the background and was discarded because the shell's job numbers looked inconsistent; the check was repeated in the foreground.

## Decisions
Provisional; each is confirmed or changed in 2.1.2.
- SDK: the v2 line, because it targets the current spec and Python 3.12 meets its 3.11 minimum.
- Transports: stdio for local development and tests; Streamable HTTP later for the OCI VM; HTTP+SSE not used.
- Not used: Roots, Sampling and Logging (deprecated).
- Candidates to expose in Story 2.2 (not decided): a tool that answers a question through the existing pipeline, a retrieval-only search tool, and a resource describing the index.

### Update after 2.1.2
- Go on the SDK v2 line, pinned at 2.3.0. The conditions set in 2.1.2 (a real install from the requirements file in a fresh venv, the image size) were checked in 2.1.3; see the Dependency section.
- Placement confirmed in 2.1.3: the runtime requirements file (requirements.txt), because the Story 2.2 server will run inside the app image.
- The HTTP server in 2.2 must not use ports 8000 or 8001 in this setup.

## Open Questions
- Which hosts already speak 2026-07-28, and does the legacy-client path matter?
- Does the installed SDK support what was not exercised (Roots, Sampling and Logging are deprecated and were never run)?

- Why the Inspector used the old handshake was not determined; the Inspector docs have a page on legacy versus modern operation that was not read.
- Which wire format the SDK Client used in each mode was not captured.
- Why listChanged was false in the handshake reply and true in the discover reply was not determined.
- Whether `mcp dev` or `mcp run` work inside the runtime image was not tested (only the `mcp` command file was seen there).
- What happens when the Mcp-Name header is omitted was not run (an omitted Mcp-Method and a wrong Mcp-Name were; see the 2.1.6 section). Closed in 2.1.7: an omitted `Mcp-Name` gets HTTP 400 and -32020 (see the 2.1.7 section).
- How to return a readable tool error (the SDK documents error handling on its own page) and how to set a real serverInfo version.

### Closed after 2.1.6
- SDK support: discover, tools, resources and error results were exercised on mcp 2.3.0 (2.1.2, 2.1.4, 2.1.5, 2.1.6).
- Failing tool: the SDK returns an error result (`is_error` true, a generic message), observed in memory, over stdio and over HTTP (2.1.2, 2.1.6).
- `pip check`: passed in a clean venv and after the pin in the project images (2.1.2, 2.1.3).
- Node for the Inspector: v24.22.2 installed with nvm in WSL (2.1.2).
- Omitted `Mcp-Method`: rejected with HTTP 400 and error -32020 (2.1.6).

## Hello server and client (2.1.4)
- Files: labs/mcp_hello_server.py (tools `add` and `fail`, resource `greeting://{name}`; stdio by default, `--transport streamable-http --port 3001`) and labs/mcp_hello_client.py (`--mode stdio|url`). Make targets: `mcp-hello-server`, `mcp-hello-client` (`MCP_MODE=stdio|url`), `mcp-inspect` (scripts/mcp-inspect.sh). They run in the host venv, because the compose file has no port 3001 mapping.
- Observed: stdio and URL mode gave the same four results. In stdio mode the server's stderr (log lines and the `fail` traceback) reached the client's terminal. The HTTP server logged 5 `POST /mcp` lines for 4 client calls; the fifth was not explained.
- `mcp.run()` let a KeyboardInterrupt traceback through after a clean shutdown; `main()` now catches it and logs "stopped by Ctrl+C".
- `node` was not on PATH in the shell used, although Node v24.22.2 is installed under ~/.nvm and ~/.bashrc loads nvm. The cause was not determined. scripts/mcp-inspect.sh loads nvm itself and checks for Node 22.19 or newer. The Inspector page was reported (by the user, not independently seen) to list `add`, `fail` and `greeting://{name}`.
- Error behavior through the in-memory client (mcp 2.3.0): a wrong argument type or a missing argument returns `is_error` true with the validation text; an unknown tool returns `is_error` true with "Unknown tool: nope"; `fail` returns only "Error executing tool fail"; an unknown resource raises `MCPError` with code -32602; an empty template value and a non-ASCII name are accepted.
- An exception that left `async with Client(mcp)` reached pytest wrapped in nested ExceptionGroups, so `pytest.raises(MCPError)` did not match; catching it inside the block gave a bare `MCPError`. Observed for the unknown-resource case only.
- Tests: tests/test_mcp_hello.py, 10 tests with the in-memory client (no subprocess, no port). `make test-fast` 373 passed, 15 deselected (166.22 s); `make rag-eval` unchanged (7 pass, 0 fail, 2 xfail, MRR 0.81); the index still held 886 chunks, 98 primary.

## Design input for 2.2

(Superseded by the eight-resource table in the 2.2.2 section; kept as the record of the earlier design.)
Read from src/eai in 2.1.4 (signatures only; nothing was run).

| Candidate | Inputs | Output | Wraps |
|---|---|---|---|
| Tool: ask | question; optional k, doc_type, mode, use_reranker | answer, sources, contexts | `eai.rag_pipeline.answer_question(adapter, llm_provider, question, k, doc_type, mode, use_reranker, config)`, which returns a dict with `answer`, `sources`, `contexts` |
| Tool: search (retrieval only) | query, k, doc_type | chunks | `adapter.query(query_text, k, doc_type)`, which returns Chroma's own result dict (see the 2.1.7 section), so the tool must flatten it. There is no public hybrid or reranked retrieval function (`_resolve_candidates` is private) |
| Resource: index description | none | known sources, chunk counts | `adapter.get_all_known_sources()` (set of str) and `adapter.get_all_chunks(doc_type)`; the adapter base has no count method |

Setup the server needs, as `eai.scripts.rag_query` does it: `import eai.registrations`, `AppConfig.load()`, `get_embedding_provider_from_config`, `get_adapter(config.vector_db, embedder)`, `adapter.connect()`, `get_llm_provider_from_config`.

Provisional decisions (design judgment, not yet confirmed in 2.2):
- One MCP server for the whole app. The plugin domains (vector DB, LLM, embeddings, chunking, loaders) are internal swap points chosen by config, so tools describe what the app does, not how it is built. A server per domain would need its own process and port, and `answer_question` needs the adapter and the LLM together.
- stdio for local use and tests; Streamable HTTP later for the OCI VM; not port 8000 or 8001.

Open questions for 2.2:
- Does the index have to exist first, and what should a tool return when it is missing or empty?
- What does `answer_question` do when Ollama is unreachable, and how does that appear to the client (the SDK shows only a generic message for an unhandled exception)?
- How should mode `all` without the reranker (a ValueError in `answer_question`) be reported?
- Build the embedder, adapter and LLM once at server start or per call? Start-up cost was not measured.
- (Answered in the 2.1.7 section: what `adapter.query` returns, and that `doc_type` filtering and `get_all_chunks` do not work beyond Chroma.)
- How to set a real serverInfo version, and whether the unexplained fifth POST matters.

### Design table for 2.2 (2.1.7)

(Superseded by the eight-resource table in the 2.2.2 section; kept as the record of the earlier design.)
Read from `src/eai/rag_pipeline.py` and `src/eai/scripts/rag_query.py` in 2.1.7 (nothing was run for the answer path). "Observed" means read in the source; "Provisional" is design judgment, to be confirmed in 2.2.

| Item | Inputs | Output | Wraps |
|---|---|---|---|
| Tool `ask` | `question` (required); optional `k`, `doc_type` | `answer`, `sources`, `contexts` | `answer_question(adapter, llm_provider, question, k, doc_type, mode, use_reranker, config)` |
| Tool `search` | `query` (required); optional `k`, `doc_type` | one entry per chunk: text, source, chunk_index, doc_type, distance | `adapter.query(query_text, k, doc_type)`, flattened from Chroma's nested lists |
| Resources for browsing the index | see the next section | sources and chunks | see the next section |

Observed:
- `answer_question` returns a dict with `answer`, `sources` (one per retrieved chunk, same order as `contexts`, not deduplicated) and `contexts`.
- A parameter left as `None` resolves from config at call time. Config is loaded only when `k`, `doc_type` or `mode` is `None` and no `config` was passed.
- Mode `all` without the reranker raises `ValueError`. Keyword, hybrid and `all` need `get_all_chunks`, which is Chroma-only.
- The LLM call is not wrapped, so provider exceptions propagate (the Ollama `ConnectionError` seen on the VM in 1.8.2).
- Setup in `rag_query`: `import eai.registrations`, `AppConfig.load()`, `apply_config_overrides`, the embedder, `get_adapter(config.vector_db, embedder)`, `adapter.connect()`, then the LLM provider.
- An unhandled exception in an SDK tool reaches the client as an error result with a generic message; the detail stays in the server log (observed with `fail`, 2.1.2 and 2.1.6).
- `get_all_known_sources()` on Chroma reads every stored metadata entry and dedupes the `source` field. The adapter base has no chunk-count method.

Provisional (design judgment):
- Expose only `question`, `k` and `doc_type` in the first version of `ask`; `mode` and `use_reranker` stay in config.
- Build the embedder, adapter and LLM provider once at server start; start-up cost was not measured locally (on the VM a fresh process loaded both models on every call).
- Resource URIs are proposed in the next section, not confirmed.

Still open for 2.2:
- What an invalid `mode` string raises (not run).
- How a client should see a configuration or provider error, since the generic message hides it.
- What the tools return when the collection is missing or empty.

### Resources for 2.2 (2.1.7)

(Superseded by the eight-resource table in the 2.2.2 section; kept as the record of the earlier design.)
Discussed 2026-11-07. This is design judgment; no URI below was tried in the SDK.

| Resource | Provisional URI | Backed by |
|---|---|---|
| Sources by type | `eai://sources/{doc_type}` with `primary`, `meta` or `all` | `get_all_chunks(doc_type)` (no filter for `all`), deduplicated on `source_id`; each entry carries its `doc_type` |
| Chunks of one source | `eai://chunks/{source}` | a per-source lookup ordered by `chunk_index` (Chroma `get` with a `where` on `source`) |
| One chunk | `eai://chunks/{source}/{chunk_index}` | the same lookup, one chunk; the URI is chosen, whether to build it is not decided |

Decided:
- The type filter is a path segment, `{doc_type}` directly. A query-parameter form was not chosen because it is not known whether the SDK's URI templates support one.
- The chunk resources start with `chunks`, so they cannot overlap the `sources/{doc_type}` template.
- The one-chunk resource stays optional: no caller need is established. It would matter only if a host lets a person attach one exact chunk, or a citation has to point at one.

Open:
- Whether `{source}` can match a value containing a slash, which would make the chunk list and the one-chunk URI ambiguous (source names are bare filenames, so none is expected; not run).
- Whether template values with dots and hyphens (source names such as `dev-environment.md`) match in the SDK; the hello tests covered an empty value and a non-ASCII name only. Both points are to probe first in 2.2.1.
- An unknown `doc_type`: provisionally an error (-32602), not an empty list.
- Every chunk of a source is assumed to share one `doc_type`; this was not checked on the index.
- How Chroma combines a `source` filter with a `doc_type` filter in one `where` was not run.
- `chunk_index` could collide if one source held chunks from two strategies (`strategy` is stored per chunk); not observed.
- The size of a long chunk list, pagination and cache hints were not measured.
- `ask` returns source names and texts but no chunk indices, so linking an answer to a chunk resource would change its return value (its own decision).
- The backend limits stay: `doc_type` filtering and `get_all_chunks` are Chroma-only.

## Tests of the hello server (2.1.5)
Layout as of 2.1.5; the files and counts were changed in 2.1.6 (see the section below).
Observed 2026-11-06 with mcp 2.3.0. The tests run in the app container through `make test-fast`; the 10 in-memory tests from 2.1.4 are unchanged. 15 tests were added in five files.

What each new test file exercises:
- `tests/test_mcp_hello_transports.py` (renamed `tests/test_mcp_hello_stdio_raw.py` in 2.1.6) (1 test): starts the stdio server as a subprocess and sends raw JSON-RPC lines (a legacy-style `initialize`, `notifications/initialized`, `add`, `fail`). It waits for the three replies, then closes stdin and reads stdout to the end. Every stdout line must parse as JSON; the ids are 1, 2 and 3; `add` gives 3; `fail` is an error result; the exit code is 0; the startup log line is on stderr; no hello-server process is left. It does not use the SDK client. A first probe that closed stdin right after sending got no reply for the `fail` call; the cause was not determined, so the test waits for the replies before closing stdin.
- `tests/test_mcp_hello_http.py` (4 tests): one test starts the server on a free port, calls it through the SDK client, sends SIGTERM, and checks that the process ended, the port closed, no process is left and the log has the shutdown line. Three tests share one server and cover tool results (good call, wrong type, missing argument, unknown tool, `fail`), resources, and the unknown-resource error leaving the client block.
- `tests/test_mcp_hello_stdio_client.py` (3 tests): the same three cases through the SDK's stdio client, which starts the server itself.
- `tests/mcp_process_helpers.py` (moved into `tests/mcp_test_helpers.py` in 2.1.6) and `tests/test_mcp_process_helpers.py` (1 test): the `/proc` scan the process checks use, because the image has no pgrep or ps. The test starts a dummy process whose command line names the server module and checks that the scan finds it.
- `tests/test_mcp_inspect_script.py` (6 tests): runs `scripts/mcp-inspect.sh` with fake `node`, `npx` and `mcp` commands on a temporary PATH and HOME pointing nowhere. Cases: no node, no npx, Node 22.18.0 and 20.19.0 rejected, 22.19.0 accepted (the fake `mcp` receives `dev labs/mcp_hello_server.py`), no mcp. The real Inspector and the real nvm loading are not exercised.

Failures seen on purpose (each change was undone and checked with git):
- A stray `print` in the server: the stdio test failed.
- `fail` returning normally: the tool-result tests failed.
- The HTTP branch exiting with code 3: the HTTP tests failed.
- The stdio branch exiting with code 3: the first stdio-client test failed (run with `-x`, so only that test was seen).
- A wrong module name in the scan: the scan test failed.
- The Node version boundary changed from 19 to 18: the v22.18.0 case failed. The node/npx-missing exit code changed from 2 to 1: two tests failed.
- Not seen failing: the characterization tests (they fail only if the SDK changes), the resource tests, and the leftover-process checks inside the server tests (only the scan test proves that the scan can detect a process).

Observations:
- Over stdio, over HTTP and in memory the error results are the same. An unknown resource that leaves the `async with Client(...)` block arrives wrapped in two nested ExceptionGroups with one `MCPError` (code -32602) at the bottom, in all three (tested on all three from 2.1.6). Seen for this case only.
- In HTTP mode stdout carries uvicorn access-log lines (three `POST /mcp` lines for two client calls, one more than the calls, as in 2.1.4; not explained), and no POST lines reach stderr. After SIGTERM the log shows a normal shutdown and the exit code is -15 (ended by the signal); the cause was not determined.
- When a stdio server dies at start-up the SDK client reports `MCPError(-32000, 'Connection closed')` without the exit code; the cause is in the captured stderr.
- Incident (2026-11-06): after the containers were restarted, `/app` in the app container was an empty tmpfs although the compose file lists a bind mount, and the tests failed with `ModuleNotFoundError` for `labs`. `docker compose up -d --force-recreate --no-deps app` fixed it. Why the mount came up empty was not determined.

Manual checks (hand-run, not covered by a test):
- App container: `python -m labs.mcp_hello_client --mode stdio` exited 0 with four results. The image has `mcp` but no `node` or `npx`, so `mcp dev` was not tried there. `mcp run labs/mcp_hello_server.py` with stdin closed exited 0 and printed nothing; no request was served.
- Clean clone: a local clone of the branch with the existing host venv (not a fresh one). `make mcp-hello-client` ran from the clone's files, and the six MCP test files gave 25 passed on the host. The `mcp-hello-server` make target was not re-run.

Numbers: `make test-fast` 388 passed, 15 deselected, 161.73 s (373 and 166.22 s before; one measurement each). The retrieval eval with 3 repeats: 7 pass, 0 fail, 2 xfail, 0 xpass, hit and recall 1.00, MRR 0.81, 0 flaky. The corpus count was 886 total, 98 primary, as before.

Open after 2.1.5:
- The first test of a pytest run shows 1.5 s to 5 s of setup; the cause was not investigated. It may relate to the `make test-fast` time question.
- The container incident above was not explained.
- Whether the exit code -15 after SIGTERM is expected was not checked against the SDK or uvicorn docs.

## Test consolidation (2.1.6)
Observed 2026-11-07 with mcp 2.3.0. The 2.1.5 section above is the record of that sub-task; its file layout and counts were changed here.

Layout now:
- `tests/mcp_test_helpers.py`: the `/proc` scan, `free_port`, `port_is_open`, `wait_for_port`, `stop`, `hello_http_server` and `leaf_exceptions` (one definition; there were two copies). It replaces `tests/mcp_process_helpers.py`.
- `tests/test_mcp_hello_shared_cases.py`: three test functions run against three backends, 9 runs with the ids `memory`, `stdio` and `http`. Memory is the server object in the same process; stdio is a subprocess started by the SDK client; http is a server started by the test, one per module. Cases: tool and error results; resources (a greeting, an empty template value, a non-ASCII name, and an unknown resource caught inside the client block); an unknown resource left to escape the client block. Every run has a 30 s timeout. Leftover-process checks run for stdio and http.
- Removed: `tests/test_mcp_hello.py` (10 in-memory tests) and `tests/test_mcp_hello_stdio_client.py`. Their cases moved into the shared file. `tests/test_mcp_hello_http.py` now holds only the start, SIGTERM and stop test.
- Renamed: the raw stdio test file is now `tests/test_mcp_hello_stdio_raw.py`; its request bodies come from `tool_call` in `tests/mcp_test_helpers.py` and the handshake is the constant `HANDSHAKE` in that file.
- Unchanged: the scan test and the Inspector script tests.

Counts: 22 MCP tests (1 http, 9 shared, 1 raw stdio, 4 raw http, 6 Inspector, 1 scan). `make test-fast` 385 passed, 15 deselected, 156.86 s. The same command gave 143.29 s before the refactor, 161.83 s after the first two commits (391 tests) and 150.68 s with 381 tests; one measurement each, and no conclusion is drawn from the differences. Corpus count 886 total, 98 primary at the start of 2.1.6.

Findings:
- The wrapped exception group for an unknown resource that leaves the client block is now tested on all three backends. The test checks that the exception has `.exceptions`, that there is one leaf, and that the leaf is an `MCPError` with code -32602. It does not check how deeply the groups are nested; "two nested groups" remains an observation from 2.1.4 and 2.1.5.
- The wrong-type case was checked more strictly in memory ("validation error" and "valid integer") than over stdio and http ("valid integer" only). It now uses the stricter check on all three and passed.
- An empty template value and a non-ASCII name were read successfully on all three backends. Before this, only memory was tested.

Failures seen on purpose (single runs without `-x`; each change was undone and `git status` was empty afterwards):

| Change | Tests that failed |
|---|---|
| Stray `print` in the server | Raw stdio test only; the three stdio shared runs passed |
| `fail` returns normally | Tool and error results on memory, stdio and http; raw stdio test |
| HTTP branch exits with code 3 | Start and stop test; the three http shared runs, as setup errors ("server exited early with 3") |
| Stdio branch exits with code 3 | The three stdio shared runs (`MCPError(-32000, 'Connection closed')`); raw stdio test |
| Wrong module name in the scan | Scan test only |

- The stdio client did not fail on the stray `print` line; why was not determined.
- With the scan broken, the server tests still passed, because their leftover checks compared two empty lists. Only the scan test shows that the scan can find a process.
- After the in-memory file was removed, the `fail` break was run again and the memory run still caught it.

Not covered by a test: `labs/mcp_hello_client.py` (closed in 2.1.7: see Closed below, the client script test).

### Raw HTTP tests (2.1.6)
`tests/test_mcp_hello_http_raw.py` (4 tests) posts JSON-RPC to the streamable-http server with the standard library, with no SDK client. It starts the server with `hello_http_server`, one per module.

Observed 2026-11-07 with a probe script (one run each, mcp 2.3.0, version 2026-07-28); the tests assert the status and the error code, not the message text or the Content-Type header:

| Request | HTTP status | Result |
|---|---|---|
| Correct `tools/call` on `add` | 200 | `isError` false, `structuredContent` result 3 |
| Correct `resources/read` of `greeting://world` | 200 | text "Hello, world!" |
| `Mcp-Method` header omitted | 400 | error -32020 |
| `Mcp-Name` header different from the body's name | 400 | error -32020 |
| No `params._meta` | 400 | error -32602 |

- A request needs `params._meta` with the protocol version and the client capabilities, and the `MCP-Protocol-Version`, `Mcp-Method` and `Mcp-Name` headers must match the body. This was read in `mcp/shared/inbound.py` and then observed in the probe. No `Mcp-Session-Id` header was in any response.
- This answers the earlier open question about an omitted `Mcp-Method`: it is rejected with 400 and -32020. An omitted `Mcp-Name` was not run; only a wrong one was. Run in 2.1.7: an omitted `Mcp-Name` is also rejected with 400 and -32020 (see the 2.1.7 section).
- A request without `_meta` was rejected and not routed to a legacy path, for this server version and request shape only.
- Break check: the omitted-method case was changed to send the correct header and the test failed with `200 == 400`. This shows that the assertion can fail; it does not test the server's own header rule, which is in the installed SDK.

## Open items review (2.1.7)
Observed 2026-11-07 with mcp 2.3.0 and uvicorn 0.52.1. Single runs unless stated.

### Closed
- Omitted `Mcp-Name`: a probe against the HTTP server got HTTP 400 and error -32020, the same as the omitted `Mcp-Method` case. One case added to `tests/test_mcp_hello_http_raw.py` (id `mcp-name-omitted`, 5 tests in that file).
- Exit code -15 after SIGTERM: the hello server has no SIGTERM handler. In the installed uvicorn, `capture_signals` restores the previous handlers after a graceful shutdown and re-raises each captured signal, which ends the process with the default action. This was read in the installed source, not shown by an experiment; the shutdown log line is consistent with it.
- First-test setup of 1.5 s to 3.5 s: one MCP test run alone showed 1.54 s of setup and 0.02 s of call. Timed separately in the app container: `import chromadb` 1.61 s, `HttpClient` 0.32 s, snapshot 0.03 s. This fits the production guard's first Chroma import and connection running in the first test's setup (an inference: `_baseline()` was not timed inside pytest). It is not MCP-related. The 3.5 s end of the range was not reproduced.
- Client script: `tests/test_mcp_hello_client_script.py` runs `labs/mcp_hello_client.py --mode stdio` as a subprocess and checks exit 0, the exact four stdout lines and no leftover server process. It was shown to fail when a printed label was changed. URL mode is not covered (it needs a running server); stderr is not asserted.
- Greeting URI and text, error codes, tool names: considered and kept as literals in the tests, so a change in the server fails loudly. `UNKNOWN_URI` stays (an input used twice, not an expectation).
- `/app` mount incident: accepted as not reproducible; the cause was not determined.
- The SDK stdio client tolerating a stray stdout line: accepted as observed SDK behaviour; the cause was not determined. The raw stdio test is the only guard against stdout pollution.

### Findings for 2.2
- `adapter.query` returns a dict, which is Chroma's own result. Keys seen: `data`, `distances`, `documents`, `embeddings`, `ids`, `included`, `metadatas`, `uris`. `distances`, `documents`, `ids` and `metadatas` have one inner list per query text. Metadata of a hit has `chunk_index`, `doc_type`, `source` and `strategy`. For one query with k=2 the distances were 0.4407843 and 0.9947977. What `data`, `embeddings` and `uris` hold was not printed.
- Default k: 5 for Chroma, 3 for Qdrant, pgvector and the base class.
- `doc_type` filtering is Chroma-only: Qdrant and pgvector `query` raise `NotImplementedError` when it is given, and their `get_all_chunks` raises it in every case.
- A retrieval-only tool must flatten the nested lists into one entry per chunk, and must decide how a `NotImplementedError` from a non-Chroma backend reaches the client.

### Deferred or dropped (decided 2026-11-07)
- Moved to the 2.2 design: how to return a readable tool error, how to set a real serverInfo version, what happens when Ollama is unreachable.
- Deferred to 2.2.7: the extra POST line in HTTP mode (3 lines for 2 calls); the Inspector's legacy handshake; which hosts speak 2026-07-28; the wire format per mode; listChanged false versus true; `mcp dev` and `mcp run` in the runtime image.
- Dropped: SDK support for Roots, Sampling and Logging (deprecated, not used here).

## Server probes (2.2.1)
Observed 2026-11-08 with mcp 2.3.0 through the in-memory SDK client, on a throwaway server with stub data (the probe script lived in /tmp and is not in the repo). "Read in source" means read in the installed package and not run. Nothing was tried over stdio or HTTP, and the index was not touched.

### Resource design (final, decided 2026-11-08; replaces the URI table in "Resources for 2.2 (2.1.7)")
| URI | Returns |
|---|---|
| `eai://sources` | all sources (static) |
| `eai://sources/{doc_type}` | sources under one type |
| `eai://chunks` | all chunks (static) |
| `eai://chunks/type/{doc_type}` | chunks under one type |
| `eai://chunks/source/{source}` | chunks of one source |
| `eai://chunks/source/{source}/{chunk_index}` | one chunk, by source and index |
| `eai://chunks/chunk/{chunk_id}` | one chunk, by id |

Both single-chunk forms stay. The source and index form suits walking one source in order; the id form suits picking chunks from different sources (for example search hits).

### Matching (observed unless marked)
- Static URIs and templates coexist: the resource list held the two static URIs and the template list held the five templates. The three overlapping URIs reached the expected handler with the design registration order and with the reverse order.
- A plain `{source}` matched `dev-environment.md` (dots and hyphens are fine). `a%2Fb.md` arrived as `a/b.md`. A raw slash (`a/b.md`) did not reach the source-only template; the result was -32603, which fits the two-segment template failing its integer cast (the matched handler was not printed).
- A comma or an ampersand in a value (`a,b.md`, `a&b.md`) gave -32602 "Unknown resource". Read in source: a plain variable stops at `/ ? # & ,`. Percent-encoded forms were not tried.
- `..` and `%2E%2E` gave -32602 "Unknown resource". Read in source: the SDK rejects a value with a `..` component, a leading slash or backslash, a NUL, or a letter followed by a colon (`x:y`). A rejected value looks the same as a missing one to the client. `x:y` was rejected; `1:2` and `abc123` were read.
- `chunk_index` annotated as int: `3` arrived as the integer 3 (read in source: the SDK validates arguments with pydantic). `abc` and an empty index gave -32603 "Error creating resource from template ...", not -32602.
- Chunk ids: `make_chunk_id` in `src/eai/chunking/base.py` returns `<source_id>::<first 16 hex characters of a sha256>` (read in source). The id has no slash. Inferred from the check above and not run with a real id: it passes unless the source id is one character long. Per its docstring, changed content gives a new id, so an id taken from a search result can stop resolving after the source is edited (a chunk index can also point at different text after a re-index; inferred).
- The 19 file names in `notes/` use only letters, digits, dot, underscore and hyphen (`ls notes` filtered for any other character printed nothing). Other source folders were not checked.

### Errors from a resource (observed)
| Handler raised | Client saw |
|---|---|
| `MCPError(code=-32602, message=...)` | -32602 with the message |
| `ResourceError(message)` | -32603 with the message |
| `ValueError` or `NotImplementedError` | -32603 "Error creating resource from template <uri>"; the detail stays in the server log |
| no template matched, or a value rejected | -32602 "Unknown resource: <uri>" |

Design (not yet built): an unknown `doc_type` raises `MCPError` with -32602 (confirms the provisional choice); a non-Chroma backend raising `NotImplementedError`, and other backend failures, are caught and re-raised as `ResourceError` with a readable message, because the SDK hides the detail of any other exception.

### Errors from a tool (observed)
- `ToolError(message)` and `ResourceError(message)`: a result with `is_error` true and the text "Error executing tool <name>: <message>".
- Any other exception: `is_error` true and only "Error executing tool <name>".
- `MCPError`: raised on the client as a protocol error, not returned as a result.
- Design: tools raise `ToolError` for expected failures (empty collection, unreachable LLM, invalid mode).

### Server version and capabilities (observed)
- `MCPServer(name, version="0.0.1")` showed as `server_info.version` on the client. The constructor default is an empty string (read in source), which matches the empty version seen in 2.1.2.
- In this in-memory run `server_capabilities` showed `list_changed` true for tools, resources and prompts and `subscribe` true for resources. This bears on the deferred listChanged item; not investigated.

### Read in source, not run
- A concrete resource is matched by exact URI first, then templates in registration order; the first match wins.
- A synchronous handler runs in a worker thread and an async one on the event loop.
- The low-level server has hooks for custom resource and template lists; the high-level server lists what is registered. Templates are listed without extra code.

### Closed from the 2.1.7 open list
Dots and hyphens in `{source}`; a slash in `{source}` (raw no, percent-encoded yes); the unknown `doc_type` code; how a readable tool error reaches the client; how to set a real server version.

### Index probes (2.2.1)
Observed 2026-11-08, read-only, against the production collection (`capstone_docs`, 886 chunks, 17 sources) from the app container, with a throwaway script in /tmp. The client was built with `get_collection`, which fails and creates nothing if the collection is missing.
- A query result has `ids`, `distances`, `metadatas` and `documents` filled; `embeddings`, `uris` and `data` are `None`, and `included` lists metadatas, documents and distances. So `search` can return the chunk id, source, chunk_index, doc_type, text and distance without an extra call.
- A `get()` with no limit returned all 886 ids, equal to the count, so no default cap showed up at this size.
- doc_type totals: 788 meta, 98 primary (matches the guard line). Every source has one doc_type, one strategy and no repeated chunk_index on this index (checked on all 17 sources). This is an observation of this index; the code does not enforce it (inferred: doc_type is set per source file).
- All 886 ids start with `<source>::`, so an id carries its source. All 17 source names use only letters, digits, dot, underscore and hyphen.
- One source (25 chunks) read back with chunk_index 0 to 11 in sequence (first 12 printed). The adapter does not sort, so a list should be sorted by chunk_index (design).
- Chroma `where`: two keys in one dict raise `ValueError: Expected where to have exactly one operator`. A `$and` list works: source plus doc_type primary returned 25, the same source with doc_type meta returned 0, source plus chunk_index 0 returned 1, source alone returned 25.
- `get(ids=[...])` returned the chunk metadata for a real id and an empty list for an unknown id (no error), so a by-id read must turn an empty result into -32602 itself (design).

### Adapter lookups (read in source)
- Defined on all three adapters: `get_ids_for_source` (ids only), `get_all_known_sources` (no type filter), `get_all_chunks(doc_type)` and `query`. Qdrant and pgvector raise `NotImplementedError` in `get_all_chunks`, and in `query` when a doc_type is given; their other bodies were not read.
- Not present: a read that returns the chunks of one source, and a read by id. Both are new Chroma-side work for 2.2.4 (design). `eai://sources/{doc_type}` can be built from `get_all_chunks(doc_type)` deduplicated on source.

### Decisions (2.2.1, confirmed 2026-11-08)
1. Module: `src/eai/mcp_server/` as a package (setup, tools, resources), started with `python -m eai.mcp_server`. `eai.mcp` would probably also import fine next to the SDK package `mcp` (absolute imports; not tested); `mcp_server` was chosen so that a search for "mcp" and patch targets stay unambiguous (a readability preference, not a technical need). It is not a plugin domain, so there is no `base.py` plus subpackage, like `settings` and `registrations`.
2. New adapter lookups on the base class, with the usual `NotImplementedError` default and implemented on Chroma only: `get_chunks_for_source(source_id)` (sorted by chunk_index) and `get_chunk(chunk_id)`. The by-index resource filters the chunks of one source, so no third method is needed. An empty by-id or by-source result becomes -32602 in the server, not in the adapter.
3. `search` entries carry the chunk `id` together with `source` and `chunk_index`; `ask` is unchanged. Semantics to document: an id identifies content, so changed content gives a new id and the old id stops resolving (a design limitation, accepted). Source plus chunk_index identifies a position in the current index and keeps resolving after an edit, but may then point at different text. Both references are returned so a caller can use either.
4. `doc_type` accepts `primary` and `meta` only (the only two values in the index, observed). `all` is dropped because `eai://sources` and `eai://chunks` cover it. Any other value raises `MCPError` -32602 in the two type templates and a `ToolError` with the same wording in the tools.

### Final design table (2.2.1)
| Item | Inputs | Output | Backed by |
|---|---|---|---|
| Tool `search` | `query`; optional `k`, `doc_type` | one entry per hit: `id`, `text`, `source`, `chunk_index`, `doc_type`, `distance` | `adapter.query`, flattened from Chroma nested lists |
| Tool `ask` | `question`; optional `k`, `doc_type` | `answer`, `sources`, `contexts` | `answer_question`; `mode` and `use_reranker` stay in config |
| `eai://sources` | none | all sources, each with its doc_type | `get_all_chunks()` deduplicated on source |
| `eai://sources/{doc_type}` | `doc_type` | sources under one type | `get_all_chunks(doc_type)` deduplicated on source |
| `eai://chunks` | none | all chunks | `get_all_chunks()` |
| `eai://chunks/type/{doc_type}` | `doc_type` | chunks under one type | `get_all_chunks(doc_type)` |
| `eai://chunks/source/{source}` | `source` | chunks of one source | new `get_chunks_for_source` |
| `eai://chunks/source/{source}/{chunk_index}` | `source`, `chunk_index` | one chunk | `get_chunks_for_source`, filtered by index |
| `eai://chunks/chunk/{chunk_id}` | `chunk_id` | one chunk | new `get_chunk` |

Rules (design):
- Tools raise `ToolError` for expected failures: empty or missing collection, unreachable LLM, invalid mode or doc_type, a backend without the feature.
- Resources raise `MCPError` -32602 for an unknown value (doc_type, source, id, or a chunk_index that is not an integer) and `ResourceError` for backend failures, including `NotImplementedError` from a non-Chroma backend. Handlers take `chunk_index` as a string and parse it themselves, because the SDK cast gives -32603 on a bad value (observed).
- Lists are sorted: chunks by source then chunk_index, sources by name.
- Handlers are plain synchronous functions; the SDK runs them in a worker thread, so the blocking Chroma client does not stall the event loop (read in source).
- Embedder, adapter and LLM provider are built once at server start (provisional; start-up cost is measured in 2.2.2).

### Still open after 2.2.1
- Behaviour of these URIs over stdio and HTTP; size of `eai://chunks` and whether it needs pagination (2.2.2).
- What a missing or empty collection looks like to a tool, and what an unreachable LLM or an invalid mode looks like through `ask` (2.2.2).
- Start-up cost of building the embedder, adapter and LLM provider once (2.2.2).
- Resource payload format and mime type (JSON text is the likely choice; not decided).
- The server version string (2.2.3).

## Prototype findings (2.2.2)
Observed 2026-11-09 and 2026-11-10 with mcp 2.3.0, against the real index, with a throwaway prototype in `labs/` (`mcp_server_prototype.py`, `mcp_prototype_probe.py`, `mcp_prototype_errors.py`; branch `lab/2.2.2-mcp-server-prototype`). Nothing under `src/` changed. Single runs unless stated. The production collection was only read: 886 chunks, 98 primary, before and after every run. The error script created a throwaway collection `lab_2_2_2_throwaway` and removed it after each case (checked: removed). Clients used: the SDK in memory, over stdio (SDK starts the server) and over streamable HTTP (the probe starts the server on a free port).

### Design after the Lab (decided 2026-11-10; design judgment unless marked)
| Item | Inputs | Output | Backed by |
|---|---|---|---|
| Tool `search` | `query`; optional `k`, `doc_type` | list of `Hit`: `id`, `source`, `chunk_index`, `doc_type`, `text`, `distance` | `adapter.query`, flattened; raw vector order |
| Tool `ask` | `question`; optional `k`, `doc_type` | `AskResult`: `answer`, `sources`, `contexts` | `answer_question`; reranked when enabled in config; sources not deduplicated |
| `eai://sources` | none | all sources: `source`, `doc_type`, `chunk_count` | `get_all_chunks()` grouped by source |
| `eai://sources/type/{doc_type}` | `doc_type` | sources under one type, same fields | `get_all_chunks(doc_type)` grouped |
| `eai://sources/source/{source}` | `source` | one source: `source`, `doc_type`, `chunk_count` | new `get_source_info` (metadata only) |
| `eai://chunks` | none | all chunks | `get_all_chunks()` |
| `eai://chunks/type/{doc_type}` | `doc_type` | chunks under one type | `get_all_chunks(doc_type)` |
| `eai://chunks/source/{source}` | `source` | chunks of one source | new `get_chunks_for_source` |
| `eai://chunks/source/{source}/{chunk_index}` | both | one chunk | `get_chunks_for_source(source, chunk_index)` |
| `eai://chunks/chunk/{chunk_id}` | `chunk_id` | one chunk | new `get_chunk` |

Changes against the 2.2.1 table: the type resource is renamed from `eai://sources/{doc_type}` to `eai://sources/type/{doc_type}` so every template has a literal segment after `sources` or `chunks`; `eai://sources/source/{source}` is new (eight resources: 2 static, 6 templates); `chunk_count` is added to the sources payloads; all resources carry the mime type `application/json`; both tools return typed results. Adapter lookups for 2.2.4 (base class default `NotImplementedError`, Chroma implementation): `count()`, `get_chunks_for_source(source_id, chunk_index=None)` (filters with `$and` of source and chunk_index, sorted by chunk_index), `get_chunk(chunk_id)` (None when unknown), `get_source_info(source_id)` (None when unknown). Both tools raise a `ToolError` when `count()` is 0. The prototype keeps these in a `ChromaLookups` class that reads the Chroma collection directly; nothing else in the server touches the collection. How a non-Chroma backend behaves was not tested: the prototype would fail on the missing `collection` attribute there (inferred), so the base-class methods are what give the readable error in 2.2.4.

### Start-up cost (observed)
- `create_server` took 36.14 s and 37.32 s in two in-memory runs. Pieces: `imports` 16.70 to 31.12 s over eight runs (27.87 s in the stdio child, 18.56 s in the HTTP child), `embedder` 5.41 to 6.75 s, everything else (config, production collection check, adapter connect, LLM provider) 0.51 s or less each. A second `create_server` in the same process: `imports` 0.00 s, `embedder` 6.3 to 6.6 s again.
- Time to the first answered `list_tools`: stdio 36.81 s and 24.56 s; HTTP port open after 26.88 s and 31.08 s. The SDK client waited that long without timing out.
- Import timing in two fresh processes: `eai.registrations` took 33.45 s, then 17.06 s; the other six imports took 0.01 s or less each. A run with Python's import timing put most of the cumulative time under the chunking strategies (the recursive strategy pulls in `langchain_text_splitters`, which imports `sentence_transformers`: 14.68 s of 25.77 s cumulative in that run; nested times overlap and the timing option adds overhead). Why the time varies between 17 and 33 s was not determined. Inference: the cost sits in the plugin registrations, so reducing it is a change in `src/` and out of scope for this Lab. A server start on the deployed VM was not measured.
- First `search` after start: 0.964 s and 1.036 s in memory, 1.512 s over stdio, 0.173 s over HTTP, 0.238 s in a later memory run; later calls 0.04 to 0.17 s. The cause of the slower first call was not determined (the embedder is already built at start).
- `ask` (retrieval, cross-encoder load, local model call): 54.18 s in memory, 44.64 s over stdio, 45.03 s over HTTP, 41.02 s in a later memory run. The first `ask` in a process includes loading the cross-encoder (seen in the log). The time was not split between loading, retrieval and generation. No client timeout was hit on any transport; the SDK's own limit was not looked up.

### Transports (observed)
- In memory, over stdio and over HTTP the same hits and distances, payload byte counts, error codes and messages came back. This was checked by eye in the printed output, not by an automated comparison. The server's own command line offers two transports, `stdio` and `streamable-http`; the in-memory mode is used by the tests, not offered by the command line.
- The stdio child was given the full parent environment (`env=dict(os.environ)`); whether the SDK's default reduced environment would also have worked was not tested.
- HTTP: after SIGTERM the server exit code was -15 and the port was closed, as read from uvicorn in 2.1.7. No server process was left after either transport (scan of `/proc`).

### Payload sizes (observed; identical on all three transports of the prototype: memory, stdio, HTTP)
| Read | Bytes | Items | Time |
|---|---|---|---|
| `eai://chunks` | 460,136 | 886 | 0.075 to 0.111 s |
| `eai://chunks/type/primary` | 50,452 | 98 | 0.015 to 0.048 s |
| `eai://chunks/type/meta` | 409,684 | 788 | 0.069 to 0.108 s |
| `eai://sources` | 1,389 (1,063 before `chunk_count`) | 17 | 0.073 to 0.666 s |
| `eai://sources/type/primary` | 377 (282 before) | 5 | 0.017 to 0.044 s |
| `eai://sources/type/meta` | 1,012 (781 before) | 12 | 0.061 to 0.343 s |
| `eai://chunks/source/azure-foundations.md` | 12,863 | 25 | 0.015 to 0.017 s |
| one chunk, by index or id | 612 (index 0), 282 (index 24) | 1 | 0.008 to 0.025 s |
| `eai://sources/source/azure-foundations.md` | 76 | 1 | 0.010 s |

The `chunk_count` values sum to 886 (all sources) and 98 (primary), and the 25 for `azure-foundations.md` matches the chunk list.

Pagination (spec read live, 2026-07-28 revision and draft, 2026-11-10): the pagination page lists four paginated operations, `resources/list`, `resources/templates/list`, `prompts/list` and `tools/list`. `resources/read` is not among them and the page does not mention it. Decision (design judgment): `eai://chunks` stays unpaginated; a host with a small context window should use the narrower URIs. The lists here are 2 resources, 6 templates and 2 tools. The design never lists chunks one by one; if each chunk were registered as its own resource, `resources/list` would need cursors. SDK support for cursors was not tested.

### Lookups and identifiers (observed)
- The last chunk of `azure-foundations.md` (index 24) was read by index, by raw id and by percent-encoded id on all three transports of the prototype in `labs/` (memory, stdio, HTTP); the real server's three backends are covered by `tests/test_mcp_server_shared_cases.py` (2.2.5). A raw id containing `::` was accepted, so the letter-and-colon rule from 2.2.1 did not reject it; only this source's ids were tried, not all 886.
- Unknown values give code -32602 with a readable message: unknown `doc_type`, unknown source, a `chunk_index` that is not an integer, an index with no chunk, an unknown id. `eai://sources/bogus` and the bare `eai://sources/source` match no template and give the SDK's "Unknown resource" with -32602.
- Backend failures from a resource arrive as code -32603 with the message text (`NotFoundError: Collection [<id>] does not exist.`). The message carries Chroma's internal collection id.

### Result forms in SDK 2.3.0 (observed on a stub server, then on the prototype)
- A bare `-> dict` return gives no output schema, `structured_content` None and one text block with the JSON. `structured_output=True` on a bare `dict` fails at registration (`InvalidSignature`).
- `-> list[dict]` gives a schema that wraps the list in an object with a `result` property, one text block per item, and `structured_content` as a dict. `structured_output=False` removes the schema and `structured_content` but keeps one text block per item.
- A TypedDict or a pydantic model gives a real schema. For the `ask` form `answer`, `sources` and `contexts` are required top-level properties and `structured_content` carries them; for the list form the `result` wrapper stays and the item type sits under `$defs`. The two variants behaved identically; TypedDict was chosen (design judgment). On the prototype after the change: `structured_content` was a dict for the four `search` calls and for `ask`, and None for the two error calls.
- Resources default to `text/plain` (observed); the decorator takes `mime_type`. After setting `application/json` on all eight, the probe showed 11 reads with `application/json` and none with `text/plain`. No real MCP host was used, so how a host treats the schema or the mime type is untested.

### Error cases (observed, in memory; throwaway collection where noted)
| Case | What the client sees |
|---|---|
| Empty collection, `search` | `is_error` true, "the collection is empty" |
| Empty collection, `ask` before the check | not an error: an answer saying the context holds nothing relevant, empty `sources` and `contexts`, after 32.17 s |
| Empty collection, `ask` after the check | `is_error` true, same message as `search`, 0.01 s |
| Empty collection, resources | `[]` for the list resources; -32602 for an unknown source or id |
| Collection deleted under the running server | tools: `NotFoundError: Collection [<id>] does not exist.`; resources: code -32603 with the same text |
| Mode `all` with the reranker off (config override) | `ask` `is_error` true in 0.00 s with a readable message that tells the caller to pass `use_reranker=True` or set the config option; `ask` has no such parameter, so only the config option applies |
| Invalid mode at start-up | a validation error from config naming the four valid modes |
| Invalid mode inside `answer_question` | `ValueError: 'bogus' is not a valid RetrievalMode` (closes the 2.1.7 open question); a client cannot reach it, because `mode` stays in config |
| LLM unreachable (`OLLAMA_HOST=http://127.0.0.1:9`) | `ask` `is_error` true after 11.10 s: `ConnectionError: Failed to connect to Ollama...`; retrieval and reranking run first. The Ollama client honoured `OLLAMA_HOST` in this container |

Not tested: a missing production collection at server start (the start-up check uses `get_collection`, which raises and creates nothing), an invalid mode value inside `config.yml`, and non-Chroma backends.

### `ask` against `search` (observed)
For the probe's query with `doc_type` primary, `search` returned the dev-environment document four times and one other primary document; `ask` returned the dev-environment document five times (not deduplicated). `same set` was False on all three transports of the prototype (memory, stdio, HTTP) and in four runs. The log shows the cross-encoder loading during `ask`; the difference is consistent with reranking, which was not isolated. Design: `search` stays in raw vector order, and both tool descriptions say how the two differ.

### Closed from the 2.2.1 open list
Behaviour over stdio and HTTP; size of `eai://chunks` and pagination; empty or missing collection through a tool; unreachable LLM and invalid mode through `ask`; start-up cost of building the embedder, adapter and LLM provider once; payload format and mime type. Still open: the real server version string (the prototype used `0.0.0-lab`; decide in 2.2.3).

### Incidents and limits (2.2.2)
- After a sudden laptop restart `/app` in the app container was empty again (second occurrence, first on 2026-11-06); `docker compose up -d --force-recreate --no-deps app` fixed it. The cause was not determined.
- Two details of this record: the progress bars from the embedder shared a terminal line with some result lines, so filtered output hid one `ask` timing in the missing-collection case; and one `ask` check was run with a stdout-only redirect by mistake, which did not change its result.

## Search tool build (2.2.3)
Recorded from the Jira comment for 2.2.3 and from reading `src/eai/mcp_server/`. The figures are the ones posted then (single runs); none was re-measured in 2.2.6.

- Package `src/eai/mcp_server/`, started with `python -m eai.mcp_server` or `make mcp-server`. The server reported version 0.1.0 at this sub-task; it now reports 0.2.0, which the tests pin. Logs go to stderr only.
- Setup is built once at start, in `context.build_context()`: registrations import, config load, a check that the Chroma collection exists (it uses `get_collection`, which raises and creates nothing), the embedder, the adapter with `connect()`, then the LLM provider. Importing the package or the server module loads nothing heavy; a test checks that in a fresh process (read in the test file).
- `EAI_MCP_COLLECTION` points the server at another Chroma collection. It exists so tests never read the production collection; it is refused for other backends (read in `context.py`).
- Added in this sub-task because `search` needs both: `VectorDBAdapter.count()` and `retrieval.max_results` (default 50), enforced in all adapters and validated against `top_k` and `candidate_depth`.
- `search` flattens Chroma's nested lists into one entry per chunk (`id`, `source`, `chunk_index`, `doc_type`, `text`, `distance`), in raw distance order. A `k` outside 1 to `max_results` is rejected by the adapter and reaches the client as a readable tool error (read in code).
- Posted figures: `make test-fast` 457 passed, 22 deselected; the live stdio test 8 passed on its own fixture collection, with the production index not read; the golden-set evaluation (3 repeats) 7 pass, 0 fail, 2 xfail, MRR 0.81, unchanged.
- Not covered then: a streamable-http run, `count()` on Qdrant and pgvector, a real MCP host.

## Ask, resources and HTTP (2.2.4)
Recorded from the Jira comment for 2.2.4 (a verification run after the merge of #144, with no code change) and from reading the code. Single runs unless stated.

- The server has eight resource URIs: two static and six templates, as in the 2.2.2 design table. The Jira task text for this sub-task still says seven.
- Adapter lookups the resources need, Chroma only with the base-class default of `NotImplementedError`: `get_all_sources_info`, `get_source_info`, `get_chunks_for_source`, `get_chunk`, and `count()` (moved into 2.2.3). Their logic is in `resources.py` as plain functions over a context, so they are unit-tested with a fake adapter.
- Errors (read in `resources.py`, unit-tested with fakes): an unknown source, chunk id or `doc_type`, and a `chunk_index` that is not plain ASCII digits, raise an MCP error with code -32602. A failing backend becomes a resource error with a readable message, which the client sees as -32603; `NotImplementedError` reads "this backend does not support the operation". The Qdrant and pgvector paths were not run against real services.
- `ask` returns `answer`, `sources` and `contexts`. A missing `doc_type` is passed to the pipeline as an empty string, because the pipeline would otherwise substitute the configured one (read in `tools.py`). `k` is checked here, from 1 to `max_results`, and the sources are not deduplicated.
- Verification on the production collection over stdio: all eight URIs returned `application/json`. `eai://sources` listed 17 sources (5 primary, 12 meta) and their chunk counts added up to 886, the same as `eai://chunks`; the type resources gave 98 primary and 788 meta. One 25-chunk source was read by source, by index (first and last), by raw id and by percent-encoded id, and each equalled its entry in the list. Eight bad values each raised -32602.
- `ask` on the production collection with one primary-only question: 129.8 s over stdio and 102.6 s over HTTP. Both gave the same answer as the command-line query script, five chunks from one primary document, and context lengths 446, 436, 493, 286 and 494, matching a direct call of the pipeline. One question and one run per path; the split between model loading and generation was not measured.
- Streamable HTTP: started with `--transport streamable-http --port 3001` and listened on 127.0.0.1 inside the app container. The port opened after 27.5 s and 47.3 s in two runs (imports took 35.83 s in the slower one). The SDK client listed tools, read resources and called `ask`; raw POSTs to `tools/list`, `tools/call` and `resources/read` returned 200, and a wrong `Mcp-Name` returned 400 with -32020. The server stopped with return code -15 and left no process.
- Not done in this sub-task: other questions and retrieval modes, a raw `tools/call` on `ask`, an omitted `Mcp-Name` on this server (covered by the 2.2.5 raw HTTP tests), and the Qdrant and pgvector backends.

## Transport and error tests (2.2.5)
Recorded from the 2.2.5 handoff (PR #145, commits `8f71012`, `2f124d6`, `57f3af7`, `b829ab0`). The figures are single local runs taken then; they were not re-measured in 2.2.6. Tests only: nothing under `src/` changed.

- `tests/mcp_server_fixture.py`: a six-chunk fixture collection of its own (`mcp_server_live_test`: five primary chunks and one meta chunk). The server is pointed at it with `EAI_MCP_COLLECTION`, so no test reads the production collection. The live tests fail instead of skipping when Chroma is unreachable.
- `tests/test_mcp_server_http_raw.py` (7 cases, 73.51 s, marker `live`): raw POSTs with the standard library to the real server over streamable HTTP. `tools/list`, `tools/call` on `search` and `resources/read` of `eai://sources` return 200 with no session header. An omitted `Mcp-Method`, a wrong `Mcp-Name` and an omitted `Mcp-Name` each give 400 with -32020; a request without `_meta` gives 400 with -32602. The omitted `Mcp-Name` and no-`_meta` cases were first observed on the real server by these tests.
- `tests/test_mcp_server_shared_cases.py` (57 cases, 148.50 s in the 2.2.5 run, marker `live`): one session per backend (in memory with a real context on the fixture collection, a stdio subprocess, an HTTP server) and the same 19 cases on each: the tool list and version `0.2.0`; `search` with a known answer, the `doc_type` filter, distance order, an unknown `doc_type` and a `k` above `max_results`; the eight resources; the overlapping chunk templates; raw and percent-encoded chunk ids; six bad values giving -32602. `ask` is not in this file because it needs Ollama.
- `tests/test_mcp_server_errors.py` (2 tests, 107.64 s, marker `live`): retrieval mode `all` with the reranker off gives a tool error that names the `ValueError` (in memory, real pipeline, fake adapter); an unreachable LLM (real server over stdio with `OLLAMA_HOST` on a closed port) gives a tool error that names the connection failure, and a following `search` still succeeds. Neither needs Ollama.
- Helpers in `tests/mcp_test_helpers.py`: a `/proc` scan for `-m eai.mcp_server`, and a context manager that starts the real server over HTTP on a free port and always stops it. `REAL_SERVER_START_TIMEOUT = 150` and the 300 s test timeout are guesses, not measurements.
- Counts: `make test-fast` 561 passed, 98 deselected in 148.40 s (the 66 new cases are all marked `live`); a bare `pytest` run locally with Ollama 657 passed, 1 xfailed, 1 xpassed in 2164.21 s. CI on the PR: 653 passed, 5 skipped, 1 xfailed in 270.71 s (659 tests), against 587 passed, 5 skipped, 1 xfailed in 308.97 s (593 tests) on #144. Why CI got faster was not found. The production-data guard read 886 total and 98 primary where its header was visible.
- The local xpass is the primacy-bias generation case in `tests/test_generation_quality.py` (one run of that file: 3 passed, 1 xpassed). It did not appear on CI. It was not run on main and stays on the deferred list.
- Deliberate breaks, each undone and checked with a clean status: a by-id resource sent to the by-index handler (failed on 3 of 3 backends); `run_ask` without the error mapping (both error tests failed); the version changed to 0.2.1 (3 of 3 backends); a wrong `Mcp-Name` in the raw helper (the 2 expected cases failed, the other 5 passed).
- Observations that shaped the tests: the SDK stdio client reports a server that died at start-up only as `Connection closed`, so the reason is in the captured stderr; an exception that leaves `async with Client(...)` arrives wrapped in nested exception groups, so `MCPError` is caught inside the block.
- Changed afterwards in 2.2.6: see the 2.2.6 section for the test cleanup (the separate stdio live file was folded into the shared cases).

## Review (2.2.6)
Observed 2026-11-13 and 2026-11-14 on branch `review/2.2.6-mcp-server-review`, from `main` at `2397ce0`. Single local runs unless stated.

### Test and code cleanup (four commits, behaviour of the server unchanged)
- `cdc4637`: the three copies of the `/proc` process scan became one `find_processes(marker)` in `tests/mcp_test_helpers.py`; the hello-server and real-server functions stay as thin wrappers, so no importing file changed. The scan test for the real server moved into `tests/test_mcp_process_helpers.py`.
- `737f2a9`: `tests/test_mcp_server_live.py` (a stdio-only session, about 84 s in one earlier run) was removed. By reading both files, everything it checked was already in the shared cases, which run the stdio backend too; the checks only it had (every source holds one chunk, the order of sources in the full chunk list, index 0 on every chunk, chunk text in the by-source, by-index and by-id reads) were added there. A deliberate break of the index assertion failed on all three backends (memory, stdio, http); the other moved assertions were not broken one by one. The three files that start real servers then gave 66 passed in 239.50 s.
- `12bbddf`: `REPO_ROOT` and `SRC` moved into a new `tests/paths.py`, and `TIMEOUT_SECONDS` (300, a guess) is defined once in the MCP helpers. Slow files after the change: 66 passed in 187.37 s.
- `583f2ca`: `resources.check_doc_type` became `validate_doc_type` and `resources.get_source` became `get_source_info`, matching the tool module and the adapter lookup. They still raise different exceptions (tool error against MCP error) on purpose, so they were not merged. `tests/test_mcp_server_server.py` became `tests/test_mcp_server_registration.py`. After this: 125 passed in 9.12 s for the six fast files, and 66 passed in 263.76 s for the slow ones.

### Left as it is, on purpose
- Five `FakeAdapter` classes (tools, registration, surface, ask, resources). They fake different adapter surfaces; merging them would tie unrelated tests together.
- `tests/test_path_constants.py` keeps its own base-folder constant: it checks the source modules' own path constants against it, so it must stay independent of `tests/paths.py`.
- `tests/test_import_smoke.py` still builds its own `SRC`; it was not read in this sub-task.

### Seen once and not explained
- `test_scan_sees_a_process_whose_command_line_names_the_hello_server` failed once, right after the first edit, on its first assertion (the values were not captured). It then passed 11 times in a row (once after stashing the edit, ten in a loop) and was not reproduced. The test lists matching processes, starts a dummy one and expects exactly one new process; whether something else started or ended in that window was not checked.

### Path constants (found while reviewing, not changed)
A search for `parents[`, `.parent.parent` and `__file__` found six places in `src/` (`vector_db_comparison.py` twice, `rag_pipeline.py`, `check_env_sync.py`, `golden_set.py`, `settings.py`) and seven in `tests/` that build a base-folder path by counting parent levels. Deriving it by walking up until a marker is found is a candidate fix, but it needs a marker that exists in the production image, which was not checked against the Dockerfile. Decision: out of this sub-task; it goes to the repository review and cleanup story.

### Final checks
Run on 2026-11-14 after the notes were finished, single local runs, Ollama running:
- `ruff check` passed and `ruff format --check` reported 170 files already formatted.
- Index refreshed once with the pipeline demo: `capstone_docs` went from 886 chunks (98 primary) to 1112 (98 primary). The extra chunks are inferred to be meta, from the unchanged primary count.
- `make rag-eval ARGS="--repeats 3 --no-output"` (one combination, vector with rerank): 7 pass, 0 fail, 2 xfail, 0 xpass, 0 error, keyphrase 1.00, hit 1.00, recall 1.00, MRR 0.81, 0 flaky. Identical before and after the refresh and to the 2.2.4 baseline.
- Retrieval test file `tests/test_retrieval_quality.py` (the check run after every notes edit): 7 passed, 1 xfailed, last measured at 73.95 s before the refresh; it also ran inside the full suite below.
- `make test`: 641 passed, 1 xfailed, 1 xpassed in 813.18 s. The production-data guard read 1112 total and 98 primary. The xpassed test was not identified in this run; the 2.2.5 run had one xpass too. The time is lower than the 2164.21 s of the 2.2.5 run and the reason was not found. CI on PR #146: 637 passed, 5 skipped, 1 xfailed in 480.69 s (643 collected); why CI took longer than the 270.71 s of #145 was not found. The xpassed test was identified in 2.2.7 when the generation file ran alone (see the 2.2.7 section).

## Open items review (2.2.7)
Observed 2026-11-14 to 2026-11-16 on branch `test/2.2.7-inspector-and-open-items`, from `main` at `a7079e1`. Single runs unless stated. Nothing under `src/` changed in this sub-task.

### Inspector against the real server
- The MCP Inspector (its client reported version 2.15.0) was run against `python -m eai.mcp_server` in the app container over stdio, in its CLI mode and in its web UI. `mcp dev` cannot start the real server: its help says it takes a Python file, optionally with an `:object` suffix, and not a module, so the Inspector is started with `npx` and the server command instead.
- CLI mode: `tools/list`, `resources/list`, `resources/templates/list`, `tools/call search` and `tools/call ask` all returned (exit 0). The tool list showed `search` and `ask` with input and output schemas. `search` with a `query` and `doc_type=primary` returned 5 hits from one primary source in ascending distance (0.6557052 to 1.2488806), both as `structuredContent` and as 5 separate text blocks; a repeat run gave the same ids and distances. Both resource lists showed `application/json` (2 static, 6 templates).
- The Inspector's default connect timeout is 15 s, shorter than this server's start-up, so the first CLI call failed with `Connection timed out after 15000 ms` after 19 s. With `--connect-timeout 120000` the same call took 28.16 s in total (imports 13.80 s and embedder 5.07 s in that run). In web mode the flag is not read as an Inspector option (it was taken as the server command and failed to spawn), and the web UI connected without it in under a minute.
- `ask` through the CLI took 1 m 21.5 s end to end (one question, `doc_type=primary`): `isError` false, 5 sources (four from one document and one from another, not deduplicated) and 5 contexts. The web UI stopped the same tool at 60 s (`MCP request 16 timed out after 60000ms`) and showed no timeout setting to change, so `ask` cannot finish there (it took 100 s or more over HTTP and stdio earlier). The answer text was vague although the retrieved chunks held the fact; that is the local 3B model and not the server.
- Process cleanup: a scan of `/proc` after the CLI runs and after the web UI was stopped with Ctrl+C found no leftover server process (checked after each group of runs, not after every call).

### Protocol era and the listChanged item
- The CLI's default for ad-hoc commands is the legacy era (its help text says so). A capture of what it sent over stdio showed `initialize` with protocol version 2025-11-25, `notifications/initialized` and then `tools/list` with no `_meta`, and the real server answered. With `--protocol-era modern` the client sent `server/discover`, then `subscriptions/listen`, then `tools/list` with `_meta` holding 2026-07-28, and the tool list came back. So the legacy handshake seen in 2.1.2 and 2.1.4 came from the client's default and not from the server. The server's replies to `server/discover` and `subscriptions/listen` were not captured.
- listChanged, read in the installed SDK and not shown by a captured reply: `get_capabilities` derives the `listChanged` flags and `resources.subscribe` from whether `subscriptions/listen` is served when the protocol version is modern (2026-07-28 or later), and from `NotificationOptions` (default all false) otherwise. That fits false in the handshake reply and true in the discover reply. True advertises that change notifications can be delivered on a listen stream; whether any event fires depends on what the server publishes, and this server's lists are static (not checked in our code).
- Which hosts speak 2026-07-28: only third-party sources were found (a vendor client comparison and blog posts); no host's own documentation was read. The comparison describes the Inspector 2.0.0 as the reference client for the current revision, the Python SDK 2.0.0 as defaulting to it and the TypeScript SDK 2.0.0 as still defaulting to the earlier one, and gives no revision for the hosts. It also says one terminal agent allows 10 s for a server to start and 60 s for a tool call; this server needs 17 to 47 s to start and `ask` takes 81 to 130 s, so such a host would need those limits raised (third-party, not checked against that host's documentation). Left open.

### Closed or accepted
- `mcp dev` and `mcp run` in the runtime image: a production image built from the current tree (3.23 GB, content size 709 MB; the existing tag was older and had no SDK) has `mcp` at `/usr/local/bin/mcp`, `mcp run --help` works and `mcp run labs/mcp_hello_server.py` with stdin closed exited 0, as in the dev image in 2.1.5. It has no `node` or `npx`, so `mcp dev` cannot run there. Neither is needed, because the server starts with `python -m eai.mcp_server`. The temporary tag was removed.
- The extra POST line in HTTP mode: not checked. A modern client sends `server/discover` and `subscriptions/listen` before the call (seen over stdio), which may explain extra lines, but this was not captured for the SDK client over HTTP. Left open as a hypothesis.
- Wire format per mode: stdio in both eras and raw HTTP are captured above and in the 2.2.5 tests; the SDK client's own HTTP bodies are not. Left open.
- The unexpected pass: `tests/test_generation_quality.py` run alone with `-rX` gave 3 passed, 1 xpassed in 347.43 s, and the xpassed test is the primacy-bias generation case. Which notes edit changed it was not isolated: a bisect costs about 10 minutes per eval run and the file alone took about 6 minutes, the marker is not strict so the suite passes either way, and the cause is unknown. The xpass in the full local run is inferred to be the same case and was not rerun.

### Seen once in 2.2.7 and not explained
- In 2.2.7, a whole-file run of the retrieval-quality test file failed on one test after the first draft of this section was added (1 failed, 6 passed, 1 xfailed; the run took 524 minutes of wall time because the laptop slept). The same test passed alone with the full text and with each of the four subsections removed (6 runs), and the whole file then passed on the next run (7 passed, 1 xfailed). The cause was not found. **Single run.**

### Final checks (2.2.7)
Run on 2026-11-17 on the branch after the documentation commits, single local runs, Ollama running:
- `ruff check` passed and `ruff format --check` reported 171 files already formatted.
- The index was refreshed once with the pipeline demo: 18 files loaded, 1 skipped, 0 errored, 1177 chunks upserted and 17 orphaned chunks cleaned up. The collection went from 1112 chunks to 1177 with 98 primary before and after (the notes grew, and process notes are tagged meta). The two VM indexes still hold 1116 chunks from the notes as of the VM refresh and were not refreshed again.
- The golden-set evaluation (3 repeats, one combination, vector with rerank): 7 pass, 0 fail, 2 xfail, 0 xpass, 0 error, keyphrase 1.00, hit 1.00, recall 1.00, MRR 0.81, 0 flaky, in 7m16s. It is identical to the 2.2.4 and 2.2.6 figures.
- The full suite: 654 passed, 1 xfailed, 1 xpassed in 1255.00 s (656 collected, which is the 643 of 2.2.6 plus the 13 tests added here: 6 for the inspect script and 7 for the launch script). The production-data guard read 1177 total and 98 primary. The xpass appeared again (the third full local run with one); this run did not list it by name, and the generation file run alone identified the primacy-bias case earlier. The time is above the 813.18 s of the 2.2.6 run and below the 2164.21 s of the 2.2.5 run, and the reasons were not found.
- CI for this branch (PR #147): 650 passed, 5 skipped, 1 xfailed in 452.43 s (656 collected, the same count as the local full run). Single run.

### Changes in this sub-task
- `make mcp-inspect` takes `MCP_INSPECT_SERVER=hello|eai` (default `hello`) and `MCP_INSPECT_ARGS`. For `eai` it starts the Inspector's web UI through `npx` on `docker compose exec -T app python -m eai.mcp_server`, needs the app container up, and passes the options before the server command. The CLI runs (`--cli`, `--connect-timeout`, `--protocol-era`, with `--method` after the server command) are done by hand with `npx -y @modelcontextprotocol/inspector`; they are not a make target because the method options must come after the server command.
- 6 tests were added to `tests/test_mcp_inspect_script.py` (12 in the file), with a fake `docker` that accepts only the exact container-check command and a fake `npx` that prints its arguments. Two deliberate breaks were caught: a wrong container-check command failed the 2 start tests, and dropping the passed-through options failed the options test. The stopped-container test did not fail under the first break, because a rejected command and a stopped container give the same exit code and message there.

## Story 2.3 scope (2.3.1)
Read 2026-11-18 on branch `study/2.3.1-mcp-pipeline-tool-overlap`, from `main` at `71be2f1`. Read in code: `main()` in `server.py`, `run_ask` in `tools.py` and `tests/test_mcp_server_errors.py`; the other uses of `ask` in the tests were found by searching the call sites only. Nothing was run in this sub-task. The Jira text of Story 2.3 is the generic template (study, lab, build, test, review, rest on "connect the MCP server to the pipeline as a tool") with no acceptance criteria, so the scope below is read from what 2.2 built.

### Already delivered in 2.2
| Story item | State | Evidence |
|---|---|---|
| `ask` calls the pipeline | done | `run_ask` calls `context.pipeline.answer_question` with the adapter, the model, the question, `k`, `doc_type` and the config (read in `tools.py`); built in 2.2.4 |
| `search` calls the adapter | done | the end of `search` calls `adapter.query` and flattens the result (read in `tools.py`); built in 2.2.3 |
| Failures reach the client readably | done | `run_ask` raises `ToolError` for an empty question, a bad `doc_type`, a `k` out of range and an empty collection (read in `tools.py`); backend failures go through the `tool_errors()` helper, which was not read here |
| `ask` over a transport, failure path | done | `tests/test_mcp_server_errors.py` calls `ask` on the real server over stdio with the model address pointing at a closed port and expects the connection error, then checks that `search` still works and no process is left; a second test runs an invalid retrieval mode in memory with the real pipeline module and a fake adapter; both are marked `live` and neither needs Ollama (read in the file) |
| `ask` in memory | done | `tests/test_mcp_server_surface.py` calls `ask` through the SDK client (call sites found by search; the fake behind it was not read) |
| A client other than our tests | partly | the Inspector CLI called `ask` once over stdio (2.2.7); the Inspector is a reference client, not a host |

### Open
1. The success path of `ask` over a transport is not in the automated suite (it needs a working model); it was run by hand over stdio and HTTP (2.2.4) and through the Inspector CLI (2.2.7).
2. Nothing in the repository consumes the tools as a client; only tests and the Inspector do.
3. `main()` has `--transport` and `--port` and no host argument, and the HTTP branch calls `server.run(transport="streamable-http", port=args.port)` (read). Whether `run` accepts a host was not checked.
4. No real MCP host has been used.
5. `count()` and the lookups on Qdrant and pgvector were never run against real services (unchanged from 2.2).

### Decisions (provisional, design judgment; the Lab in 2.3.2 can change them)
- Build a small in-repo client that calls `search` and `ask` through the SDK (2.3.3), and a live test of the `ask` success path (2.3.4).
- Localhost-only HTTP (a host argument defaulting to loopback and one published loopback port) is decided after the 2.3.2 Lab, and only if a host that can use it is found.
  Update after 2.3.2 (2026-11-20): included in 2.3.4, with a changed design; see the Story 2.3.2 lab section.
- Reaching the server from other machines is deferred to a later story. Reasons: the server has no authentication (the security stage comes later) and `ask` triggers the model; the VM setup publishes no ports and runs one-off containers; the server's memory use at start-up was never measured on a VM with 952 MB.
- Idea to try in the Lab (inference, not tried): run the `ask` success path in CI without Ollama by pointing `OLLAMA_HOST` at a small stub server inside the test. The variable was honoured in 2.2.2 and the unreachable-model test already relies on it. Whether the reranker and embedding models are available in CI for this path was not checked.

### Client side (read 2026-11-18)
Pages opened live on 2026-11-18 (each one loaded; what follows is what they say, put in my own words, and nothing here was run):
- SDK client: https://py.sdk.modelcontextprotocol.io/v2/client/
- SDK client transports: https://py.sdk.modelcontextprotocol.io/v2/client/transports/
- SDK "Connect to a real host": https://py.sdk.modelcontextprotocol.io/v2/get-started/real-host/
- Spec 2026-07-28, tools (the Markdown version of the page loaded; the plain page was not opened): https://modelcontextprotocol.io/specification/2026-07-28/server/tools.md

Listing and calling (SDK pages):
- `Client(x)` picks the transport from the type of `x`: a URL string gives streamable HTTP, a `StdioServerParameters` launches a subprocess, a server object connects in memory. It is used as `async with` and cannot be reused after the block.
- `await client.list_tools()` returns a `ListToolsResult`; the tools are in `.tools`, each with `name`, `title`, `description` and `input_schema`. Every `list_*` method takes `cursor=` and returns `next_cursor`; `MCPServer` returns one page, so a paging loop runs once.
- `await client.call_tool(name, arguments)` returns a `CallToolResult` with `content` (blocks for a model), `structured_content` (for code) and `is_error`.
- A tool that raises does not raise in the client: the result comes back with `is_error` true and the message in `content`. An unknown tool name does the same, according to the page. `MCPError` is raised only when the server answers with a JSON-RPC error. The page says to check `is_error` before trusting `structured_content`.

Tools in the spec (2026-07-28):
- Tools are model-controlled; the spec says a human SHOULD be able to deny a call, and clients SHOULD implement timeouts for tool calls.
- `tools/list` supports pagination and caching (`ttlMs`, `cacheScope`), and the order SHOULD be deterministic.
- There are two kinds of error: protocol errors (the page lists an unknown tool, a malformed request and server errors) and tool execution errors, reported as a result with `isError` true, which clients SHOULD pass to the model.
- A tool that returns structured content SHOULD also return the JSON as a text block, and clients SHOULD validate it against `outputSchema` when there is one.

Where this meets what was observed or is still unknown (documented claims, not runs):
- Unknown tool: the SDK page treats it as a result with `is_error` true, which matches what the SDK returned in 2.1.4 ("Unknown tool: nope"); the spec text lists an unknown tool under protocol errors. The two read differently, and nothing beyond the 2.1.4 observation was tried.
- Timeouts: the SDK's own HTTP client allows 30 s for connect, write and pool and 300 s for reads, and an HTTP client built without a timeout gets a 5 s default that would cut a long tool call. `ask` took 102.6 s over HTTP (2.2.4), inside the documented 300 s read limit. The page gives no start-up or request limit for the stdio client, so that limit is still unknown.
- Environment of a stdio child: it does not inherit the parent's environment; it gets a short allow-list (`HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM`, `USER` on POSIX) and `env=` is merged on top. The errors test passes `{**os.environ, ...}` (read in 2.3.1), so a consumer must pass what the server needs itself (`PYTHONPATH`, the Chroma address, `OLLAMA_HOST`, `EAI_MCP_COLLECTION`). The 2.2.2 note that the reduced default was never tried is now answered by the docs, not by a run.
- Child errors: the child's stderr goes to the parent's stderr, and the page says `stdio_client(server, errlog=...)` redirects it. That is the documented way to capture the reason behind `Connection closed`; it was not tried.
- Hosts: a host is described as an application with an MCP client that launches a server as a child process over stdio from one command. The page names Claude Desktop, Claude Code, Cursor and VS Code, each with a config entry holding that command and absolute paths. It gives no time limits and no protocol revision per host. Our server's command is the one the Inspector CLI ran (`docker compose exec -T app python -m eai.mcp_server`), so a host that takes a command could in principle start it over stdio. That is an inference; it was not tried, and start-up takes 17 to 47 s. It weakens the case for the localhost HTTP change as the way to a real host. Whether any of these hosts can be used at no cost was not checked.

### Not done in 2.3.1
- Nothing from these pages was run. The stdio environment, `errlog`, the timeouts and a host launching our command are documented claims until the 2.3.2 Lab tries them.
- The SDK pages on handling errors, protocol versions and caching were not opened.
- Which hosts speak 2026-07-28 and what limits they apply stays open (the pages read give neither).

## Story 2.3.2 lab: consuming the tools from a client
Observed 2026-11-19 and 2026-11-20 on branch `lab/2.3.2-mcp-client-lab`, from `main` at `14181c5`. Throwaway scripts in `labs/` (`mcp_client_lab.py`, `mcp_client_lab_modes.py`, `mcp_client_lab_tools.py`, `mcp_client_lab_stub.py`, `mcp_http_host_lab.py`, `mcp_http_client_lab.py`); nothing under `src/` changed. All figures are single runs with mcp 2.3.0 unless stated. "Read in code" means read in the installed SDK or in our source, not run.

Collections: the first four scripts built their own collection `lab_2_3_2_client` (the six fixture chunks) and deleted it at the end; the collection list was printed after each run and no longer held it. The same four printed the production counts before and after: 1177 total and 98 primary both times, and no server process was left. The HTTP runs used the existing test collection `mcp_server_live_test` for `search` calls only and did not print the production counts; the one-off containers were removed and the count of leftover ones checked (0). The running `app` container was not touched.

### Stdio client against the real server (2026-11-19)
- Start-up: entering `Client(stdio_client(params))` took 38.00 s in the first run and 26.16 s in the second (default mode); the pinned-mode run waited 26.35 s on its first call. The server's own setup lines summed to 34.91 s (imports 27.14, embedder 7.38), 23.97 s and 24.31 s (imports 17.57 and 17.68, embedder 6.14 and 6.37). About 2 to 3 s between the setup total and the client's entry time is not explained.
- `list_tools` took 0.01 s and returned `search` (arguments `query`, `k`, `doc_type`) and `ask` (arguments `question`, `k`, `doc_type`).
- `search`: 0.17 s, 0.05 s and 0.05 s. The result has one text block per hit, each holding one hit as JSON, and `structured_content` is a dict with one key, `result`. For k=2 and `doc_type` primary the sources were `dev-environment.md` then `gardening.md` (distances 0.3281 and 1.7056).
- `ask` (k=2, `doc_type` primary): 81.65 s, `is_error` false, `structured_content` with `answer`, `contexts` and `sources` (2 contexts, 2 sources), and one text block (425 characters) holding the same data as JSON. The answer named the right source file. The whole client block took 119.92 s.

### Connect modes and time limits (2026-11-19)
- The SDK client's default mode is `auto` (read in code). In the default run the session held a discover result for 2026-07-28 and no initialize result (printed by the script). The SDK's discover probe has a 10 s limit (a constant in the client session, read in code); entering took 26 to 38 s without an error, and why the limit did not cut the connect was not found.
- Pinned mode (`mode="2026-07-28"`): entering took 0.00 s, because nothing is sent (read in code: a synthesized discover result is adopted), and the wait moved to the first call (26.35 s).
- The client has a `read_timeout_seconds` field (default none) and `call_tool` takes its own `read_timeout_seconds` (read in code). `ask` with a 5 s limit raised `MCPError` with code -32001 after 5.00 s ("Request 'tools/call' timed out"); a `search` on the same session then answered in 0.07 s, and no server process was left afterwards. Whether the server stopped the abandoned `ask` was not observed.
- The client block took about 2.1 s longer than its parts in both runs (28.41 s against 26.29 s, and 33.55 s against 31.42 s); not investigated.

### Model-chosen tool calls (2026-11-20)
llama3.2 through Ollama's chat interface (temperature 0, no system prompt) was given the two tool definitions from `list_tools` (1571 characters of JSON); `ollama show` lists `tools` among its capabilities. Four questions, each answered with a tool call:

| Question | Tool | Arguments sent | Result |
|---|---|---|---|
| a lookup about the notes | `search` | `doc_type` empty string, `k` null, `max_results` 10 | error: unknown doc_type |
| a fact about a planet | `search` | `doc_type` primary, `k` 1000, `max_results` 10 | error: k above max_results (50) |
| raw chunks about a recipe | `search` | `doc_type` empty string, `k` null, `max_results` null | error: unknown doc_type |
| arithmetic (no tool needed) | `ask` | `doc_type` empty string, `k` 17 | not executed |

- None of the four calls was usable, and the model called a tool even when none was needed. `max_results` is in neither input schema (read from `list_tools`). The optional arguments are typed as integer or null and string or null with a null default, and have no descriptions and no list of allowed `doc_type` values; the server rejects an empty `doc_type` (read in `tools.py`).
- The second model call (with a tool result) never ran, because no `search` succeeded. The first model call took 91.81 s and the next three 3.71, 4.27 and 3.09 s; the cause was not determined.
- Untested: a system prompt, per-argument descriptions, the 8B model. One model and one setup; no claim beyond that.

### `ask` with a stub model (2026-11-20)
- A small HTTP stub in the script's process answered Ollama's chat request with a fixed text, and the stdio child was started with `OLLAMA_HOST` pointing at it (the variable was already known to be honoured, 2.2.2). `ask` over stdio then returned `is_error` false and the stub text both times, with 2 sources and 2 contexts.
- Timings: client entry 28.80 s, first `ask` 9.08 s, second 0.27 s; the real-model `ask` took 81.65 s in the first run. The difference between two single runs suggests most of that time is the model call (the provider sets `keep_alive` to 0, read in code, so the model is reloaded each call); the split was not measured.
- The stub received 2 requests, each to `/api/chat` with model `llama3.2`, `stream` false, `keep_alive` 0.0, options temperature 0.0, one message of 523 characters and a `tools` key (its value was not printed). The `ollama` client (0.6.2) accepted a reply with `message` (role and content) and `done`.
- Not checked: whether the reranker model is available on CI. The first `ask` includes the reranker load (about 9 s here).

### HTTP from the host (2026-11-20)
- `MCPServer.run` for streamable HTTP takes `host` and `port` (the typing overload, read in code), so a `--host` argument is a pass-through. `labs/mcp_http_host_lab.py` does that without touching `src/`, run in a one-off container (`docker compose run --no-deps` with `-p 127.0.0.1:3002:3001`), so the running `app` container and its mount were not touched. The `app` service publishes only `127.0.0.1:8000:8000` today (read in the compose file).
- Server bound to 127.0.0.1 inside the container: the port opened after about 36 s, and `curl` from the host got no HTTP reply (code 000, curl exit 56).
- Server bound to 0.0.0.0 inside the container: the port opened after about 33 s; `docker ps` showed the mapping as `127.0.0.1:3002->3001/tcp` only; `curl` with GET on `/mcp` gave HTTP 400; the SDK client in the host venv entered after 0.21 s, listed both tools and called `search` (2 hits, 5.96 s on that first call).
- Default and pinned client on one server: entered after 0.15 s and 0.06 s; `search` 3.49 s and 2.41 s. The server log showed `POST /mcp` lines in counts of 0, then 3 after the default client, then 5 after the pinned one: 3 requests against 2. This fits the discover probe sent on connect in default mode (read in code); the request bodies were not captured, so the cause comes from the code and not from the wire. It closes the extra-POST item from 2.2.7 as an observed difference of one request.
- `search` from the host over HTTP took 2.41 to 5.96 s, against 0.05 to 0.17 s over stdio and 0.17 s over HTTP in the 2.2.2 prototype; not explained.

### Documentation read: hosts (2026-11-20)
The pages came from search results and were not opened in full. No host was tried, and licence and plan terms were not read, so "no cost" is not established for any of them.
- Goose: stdio and streamable-HTTP extensions; a per-extension timeout in seconds (the official getting-started page shows 300 in its example). A mirror of its docs that is not the official site gives 120 s as the default (third-party).
- VS Code: stdio and HTTP servers in `mcp.json`; a Docker-based stdio server must run in the foreground (our `exec -T` command does). The pages returned state no start-up or call limit.
- Claude Code: a start-up timeout through the `MCP_TIMEOUT` environment variable and a per-server `timeout` field in milliseconds for tool calls (its docs). User reports on its issue tracker say values above 60 s for the start-up timeout were not honoured and that Claude Desktop has a fixed tool timeout (user reports, not confirmed). Not checked against the "no paid tools" rule.
- None of the pages states which protocol revision a host speaks.
- Against our numbers (inference): start-up of 24 to 38 s and `ask` of 82 to 130 s would exceed a 10 s start-up limit or a 60 s call limit if a host had one; only Goose and Claude Code document settings to raise them. The SDK page read in 2.3.1 says hosts launch a stdio command and gives no limits.

### Decisions for 2.3.3 and 2.3.4 (design judgment unless marked)
- 2.3.3, the consumer (option B): a small in-repo client that runs a fixed sequence, `search` then `ask`, over stdio with the SDK, and builds the arguments itself. Reason: the model-chosen run gave 4 unusable calls out of 4. Dropped: a model-driven agent loop with the local 3B model. Details: default connect mode (the connect waits for the server, 26 to 38 s); pass the environment explicitly (the child gets a short allow-list, documentation read in 2.3.1); omit `doc_type` for the whole corpus; a per-call `read_timeout_seconds` for `ask` above the observed 82 to 130 s (the value is an estimate, set in 2.3.3); map the -32001 error, an `is_error` result and a start-up failure to readable messages. The stderr capture with `errlog` is documented and was not tried, so 2.3.3 tries it first.
- 2.3.4, option C (live `ask` test over stdio): goes in. The stub variant ran here (9.08 s for the first call against 81.65 s with the real model, two single runs). Whether the reranker and embedding models exist on CI was not checked, so the first CI run decides whether the stub variant runs there or skips with a reason that names the model. A real-model variant that skips without Ollama stays an option.
- 2.3.4, option D-lite (localhost HTTP): decided on 2026-11-20 to include it. Changed design: the `--host` argument keeps the default 127.0.0.1, but the container side must bind 0.0.0.0 for the published port to answer (the run with the default host got no reply, the run with 0.0.0.0 worked), while the compose mapping stays on 127.0.0.1 on the host side. Costs and risks: a compose edit and recreating `app` (the empty mount came up four times, see the 2.2 notes); no authentication, so other containers on the compose network could reach port 3001 (inferred from the bind address, untested); no host is known to need a URL, because documented hosts take a launch command. Benefit: a connect in 0.06 to 0.21 s once the server runs, against 26 to 38 s for a new stdio server each time.
- Deferred, with reasons: reaching the server from other machines (D-full). The server has no authentication until the security stage, and `ask` triggers the model and the Cloudflare quota; the VM design publishes no ports (SSH only, one-off app containers) and a permanent server container would break it; start-up memory on the 952 MB VMs was never measured. An untested alternative: stdio over SSH would reach the server without opening a port (inference).

### Open and unexplained after the Lab
- The 91.81 s first model call against 3 to 4 s for the next ones. The provider sets `keep_alive` to 0, but the lab's own Ollama client did not, so that is only a candidate.
- About 2 to 3 s between the server's setup total and the client's entry time, and about 2.1 s of extra time in each client block.
- Why the SDK's 10 s discover limit did not cut a 26 to 38 s connect.
- The first `search` over HTTP from the host taking 2.41 to 5.96 s.
- Whether the server stops an `ask` that the client abandoned after a timeout.
- Which protocol revision each host speaks, whether any host works with this server, and the licence or plan of each: none was read or tried.
- Whether the reranker model is available on CI, and whether `errlog` captures the start-up failure (not tried).

## Story 2.3 build and test (2.3.3 to 2.3.7)
Naming: the packages were `eai.mcp_server` and `eai.mcp_client` until 2.3.5. They are `eai.mcp.server` and `eai.mcp.client` now, and in 2.3.6 the module `eai.mcp.server.server` became `eai.mcp.server.app`. The sections above this one, and the commands in them, keep the names that were true when they were written. In 2.3.7 the client modules `stdio.py` and `streamable_http.py` moved to `eai.mcp.client.transport.connections`, and `ask_through_stdio` and `ask_through_http` became `StdioConnection` and `HttpConnection` (see the section on the client transport plugins below).

Source: the hand-over files written at the end of 2.3.4 and 2.3.5 and in the first part of 2.3.6, which record the Jira comments, the command output and the decisions. Every figure is a single local run taken at the time (CI figures are marked); none was re-measured while this section was written. Code is described as those files describe it, except where a line says "read in code" (read in 2.3.6 from the Makefile and from `src/eai/mcp/client/__main__.py`).

### Consumer (2.3.3, PR #150)
- Package `src/eai/mcp/client/` (built as `src/eai/mcp_client/`): a docstring-only `__init__.py` and the modules `consumer.py`, `stdio.py`, `streamable_http.py` (added in 2.3.4) and `__main__.py`. A test checks that a fresh process importing the consumer loads none of `chromadb`, `sentence_transformers` and `torch`.
- `run_question(session, question, ...)` works over any object with `list_tools()` and `call_tool(...)`, so the tests use a fake session. It lists the tools, then calls `ask`; with `with_hits` it calls `search` first and keeps the hits. It returns the answer, the sources, the contexts and the hits. The defaults are 60 s for `search`, 300 s for `ask` and 150 s for the server to start. **Estimate**: they were chosen above the times seen in 2.3.2, not derived from a measurement of their own.
- The error classes carry the exit code: `ToolFailed` 1, `ServerStartFailed` 3, `ServerUnreachable` 3 (added in 2.3.4), `ConsumerTimeout` 4 (an MCP error with code -32001 becomes "<tool> did not answer within <n> s"), `UnexpectedResult` 4 and `ConsumerError` 4.
- `stdio.py` turns the SDK's `MCPError(-32000, "Connection closed")` from a server that died at start-up into `ServerStartFailed` with the last 15 non-empty stderr lines, because the SDK client reports nothing else. A timeout before the connect becomes `ConsumerTimeout`.
- `python -m eai.mcp.client --question Q [--k N] [--doc-type T] [--show-hits] [--url URL] [--start-timeout S] [--search-timeout S] [--ask-timeout S]`. The answer goes to stdout, then a blank line and `Sources:` with the unique names in order (or `Sources: (none)`); with `--show-hits` a list of search hits in raw vector order follows. Errors go to stderr as one `Error:` line. **Read in code.**
- `make mcp-ask QUESTION='...' [K=] [DOC_TYPE=] [MCP_COLLECTION=<name>] [SHOW_HITS=true] [MCP_URL=<url>]` runs the client in the app container with `docker compose exec -T`. Make reports any non-zero exit of the client as its own status 2. **Read in code.**
- `python -m eai.mcp.client (--list-resources | --read-resource URI) [--resource-timeout S] [--url URL] [--start-timeout S]` (2.4.3) lists the resource URIs and URI templates or prints the text of one resource; `make mcp-resources [RESOURCE_URI=<uri>] [MCP_URL=<url>] [MCP_COLLECTION=<name>]` runs it in the app container. **Read in code and run** (see the Story 2.4 build section).
- Design change from the 2.3.2 plan (design judgment): `ask` is the default call and `search` is optional behind `--show-hits`. A model-driven loop was not built: the local 3B model made 4 unusable calls out of 4 in 2.3.2 (single setup).
- Tests: `tests/test_mcp_client_consumer.py` (21 tests) and `tests/test_mcp_client_stdio.py` (8 tests, including two real child processes that are not the server). Tool names, argument names, timeouts and exit codes are literals.

Real runs on the fixture collection (single runs, 2026-11-21):

| Run | Result |
|---|---|
| success, `K=2 DOC_TYPE=primary SHOW_HITS=true` | exit 0 in 124 s; sources `dev-environment.md` and `cooking.md`; raw hits `dev-environment.md` chunk 0 (distance 0.3281) and `gardening.md` chunk 0 (distance 1.7056) |
| a bad `doc_type` | exit 1 in 40 s |
| a collection that does not exist | exit 3 in 25 s |
| `--ask-timeout 5` | exit 4 in 36 s |

CI for PR #150: 691 passed, 5 skipped, 1 xfailed in 412.60 s (single run).

### Ask coverage and HTTP (2.3.4, PR #151)
Figures are single runs from 2026-11-22 to 2026-11-24, local unless marked.

What was built:
- `tests/ollama_stub.py`: a small HTTP stub that stands in for Ollama's chat endpoint. `ollama_stub()` yields its URL and the list of requests it received, and `STUB_ANSWER` is the fixed reply. `tests/test_ollama_stub.py` has 2 tests.
- `tests/test_mcp_server_errors.py` has 5 tests, all marked `live`: the two failure tests from 2.2.5, a stdio `ask` test and an HTTP `ask` test that point `OLLAMA_HOST` at the stub, and a real-model `ask` test. The real-model test skips when Ollama is unreachable or the model is not pulled; its skip check lists the models through the Ollama client and matches a name prefix, so it loads no model. The HTTP test starts the real server over HTTP on a free port; the stub received exactly one chat request, which shows the environment variable reached the server process. The assertions are literals that do not depend on the model's wording (from the sub-task text).
- Server: a `--host` argument (default 127.0.0.1) passed to the SDK's `run`, and `MCP_HOST` in `make mcp-server`. Compose: the `app` service publishes `127.0.0.1:3001:3001`, so the host side stays loopback. HTTP mode of `make mcp-server` runs `docker compose exec` without `-T`, so the command needs a terminal; stdio keeps `-T` so that stdout carries only the protocol. To reach the server from the host terminal use `make mcp-server MCP_TRANSPORT=streamable-http MCP_HOST=0.0.0.0` (**read in code**: the Makefile comment).
- Client: `streamable_http.py` with `ask_through_streamable_http`, the `--url` option and `MCP_URL`, `ServerUnreachable` (exit 3), and `exception_leaves` in `consumer.py`, which flattens the nested exception groups the SDK raises.
- Error mapping (`translate_failure` in `streamable_http.py`): a `ConsumerError` leaf passes through; any `httpx2.NetworkError` leaf becomes `ServerUnreachable` with the text `<what> <url> (<ClassName>: <message>)`, where `<what>` is "could not connect to" only for a `ConnectError` before the session is up and "lost the connection to" otherwise; a `TimeoutError` before the session is up becomes `ConsumerTimeout`; anything else is re-raised and caught by `main()`, which prints `Error: <Class>: <message>` and returns 4.
- Exit codes of `python -m eai.mcp.client`: 0 success; 1 tool error or a rejected resource URI (2.4.3); 2 bad arguments; 3 the server failed to start or closed the connection, or with `--url` could not be reached; 4 a timeout, an unexpected result or any other exception. **Read in code.**

Who can reach what. Two settings decide it: the address the server binds inside the container (`--host`) and the host side of the compose mapping (loopback). `0.0.0.0` is a bind setting ("all interfaces"), not an address a client connects to.

| Client | Server bound to 127.0.0.1 inside | Server bound to 0.0.0.0 inside |
|---|---|---|
| Same container (tests, probes), `http://127.0.0.1:3001/mcp` | works (observed) | works (observed) |
| Host terminal through the published port | no reply (observed) | works (observed) |
| Another container on the compose network | not reachable (inference) | reachable, with no authentication (inference) |
| Another machine or VM | not reachable (general knowledge) | only if the host side of the mapping is changed from loopback and a firewall allows it (general knowledge) |

pytest runs inside the app container, so a test cannot reach the host side of the mapping; the host check is a recorded manual run. Programs on Windows outside WSL were not tested. Docker forwards a host request with a bridge source address (seen in the server log; the address is not recorded here).

Results:
- `ruff check` and `ruff format --check`: clean (189 files).
- `make test-fast`: 645 passed, 84 deselected in 122.51 s (2m20.5s wall clock), against 616 passed, 81 deselected in 146.87 s before 2.3.4. The prediction of 29 new non-live tests (2 stub, 3 registration, 3 CLI, 17 streamable HTTP, 4 in the new CLI file) matched, and the deselected count rose by 3, the new live tests.
- `tests/test_mcp_server_errors.py` with Ollama running: 5 passed in 176.33 s (3m10.46s wall clock), no skip. Earlier single runs: the stdio stub test took 97.08 s (the estimate was 40 to 70 s, so the estimate was wrong); the real-model test failed on its first run at the outer 300 s guard (the estimate was too tight) and passed after the limits were raised to 420 s inside and 600 s outside, in 196.05 s; the HTTP stub test took 57.76 s (the estimate was about 100 s). The limits stay estimates.
- Skip paths run on purpose: `OLLAMA_HOST` on a closed port gave a skip whose reason names Ollama (64.81 s); an unknown model name in `EAI_LLM_MODEL_NAME` gave a skip whose reason names the missing model (41.86 s).
- Production collection `capstone_docs`: 1177 total and 98 primary before and after the errors-file run; fixture collection `mcp_server_live_test` 6 both times. The reading was taken after `make test-fast`, so the pair brackets the errors-file run only.
- CI for PR #151: 722 passed, 6 skipped, 1 xfailed in 362.26 s (PR #150: 691 passed, 5 skipped, 1 xfailed in 412.60 s). The change, +31 passed and +1 skipped, is 32, the count of new tests (29 non-live and 3 live). The numbers fit the two stub tests having run on CI and the real-model test being the extra skip. **Inference**: the per-test list of the CI log was not read, so it is also not known whether CI has the reranker and embedding models.
- HTTP bind probes (a manual script that waits until the server answers inside the container and then asks from the host): the default host gave `inside=406 host=000`; `--host 0.0.0.0` gave `inside=406 host=400`. A plain GET got 406 from Python `urllib` and 400 from `curl`; the headers were not compared.
- Host client over `--url` through the published port, on the production collection, k=2, primary: 76.6 s, exit 0, one source `dev-environment.md`. `make mcp-ask MCP_URL=http://127.0.0.1:3001/mcp K=2 DOC_TYPE=primary` with the client in the app container and the server in another terminal: 60.768 s, exit 0, an answer citing `dev-environment.md`. The whole `make mcp-ask` over stdio on the fixture took 232.67 s (earlier runs: 124 s, and 81.65 s for `ask` alone). The spread is not explained.
- A stopped server behind the still-published port: before the fix the client printed a traceback ending in `httpx2.ReadError` and exited 1; after the fix it prints `Error: lost the connection to http://127.0.0.1:3001/mcp (ReadError: )` and exits 3. The message after the class name is empty, so the class name in the text is what makes it readable.
- `httpx2` classes (read from the pinned `httpx2==2.16.0`): `ConnectError`, `ReadError`, `WriteError` and `CloseError` sit directly under `NetworkError`; `RemoteProtocolError` is under `ProtocolError`; `ReadTimeout` and `ConnectTimeout` are under `TimeoutException`. The tests cover made-up exceptions, a closed port, `ReadError`, `WriteError` and `CloseError` in both phases (before and after the session is up), `RemoteProtocolError` and `ReadTimeout` as not recognised, and a real socket server that accepts and resets. The last one passed; which `httpx2` class its leaf was is covered under 2.3.5.
- Ctrl+C on `make mcp-server`: without `-T` the server shut down cleanly and no server process was left (three runs, the last one through make); with `-T` one server process stayed running in both earlier runs. The cause was not observed.
- During an `ask` through `make mcp-ask MCP_URL=...` the server log showed the cross-encoder reranker model loading, with HEAD and GET requests to huggingface.co. What triggers the load, whether offline mode is set in the local app container and how long the load took were not checked.
- The empty `/app` mount in the app container happened a fifth time on 2026-11-24 (a test run and a host client run earlier that evening were fine). `docker compose up -d --force-recreate --no-deps app` fixed it. The cause is still unknown.

Decisions (mine, with the reason):
- The scope stayed small: reaching the server from other machines is a separate follow-up story (see the Story 2.3 outcome).
- Both `ask` variants exist: a stub test that runs everywhere and a real-model test that skips without Ollama.
- Host port 3001 is shared with `make mcp-hello-server` in the host venv, so the two cannot run together (accepted).
- Client modules are named after the transport (`streamable_http.py`); the CLI option stays `--url`.

### Package rename and break checks (2.3.5, PRs #152 and #153)
Single local runs, 2026-11-25, with Ollama running unless marked.

Rename:
- `eai.mcp_server` became `eai.mcp.server` and `eai.mcp_client` became `eai.mcp.client`: 32 files edited (29 Python files) and `git mv` of both packages; only a docstring `__init__.py` sits directly under `src/eai/mcp/`. `python -m eai.mcp.server` and `python -m eai.mcp.client` replace the old commands in the Makefile, the README, `scripts/mcp-inspect.sh`, the labs scripts and the tests. The process-scan marker is `-m eai.mcp.server`, and the logger name `eai.mcp.server` follows the package. Test file names (`test_mcp_server_*`, `test_mcp_client_*`, `mcp_server_fixture.py`) and the labs file names were kept on purpose.
- Git shows `src/eai/mcp/server/__main__.py` as a delete plus a create, because the file is five lines and its edited lines fall under the similarity threshold. The content is fine.
- `tests/test_mcp_package_paths.py` pins the new module paths, that the old paths are gone, the folder layout, that `import mcp` from the project folder reaches the SDK and that `python -m eai.mcp.server --help` runs (15 tests then, 16 now).
- A grep for the dotted old name missed `from eai import mcp_server` (a space instead of a dot) and one test file failed at collection; the edit script now counts every form per file and refuses on a mismatch (all 32 counts matched).
- `notes/`, `CHANGELOG.md` and `docs/` keep the old module names as history (decision); the naming line at the top of this part says so.
- `import mcp` next to `eai/mcp/` (**single run**, Python 3.12 in the app container, a throwaway tree under /tmp): from the project folder, from `src/` and after `import eai.mcp` it reaches the SDK (the `mcp` package in site-packages); a `python -c` run with the working folder `src/eai`, and a script file inside `src/eai/`, resolve `mcp` to `eai/mcp` and shadow the SDK. Nothing in the repo starts from inside `src/eai/`. This is a known limitation, in the same family as the reason `streamable_http.py` is not called `http.py`.

Deliberate breaks (a local branch that was never pushed; nothing was committed for them; each was undone with `git checkout -- <file>` and checked with a clean `git status --short`):

| # | Break (file) | Failed (single run) |
|---|---|---|
| 1 | tool name `ask` changed to `ask_question` (`consumer.py`) | 16 of 21, 5 passed; four of the passes were wrong passes (same exception class and code, message fragment still matched). After PR #153 the same break fails 20 of 21; the one pass checks imports only |
| 2 | `k` not put into the arguments (`consumer.py`) | 2 (the two `k` tests) |
| 3 | `ask` returns without `contexts` (`tools.py`) | 2: `test_mcp_server_ask.py::test_ask_returns_answer_sources_and_contexts_only` and `test_mcp_server_surface.py::test_ask_returns_the_answer_sources_and_contexts` |
| 4 | `translate_failure` maps only `ConnectError` (`streamable_http.py`) | 7: `ReadError`, `WriteError` and `CloseError` in both phases (6) plus the reset-socket test. So that test's leaf is a `NetworkError` but not a `ConnectError`; the exact class stays undetermined |
| 5 | `host=args.host` removed from `server.run` (`server.py`, now `app.py`) | 2 (the default-host and the `--host 0.0.0.0` tests) |
| 6 | the `main()` catch-all changed to catch only `ZeroDivisionError` (`client/__main__.py`) | 3; the Ctrl+C test passed |
| 7 | `run_ask` without `tool_errors()` (`tools.py`) | 5: three in `test_mcp_server_ask.py` and both live error tests (73.25 s) |
| 8 | scan marker `-m eai.mcp_server` (`mcp_test_helpers.py`) | 1: the real-server scan test (the hello-server scan test passed) |

Finding: a test that asserts only an exception class, an exit code or a message fragment can pass for the wrong reason. Break 1 showed it for four consumer tests, and PR #153 made them assert the full error text (test-only change).

Predictions that were wrong: break 1 (I predicted most tests would fail; four wrong passes were a surprise), break 4 (one more failure than the six I predicted), the time of the live run (I said 8 to 10 minutes; it took 349.94 s), the time of the full suite (I said 25 to 30 minutes; it took 1090.96 s) and the diff stat of the break-1 fix (I said 6 insertions; it was 4).

Final checks:
- `ruff check` and `ruff format --check`: clean (191 files).
- `make test-fast` after the rename: 660 passed, 84 deselected in 149.07 s (2m29s); that is 645 before plus the 15 new tests.
- The three live files that start the real server: 69 passed in 349.94 s (6m11s wall clock), no skips.
- Full suite on main after both PRs: 742 passed, 1 xfailed, 1 xpassed in 1090.96 s (18m10s; 19m33s wall clock); 744 collected against 656 in 2.2.7; no skips. The xpass is the generation case with the unassisted weakness, as in earlier runs; the xfail is the long-standing retrieval marker in `tests/test_retrieval_quality.py`.
- The golden-set evaluation (3 repeats, no output file): 7 pass, 0 fail, 2 xfail, 0 xpass, keyphrase 1.00, hit 1.00, recall 1.00, MRR 0.81, 0 flaky, in 6m58.220s (7m16s before); identical to the baseline.
- Production collection `capstone_docs`: 1177 total and 98 primary before and after every run; fixture collection 6; 0 leftover server processes.
- CI: PR #152 737 passed, 6 skipped, 1 xfailed in 479.61 s; PR #153 the same counts in 511.40 s (the 722 of PR #151 plus the 15 new tests; CI has no Ollama, hence the 6 skips).

### Module rename to `app` (2.3.6, PR #154)
Single local runs, 2026-11-25.
- `src/eai/mcp/server/server.py` became `app.py` with `git mv` (a 100% rename); `create_server`, `build_parser` and `main` stay in it. Design judgment: `eai.mcp.server.server` repeated itself. The names producer, generator and handler were considered and rejected: MCP calls the two sides client and server; "consumer" is what `eai.mcp.client.consumer` does, and this module is not a producer; "handler" suggests per-request code, which lives in `tools.py` and `resources.py`.
- 8 files were edited besides the move (27 insertions and 27 deletions in all): the import in `__main__.py`, the labs host script and the two live test files, the import and the test alias in the registration and surface tests (`server_module` became `app_module`), a docstring in `resources.py` that named the file, and `tests/test_mcp_package_paths.py`, which now pins `eai.mcp.server.app` and checks that `eai.mcp.server.server` is gone (16 tests). The logger name `eai.mcp.server` did not change.
- Checks: `ruff check` and `ruff format --check` clean (191 files); `make test-fast` 661 passed, 84 deselected in 160.58 s (660 before plus the new `OLD_MODULES` case); the three live files 69 passed in 360.81 s with 0 leftover server processes; CI 738 passed, 6 skipped, 1 xfailed in 271.02 s. The full suite and the golden-set evaluation were not run again, because nothing in retrieval or generation changed (decision).
- Not done: moving `build_parser` and `main` into `__main__.py`, as the client does, with the registration kept in a separate module. The layouts of the two packages differ (the server's command line is in `app.py`, the client's in `__main__.py`); the 2.3.6 review decided to keep them (see the Review part below).

### Review (2.3.6, part b)
Single local runs, 2026-11-27 and 2026-11-28, on the branch `review/2.3.6-mcp-notes-readme-changelog`. The review went through the duplication list; each case was decided separately, and cases were merged only where they were really shared.

Done:
- `leaf_exceptions` (a test helper) and `exception_leaves` (in the client) were the same recursion. The helper was deleted, and its users (the hello shared cases and four lab scripts) import `exception_leaves` from `eai.mcp.client.consumer`. The tests now depend on the client package for this one function; that module imports only the SDK and the standard library, and a test pins this.
- The two inline copies of the stdio server parameters (the shared cases and the unreachable-model test) use `fixture_server_params`, and the imports that became unused (`os`, `sys`, `SRC`, `StdioServerParameters`) went with them. `stdio.server_parameters` stays: it is the client's own default (the process environment only, with no `PYTHONPATH` and no collection setting). The hello `PARAMS`, the `-c` child in `tests/test_mcp_client_stdio.py` and the lab scripts stay, because they start other servers or are history.
- Names: `ask_through_server` became `ask_through_stdio` and `ask_through_streamable_http` became `ask_through_http` (the module stays `streamable_http.py`, because a module named `http.py` would shadow the standard library module). The `main()` keywords `runner` and `url_runner` became `stdio_runner` and `http_runner`, and the CLI test helpers became `fake_stdio_runner` and `fake_http_runner`. The 2.3.4 section above keeps the names that were true then.
- `tests/test_mcp_client_cli_unexpected.py` (3 tests, 4 cases) was merged into `tests/test_mcp_client_cli.py`, and its comment that pointed at the removed helper was reworded.

Kept, with the reason (design judgment):
- The test file names (`test_mcp_server_*`, `mcp_server_fixture.py`): they describe the MCP server tests and still read correctly next to `eai.mcp.server`; a rename would touch many files and the README table.
- The layout difference between the two packages (the server's command line in `app.py`, the client's in `__main__.py`): moving `build_parser` and `main` would change about 15 lines of patch targets in the registration tests for symmetry only.
- The five `FakeAdapter` classes and the base folder constant in `tests/test_path_constants.py`: unchanged from the 2.2.6 decision.

Checks:
- The non-live MCP tests (`tests/test_mcp_*.py`, live tests deselected): 240 passed and 69 deselected after each of the three code commits, in 84.23 s, 136.01 s and 52.29 s. The spread of times is not explained.
- Live files: the shared cases and the errors file 62 passed in 357.72 s after the helper change; the errors file 5 passed in 212.49 s after the renames; 0 leftover server processes both times.
- `ruff check` and `ruff format --check` clean (191 files, then 190 after the merge of the two test files).

Open for 2.3.7:
- A plugin layout for the client transports (design judgment, the same pattern as the five plugin domains): a `transports` folder with a base class, a registration decorator and the two modules as registered classes, and `main()` picking the transport by `--url`. It would also merge the roughly 12 duplicated lines of the two `ask_through_*` functions behind two hooks (how to open the client, how to read a failure). It was not done here because it is a refactor with a new abstraction (about 15 files, the live files to re-run), the protocol revision in use has two transports (HTTP+SSE is deprecated), and the transport is chosen by `--url` and not by `config.yml`. Decided on 2026-11-28: do it in 2.3.7 as its own pull request after this one merges; the `main()` keywords above would then be replaced by a registry lookup. Done in 2.3.7 (PR #156): the next section records what was built and where it differs from this proposal.

### Client transport plugins (2.3.7, PR #156)
Single local runs, 2026-11-28 and 2026-11-29, on the branch `refactor/2.3.7-mcp-client-transports` (three commits, one per step). The client was meant to behave as before: the changes are moves, renames and a shared base.

Built:
- The layout follows the other plugin domains, with the base outside the plugin package. `src/eai/mcp/client/transport/base.py` holds the `Connection` base class, `register_connection`, `get_connection` and `DEFAULT_START_TIMEOUT`. The plugin package `src/eai/mcp/client/transport/connections/` holds `stdio.py` (`StdioConnection`, registered as `stdio`) and `streamable_http.py` (`HttpConnection`, registered as `http`). Its `__init__.py` imports both modules and lists them in `__all__`, as the other plugin packages do. The old-to-new table is in the CHANGELOG.
- The shared flow is written once in `Connection.ask`: the start limit that is switched off when the client is up, the call to `run_question` and the failure translation. A plugin supplies two hooks, `open_client()` and `map_leaves()`. A `ConsumerError` among the leaves passes through in the base, so a plugin never sees it.
- `main(argv, connection_getter=get_connection)` asks for `http` with `url=` when `--url` is given and for `stdio` otherwise. The keywords `stdio_runner` and `http_runner` are gone, and the command line tests use one fake getter that records the names and settings it was asked for.
- `StdioConnection.open_client()` creates the temporary file for the child's stderr and, when it ends, reads the text into `stderr_text`, which `map_leaves` adds to the error. This works because one instance serves one call (design judgment).
- `register_connection` raises `ValueError` for a name that is already registered, and `get_connection` raises `ValueError` for an unknown name and lists the available ones. The `llm` registry (read in `eai/llm/base.py`) overwrites a duplicate silently; the other registries were not read. Making the five consistent is planned for Story 2.5, in its own pull request, as an added feature because a duplicate name would then raise (decided 2026-11-29; on 2026-11-28 it was a separate pull request without a story). Done in 2.5.7: all six registries raise `ValueError` on a duplicate name.
- `consumer.py` is unchanged and `eai/registrations.py` is untouched. The base imports only the consumer and the standard library, and the command line imports the connections package directly. The existing test that checks that importing the consumer loads no heavy module was part of the passing runs.

Decided on 2026-11-28, against the proposal in the 2.3.6 review above:
- The class is `Connection` and the plugin package is `connections`, because the `client` package already says what they belong to (the proposal said `transports` and `ClientTransport`).
- Common code goes in the base, and each plugin file holds only what differs.
- There is no `--transport` option: `--url` keeps meaning http, so there is no case of http without a URL to validate.
- One commit per step, and the file `streamable_http.py` keeps its name.

Checks (single runs):
- The 16 new tests in `tests/test_mcp_client_transport_base.py` use fakes only. The non-live MCP tests (`tests/test_mcp_*.py`, live deselected) went from 240 to 256 passed after the base, 262 after the stdio move and 265 after the http move, with 69 deselected each time (70.25 s, 63.46 s and 82.90 s).
- `make test-fast` 686 passed, 84 deselected in 368.20 s (661 in 160.58 s before). The difference in time is not explained.
- `tests/test_mcp_server_errors.py` (live, real servers): 5 passed in 188.19 s after the stdio move (second run, see below) and 5 passed in 414.13 s after the http move, with 0 leftover server processes each time.
- `ruff check` and `ruff format --check` clean (193 files after the first commit, 194 after the others). CI for PR #156: 763 passed, 6 skipped, 1 xfailed in 492.33 s.
- The CI log of #156 was read in the browser (searches for the test names and the skip lines). `tests/test_mcp_server_errors.py` showed `....s`. The 6 skips add up from the lines of three files (1 in the live evaluation file, 4 in the generation quality file, 1 in the errors file). The two stub `ask` tests are the third and fourth tests defined in the errors file and show as passed; the skipped one is inferred to be the real-model test, which skips when Ollama or its model is missing (the log gives no skip reasons, and the order is the default one). Searches for the two model names and for `huggingface` found nothing in the log.
- Twelve deliberate breaks of the new code were run in the repository on 2026-11-29 (single run), one at a time, each in one source file and restored with `git checkout` afterwards. After each, the six non-live client test files were run with `-x` (`test_mcp_client_cli.py`, `_consumer.py`, `_stdio.py`, `_streamable_http.py`, `_transport_base.py` and `test_mcp_package_paths.py`). All 12 were caught by at least one test, and the tree was clean afterwards. The breaks: the start limit not switched off; `ask()` catching only `RuntimeError`; a duplicate name not refused; an unknown name giving a `KeyError`; `get_connection` dropping its settings; the stderr text not kept; the stderr tail keeping the first lines; a dead server not recognised; a refused HTTP connection not mapped; the two unreachable messages swapped; the timeout message changed; `--url` ignored. `-x` stops at the first failing test, so only that test is known for each break (the stdio dead-child test caught two of them). The live errors file was not run against the breaks.

Seen once and not explained:
- After the stdio move, the stdio stub test in `tests/test_mcp_server_errors.py` failed once with `ConsumerTimeout: the server did not start within 150 s` (the file: 4 passed, 1 failed in 524.78 s, 0 leftover processes). The server stderr tail in the message showed name resolution to huggingface.co failing, with retries. The next run of the file passed. The cause was reported as a network problem on the machine; it was not otherwise checked, and no run on the code from before the move was made for comparison.

Not done:
- Reading the other four registries for their duplicate-name behaviour.
- The breaks against the live errors file, and a break of the shared flow that is checked only by a real server.
- The real `ask` path in offline mode, and any check on a VM.

Open items at close-out (2.3.7):
- CI log of #156: closed (see the checks above). The stub `ask` tests ran and passed in CI. Whether the models are downloaded in CI is not recorded in the log: the compose file keeps them in a named volume and the workflow (`dev-env.yml`) shows no cache step, so a fresh runner most likely downloads them (inference).
- Offline mode in the app container: it is not set there (`HF_HUB_OFFLINE` and `TRANSFORMERS_OFFLINE` are empty), and the models are in `/hf-cache`, which `HF_HOME` points to. The stdio client starts the server with a copy of its own environment, so the setting reaches the server (read in code, not observed in the server). With `HF_HUB_OFFLINE=1` set in the test process, the errors file gave 5 passed in 233.21 s and 0 leftover server processes (single run, no control run, so no speed-up is shown).
- `-T` and Ctrl+C: after Ctrl+C on `docker compose exec -T app pytest tests/test_mcp_server_errors.py`, the prompt returned but pytest kept running in the container, and it had ended by itself a few minutes later with 0 leftover server processes (single run). An interrupt in the middle of a run was not tested. Accepted as it is.
- Deliberate breaks of the new code: done, see the checks above.
- The first-run start failure: seen once, not explained (see above).
- The time spreads: open, not explained (see the open questions).
- The two VM indexes: refreshed on 2026-11-30 after #157 merged (see the list after these items).
- Duplicate-name behaviour of the older registries: Story 2.5, in its own pull request, as an added feature (decided 2026-11-29).
- Remote access: a new story after Story 2.5 (decided 2026-11-29).

After the merge of #157 (2026-11-30, single runs, no timings were taken):
- CI for #157: 763 passed, 6 skipped, 1 xfailed in 506.65 s.
- The pipeline demo (the local re-index): 18 files loaded, 1 skipped, 0 errored; 1367 chunks upserted and 14 orphaned chunks cleaned up. `capstone_docs` went from 1177 to 1367 chunks, with 98 primary before and after (read with a probe that does not use `adapter.connect()`).
- The golden-set evaluation with three repeats and no output file: 7 pass, 0 fail, 2 xfail, 0 xpass, 0 error, MRR 0.81, flaky 0, the same as the baseline, with the same two expected failures as before; the baseline stays as it is.
- The two VM indexes: the production image was built from the project folder at the #157 merge (the production stage copies the whole folder, `notes/` included; read in the `Dockerfile`) and sent with `make deploy-image`, then `make deploy-index` ran on each VM, one at a time. First VM: 18 files loaded, 1 skipped, 0 errored, 1367 chunks upserted and no orphan clause in the output; the smoke check passed with 1367 chunks and 712 MB of memory available. Second VM: 1367 chunks upserted and 18 orphaned chunks cleaned (3, 10 and 5 in three files); the smoke check passed with 1367 chunks and 693 MB available. Why the first VM showed no orphans and the second 18 is not explained. The smoke check makes one 16-token call to the Cloudflare model.
- CI for #158 (merged after the items in this list; its figure was added on 2026-12-02): 763 passed, 6 skipped, 1 xfailed in 376.90 s.

## Story 2.4 study (2.4.1)
Written on 2026-12-01 and 2026-12-02. Single runs on the local machine unless marked; no code or test changed in this sub-task. A statement that is an inference or a design judgment says so.

### Baselines on `main` after #158 (before any Story 2.4 change)
- `ruff check .` clean; `ruff format --check .`: 194 files already formatted.
- `make test-fast`: 686 passed, 84 deselected in 215.50 s (pytest's time; 4 m 7.8 s wall-clock).
- `make test`: 768 passed, 1 xfailed, 1 xpassed in 2980.17 s (49 m 40 s; 53 m 9.6 s wall-clock); 770 collected, which equals the CI total for #157 (763 passed, 6 skipped, 1 xfailed); 0 leftover server processes. Nothing is skipped locally because the real-model test ran. The unexpected pass is in `tests/test_generation_quality.py`; which case it is was not read (an unexpected pass seen locally and not in CI is recorded under the known limitations).
- The production-data guard printed `capstone_docs = 1367 total / 98 primary`.
- CI for #158: 763 passed, 6 skipped, 1 xfailed in 376.90 s (no repository file held this figure before).

### Time spread after the WSL settings change (unexplained)
- `.wslconfig` was changed on Saturday 2026-11-28 around 8 am: memory 8 GB, processors 8, swap 4 GB, autoMemoryReclaim gradual. The values before it were not recorded (an earlier note says WSL2 had about 6.7 GiB). The machine is an AMD Ryzen 7 5800H with 16 threads, so WSL uses half of them: `nproc` printed 8 and Task Manager showed half of the CPU in use during the run below.
- Before the change: full suite 1090.96 s (2026-11-25); `make test-fast` 160.58 s (661 tests); the three live files (`tests/test_mcp_server_shared_cases.py`, `tests/test_mcp_server_http_raw.py`, `tests/test_mcp_server_errors.py`: 69 tests) 360.81 s.
- After the change: `make test-fast` 368.20 s (686 tests, during 2.3.7; its time against 8 am on the 28th was not recorded) and 215.50 s (686 tests); full suite 2980.17 s; the same three live files 534.26 s (10 m 4.5 s wall-clock), of which the real-model `ask` test took 230.57 s, the two stub `ask` tests 43.88 s and 42.53 s, the unreachable-model test 43.28 s, and the three slowest server set-ups 50.39 s, 32.31 s and 32.10 s.
- Real-model times of 60.8 s, 76.6 s and over 300 s are recorded for earlier runs, and `make test-fast` took 368.20 s and 215.50 s under the same settings, so these figures do not separate the settings from run-to-run spread.
- Memory was sampled every 30 s during the live-files run (19 samples, 21:56:22 to 22:05:54). Swap in use was 3946 MB of 4096 MB at the first sample and 3942 to 3948 MB until 22:03:16, then 4096 MB (full) from 22:04:50 to 22:05:22 and 4095 MB at the end; memory in use rose from 2683 MB to a maximum of 5927 MB at 22:05:22 (1800 MB available) and was 3049 MB at the last sample. Memory in use plus available at the first sample was 7728 MB, which fits the 8 GB limit.
- Observed: swap was almost full before the run began. Not measured: whether pages moved in and out of swap during the run (that needs `vmstat` or the counters in `/proc/vmstat`), so these figures do not show whether swap slowed the run. The memory rise in the last minutes coincides with the real-model test, the last test of the run (inferred from the order of the tests and its duration, not from per-process data).
- Not tested: the processor limit (the same workload with the setting changed, repeated). Optional, outside the acceptance criteria of Story 2.4.

### Hosts that could be tried (documentation read on 2026-12-01; no host tried)
Three pages were opened in full; every other fact here comes from search results only and is marked. None of the pages states which protocol revision a host speaks.
- Goose (opened: https://goose-docs.ai/docs/getting-started/using-extensions): extensions of type command-line (stdio) or remote (streamable HTTP); a timeout in seconds per extension for a tool call, with 300 in the examples; no default value on that page. Search results only: SSE is not supported; an Ollama provider exists for local models; a third-party mirror gives 120 s as the default timeout.
- VS Code (opened: https://code.visualstudio.com/docs/agent-customization/mcp-servers): the add-server flow offers a command (stdio) or a URL (the page's wording: HTTP or Server-Sent Events); AI features must be enabled; resources can be attached to a request or browsed with a command; no timeout is stated. Whether it can use a local model at no cost was not established. Search results only: a mirror of GitHub's documentation says any Copilot plan, Free included, gives Copilot access.
- LM Studio (opened: https://lmstudio.ai/docs/app/mcp): an MCP host from version 0.3.17, for local and remote servers, configured in `mcp.json` in Cursor's notation (the page does not name the transports); no timeout is stated. Search results only: free to use at home and at work (2025 announcement).
- Claude Code: not re-checked (the 2.3.2 section says it was not checked against the rule of no paid tools).
- The model decides the result: `llama3.2` (the 3B class) chose 4 unusable tool calls out of 4 in the 2.3.2 lab. Installed in Ollama now: `llama3.2` (2.0 GB), `llama3.1` (4.9 GB) and `nomic-embed-text`. Whether `llama3.1` supports tool calling in Ollama was not verified. The machine has 16 GB RAM and a GPU with 2 GB dedicated and 7 GB shared memory.
- Plan for the Lab (proposal): Goose CLI inside WSL with Ollama first, then one Windows-side host; both are untried.

### SSE (design judgment)
- SSE (Server-Sent Events) lets a server keep one HTTP response open and push events to the client. The earlier MCP remote transport used it, with a second endpoint for the client's messages; streamable HTTP replaced it (general knowledge, not checked in this study). Search results only: a Dart SDK page calls the legacy HTTP+SSE transport deprecated and kept only for compatibility; a Goose article says Goose does not support SSE. Not checked: whether the installed SDK (`mcp` 2.3.0) can serve SSE.
- Proposal (not implemented): the transport is deprecated; Goose documents stdio and streamable HTTP, VS Code documents a command or a URL, and LM Studio documents local and remote servers; Story 2.4 tests and documents what exists. Revisit only if a host in the Lab offers SSE alone.

### Documentation gaps found by reading the README MCP section (lines 692 to 766) and these notes
1. The MCP section says only "host terminal, app container up": in the lines read it does not say that the collection must be indexed first (an empty collection gives an error) or where the model for `ask` comes from.
2. The repository's client calls `search` and `ask` only, so the resources can be read only with the Inspector or the SDK.
3. `ask` times appear in three ranges with no common definition: 100 to 130 s in the tool table, about 80 s or more in the Inspector paragraph, and 124 s and 233 s for `make mcp-ask`.
4. The figure "about 460 KB for 886 chunks" is tied to an earlier collection size (1367 chunks now); it was not remeasured.
5. The reachability facts appear in two places: the run paragraph (a server bound to 127.0.0.1 inside the container got no reply from the host) and the client paragraph (127.0.0.1 in `MCP_URL` is the container's own loopback).
6. The known limits are in two places: the README "Not covered" line and the "Known limitations" section here.
7. Placement: one document in `docs/` (not indexed, so no ranking test) plus a short README section.

### Coverage of the documented paths, by test name
Read: the names of 117 tests in six files (`pytest --collect-only`), lines 100 to 215 of `tests/test_mcp_server_errors.py`, and four greps. Test bodies were not read except where stated.
- Covered: the `ask` success path through `StdioConnection` and `HttpConnection` against real servers on the fixture collection (stub model over stdio and over HTTP, real model over stdio), each with a leftover-process check; all eight resources and the two tools in memory, over stdio and over HTTP (19 tests in three variants, 57 cases; the two chunk-by-source resources by the URIs in lines 65 and 66 and the comment at line 213 of the shared-cases file); the raw HTTP rules (7 tests); client failures by name (dying child, silent child, closed port, reset connection, timeouts) and the exit codes 0 to 4 with fake connections (inferred from test names such as "options reach the connection").
- Not covered (by name or grep): the command line `python -m eai.mcp.client` against a real server (its printed output and `--k`, `--doc-type`, `--show-hits`; the only `show_hits` test is in `tests/test_mcp_client_cli.py`); the `make` targets and the README commands in order (no test calls a `make mcp-` target; the only mentions in tests are a comment and the Inspector script test with fake commands); the port published on the host (a comment in the HTTP `ask` test says it stays manual); a real host; Qdrant and pgvector. Update (2.4.3, PR #161 and #162): the command line against a real server and the `make` targets in order are now covered, by `tests/test_mcp_client_cli_end_to_end.py` and `make mcp-end-to-end`; the other items in this list were not re-checked.

### Decisions and plan (2026-12-01; design judgment unless marked)
- End-to-end check, both parts: (A) a pytest check that runs `python -m eai.mcp.client` as a subprocess against a real server over stdio and with `--url`, with the stub model and the fixture collection, asserting the full output and the exit codes; (B) a host-side script that runs the documented `make` commands in README order, not in CI, used by the clean-clone run in 2.4.5.
- Resource reads through the Inspector's CLI (needs Node 22.19 or newer and an `npx` download) stay out of the automated check.
- Qdrant and pgvector through the server: a throwaway script in the 2.4.2 Lab; if the lookups are not implemented there, record a documented limit.
- Resource reading in the client (done: merged in part (a), PR #161; the rest of this line is the plan as written at the end of 2.4.2): planned, conditional; decided at the end of 2.4.2 (lean: yes, because a clean-clone run would otherwise need Node). If yes: its own pull request as part (a) of 2.4.3 (a method beside `ask` on the connection class, a command-line option, the same exit codes, tests over stdio and HTTP, deliberate breaks, documentation), and one explicit exception line in the Story 2.4 Jira text.
- SSE: proposed not to implement (see above).
- Integration document: one file in `docs/` plus a short README section that links to it; the notes keep history and measurements.
- Branches: study/2.4.1-mcp-end-to-end-study, lab/2.4.2-mcp-host-and-backends-lab, build/2.4.3-mcp-end-to-end-check, build/2.4.4-mcp-integration-document, test/2.4.5-mcp-clean-clone-and-breaks, review/2.4.6-mcp-notes-readme-changelog, review/2.4.7-open-items-and-close-out.
- The 2.4.5 full run uses `--durations=25`, with memory sampled every 30 s.

### Open and unexplained after 2.4.1
- The time spread (above), with the processor limit as an untested candidate and swap in and out as unmeasured.
- Whether any host works with this server, and what each shows for the result schemas, the mime type and a long-running `ask` (Lab, 2.4.2).
- Whether the server stops an `ask` that the client abandoned; the first model call time; Qdrant and pgvector through the server (Lab or 2.4.7).
- Whether `llama3.1` supports tool calling in Ollama and can drive a host.

## Story 2.4 lab (2.4.2)

Scope: try real MCP hosts against the real `eai` server (`python -m eai.mcp.server`, version 0.2.0, two tools, eight resources, HTTP endpoint `/mcp` on port 3001) and record what worked, what failed, and what each host showed. Lab scripts kept as records in `labs/`: `mcp_http_proxy_lab.py` (HTTP logging pass-through), `mcp_stdio_spy_lab.py` (stdio logging pass-through) and `mcp_backends_lab.py` (Qdrant and pgvector through the server). Hosts tried between 2026-12-03 and 2026-12-06: Goose 1.61.1 (WSL, Ollama), VS Code 1.148.0 (Windows, and a WSL window) and LM Studio 1.2.5 (Windows). Labels: observed (seen in a log or output), inferred, not tested.

### WSL processor limit (four runs of the three live files, 69 tests)
| | Run 1 | Run 2 | Run 3 | Run 4 |
|---|---|---|---|---|
| `processors` | 8 | 16 | 16 | 8 |
| Docker | 29.9.3 | 29.10.1 | 29.10.1 | 29.10.1 |
| VM at start | up for days | fresh | same VM as run 2 | fresh |
| pytest time | 552.03 s | 330.57 s | 357.27 s | 317.50 s |
| wall-clock | 623 s | 378 s | 408 s | 364 s |
| real-model `ask` test | 236.23 s | 99.29 s | 120.59 s | 97.50 s |
| swap at start | 543 MB | 0 | 7 MB | 0 |
| swap written out (converted from `vmstat`) | about 243 MB | about 9.7 MB | about 157 MB | about 0.3 MB |
- Observed: the three runs on a fresh or recently started VM took 317 to 357 s whatever the setting, so the processor limit does not explain the speed-up. The spread between the two runs at 16 was 27 s.
- Not explained: why run 1 took 552 s. It differed in three ways at once (VM up for days, 543 MB already in swap, older Docker), so the data cannot separate them. Whether Ollama held the model in each run was not checked. Each run is single.
- Decision: `processors=8` stays (`.wslconfig` equals the backup taken before the test).
- CI for #159: 763 passed, 6 skipped, 1 xfailed in 546.33 s.
- CI for #160: 763 passed, 6 skipped, 1 xfailed in 532.24 s.
- CI for #161: 808 passed, 6 skipped, 1 xfailed in 564.68 s.
- CI for #162: 820 passed, 6 skipped, 1 xfailed in 511.98 s.

### Hosts: protocol revision and what each requested
| Host | Transport | Revision | First request | Requests seen |
|---|---|---|---|---|
| Goose 1.61.1 | HTTP | `2026-07-28`, stateless | `server/discover` | `tools/list`, `tools/call`; every request has `params._meta` (version, `clientInfo` goose-cli, `clientCapabilities`) and the `Mcp-Method` / `Mcp-Name` headers; no session id |
| Goose 1.61.1 | stdio | `2026-07-28`, falls back to `initialize` | `server/discover` | the fallback `initialize` came after about 10 s without an answer |
| VS Code 1.148.0 (Windows) | HTTP | `2025-11-25`, with a session id | `initialize` | `notifications/initialized`, a `GET /mcp` stream, `prompts/list` (empty), `tools/list`; on each Browse Resources `resources/templates/list` and `resources/list`; then `resources/read` |
| LM Studio 1.2.5 | HTTP | `2025-11-25`, with a session id | `initialize` | `notifications/initialized`, a `GET /mcp` stream, `tools/list`; no `prompts/list` and no resource requests |
- Observed: one server process served both eras. VS Code replies came as `text/event-stream`; the server advertises `prompts` but has none.
- LM Studio client name `lmstudio-mcp-server-session` 1.0.0, user agent `node`. VS Code logs did not show the revision; it was read from the proxy.
- Proxy limit: `mcp_http_proxy_lab.py` reads each upstream reply to the end, so a long-lived `GET /mcp` stream gets no reply line, and one ended with an `IncompleteRead` traceback when the host closed. Request and reply lines for `POST` are complete.

### Goose
- Observed (HTTP, `llama3.2`): `tools/call` for `search` and `ask` worked. Goose offered the model three tools: `ask`, `search` and `load_skill` (run with `--no-profile`); no tool to read resources. Not checked: Goose with its default extensions.
- Observed: the model sent `"doc_type": ""` (and `k` and `max_results` as strings in one run). The server answered `unknown doc_type ''; use 'primary' or 'meta'`, which Goose showed; the model ignored it and wrote an answer from nothing the server returned. That is a model failure, not a server one.
- Observed: `ask` over HTTP took 55.24 s. The reply was `text/event-stream` with three `: ping` comments before the result; Goose showed the result as one raw text block holding the JSON string (`answer`, `sources`, `contexts`). The 300 s extension limit was not reached, so it was not tested. Server-side warm-up `load_s` 49.11 s.
- Observed (stdio, real server): Goose failed with `failed to start extension "eai"` and `process quit before initialization`, 35.1 s to 64.6 s after the start in different runs. A hello server ready in about 4 s worked; the same server behind a 45 s delay failed at 52.8 s. The stdio spy (real server) showed why, in this order: `server/discover` from Goose at 0.01 s; the server's first log line at 2.81 s; Goose's fallback `initialize` at 9.94 s; the end of the set-up at 42.75 s (imports 32.19 s, embedder 7.32 s); the answer to `server/discover` at 42.90 s; the answer to `initialize` at 42.91 s, an error -32022 (`connection is serving the 2026-07-28 protocol; the initialize handshake is not accepted`); Goose closed its output at 42.95 s.
- Inferred, from the spy: no fixed Goose start limit explains the failure times. The fix is on the server side (answer `server/discover` before the set-up), planned in 2.4.4.

### VS Code (Windows)
- Observed: added with `MCP: Add Server` (HTTP) in the User scope; it started at once, listed 2 tools, and `MCP: Browse Resources` listed all eight resources by name (for example `sources_all`). Reads worked for `sources_all`, `sources_by_type`, `chunks_by_source` (11 chunks for one file) and `chunk_by_id` (an id with `::` worked). `resources/read` took 0.14 s for `sources_all`.
- Observed: each result opened in an editor tab as compact one-line JSON. `sources_all` was in Plain Text language mode; the other views were not checked. `chunks_all` is about 0.7 MB on a single line (674.7K as shown, 700,825 characters counted); it replied at once and the editor stayed responsive. Pretty-printing is a possible server change; not proposed.
- Not tested: tool calls (they need a chat model; no sign-in was made), and the resource `chunk by index`.
- VS Code in a WSL window: the entry was stored in the Remote scope (`~/.vscode-server/data/User/mcp.json`) and in the Workspace scope; both stayed stopped after the add, and a manual start failed with `Cannot start an MCP server before the session runtime has been created. Send a message first.` Not investigated; the server was never reached.

### LM Studio
- Observed: added as a web address (`url`, authentication automatic, no token); it showed connected and listed the tools. The first model load failed (`failed to allocate compute pp buffers`, `failed to allocate buffer for kv cache`) with 1.6 to 2.3 GB of memory available next to the WSL stack; it loaded after Edge and Teams were closed (available memory was not measured again).
- Observed: with Llama-3.2-3B-Instruct Q4_K_M (no tool-use badge shown), three chats (the first before the connection existed) produced no `tools/call` in the proxy log; the answers named tools the server does not have (`get_search_results`, `deliver_search_result`) and sources that are not in the corpus. A second model (Qwen 3 1.7B) gave the same result: the proxy log has no request between the 15:14:01 `tools/list` and the end of the log at 15:51, so LM Studio did not reconnect and sent no `tools/call`. The proxy's own traceback at the end (15:51:19) came when LM Studio was uninstalled.
- Not tested: the tool-call display. Cause not isolated (the model, the missing badge, or how this version presents tools).

### Server findings (candidates, each its own later pull request)
- 2.4.4: accept an empty-string `doc_type` as omitted (seen with Goose); answer `server/discover` before the set-up; set `HF_HUB_OFFLINE=1` in the server process only (observed: about 32 Hugging Face requests per embedder load; with the switch 0 requests and a load of 1.01 s against 7.6 to 8.5 s; first-download caveat; import time varied from 10 to 31 s, cause not found).
- Observed: `k` as the string `"3"` was accepted by the SDK; no change planned.
- Qdrant and pgvector through the server: every call fails (documented limit). Observed: the error code is -32603; Inferred: `search` fails at `count()` before the query although a direct `query` works; `ask` failed in 0.0 s (the guard was not isolated). The NotImplementedError handling and the "Chroma-only for v1" messages were moved from 2.4.7 to Story 2.5 (the adapter messages are in the 2.5.7 plan).
- Inferred: the server does not stop an `ask` the client abandoned (the server log was not captured).
- Observed: the server's mime type for resources is `application/json`; what a host shows for it is above.

### Decision: resource reading in the client
Yes (2026-12-06). LM Studio requested no resources, Goose offered the model no resource tool, and VS Code is the only host here that browses them; without it a clean-clone run would need Node. Its own pull request as part (a) of 2.4.3, as planned above.

### Open after the Lab
- The tool-call display in a host with a model that calls tools.
- VS Code tool calls, and in a WSL window.
- Whether the server stops an abandoned `ask`; why import time varied; the first model call time spread; why run 1 of the processor check was slow.

## Story 2.4 build (2.4.3), part (a): resource reading in the client

Branch `build/2.4.3-mcp-client-resources`; part (b), the end-to-end check, is its own pull request after this one (design judgment, agreed 2026-12-06).
- Added (observed in the diff): `list_resources` and `read_resource` in `eai.mcp.client.consumer` (with `ResourceListing` and `DEFAULT_RESOURCE_TIMEOUT`, 60 s, an estimate); `Connection.list_resources` and `Connection.read_resource` in `transport/base.py`; `--list-resources`, `--read-resource URI` and `--resource-timeout` in the command line; `make mcp-resources [RESOURCE_URI=] [MCP_URL=] [MCP_COLLECTION=]`. No file under `transport/connections/` changed: the two plugins inherit the new methods.
- Refactor (observed): `Connection.ask` and the two new methods share one private `_run` (start timeout, open the client, failure mapping). The 16 existing tests in `tests/test_mcp_client_transport_base.py` and the 19 existing command line tests passed unchanged afterwards.
- SDK facts (observed from the installed client's signatures and model fields): the three resource calls take no read-timeout argument, so each call runs inside `asyncio.timeout`; list results carry `next_cursor`, followed until empty, and a repeated cursor stops the loop with exit 4; a read result holds items with `text` or `blob`, and only text is accepted.
- Exit codes (observed, in unit tests with a fake session and in tests against the real server): an `MCPError` with code -32602 (an unknown URI) is `ToolFailed`, exit 1, with the server's message; any other `MCPError` and a timeout are exit 4; binary or empty contents are exit 4. Against a real server the unknown URI `eai://nope` gave exit 1 and the message `Unknown resource: eai://nope`.
- Command line (observed in tests): `--question`, `--list-resources` and `--read-resource` are a required, mutually exclusive group; `--k`, `--doc-type` and `--show-hits` with a resource option exit 2. `--list-resources` prints a `Resources:` block and a `Resource templates:` block; `--read-resource` prints the server's text and adds a newline only if it is missing.
- Tests (observed): 17 consumer unit tests, 6 connection tests, 19 command line tests, and 3 `live` tests against the real server (stdio list and read 46.87 s, stdio unknown URI 22.28 s, HTTP list, read and unknown URI 21.62 s; 105.75 s together, one run; no model called).
- Real runs (observed, single runs, production collection, no timing recorded): `make mcp-resources` listed two resources and six templates; `make mcp-resources RESOURCE_URI=eai://sources` printed 1461 characters of JSON with exit 0; `eai://nope` through the module gave exit 1. No server process was left running afterwards (count 0).
- Deliberate breaks (observed, baseline 58 passed in the three new or changed unit test files): the unknown-URI check turned off failed 2 tests; pagination stopping after the first page failed 3; non-text content let through failed 1; a newline always added failed 1; the option guard removed failed the 3 flag cases (the other 3 combinations are rejected by argparse itself and still passed). The repeated-cursor guard was not broken on purpose, because a fake session that never waits could loop forever; one unit test covers it and it failed under the pagination break.
- Not tested: a server that dies during a resource call; `eai://chunks` through the client on the production collection (about 0.7 MB printed); the SDK's `cache_mode` setting; resource reads against the Qdrant and pgvector backends; resource reads through the Inspector (they stay out of the automated check).

## Story 2.4 build (2.4.3), part (b): end-to-end check of the command line

- What was built: a pytest file, `tests/test_mcp_client_cli_end_to_end.py` (12 tests, marked `live`), that runs `python -m eai.mcp.client` as a subprocess against the real server on the fixture collection with the stub model, and a host script, `scripts/mcp-end-to-end.sh` (`make mcp-end-to-end [MCP_E2E_ARGS=--skip-ask]`), that runs the documented `make` commands in README order. The script is not part of CI. `make test-fast` skips the new file (observed: 99 deselected, up from 87). CI for #162: 820 passed, 6 skipped, 1 xfailed in 511.98 s.
- The tests: over stdio (the client starts the server) an ask with `--k 2 --doc-type primary` and a read of `eai://sources`; with `--url` against one real server for the module an ask, an ask with `--show-hits`, `--list-resources`, a read of `eai://sources`, an unknown URI, `--doc-type all` and last a 0.001 s `--ask-timeout`; without a server a closed port, no arguments and `--list-resources --k 3`.
- Result (observed, one run): 12 passed in 118.46 s. The slowest were the stdio ask (30.78 s), the HTTP ask (23.11 s) and the stdio read (17.98 s); the module server set-up took 16.26 s. Exit codes seen through the real command line: unknown URI 1 with exactly `Error: Unknown resource: eai://nope`; `--doc-type all` 1 with an `Error: ` line; the 0.001 s ask timeout over HTTP 4; a closed port 3; no arguments 2; `--list-resources --k 3` 2. `dev-environment.md` was among the two sources of the stdio ask.
- Looser than designed (not asserted): the key names, order, `chunk_count` and document types of the `eai://sources` JSON (only that the six fixture source names and `chunk_count` appear), and the exact `--list-resources` lines (only that the two resources and six templates appear).
- Not tested: exit 3 for a stdio server that fails to start (after #164 a failed set-up no longer ends the server process, so that case now gives an error result on the first call; read in code and unit tests, not run); whether the server stops an abandoned `ask` (the 0.001 s test abandons one on the shared server); a run of the script with the model switched off; the script started from another directory.
- Deliberate breaks (observed): eight one-line breaks of `src/eai/mcp/client/__main__.py`, one at a time, the file restored each time and `git status --short` empty afterwards. The new file caught seven: no blank line after the answer, the `Sources:` heading changed, the source line prefix changed, hit distances with 2 decimals, the hits heading reworded, the error prefix changed, mapped errors always exiting 4. The eighth (unmapped exceptions exiting 1 instead of 4) was not caught by the new file, which cannot reach that branch; four tests in `tests/test_mcp_client_cli.py` and `tests/test_mcp_client_cli_resources.py` that call `main` with a fake connection getter caught it (4 failed, 34 passed).
- Stopping the server (observed, one run): killing the host-side `docker compose exec` client left 1 server process in the container; killing it inside the container brought the count to 0. The script does both and ends with a count of leftover processes (0 in every run).
- Script runs (single runs): 50 s with `--skip-ask`; 218 s with the model calls (stdio list 14 s, read 20 s, ask 98 s; HTTP server listening after 27 s, list 2 s, read 2 s, ask 49 s). The server was listening after 13 to 27 s in the script runs and 18 s in the stop dry run. The checks are light: the list output has both headings and `eai://sources`, the read output parses as JSON, the ask output has a `Sources:` line; the answer text is not checked.
- First script run failed on both read steps: the inner `make` printed `Entering directory` and `Leaving directory` lines into the output, which broke the JSON check. Fixed with `--no-print-directory`.
- Negative cases for the script (observed): a bad argument exits 2 with the usage lines; a server already running exits 1 at the pre-flight check before any step runs; a copy whose JSON check always failed showed FAIL for both read steps, left the other steps alone and exited 1.
- Reads through the Inspector CLI stay out of the automated check.

## Story 2.4 build (2.4.4): three server changes (PRs #163, #164, #165)
Single runs unless stated. What is true now is in `mcp-integration-overview.md`.
- Empty `doc_type` counts as omitted (#163): seen with Goose in the 2.4.2 Lab. Only the exact empty string; any other value is still rejected. The resource URIs are unchanged.
- `server/discover` before set-up (#164): set-up runs in a background thread; `--setup-wait SECONDS` (default 600). Goose over stdio, 2026-12-09: `server/discover` answered at 3.24 s while set-up ended at 40.73 s, and no fallback `initialize` was sent. With `--offline`, a call sent at 15.74 s was answered at 33.60 s. A failed set-up against a real server and `--setup-wait 0` against a real server were not run.
- `--offline` and `make hf-cache-fill` (#165): 5 alternating runs per setting, server started directly: embedder load 5.06 to 5.38 s without the flag and 0.25 to 0.31 s with it; 32 log lines naming huggingface.co without it and 0 with it; import time 7 to 14 s in both settings, cause not found. `make hf-cache-fill` was not run in 2.4.4; it was run in 2.4.5 (below).
- Client exit codes 1, 2, 3 (unreachable URL) and 4 (`--ask-timeout 1`) were each run once.

## Story 2.4 test (2.4.5): clean clone and six deliberate breaks (PR #167)
Single runs, 2026-12-10.
- Clean clone (folder `eai-clean-clone`, empty `hf-cache` volume, working stack stopped meanwhile): `make up` 16.1 s (layers probably reused, not a cold build); `make rag-demo` 1m30 s, 19 files loaded, 1 skipped, 1480 chunks; `make hf-cache-fill` 1m29 s, printed `both models cached`; `make mcp-end-to-end` 237 s, all 8 steps passed, 0 leftover server processes. Skipped on purpose: README steps 3, 6 and 7.
- Four differences between the text and the result, all fixed in 2.4.6: the clone folder name clashes with a working copy (README note); the README said `make up` starts all three databases (it starts `app` and `chroma`); the integration document did not name `make rag-demo`; the two start-up ranges measured different things (recounted).
- Breaks (one file each, reverted after each): client `Sources:` to `Source:` (caught by the end-to-end file; by the script only in the full run); client final `return 0` to `return 1` (caught by both); client catch-all `return 4` to `return 0` (not caught end to end, caught by 3 unit tests; deferred); `run_ask` always passing `doc_type="meta"` (caught by the end-to-end file and 2 unit tests); `run_search` ignoring `doc_type` (not caught end to end, 1 unit test; fixed with a new end-to-end test, then caught); `eai://sources` returning `[]` (caught by the end-to-end file and 6 unit tests; not by the script, fixed with `check_sources_json`, then caught).
- The script's `ask` check needs a line exactly `Sources:` and never checks the answer text. The stronger `check_sources_json` was run against the break only, not as a full unbroken run on the working copy.
- Suites: `make test-fast` 780 passed, 101 deselected in 89.52 s; `make test` 879 passed, 1 xfailed, 1 xpassed in 2007.98 s locally; CI (#167) 874 passed, 6 skipped, 1 xfailed in 397.17 s. The xpass is a model-dependent generation case; cause not found. Time spreads (end-to-end file 218.58 s against 46 to 53 s with `HF_HUB_OFFLINE=1`; `make test` 2007.98 s local against 397.17 s in CI) were not explained.

## Story 2.4 open items from Story 2.3 (2.4.7)

Each open item from Story 2.3 is closed, accepted or deferred. Labels: observed, read in the notes, inferred, not tested.
- **Real MCP host: closed for the protocol and for resources, accepted for model-driven tool calls.** Goose 1.61.1 called `search` and `ask` over HTTP with `llama3.2` (observed, 2.4.2); its stdio start failure was a server-side delay before answering `server/discover`, fixed in PR #164. VS Code 1.148.0 listed the tools and browsed and read the resources, with no tool call because no chat model was signed in (observed). LM Studio 1.2.5 connected and listed the tools but sent no `tools/call` with two small models; the cause was not isolated (model size, a missing tool-use badge, or how this version presents tools; not tested).
- **Inspector 60 s limit: accepted.** The Inspector web UI stopped `ask` at 60 s and showed no setting to change; the Inspector command line ran the same `ask` in 1 m 21.5 s (observed, 2.2.7). Both whole-command times of `make mcp-ask` in 2.4.7 were above 60 s, so a retry of the web UI would very probably stop again (inferred); no retry was made. The limit is in the Inspector web UI, not in the server.
- **Abandoned `ask`: closed with a result.** Single run, observed in the server log: a client with `--ask-timeout 1` exited with code 4 after about 4 s, and the server went on through the whole `ask` (Chroma query, embedder batch, reranker load, reranker batches) to the call to the model, which returned 200 OK. The reply text was not seen. The server does not stop an `ask` that nobody waits for. Accepted for local use. Candidate fixes (not tried): cancel the handler when the client disconnects, if the SDK supports it; or a server-side time limit on `ask`. A change of this kind is a new feature, so it goes to the remote-access story, where an open port makes the cost real.
- **First model call time: accepted, unexplained.** Lab: 91.81 s against 3 to 4 s for the next calls. In 2.4.7, two `make mcp-ask` runs with one question took about 89 s and 181 s for the whole command, set-up included (single pair, read from start times, so accurate to a few seconds); the second run was the slower one, so the pair does not show a slow first call followed by fast ones. `ollama ps` printed an empty table after an `ask`, which fits `keep_alive` 0 and also fits a model that had finished; not tested further.
- **Qdrant and pgvector through the server: accepted as a documented limit.** Every call fails with -32603 (observed, 2.4.2); resource reads on both were not tested. The error handling and the Chroma-only messages were moved to Story 2.5 in 2.4.7 (the adapter messages are in the 2.5.7 plan); running the server on real Qdrant and pgvector services would be new work and is not planned.
- **Unexplained time spreads: accepted, deferred to Story 2.5 as leads for `pytest --durations`.** New figures: CI #167 397.17 s and #168 681.70 s with the same counts; the whole-file ranking test took 175.02 s on 2026-12-10 against 67 to 100 s before. No cause was tested.
- **One start failure: accepted, unexplained.** Inferred from the notes: this is the first run after the stdio move that waited 150 s on name resolution to huggingface.co and ended in `ConsumerTimeout`, reported as a network problem with no control run. Deferred to Story 2.5 as a lead.
- Start-up in one HTTP start on 2026-12-11 (single run, from the server log): imports 24.95 s, embedder 15.77 s.

## Outcome (Story 2.2)
- An MCP server (`python -m eai.mcp_server`, version 0.2.0) with two tools (`search`, `ask`) and eight resources, over stdio and streamable HTTP, on the existing Chroma collection; backend failures reach the client as readable errors.
- Covered by unit tests with fakes and by live tests over memory, stdio and HTTP on a fixture collection of its own. The production collection was only read, by hand, in 2.2.4.
- Not done: a real MCP host, the Qdrant and pgvector backends against real services, a deployment on a VM.

## Outcome (Story 2.3)
Written during 2.3.6 and reviewed in 2.3.7: the last two bullets still hold, with the 2.3.7 breaks added to the first of them.
- A small client in the repository (`python -m eai.mcp.client`, `make mcp-ask`) answers one question through the server's `ask` tool and can show the `search` hits. It starts the server over stdio, or with `--url` connects to a server that is already running over streamable HTTP. Exit codes 0 to 4 are listed under 2.3.4.
- The success path of `ask` is in the suite over stdio and over HTTP with a stub model, and with the real model in a test that skips without Ollama (single runs).
- The server takes a host from `--host` (default 127.0.0.1) and the `app` service publishes `127.0.0.1:3001`; from the host terminal the server answered only when it was bound to 0.0.0.0 inside the container (single run). Since 2.6.3 the server also passes its own Host and Origin check to the SDK (loopback names only), so the check is on for a 0.0.0.0 bind too; details in `notes/remote-access-overview.md`.
- The packages are `eai.mcp.server` and `eai.mcp.client`, and the server module is `app` (2.3.5, 2.3.6).
- The client's two ways of reaching the server are plugins (`eai.mcp.client.transport`: a `Connection` base class, a registry, and the `stdio` and `http` connections; 2.3.7, PR #156).
- Eight deliberate breaks were run. One of them showed four tests that passed for the wrong reason; they now assert the full error text (PR #153). Twelve more were run on the client plugin code in 2.3.7 and all were caught (single run).
- Not done: a real MCP host (only documentation was read, in 2.3.2); reaching the server from other machines or from a VM; the Qdrant and pgvector backends.

### Remote access is a planned follow-up
The requirement behind it: any machine or host that has network access to the port, on the local app container (development and tests) and on a VM (deployment). It is out of Story 2.3 for these reasons:
- The server has no authentication, and `ask` triggers the language model and, on the VMs, the Cloudflare daily allowance. The authentication work comes later in the plan (the README roadmap lists it as Stage 7).
- The VM setup publishes only SSH and runs one-off containers, so a permanent server container would change it, and the server's start-up memory on the 952 MB VMs was never measured.
- A reverse proxy (TLS, a key header, rate limits, an address allowlist) was considered and not built. It is untested, it overlaps the authentication work, it would cost memory (not measured), and TLS needs a certificate and a domain name (not checked).
- Untested alternative (inference, from 2.3.2): stdio over SSH would reach the server without opening a port.

Placement (decided 2026-11-29): a new story of its own, after Story 2.5. Story 2.4 (test and document the MCP integration end to end) and Story 2.5 (repository review and cleanup, with new features out of scope) do not cover deployment or HTTP exposure. The split into two parts is a proposal (design judgment, not settled). Part one, before authentication: bind and publish options, the Host-header question, an SSH-tunnel check and a VM service with a memory measurement, limited to a named address. Part two, after the authentication work: open the port to any host with authentication in front.

## Known limitations
Each is tagged **measured**, **single run**, **estimate**, **untested**, **by design** or **read in code**.
- Start-up is slow: the port opened after 27.5 s and 47.3 s (single runs), and imports took 16.7 to 35.8 s across runs; the cause of the variation was not found. **Measured.**
- `ask` took 102.6 s over HTTP and 129.8 s over stdio on the production collection, one question and one run per path; the split between model loading and generation was not measured. **Single run.**
- HTTP: `--host` defaults to 127.0.0.1 and is passed to the SDK (`MCP_HOST` in `make mcp-server`). A server bound to 127.0.0.1 inside the container got no reply from the host through the published port; bound to 0.0.0.0 it answered (single runs, 2.3.4). **Single run.** Since 2.6.3 the server also passes its own Host and Origin check to the SDK (loopback names only), so the check is on for a 0.0.0.0 bind too; details in `notes/remote-access-overview.md`.
- There is no authentication, so anything that can reach the port can call `ask`; other machines and the VMs are out of scope until the follow-up story. **By design.**
- `make mcp-server` in HTTP mode runs without `-T`, so it needs a terminal, and host port 3001 is shared with `make mcp-hello-server`, so the two cannot run together. **By design.**
- `eai://chunks` returns the whole collection in one reply (460 KB for 886 chunks, measured in 2.2.2; about 0.7 MB printed for the production collection in 2.4.3, a rough reading with no chunk count recorded; the size grows with the chunk count) with no pagination; the spec's pagination page lists no paginated read operation. **Measured** (size), **read live** (spec).
- A chunk id is a content hash, so an id taken from a search result stops resolving after the source is edited; source plus index keeps resolving but may point at different text. **By design.**
- The success path of `ask` is in the suite over stdio and over HTTP with a stub model on `OLLAMA_HOST` (the stub tests run without Ollama) and with the real model in a test that skips when Ollama is missing. The assertions avoid the answer wording by design. On CI the stub tests are inferred to run, from the counts; the per-test list was not read. **Single run.**
- `import mcp` is shadowed by `eai/mcp` for a script started from inside `src/eai/`; the repository starts everything from the project folder or `src/`. **Single run.**
- The consumer's default limits (60 s for `search`, 300 s for `ask`, 150 s to start) and the test limits (420 s inside, 600 s outside for the real-model test) are guesses; the first 300 s guard failed once. **Estimate.**
- A hung model server and a missing model were never tried; no timeout was seen in the Ollama provider. **Untested.**
- The unreachable-model test has no wait before its leftover-process check; it passed once. **Single run.**
- `count()` and the four lookups were not run on Qdrant or pgvector. **Untested.**
- No real MCP host was used, so how a host treats the result schemas or the mime type is unknown. The Inspector (CLI and web UI, stdio only, single runs) read the schemas, the mime types and the results without trouble, but it is a reference client and not a host. The Inspector's web UI stops `ask` at a fixed 60 s. **Untested** for hosts.
- The test timeouts (150 s start-up, 300 s per test) are guesses. **Estimate.**
- Every server start makes requests to huggingface.co; offline mode was not set locally. **Observed in 2.2.3**, relevance on a VM untested.
- A server start that cannot resolve huggingface.co can pass the 150 s start limit: one stdio stub test failed with `ConsumerTimeout` while the server's stderr showed name resolution to huggingface.co failing and retrying (2.3.7); the cause was reported as a network problem on the machine. **Single run.**
- The fixture collection stays in Chroma after the tests. **Observed.**
- A local full run showed an unexpected pass of the primacy-bias generation case; it did not appear in CI and which notes edit changed it was not isolated. **Single run.**

## Open questions
- Decided in 2.2.7: see the Open items review (2.2.7) section for what was closed, accepted or left open, and the deployment notes for the VM items.
- Whether a walk up the folder tree is a safe way to find the base folder in the production image (cleanup story).
- Whether and how the server should be reachable from other machines and from a VM: a follow-up story, see "Remote access is a planned follow-up" under the Story 2.3 outcome.
- Open after 2.3.4 and 2.3.5, none investigated: why `-T` leaves the server running after Ctrl+C (2.3.7: the test process itself kept running in the container after Ctrl+C and ended on its own with 0 leftover servers; single run); why a plain GET gets 406 from `urllib` and 400 from `curl`; why the server log shows session-ID lines under a revision without sessions; the spread of real-model times (60.8, 76.6 and over 300 s across runs; 124 and 232.67 s for the same `make mcp-ask`); why the stdio stub test took 97 s; the 14 to 27 s between pytest's time and the wall-clock time; skip runs of 42 to 65 s; what triggers the reranker load with requests to huggingface.co during an `ask`, whether offline mode is set in the local container (2.3.7: it is not; the errors file passed with `HF_HUB_OFFLINE=1` in the test process, 5 passed in 233.21 s, single run; the real `ask` path was not tried offline) and how long the load takes; which `httpx2` class the reset-socket test produced (a `NetworkError` that is not a `ConnectError`); the empty message after `ReadError:`; the fifth empty `/app` mount.
- Open from 2.3.5: why CI time differs between pull requests (270.71 s for #145, then 452.43, 337.35, 533.03, 412.60, 362.26, 479.61, 511.40 and 271.02 s for #147 to #154); why the full suite took 1090.96 s against 1255.00 s in 2.2.7 although 88 more tests were collected; why the golden-set evaluation took 6m58s against 7m16s; whether anything other than a script started from inside `src/eai/` can shadow `import mcp`; whether CI has the reranker and embedding models (2.3.7: the compose file keeps them in a named volume and the workflow shows no cache step, so they are most likely downloaded on a fresh runner; the log shows no download lines; inference).
- Open from 2.3.7: the time spreads continued, none explained (the errors file took 188.19 s, 233.21 s with offline mode, 414.13 s and 524.78 s for a run with one failure; `make test-fast` took 368.20 s against 160.58 s before the pull request; CI took 492.33 s for #156); why the first run after the stdio move waited 150 s on name resolution to huggingface.co (reported as a network problem, no control run); the two VM indexes (refreshed on 2026-11-30, see the open items at close-out); the duplicate-name behaviour of the older registries (Story 2.5, own pull request, added feature); remote access (a new story after 2.5).

## Status
- 2.1.1 Study done: spec and SDK documentation read, notes written.
- 2.1.2 Lab done: SDK installed and exercised in a throwaway environment; results above.
- 2.1.3 Build done: SDK pinned in requirements.txt, image and fresh-venv checks passed, import smoke test added.
- 2.1.4 Build done: hello server and client, make targets, in-memory tests, design input for 2.2.
- 2.1.5 Test done: tests over real stdio and HTTP transports, error paths, process cleanup checks and the Inspector script; results in the 2.1.5 section.
- 2.1.6 Review done: test files consolidated (shared helpers, shared cases, raw stdio and raw http tests), results in the 2.1.6 section; README, CHANGELOG, portfolio and progress log updated (PR #139).
- 2.1.7 Rest done: open items closed, accepted or deferred; the 2.2 design was written (see the 2.1.7 section).
- 2.2.1 Study done: probes, decisions and the final design table are in the 2.2.1 section.
- 2.2.2 Lab done: prototype server and probes in `labs/`, measurements, the eight-resource design and the error cases are in the 2.2.2 section.
- 2.2.3 Build done: `search` tool, setup once at start, `count()` and `max_results` (see the 2.2.3 section).
- 2.2.4 Build done: `ask`, the eight resources and the HTTP run (see the 2.2.4 section).
- 2.2.5 Test done: tests over real stdio and HTTP, error cases and the helpers (see the 2.2.5 section).
- 2.2.6 Review done: cleanup, notes, README, CHANGELOG, portfolio and progress log (PR #146).
- 2.2.7 Rest done: the Inspector was run against the real server, and the deferred items were closed, accepted or left open with a reason (see the 2.2.7 section here and in the deployment notes).
- 2.3.1 Study done: the scope of Story 2.3 was read against what Story 2.2 delivered.
- 2.3.2 Lab done: a stdio client, connect modes, model-chosen tool calls, a stub model and HTTP from the host were tried.
- 2.3.3 Build done: the consumer, its command line and `make mcp-ask` (PR #150).
- 2.3.4 Build done: stub and real-model `ask` tests, `--host`, the published loopback port and the HTTP consumer (PR #151).
- 2.3.5 Test done: the packages renamed to `eai.mcp.server` and `eai.mcp.client`, the break table and the full checks (PRs #152 and #153).
- 2.3.6 Review done: the server module renamed to `app` (PR #154); the notes, README, CHANGELOG, portfolio and progress log were brought up to date (PR #155; see the Review (2.3.6, part b) section).
- 2.3.7 Rest done (PR #156 and the close-out PR #157; the two VM indexes were refreshed after the merge on 2026-11-30): the client transports became plugins (PR #156); the open items were closed, accepted or left open with a reason; twelve deliberate breaks were run; the notes, README, CHANGELOG, portfolio and progress log were brought up to date.
- 2.4.1 Study done: the baselines, the host table, the documentation gaps, the coverage by test name and the plan are in the Story 2.4 study section.
- 2.4.2 Lab done: Goose, VS Code and LM Studio were tried against the real server, the protocol revisions and requests were recorded, the processor-limit check was run, and Qdrant and pgvector through the server fail (see the Story 2.4 lab section); the scripts are in `labs/`.
- 2.4.3 Build, part (a): resource reading in the client, merged, PR #161; part (b), the end-to-end check, merged, PR #162 (see the Story 2.4 build section).
