# Repository review (Story 2.5): study findings

Written 2026-12-11 in sub-task 2.5.1 (Study). Read-only findings and decisions. Labels: observed (run or printed), read (in code or text), inferred (from names or path arithmetic), not tested. All runs are single runs.

## Baselines (before any move)
- make test-fast: 780 passed, 101 deselected in 217.89 s (last known 89.52 s; cause not tested).
- make test: 879 passed, 1 xfailed, 1 xpassed in 2027.12 s; no FAILED/ERROR lines in the log; the make exit line was not seen.
- ruff check: all checks passed. ruff format --check: 204 files already formatted.
- capstone_docs guard: 1367 total / 98 primary, before and after the full run.
- Whole-file ranking test after the progress-log edit: 7 passed, 1 xfailed in 100.80 s.

## Inventory (*.py and *.md files; plain line counts)
- src: 70 py files, 5585 lines. tests: 79 py files, 11388 lines (71 test files, 8 helpers). labs: 19 py files, 2402 lines (one in labs/containerization). notes: 19 files, 6055 lines. docs: 1 file, 782 lines.
- Largest: tests/test_vector_db.py 898 lines; src/eai/rag_pipeline.py 339. Longest notes: mcp-overview 1163, containerization-overview 1015, capstone-progress-log 758.
- Test functions per planned folder (def test_ lines, 678 in total, not pytest cases): mcp/client 130, mcp/server 135, mcp/hello 8, mcp 26, evaluation 95, rag 30, retrieval 15, vector_db 98, ingestion 58, llm 33, settings 19, deploy 5, repo 26.

## Target test layout (71 files, one folder each; table in the 2.5.1 pull request)
mcp/client 9, mcp/server 10, mcp/hello 5, mcp 5, evaluation 9, rag 4, retrieval 4, vector_db 7, ingestion 7, llm 3, settings 3, deploy 1, repo 4. File names stay as they are, so git history follows the moves.
- Helpers: mcp_test_helpers, mcp_server_fixture and ollama_stub move to tests/mcp/ (decided: option B). paths.py, conftest.py, production_guard.py and fixtures/ stay at the tests/ root.
- Import edits for option B: 15 test files and 4 labs.
- A folder named mcp can shadow the mcp SDK package (inferred): labs/mcp must have no __init__.py or get another name. Checked in the 2.5.2 pilot.

## Path findings
- Hand-counted parents in tests (read): paths.py, test_import_smoke, test_launch_oci_instance_script, test_mcp_hello_stdio_raw, test_mcp_inspect_script, test_path_constants (parents[1]); test_mcp_client_cli_end_to_end (two dirname calls); test_retrieval_eval (.parent / "fixtures"). Nine places, not seven.
- Working-directory paths to tests/fixtures: test_document_loader (2 lines), test_ingestion_e2e. They stay correct when pytest runs from the repo root.
- Hand-counted parents in src (read): six places, as in the Jira text.
- Labs: four import tests.mcp_server_fixture and tests.mcp_test_helpers; each lab builds SRC with parents[1].
- Names of other test files in docstrings and comments: 22 lines in 14 files; four carry a tests/ prefix and go stale on a move.
- Makefile names no test file; CI names one (dev-env.yml line 35, test_retrieval_eval.py). pyproject.toml has testpaths = ["tests"].
- Marker (decided): walk up the parents in a loop until a folder contains src/eai; raise a clear error if none does. .git cannot be the marker (excluded by .dockerignore). Not tested inside the production image.

## Decisions (2026-12-11)
- VM cache-fill: an exception, own pull request, thin wrapper like deploy-index. No deploy-cache-fill exists (observed).
- Exit 4 of the MCP client: option 2, an experiment with a local port that answers 200 with a non-MCP body; outcome recorded whatever it is.
- No extra sub-task: the new refactors go into 2.5.3 and 2.5.4, and the path-constant work that the test move needs goes into 2.5.3.
- Folder grouping for tests and labs; unclear names, misleading function names and repeated code are reviewed.
- Registries: one shared helper with a single register name; each area keeps its own registry. First a refactor with no behaviour change, then the duplicate-name ValueError in its own pull request (the decided exception).
- with_overrides: renamed and moved into its own module (proposed: apply_config_overrides in eai/config_overrides.py; name not final). No behaviour change.
- get_*_from_config: the config becomes a required argument everywhere. This is a behaviour change, so it gets its own pull request after the baseline comparison.
- Agreed as planned: reword the "Chroma-only for v1" messages with one shared doc_type guard helper; fix both "planned for 2.4.7" lines in 2.5.6; fix the stale src/rag_pipeline.py docstring in 2.5.6 and grep for the same pattern elsewhere.

## Sizes counted for the refactors (read in greps, single runs)
- Registry decorator uses in src: 16 (embeddings 2, vector_db 3, chunking 3, llm 2, loaders 4, connections 2), plus one fake in test_mcp_client_transport_base.py. Another 16 lines in docstrings and comments name the old decorators.
- Tests that pin registry internals: test_mcp_client_transport_base.py:99 patches _REGISTRY; test_import_smoke.py:94-95 lists _LOADER_REGISTRY and _REGISTRY. The registry names for embeddings, vector_db and chunking were not seen.
- with_overrides: 2 files in src (plus one comment in settings.py), 3 test files, 2 labs, 7 test names, 3 indexed notes files (mcp-overview, rag-evaluation-overview, containerization-overview). Progress log and CHANGELOG mentions are history.
- Calls of get_embedding_provider_from_config() without an argument: 11 calls in 9 files (2 in src, 6 test files, 1 lab). test_embeddings.py:216 pins the config=None behaviour; two lambdas in test_reset_vector_db.py take no argument.

## Sub-task split (proposed; the seven sub-tasks stay)
- 2.5.3 Build (tests): move the 71 test files, test-side root finding, the json.loads post helper, the with_overrides rename and move.
- 2.5.4 Build (src and labs): root finder in the six src places, labs regrouping, the registry helper (refactor only), the normalize_doc_type rename.
- 2.5.5 Test and 2.5.6 Review as in Jira.
- 2.5.7 Rest: behaviour changes only (duplicate-name ValueError, adapter messages with the doc_type helper, required config, exit-4 experiment) and the leads. Each of these pull requests updates the docs it touches, because Review runs before them.
- Open: whether the analysis tools run in 2.5.1 as read-only findings (not checked: whether they install in the container).

## Leads and their outcome
- "Chroma-only for v1" message repeated in qdrant.py and pgvector.py (four places); four tests match "Chroma-only". Planned: shared helper, messages naming the class and the method.
- "planned for 2.4.7" appears in README.md line 718 and mcp-integration-overview.md line 25. Planned: reword in 2.5.6.
- tests/test_rag_pipeline.py says "src/rag_pipeline.py"; the module is src/eai/rag_pipeline.py. Planned: fix in 2.5.6.
- get_*_from_config signatures differ today (config optional only for the embedder). Planned: required everywhere, own pull request.

## 2.5.2 Lab: the tests/mcp pilot (2026-12-12)
Branch `lab/2.5.2-tests-mcp-pilot`, merged as PR #171 (a notes commit came after these seven). Seven commits on top of main at `48b2588` when the pilot was written (read in `git log`; 50 files changed, 312 insertions and 262 deletions in `git diff --shortstat`). The commits: two progress-log commits (the #170 CI figures and the Story 2.5 section); the move of the MCP tests and helpers into `tests/mcp`, with the base folder found from `src/eai` (as the commit message says; that diff was not read for this note); the README and `mcp-integration-overview.md` path updates; and three helper commits (a `support` folder, then `hello`, `server` and `client` subfolders, then the real-server helpers under `server`).
- Layout now (observed, test files per folder): `tests/mcp` 2 (`test_mcp_inspect_script.py`, `test_mcp_package_paths.py`), `client` 9, `hello` 6, `server` 12, `support` 1; 30 test files. The 2.5.1 plan had 29 (9 + 10 + 5 + 5). The extra file is `server/test_mcp_real_server_scan.py`, split out of the old process-helpers test (inferred from the file names).
- Differs from the 2.5.1 plan (read in this file): the plan kept three helpers flat in `tests/mcp/` (option B). The pilot puts each helper beside the tests that use it: `hello/hello_helpers.py`; `server/real_server_helpers.py` (process scan for the real server, timeouts, the HTTP server manager), `server/mcp_server_fixture.py` (the fixture collection) and `server/response_decoding.py`; `support/mcp_test_helpers.py` (process scan, ports, stop, `tool_call`) and `support/ollama_stub.py` (the stub for the model) stay shared. Test files that moved or were renamed (inferred from `git status`): `test_mcp_process_helpers.py` became `hello/test_mcp_hello_server_scan.py`, `test_mcp_response_decoding.py` went to `server/`, `test_ollama_stub.py` went to `support/`.
- The old-to-new table below still lists the flat helper paths (`tests/mcp/mcp_test_helpers.py`, `tests/mcp/mcp_server_fixture.py`, `tests/mcp/ollama_stub.py`). Those three rows are superseded by this layout; 2.5.3 follows the pilot.
- Names (design judgment, agreed 2026-12-12): `real_server_helpers.py` follows `hello_helpers.py`; the scan test keeps the name `test_mcp_real_server_scan.py`; the fixture file keeps its name.
- Checks (observed, single runs): `ruff check` and `ruff format` passed in the hooks of each commit. Collection of `tests/mcp`: 447 tests, no errors, before and after the final helper move. `make test-fast` after the final helper move: 780 passed, 101 deselected in 122.52 s (the 2.5.1 baseline: 780 passed, 101 deselected in 217.89 s; the time difference is not explained and was not investigated). All of `tests/mcp`, live tests included: 447 passed in 512.79 s, none skipped (the real-model `ask` test ran, 93.07 s), and 0 leftover server processes afterwards. `tests/mcp/test_mcp_package_paths.py` alone: 21 passed.
- Name shadowing (observed for the tests, not tested for the labs): the `tests/mcp` folder did not shadow the `mcp` SDK in these runs; the package-path tests passed and the server and client tests import the SDK. The note about `labs/mcp` above is unchanged: `labs` holds `mcp_*` files and no `mcp` folder yet, so that check belongs to the labs regrouping in 2.5.4.
- Imports (observed): a grep outside `notes/` and `CHANGELOG.md` found no old helper path after the last move; the four labs scripts import from `tests.mcp.server`.
- CI on the new layout (observed, PR #171, single run): 874 passed, 6 skipped, 1 xfailed in 364.95 s, the same counts as #170 (604.20 s); the time difference was not investigated.
- Not tested: a clean-clone run, test discovery in VS Code, notebooks that may mention test paths.
- Decision: go for 2.5.3 with this layout. The remaining test files move into the same kind of folders, and the helper rows of the path table are replaced by the placement above.

## 2.5.3 Build: test layout and config overrides (2026-12-12 to 2026-12-13)

Branch `build/2.5.3-test-layout-and-config-overrides`, merged as PR #172. One commit per step, so each can be reverted alone: notes `e152cc4`; areas settings `fe98083`, repo `64b8f46`, deploy `d71421a`, llm `2fc662a`, ingestion `dbf90c7`, retrieval `75604bb`, rag `dd61f76`, vector_db `4c176b6`, evaluation `680aa2a`; the production-guard test back to the top level `ec37acc`; the rename `b5705f7`; the hello decoder `8625ceb`; the workflow `91ba235`; the README `eed9cbb`. The move script and the rename script were kept outside the repository.

**Layout (observed):** 41 test files in nine area folders (settings 3, repo 3, deploy 1, llm 3, ingestion 7, retrieval 4, rag 4, vector_db 7, evaluation 9) next to the 30 in `tests/mcp/`. `conftest.py`, `paths.py`, `production_guard.py`, `test_production_guard.py` and `fixtures/` stay at the top level of `tests/`. File names did not change, so history follows the moves. Every area has an `__init__.py`, and no two test files share a name.

**Checks (single runs):** the collected count was 881 before the first move and after every move. `make test-fast` gave 780 passed, 101 deselected after each area move, in 103.11 to 189.55 s (the spread is still unexplained). The area folder alone was run before each commit. The whole-file ranking test gave 7 passed, 1 xfailed after the retrieval move (146.40 s) and after the rename (96.03 s). `ruff check .` and `ruff format --check .` were clean (224 files) after the last code commit. Final runs (single runs, after the last code commit): full `make test` 879 passed, 1 xfailed, 1 xpassed in 1381.28 s; CI on PR #172 (observed) 874 passed, 6 skipped, 1 xfailed in 580.88 s, the same counts as #170 and #171. After `actions/checkout@v6` GitHub showed no Node warning on the PR page (observed, read by the user on the GitHub page).

**Method:** a script moved the files with `git mv` and rewrote the slash and dotted path forms in `tests`, `labs`, `scripts`, `src`, `.github`, `README.md`, `Makefile` and `pyproject.toml` (the notes and the CHANGELOG stay as history), then ran ruff, listed leftover mentions, and the count and `make test-fast` followed. It stopped without changes if a source was missing or a destination existed. The path rewrite also covered the docstrings and comments that name a test file (seen in the diffs of `test_llm`, `test_chunking_strategies_semantic`, `test_generation_quality`, `test_vector_db_comparison_quality` and one docstring in `settings.py`).

**Paths:** `tests/paths.py` has the new `FIXTURES_DIR`, used by `test_document_loader` (2 lines), `test_ingestion_e2e` and `test_retrieval_eval`. The loader sets `source` to the bare file name for relative and absolute folders (stated in its docstring) and the e2e test ran, not skipped, so chunk ids did not change. `test_import_smoke` and the launch-script test use the shared constants. `test_path_constants` keeps its own copy (`parents[2]` now) as an independent check. The nine hand-counted places of 2.5.1 are eight test files: `paths.py` and the MCP files were done in 2.5.2 (inferred), the rest here. A final grep finds hand-counted parents only in `paths.py`, `test_path_constants` and the fixture generator, which stays beside its fixtures. `test_check_env_sync` needed no change: `test_path_constants` already checks that module's constant against its own value. A grep for the old `tests/test_` and `tests.test_` forms finds none outside the notes and the CHANGELOG.

**Deviation from the 2.5.1 table:** `test_production_guard.py` stays at the top level (decided 2026-12-13). Only `conftest.py` imports `production_guard` (grep), and the test checks that module, not the repository, so `repo/` has 3 files. The table below stays as the 2.5.1 record.

**Other items:** the post helper in `test_mcp_hello_http_raw.py` calls `decode_json_or_event_stream`, as `test_mcp_server_http_raw` does, instead of `json.loads` (the file passed, 5 tests, 0 leftover server processes). `with_overrides` is now `apply_config_overrides` in `src/eai/config_overrides.py`, body unchanged: 2 scripts (`rag_query`, `rag_eval`), one docstring in `settings.py`, 3 test files (7 test names), 2 labs and 3 indexed notes (mcp-overview, rag-evaluation-overview, containerization-overview). The progress log, the CHANGELOG and this file keep the old name as history. `tests/evaluation` and `tests/settings` passed (121 passed, 1 deselected). The workflow uses `actions/checkout@v6` (the only action in `.github`; v5 moved to the node24 runtime), and the line for the retrieval-only evaluation step names the new test path. The README has the new layout paragraph, the single-file command with an area folder and the shared-helpers row (`../paths.py`).

**Not tested:** test discovery in an editor, notebooks that mention test paths (notebook 06 had one path, now fixed; the other notebook mentions are bare file names inside saved output and were left), a clean-clone run, the `labs/mcp` name clash (2.5.4), and `load_documents("notes/")` in `test_vector_db_comparison_quality`, a working-directory path that works when pytest runs from the repository top folder (a live test, not changed).

**Leads (proposals, not decided):** split `settings.py` (236 lines, 11 classes) into a package with `config_overrides` inside it, as part of 2.5.4: every import found in `src`, `tests`, `labs` and `scripts` has the form `from eai.settings import <name>` (about 46), notebooks 04, 05 and 06 import it too, and `DEFAULT_CONFIG_PATH` is built with `parents[2]`, so it would need `parents[3]`. Move `tests/mcp/server/response_decoding.py` to `tests/mcp/support/` now that the hello tests use it too (one `git mv`, 3 imports). Consider `src/eai/rag_pipeline.py` as `src/eai/rag/pipeline.py` (a candidate for the 2.5.7 leads; it touches every import of the module).

## Old-to-new test path table (2.5.1)
Built by a script that mapped every top-level test file to a folder exactly once (71 of 71, none unmapped, none missing on disk). The three MCP helpers follow the option B decision. paths.py, conftest.py, production_guard.py and fixtures/ stay at the tests/ root. Not applied yet; the 2.5.2 pilot checks the first area.

```
tests/test_mcp_client_cli.py -> tests/mcp/client/test_mcp_client_cli.py
tests/test_mcp_client_cli_end_to_end.py -> tests/mcp/client/test_mcp_client_cli_end_to_end.py
tests/test_mcp_client_cli_resources.py -> tests/mcp/client/test_mcp_client_cli_resources.py
tests/test_mcp_client_consumer.py -> tests/mcp/client/test_mcp_client_consumer.py
tests/test_mcp_client_consumer_resources.py -> tests/mcp/client/test_mcp_client_consumer_resources.py
tests/test_mcp_client_resources_real.py -> tests/mcp/client/test_mcp_client_resources_real.py
tests/test_mcp_client_stdio.py -> tests/mcp/client/test_mcp_client_stdio.py
tests/test_mcp_client_streamable_http.py -> tests/mcp/client/test_mcp_client_streamable_http.py
tests/test_mcp_client_transport_base.py -> tests/mcp/client/test_mcp_client_transport_base.py
tests/test_mcp_server_ask.py -> tests/mcp/server/test_mcp_server_ask.py
tests/test_mcp_server_errors.py -> tests/mcp/server/test_mcp_server_errors.py
tests/test_mcp_server_http_raw.py -> tests/mcp/server/test_mcp_server_http_raw.py
tests/test_mcp_server_package.py -> tests/mcp/server/test_mcp_server_package.py
tests/test_mcp_server_pending_context.py -> tests/mcp/server/test_mcp_server_pending_context.py
tests/test_mcp_server_registration.py -> tests/mcp/server/test_mcp_server_registration.py
tests/test_mcp_server_resources.py -> tests/mcp/server/test_mcp_server_resources.py
tests/test_mcp_server_shared_cases.py -> tests/mcp/server/test_mcp_server_shared_cases.py
tests/test_mcp_server_surface.py -> tests/mcp/server/test_mcp_server_surface.py
tests/test_mcp_server_tools.py -> tests/mcp/server/test_mcp_server_tools.py
tests/test_mcp_hello_client_script.py -> tests/mcp/hello/test_mcp_hello_client_script.py
tests/test_mcp_hello_http.py -> tests/mcp/hello/test_mcp_hello_http.py
tests/test_mcp_hello_http_raw.py -> tests/mcp/hello/test_mcp_hello_http_raw.py
tests/test_mcp_hello_shared_cases.py -> tests/mcp/hello/test_mcp_hello_shared_cases.py
tests/test_mcp_hello_stdio_raw.py -> tests/mcp/hello/test_mcp_hello_stdio_raw.py
tests/test_mcp_inspect_script.py -> tests/mcp/test_mcp_inspect_script.py
tests/test_mcp_package_paths.py -> tests/mcp/test_mcp_package_paths.py
tests/test_mcp_process_helpers.py -> tests/mcp/test_mcp_process_helpers.py
tests/test_mcp_response_decoding.py -> tests/mcp/test_mcp_response_decoding.py
tests/test_ollama_stub.py -> tests/mcp/test_ollama_stub.py
tests/test_evaluation_config.py -> tests/evaluation/test_evaluation_config.py
tests/test_evaluation_live.py -> tests/evaluation/test_evaluation_live.py
tests/test_evaluation_metrics.py -> tests/evaluation/test_evaluation_metrics.py
tests/test_evaluation_metrics_edges.py -> tests/evaluation/test_evaluation_metrics_edges.py
tests/test_evaluation_results.py -> tests/evaluation/test_evaluation_results.py
tests/test_evaluation_runner.py -> tests/evaluation/test_evaluation_runner.py
tests/test_golden_set.py -> tests/evaluation/test_golden_set.py
tests/test_rag_eval_cli.py -> tests/evaluation/test_rag_eval_cli.py
tests/test_retrieval_eval.py -> tests/evaluation/test_retrieval_eval.py
tests/test_answer_question_contexts.py -> tests/rag/test_answer_question_contexts.py
tests/test_rag_pipeline.py -> tests/rag/test_rag_pipeline.py
tests/test_rag_query_cli.py -> tests/rag/test_rag_query_cli.py
tests/test_generation_quality.py -> tests/rag/test_generation_quality.py
tests/test_hybrid_retrieval.py -> tests/retrieval/test_hybrid_retrieval.py
tests/test_keyword_search.py -> tests/retrieval/test_keyword_search.py
tests/test_reranking.py -> tests/retrieval/test_reranking.py
tests/test_retrieval_quality.py -> tests/retrieval/test_retrieval_quality.py
tests/test_vector_db.py -> tests/vector_db/test_vector_db.py
tests/test_vector_db_max_results.py -> tests/vector_db/test_vector_db_max_results.py
tests/test_vector_db_comparison_quality.py -> tests/vector_db/test_vector_db_comparison_quality.py
tests/test_reset_vector_db.py -> tests/vector_db/test_reset_vector_db.py
tests/test_check_chroma.py -> tests/vector_db/test_check_chroma.py
tests/test_check_qdrant.py -> tests/vector_db/test_check_qdrant.py
tests/test_check_pgvector.py -> tests/vector_db/test_check_pgvector.py
tests/test_chunking.py -> tests/ingestion/test_chunking.py
tests/test_chunking_strategies_semantic.py -> tests/ingestion/test_chunking_strategies_semantic.py
tests/test_document_loader.py -> tests/ingestion/test_document_loader.py
tests/test_loaders.py -> tests/ingestion/test_loaders.py
tests/test_embeddings.py -> tests/ingestion/test_embeddings.py
tests/test_ingestion_e2e.py -> tests/ingestion/test_ingestion_e2e.py
tests/test_reconciliation_live.py -> tests/ingestion/test_reconciliation_live.py
tests/test_llm.py -> tests/llm/test_llm.py
tests/test_llm_cloudflare.py -> tests/llm/test_llm_cloudflare.py
tests/test_check_ollama.py -> tests/llm/test_check_ollama.py
tests/test_settings_config_path.py -> tests/settings/test_settings_config_path.py
tests/test_settings_llm_env_override.py -> tests/settings/test_settings_llm_env_override.py
tests/test_settings_max_results.py -> tests/settings/test_settings_max_results.py
tests/test_launch_oci_instance_script.py -> tests/deploy/test_launch_oci_instance_script.py
tests/test_import_smoke.py -> tests/repo/test_import_smoke.py
tests/test_path_constants.py -> tests/repo/test_path_constants.py
tests/test_production_guard.py -> tests/repo/test_production_guard.py
tests/test_check_env_sync.py -> tests/repo/test_check_env_sync.py
tests/mcp_test_helpers.py -> tests/mcp/mcp_test_helpers.py
tests/mcp_server_fixture.py -> tests/mcp/mcp_server_fixture.py
tests/ollama_stub.py -> tests/mcp/ollama_stub.py
```
