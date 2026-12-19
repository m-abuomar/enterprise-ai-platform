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
- Agreed as planned: reword the "Chroma-only for v1" messages with one shared doc_type guard helper; reword the two lines that said the VM cache-fill step was due in 2.4.7 (done in 2.5.6); fix the stale src/rag_pipeline.py docstring in 2.5.6 and grep for the same pattern elsewhere.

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
- The 2.4.7 cache-fill wording appeared in README.md (line 718 at the time) and mcp-integration-overview.md line 25. Outcome: reworded in 2.5.6 to say that no VM version of the fill step exists yet.
- tests/test_rag_pipeline.py says "src/rag_pipeline.py"; the module is src/eai/rag_pipeline.py. Planned: fix in 2.5.6. Outcome: fixed in 2.5.4, when the module and its test moved (src/eai/rag/pipeline.py, tests/rag/test_pipeline.py).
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
- Not tested: a clean-clone run (done in 2.5.5), test discovery in VS Code, notebooks that may mention test paths.
- Decision: go for 2.5.3 with this layout. The remaining test files move into the same kind of folders, and the helper rows of the path table are replaced by the placement above.

## 2.5.3 Build: test layout and config overrides (2026-12-12 to 2026-12-13)

Branch `build/2.5.3-test-layout-and-config-overrides`, merged as PR #172. One commit per step, so each can be reverted alone: notes `e152cc4`; areas settings `fe98083`, repo `64b8f46`, deploy `d71421a`, llm `2fc662a`, ingestion `dbf90c7`, retrieval `75604bb`, rag `dd61f76`, vector_db `4c176b6`, evaluation `680aa2a`; the production-guard test back to the top level `ec37acc`; the rename `b5705f7`; the hello decoder `8625ceb`; the workflow `91ba235`; the README `eed9cbb`. The move script and the rename script were kept outside the repository.

**Layout (observed):** 41 test files in nine area folders (settings 3, repo 3, deploy 1, llm 3, ingestion 7, retrieval 4, rag 4, vector_db 7, evaluation 9) next to the 30 in `tests/mcp/`. `conftest.py`, `paths.py`, `production_guard.py`, `test_production_guard.py` and `fixtures/` stay at the top level of `tests/`. File names did not change, so history follows the moves. Every area has an `__init__.py`, and no two test files share a name.

**Checks (single runs):** the collected count was 881 before the first move and after every move. `make test-fast` gave 780 passed, 101 deselected after each area move, in 103.11 to 189.55 s (the spread is still unexplained). The area folder alone was run before each commit. The whole-file ranking test gave 7 passed, 1 xfailed after the retrieval move (146.40 s) and after the rename (96.03 s). `ruff check .` and `ruff format --check .` were clean (224 files) after the last code commit. Final runs (single runs, after the last code commit): full `make test` 879 passed, 1 xfailed, 1 xpassed in 1381.28 s; CI on PR #172 (observed) 874 passed, 6 skipped, 1 xfailed in 580.88 s, the same counts as #170 and #171. After `actions/checkout@v6` GitHub showed no Node warning on the PR page (observed, read by the user on the GitHub page).

**Method:** a script moved the files with `git mv` and rewrote the slash and dotted path forms in `tests`, `labs`, `scripts`, `src`, `.github`, `README.md`, `Makefile` and `pyproject.toml` (the notes and the CHANGELOG stay as history), then ran ruff, listed leftover mentions, and the count and `make test-fast` followed. It stopped without changes if a source was missing or a destination existed. The path rewrite also covered the docstrings and comments that name a test file (seen in the diffs of `test_llm`, `test_chunking_strategies_semantic`, `test_generation_quality`, `test_vector_db_comparison_quality` and one docstring in `settings.py`).

**Paths:** `tests/paths.py` has the new `FIXTURES_DIR`, used by `test_document_loader` (2 lines), `test_ingestion_e2e` and `test_retrieval_eval`. The loader sets `source` to the bare file name for relative and absolute folders (stated in its docstring) and the e2e test ran, not skipped, so chunk ids did not change. `test_import_smoke` and the launch-script test use the shared constants. `test_path_constants` keeps its own copy (`parents[2]` now) as an independent check. The nine hand-counted places of 2.5.1 are eight test files: `paths.py` and the MCP files were done in 2.5.2 (inferred), the rest here. A final grep finds hand-counted parents only in `paths.py`, `test_path_constants` and the fixture generator, which stays beside its fixtures. `test_check_env_sync` needed no change: `test_path_constants` already checks that module's constant against its own value. A grep for the old `tests/test_` and `tests.test_` forms finds none outside the notes and the CHANGELOG.

**Deviation from the 2.5.1 table:** `test_production_guard.py` stays at the top level (decided 2026-12-13). Only `conftest.py` imports `production_guard` (grep), and the test checks that module, not the repository, so `repo/` has 3 files. The table below stays as the 2.5.1 record.

**Other items:** the post helper in `test_mcp_hello_http_raw.py` calls `decode_json_or_event_stream`, as `test_mcp_server_http_raw` does, instead of `json.loads` (the file passed, 5 tests, 0 leftover server processes). `with_overrides` is now `apply_config_overrides` in `src/eai/config_overrides.py`, body unchanged: 2 scripts (`rag_query`, `rag_eval`), one docstring in `settings.py`, 3 test files (7 test names), 2 labs and 3 indexed notes (mcp-overview, rag-evaluation-overview, containerization-overview). The progress log, the CHANGELOG and this file keep the old name as history. `tests/evaluation` and `tests/settings` passed (121 passed, 1 deselected). The workflow uses `actions/checkout@v6` (the only action in `.github`; v5 moved to the node24 runtime), and the line for the retrieval-only evaluation step names the new test path. The README has the new layout paragraph, the single-file command with an area folder and the shared-helpers row (`../paths.py`).

**Not tested:** test discovery in an editor, notebooks that mention test paths (notebook 06 had one path, now fixed; the other notebook mentions are bare file names inside saved output and were left), a clean-clone run (done in 2.5.5), the `labs/mcp` name clash (2.5.4), and `load_documents("notes/")` in `test_vector_db_comparison_quality`, a working-directory path that works when pytest runs from the repository top folder (a live test, not changed).

**Leads (proposals, not decided):** split `settings.py` (236 lines, 11 classes) into a package with `config_overrides` inside it, as part of 2.5.4: every import found in `src`, `tests`, `labs` and `scripts` has the form `from eai.settings import <name>` (about 46), notebooks 04, 05 and 06 import it too, and `DEFAULT_CONFIG_PATH` is built with `parents[2]`, so it would need `parents[3]`. Move `tests/mcp/server/response_decoding.py` to `tests/mcp/support/` now that the hello tests use it too (one `git mv`, 3 imports). Consider `src/eai/rag_pipeline.py` as `src/eai/rag/pipeline.py` (a candidate for the 2.5.7 leads; it touches every import of the module).

## 2.5.4 Build: path constants, registries and package moves (2026-12-13 to 2026-12-15)

Branch `build/2.5.4-path-constants-and-registries`, one commit per step so each can be reverted alone (25 commits when this was written): notes `ea37d62`; `tests/support` `59d69bb`; the finder `bb17d61`, then its users `33c496b`, `46f4305`, `93f647a`; `response_decoding` `5cb3473`; grouping into `eai.repo_paths` `572bc21`; labs `5a4b9ae`; `tests/core` `f544ea7`; the Registry helper `99ce428`, then chunking `df54e50`, embeddings `50bb013`, vector DB `070409f`, LLM `71aff2b`, connections `a9583d6`, loaders `a3b45f0`; the rename `ceaf4b5`; the settings package `d350538`, `fa799aa`, `10fe726`, `4e4fb72`, `76ba24e`; the pipeline move `cc2b631`; the README tree `a0f1c99`. PR #173 merged; CI on the PR (observed): 899 passed, 6 skipped, 1 xfailed in 610.30 s.

**Decisions (user, 2026-12-13 to 2026-12-15):** split `settings.py` into a package inside 2.5.4; move `response_decoding.py` to `tests/mcp/support/`; move the pipeline module into a `rag` package inside 2.5.4; `NOTES_DIR` constants and `PATH_CONSTANTS` rows; one `Registry` helper with one `register` name, replacing the old decorator names at the call sites; the connection duplicate message unified to `Connection 'x' already registered`; `paths.py`, `production_guard.py` and `test_production_guard.py` into `tests/support` (`conftest.py`, `__init__.py` and `fixtures/` stay at the top of `tests/`); the finder module is `eai.repo_paths` (first `eai.repo_root`), to keep it apart from `tests/support/paths.py`; `normalize_doc_type` became `none_if_empty`. Deferred to 2.5.7: where the registries live, and the duplicate-name error for LLM providers and loaders (both still overwrite silently, as before).

**Old to new (behaviour unchanged; moves, renames and import updates):**
- `eai.settings` (one module, 236 lines) is a package: `settings/__init__.py` (70 lines, 18 names in `__all__`), `deployment.py` (36), `sections.py` (112), `app_config.py` (88), `overrides.py` (40). `from eai.settings import ...` still works for every name. `eai.config_overrides` -> `eai.settings.overrides` (6 importers outside the package).
- `eai.rag_pipeline` -> `eai.rag.pipeline` (338 lines, plus a docstring-only `eai/rag/__init__.py`). `python -m eai.rag_pipeline` -> `python -m eai.rag.pipeline` (Makefile 2 lines, README 3). `tests/rag/test_rag_pipeline.py` -> `tests/rag/test_pipeline.py`. Three files keep the local name `rag_pipeline` as an alias (`context.py` and two tests).
- The 14 MCP labs moved to `labs/mcp/`, which has no `__init__.py` (a namespace package inside `labs`); they run as `python -m labs.mcp.<name>`. `import mcp` still reaches the SDK from the repository top and from `labs/` (all three variants printed the site-packages path).
- `tests/paths.py`, `production_guard.py` and `test_production_guard.py` -> `tests/support/` (19 `tests.paths` and 2 `tests.production_guard` imports rewritten). `response_decoding.py` and its test -> `tests/mcp/support/`. The finder tests -> the new `tests/core/`.
- Registry call sites: each old decorator name became `.register` (for example `register_connection` -> `MCP_CONNECTIONS.register`); `register_loader(cls)` stays and calls `.add`. `normalize_doc_type` -> `none_if_empty` in `src/eai/mcp/server/tools.py`.

**Finder and registries (observed):** `src/eai/repo_paths.py` (35 lines) has `find_repo_root`, `REPO_ROOT` and `NOTES_DIR`; it walks up to the first folder that holds `src/eai` and raises `RuntimeError` when there is none. It uses only the standard library, because the pre-commit env-sync hook imports it (the hook passed, and a run in a cleared environment printed the in-sync message with exit 0). Six path places in `src` use it. `tests/repo/test_path_constants.py` keeps its own `parents[2]` root and does not import the finder, so the check stays independent; it gained a `notes` kind and rows for the new constants. `src/eai/registry.py` (83 lines) is `Registry(kind, *, duplicates, set_name)` with `register`, `add`, `get`, `create`, `names`, `values`, `items`, `__len__` and `__contains__`; the six registries (chunking, embedding, vector DB, LLM, connections, loaders) each stay in their area's `base.py`. Two tests that pinned registry names were updated (`test_mcp_client_transport_base.py`, `test_import_smoke.py`), and `test_registry.py` has 16 tests. The loader extensions claimed today are `.docx`, `.md`, `.pdf` and `.txt`, one each, so a later duplicate error is safe on today's code.

**Checks (single runs):** collected 881 before the first move and 906 now (+6 finder tests, +2 `PATH_CONSTANTS` rows, +16 Registry tests, +1 connections test). `make test-fast` gave 780 passed, 101 deselected before and 805 passed, 101 deselected after the last code commit, in 82 to 129 s per run (the spread is still unexplained; one collection took 171 s). Ruff clean on 234 files. After the pipeline move, `tests/rag`, the path-constants test and `tests/mcp/server` gave 289 passed, 1 xpassed in 482.75 s. The xpass is the `xfail` case in `tests/rag/test_generation_quality.py`: the per-file output showed `..X.` (observed). It was not compared against an earlier full local run. CI skips 6 tests where the local full run skipped none (counts observed; the reading that CI skips tests the local run does not is inferred).

**Not tested:** running a lab as a script and a real `mcp dev labs/mcp/mcp_hello_server.py`; `python -m eai.rag.pipeline` and the VM and README commands that call it (it starts a real ingestion); the production image with `src/eai` in it (inferred from the Dockerfile, which copies the whole tree; image not built then, built in 2.5.5 with an import check only); a clean-clone run (done in 2.5.5); editor test discovery.

**Notes that still show old names (history, left as written):** `mcp-overview.md` (`register_connection` at lines 855 and 859, old paths at 104, 221, 262, 289), `embeddings-chunking-overview.md:47`, `rag-v1-retrieval-generation-overview.md:274`, and the `config_overrides` module path in this file (lines 38, 88, 92).

**Leads (proposals, not decided):** (1) 2.5.7: decide where the registries live (one central file or each area's `base.py`) and whether LLM providers and loaders should raise on a duplicate name like the other four; `registry.py` and `registrations.py` stay at the top level until then. (2) Regroup `eai.scripts` (11 modules, recounted in 2.5.6; 12 `.py` files with `__init__.py`) into subfolders. Every script runs as `python -m eai.scripts.<name>`; `git grep -c` found mentions in the Makefile (12 lines), the README (10), `.pre-commit-config.yaml` (1) and `docker-compose.prod.yml` (1), plus `docs/portfolio-highlights.md` (count not read), and none in `.github`, `docker-compose.yml`, the Dockerfile or `scripts/`. `tests/rag/test_rag_query_cli.py` would follow its script. (3) `tests/core` holds the tests of the repo-level modules (`repo_paths`, `registry`): keep those modules flat or add a matching `src/eai/core`; to revisit. (4) For 2.5.6: the stale `src/settings.py` mentions (`.env.example:47`, `config.yml:3`, the `eai.rag.pipeline` docstring line 14, `tests/rag/test_pipeline.py` line 19, `tests/ingestion/test_embeddings.py:137`, `tests/settings/test_settings_config_path.py`); the docs claim that `labs/mcp_hello_client.py` has no test (stale: `test_mcp_hello_client_script.py` smoke-tests it); the CHANGELOG entry with the old-to-new names above and the new commands (`python -m eai.rag.pipeline`, `python -m labs.mcp.<name>`); the `xpassed` case and the 8-minute run above.

## 2.5.5 Test: full suite, ruff and a clean clone against the baselines (2026-12-15 to 2026-12-16)

Branch `test/2.5.5-full-suite-and-clean-clone`, merged as PR #174; CI on the PR (observed): 899 passed, 6 skipped, 1 xfailed in 695.42 s. Notes only, no code changed. The first commit (`ad893bc`) recorded PR #173 and its CI figure and replaced the xpass wording of 2.5.4. All runs are single runs.

**Results against the 2.5.1 baselines (observed):**
- Collected: 906 (2.5.1: 881).
- `make test-fast`: 805 passed, 101 deselected in 88.19 s (2.5.1: 780 passed, 101 deselected).
- `make test`: exit 0, 904 passed, 1 xfailed, 1 xpassed in 1051.65 s (17:31), no FAILED or ERROR lines in the log (2.5.1: 879 passed, 1 xfailed, 1 xpassed in 2027.12 s, exit line not seen). `real_server_processes()` returned `[]` afterwards.
- `ruff check .`: all checks passed. `ruff format --check .`: 234 files already formatted (2.5.1: 204).
- Whole-file ranking test after the notes edit: 7 passed, 1 xfailed in 89.32 s.
- `capstone_docs` guard: live counts 1367 total / 98 primary, as in 2.5.1. Code: `git diff -M` against the PR #170 merge (`48b2588`) shows `production_guard.py` moved to `tests/support/` with 0 changed lines, and one changed line each in `tests/conftest.py` and `test_production_guard.py` (the import path).

**Test count difference (+25 on collected and on passed; xfailed and xpassed unchanged):** `tests/core` collects 22 (observed), which fits the +6 finder tests and +16 Registry tests recorded in 2.5.4. The other 3 (+2 `PATH_CONSTANTS` rows, +1 connections test) are taken from the 2.5.4 notes and were not re-counted.

**Ruff file counts (not traced):** `.py` files in git: 168 at `48b2588`, 197 now (+29). `ruff format --check` counted 204 then and 234 now (+30). `ruff check --show-files` lists 205 files now (197 `.py`, 7 `.ipynb`, 1 `.toml`), against 234 formatted. Neither gap (+30 against +29, and 205 against 234) was traced and no cause was found. Ruff is clean in both states and no test result differs because of them.

**Clean clone (observed):** the branch cloned to a temporary folder, commit `ad893bc`, 291 tracked files, no `.env`. Both Dockerfile stages built from it. In the production image `eai.repo_paths`, `eai.registry`, `eai.settings` and the pipeline module import (an import check only; the image has no real entrypoint, read in the Dockerfile). The dev image with the clone mounted and no database services (`pytest -m "not live"`): 906 collected; 795 passed, 7 skipped, 101 deselected, 3 errors in 154.13 s, and the same counts again in 160.30 s. The 10 tests that differ from `make test-fast` (805 passed) are explained by the missing Chroma, left out on purpose: 7 skips ("Chroma not reachable"; 5 in `test_ingestion_e2e.py`, 2 in `test_reconciliation_live.py`) and 3 setup errors in `test_retrieval_eval.py` (the message says Chroma is not reachable and that the check must not be skipped).

**CI against local (inferred):** CI after PR #173 is 899 passed, 6 skipped, 1 xfailed (906 in all) in 610.30 s, and after PR #174 the same counts in 695.42 s and after PR #175 in 698.53 s (the longer time was not traced); the local full run skipped none. Which 6 tests CI skips was not traced. The 7 clean-clone skips are not comparable with it (no Chroma, and the `live` tests were deselected).

**Not tested:** a clean-clone run with the database services up (so the 10 tests above and the `live` tests were not run in a clone); starting the application from the production image; the 2.5.4 items still open: running a lab as a script, a real `mcp dev labs/mcp/mcp_hello_server.py`, the `python -m` command of the pipeline module and the VM and README commands that call it, and editor test discovery.

**Done when:** counts, times, the guard and ruff match the baselines or are explained (+25 tests, the 10 clean-clone tests); the two ruff file-count gaps are the one difference left unexplained.

## 2.5.6 Review: documentation pass (2026-12-16)

Branch `review/2.5.6-documentation-pass`, merged as PR #175; CI on the PR (observed): 899 passed, 6 skipped, 1 xfailed in 698.53 s. Documents, comments and docstrings only; no behaviour change. Commits when this was written (read in `git log`): `832ab10` (PR #174 and its CI figure into the notes), `1686d1b` (comments and docstrings), `0a3ac71` (README and portfolio), `913713c` (MCP and review notes), `6490d64` (CHANGELOG), `9202c69` (vm-env.sh notes), `c21783c` (baseline); this notes commit follows. `git diff --stat origin/main...HEAD` before it: 16 files changed, 109 insertions and 68 deletions.

**Rule (user, 2026-12-16):** a statement that describes the current state (README, `docs/`, comments, the current-state parts of the notes) is corrected; history (the progress log, the CHANGELOG entries, the story notes) stays as written, with a pointer where a later fact closes it.

**Method:** a read-only script (kept outside the repository) checked every path, every `python -m eai.*` and `labs.*` module and every `make` target in README, `docs/`, the Makefile, scripts, workflows and config files against what exists, and listed the history files separately; greps covered the rest. Every edit script checked each old text for exactly one match and wrote nothing otherwise.

**Findings, fixed (observed in the diffs):**
- Five comments and docstrings that pointed to `src/settings.py` (`config.yml`, `.env.example`, `eai/rag/pipeline.py`, `tests/rag/test_pipeline.py`, `tests/ingestion/test_embeddings.py`) now point to `src/eai/settings/`; the `eai/registrations.py` docstring no longer names `@register_*`. Six code lines in all, all comments or docstrings; ruff was clean (234 files) and 49 tests of the touched areas passed.
- The 2.4.7 cache-fill wording (README and `mcp-integration-overview.md`): the progress log says the VM cache-fill step was moved to Story 2.5 instead of being done, so both now say that no VM version of the fill step exists. A grep of all tracked files finds the phrase nowhere.
- `docs/portfolio-highlights.md`: `python -m eai.mcp_server` is now `python -m eai.mcp.server`.
- README: the tree lists `cloudflare.py` under `llm/providers/`; the `make test` and `make test-fast` timings use the 2.5.5 runs (single runs) next to the original ones.
- `mcp-overview.md`: the "not covered by a test" line for the hello client points to its closure in 2.1.7; the "all three transports" headings and one line name the prototype's three transports (memory, stdio, HTTP) and say that the server's own command line offers two (`stdio`, `streamable-http`); the two "for 2.4.7" lines say the work moved to Story 2.5.
- This file: the `eai.scripts` count was 13 and is now 11 modules (12 `.py` files with `__init__.py`, recounted); the "Not tested" lists of 2.5.2 to 2.5.4 point to the clean clone and image build of 2.5.5; the two 2.4.7 lines describe the outcome.
- CHANGELOG: 13 new entries for Story 2.5 (Added 2, Changed 7, Fixed 3, Known Issues 1). The Known Issue about duplicate names named `register_connection` and said the other four registries were not read; it now says what `registry.py` shows (LLM providers and document loaders overwrite, the other four raise; the change is planned for 2.5.7). The new Known Issue records that the VM fill step does not exist.
- `oci-deployment-overview.md` has a new section on `scripts/vm-env.sh`, written from the code (48 lines); the script was not run.
- Baseline: README and `rag-evaluation-overview.md` quoted the file of 2026-10-09 (8 pass, 1 xfail, MRR 0.83). One golden-set case was marked `known_failing` on 2026-10-21 (commit `6924d18`), so every run since Story 2.2 gives 7 pass, 0 fail, 2 xfail, MRR 0.81. The file was re-recorded and both texts updated.

**Left as written (history):** the scan listed 444 stale-looking paths and module names in history files before the edits (CHANGELOG 136, `mcp-overview.md` 101, this file 105, the progress log 19, the other story notes 83 together). They are the names as they were in each story (old test paths, `src/vector_store.py`, `eai.rag_pipeline`). The 1.2.6 and 1.2.7 CHANGELOG entries about `src/settings.py`, the docstring of `tests/settings/test_settings_config_path.py` and the progress-log and `mcp-overview.md` lines that say "identical to the baseline" for 7 pass and 2 xfail also stay. The scan of the current-state files ended with 11 hits, all judged false positives (the word "make" in prose, name prefixes such as `deploy-*`, the `eai.scripts.<name>` pattern, and the Dockerfile comment that says `src/main.py` was removed).

**Open, with the reason:**
- The "Chroma-only for v1" messages and the `NotImplementedError` handling: behaviour changes, in the 2.5.7 plan.
- The `--compare` figures in README and in `rag-evaluation-overview.md` come from Story 1.6, before the `known_failing` change; they were not re-run and their text says so.
- README says a full run takes "about 20 minutes on a clean clone with cold caches": an old figure, and no newer clean-clone full run is recorded.
- The `scripts/vm-env.sh` notes come from the code; the actions were not run (`init` was tested in 1.8.7 only through its refusal path).
- `MODELS` in `scripts/vm-env.sh` and `HF_MODELS` in the Makefile are two copies, and nothing checks that they match.
- From 2.5.5, still not traced: the ruff file-count gaps, which 6 tests CI skips, and the longer CI time of #174.
- Not run in 2.5.6: a full `make test` (only comments changed in code; CI on the pull request runs it), a lab as a script, `mcp dev`, starting the production image, editor test discovery.

**Re-index and golden set (observed, single runs):**
- `make rag-demo`: 1m28.439s; 20 files loaded, 1 skipped (unsupported), 0 errored; 1635 chunks upserted and 32 orphaned chunks removed (`mcp-overview.md` 21, `capstone-progress-log.md` 6, `containerization-overview.md` 2, `oci-deployment-overview.md` 2, `rag-evaluation-overview.md` 1). `containerization-overview.md` and `rag-evaluation-overview.md` had not been edited before the re-index in this sub-task, so their orphans come from older edits (inferred). Live counts from the guard's `snapshot`: 1635 total / 98 primary (2.5.5: 1367 / 98). This was the first run of `python -m eai.rag.pipeline` after the move in 2.5.4: no traceback, and the sample query returned the expected document first. Notes edited after the re-index (the baseline wording, this section, the progress log) are not in the index.
- `make rag-eval ARGS="--repeats 3 --no-output"`: 6m39.157s; 7 pass, 0 fail, 2 xfail, 0 xpass, 0 error; keyphrase 1.00, Hit@5 1.00, Recall@5 1.00, MRR 0.81; flaky 0. The same as the figures from Story 2.2 on.
- Baseline re-recorded with `--repeats 3 --strict --output eval/baselines/baseline.json` (6m21.094s): the same figures. Its `config` differs from the old file in two fields that were added after October: `llm.prompt` (1.9.7) and `retrieval.max_results` (2.2.3). The exit code of the strict run was not seen.
- Whole-file ranking test after each notes commit: 7 passed, 1 xfailed (95.87 s, 90.79 s, 112.87 s, 100.25 s).

**Final checks (observed, single runs):** `ruff check .` clean and `ruff format --check .` 234 files already formatted; 906 tests collected (16.62 s); `make test-fast` 805 passed, 101 deselected in 117.03 s (inside the 82 to 129 s range seen in Story 2.5, which is still unexplained); `git status` clean. The collected count and the test-fast figure are the same as after 2.5.4 and 2.5.5.

**Leads (proposals, not decided):**
- For 2.5.7 (user, 2026-12-16): split `src/eai/rag/pipeline.py` (338 lines, seven top-level functions). The ingestion side is `run_pipeline`, `_reconcile_documents`, `_remove_deleted_sources`, `_print_ingestion_summary` and `_print_query_results`; the query side is `_resolve_candidates` and `answer_question`. Callers in `src`: `mcp/server/context.py`, `rag_eval.py` and `rag_query.py`; also two labs, three test files, notebook 06, and the Makefile and README (`python -m eai.rag.pipeline`). Size it first: `eai.rag.pipeline` and that command would have to keep working, and three files use the local alias `rag_pipeline`.
- For 2.5.7: a VM version of the cache-fill step (moved from 2.4.7; no sub-task has it).
- For 2.5.7: re-run `make rag-eval ARGS="--compare"` and update the comparison figures.
- For 2.5.7: a check that `MODELS` in `scripts/vm-env.sh` and `HF_MODELS` in the Makefile match.

## 2.5.7 Rest: deferred items and leads (2026-12-17 to 2026-12-18)

Branch `review/2.5.7-deferred-items-and-analysis-leads` (notes only). The four behaviour changes (items 1 to 4) were separate pull requests cut from `main`, each with the docs it touches. All figures are single runs; CI figures are from the pull request pages (observed).

**CI on the pull requests (observed):** #175 (2.5.6) 899 passed, 6 skipped, 1 xfailed in 698.53 s; #176 906 passed, 6 skipped, 1 xfailed in 636.23 s; #177 910 passed, 6 skipped, 1 xfailed in 700.27 s; #178 910 passed, 6 skipped, 1 xfailed in 519.35 s; #179 (item 4) 915 passed, 6 skipped, 1 xfailed in 734.73 s. The totals (913, 917, 917, 922) equal the collected counts after each pull request.

**1. Duplicate name raises ValueError (PR #176):** `LLM_PROVIDERS` and `DOCUMENT_LOADERS` now use `duplicates="error"`, so all six registries raise `ValueError` for a duplicate name, and `Registry` takes `duplicates="error"` as its default. `tests/core/test_duplicate_names.py` checks the six real registries (6 cases; the connection registry also keeps its own test); `tests/core/test_registry.py` has one test for the default. Collected 913, `make test-fast` 812 passed, 101 deselected. Docs: the CHANGELOG Known Issue about silent overwriting was removed and one Changed entry added, the clause in `docs/portfolio-highlights.md` was removed, and `notes/mcp-overview.md` got a pointer; the 2.3.7 history stays as written. The `"overwrite"` option is still accepted and no registry uses it (removing it is a lead, not done). `register_loader` adds one extension at a time, so a clash on a later extension leaves the earlier ones registered before the error (inferred, not tested).

**2. One doc_type guard and adapter messages (PR #177):** `VectorDBAdapter._reject_doc_type(method, doc_type)` replaces four copies of the guard in the Qdrant and pgvector adapters, and the message reads `<Class>.<method>() does not support doc_type filtering (Chroma-only)`; the user chose to leave out "for v1". `get_all_chunks() not implemented for <Class>` is unchanged. Four new test cases in `tests/vector_db/test_vector_db.py` check the exact messages. Collected 917, `make test-fast` 816 passed, 101 deselected. The three `except NotImplementedError` handlers (`mcp/server/tools.py`, `mcp/server/resources.py`, `evaluation/runner.py`) do not pass the adapter message on, so MCP clients and the evaluation do not see it (read in the code; not run against Qdrant or pgvector). "Chroma-only for v1" still appears where it describes behaviour (README, a comment in `rag/pipeline.py`, notes) and is left for the lead that removes "v1".

**3. Required config (PR #178):** `get_embedding_provider_from_config(config: AppConfig)` no longer calls `AppConfig.load()`; 12 calls in 10 files pass it themselves (two scripts in `src/eai/scripts/`, six test files, one lab, the snippet in `scripts/vm-smoke.sh`). The test that pinned `config=None` now checks that calling without a config raises `TypeError`. The first `make test-fast` run failed 4 tests (812 passed): two stand-ins in `tests/vector_db/test_reset_vector_db.py` took no argument. The sizing search had looked for calls and not for stand-ins, so it missed them; after the fix 816 passed, 101 deselected (115.79 s). The five live files that use the changed calls gave 20 passed, 1 xfailed in 278.04 s with no skips. `scripts/vm-smoke.sh` was edited and not run on the VM. The 1.x story note that writes `(config=None)` stays as history.

**4. VM cache-fill (PR #179):** `make deploy-cache-fill` runs `python -m eai.scripts.fill_model_cache` on the VM, and `make hf-cache-fill` runs the same module (it used to be an inline `python -c` with the two model names). The module loads the embedding model and the reranker with the names from `config.yml`, stops while `HF_HUB_OFFLINE` is on and for an unknown embedding provider, and asks `EmbeddingProvider.uses_hf_cache` (`True` on the sentence-transformers provider, `False` on the base class) instead of naming a provider. The user chose the config-driven names and the flag over a Makefile-only wrapper (the first version had the two names inside the recipe); the cost is that a fill needs `make deploy-image` first. Tests: 5 in `tests/repo/test_fill_model_cache.py`; collected 922; `make test-fast` 821 passed, 101 deselected in 122.14 s. Locally, `make hf-cache-fill` with the models cached took 25.6 s and printed `both models cached`. First VM (image from the first code commit, before the flag): fill 2m8.2s, `both models cached`, `offline-on` accepted, `deploy-smoke` passed (1367 chunks, 1m16s); that smoke run was also the first run on a VM of the `scripts/vm-smoke.sh` change from item 3. Second VM (final code), with the `hub` and `xet` folders of the `hf-cache` volume moved aside first: image send 2m14.7s, fill 3m25.2s, new `hub` folder 176 MB (the old one was 176 MB), `offline-on` accepted, smoke passed (1367 chunks, 1m9s); the moved-aside folders were removed afterwards. Single runs; offline mode was on in both VMs before the test and was set back on. Not tested: a brand-new volume (the moved-aside folders left the volume's top-level folder with its owner and permissions), a failed download, the Ollama path on a VM (unit tests only). The first VM runs the image from before the flag commit until the next `make deploy-image` (inferred from the order of events).

**5. Exit-4 experiment (observed):** a fake HTTP server on `127.0.0.1` inside the app container answered every request with status 200 and a non-MCP body, and the real client (`python -m eai.mcp.client --question ... --url ... --start-timeout 20 --ask-timeout 20`) ran once per reply. `text/plain` body `hello`: exit 4 in 1.6 s, last line `Error: MCPError: Unexpected content type: text/plain`. `text/html` page: exit 4 in 1.1 s, `Error: MCPError: Unexpected content type: text/html`. `application/json` body `{"hello": "world"}`: exit 4 in 1.4 s, SDK validation errors (`JSONRPCError.id` and `JSONRPCError.error` "Field required"; the final message line was not captured). Each run made two POST requests (245 and 152 bytes; what they are was not traced). No client process was left in the container (checked in `/proc`). In the code, `Connection._run` re-raises an exception that `translate_failure` does not map to a `ConsumerError`; where the exit 4 and the `Error:` line come from after that was not read (inferred: the command line's handling). The prediction before the run was exit 4 with low confidence: the exit code matched, the mechanism is not confirmed. Outcome: a 200 reply with a non-MCP body is exit 4 in all three cases, not exit 3 and not a hang. No code change.

**6. Leads and their marks:**
- `make test-fast` time spread: **accepted** (user, 2026-12-18). 82 to 129 s per run in 2.5.4 to 2.5.6 and 115.79 to 177.58 s in the six runs of 2.5.7 (124.00, 122.45, 130.04, 177.58, 120.78 with the 4 failures, 115.79). No cause was found and no test result differs.
- CI time spread: **accepted** (user, 2026-12-18). CI took 364.95 s (#171) to 734.73 s (#179): #170 604.20, #171 364.95, #172 580.88, #173 610.30, #174 695.42, #175 698.53, #176 636.23, #177 700.27, #178 519.35, #179 734.73 s (#179 ran after the mark was set). #177 and #178 have the same 917 tests. The cause was not traced, including the longer time since #174.
- Which 6 tests CI skips: **explained (inferred for CI)**. A local run in 2.5.7 without Ollama skipped 6 tests: 1 in `test_evaluation_live.py`, 1 in `test_mcp_server_errors.py` and 4 in `test_generation_quality.py` (observed in the run listing; skip reasons were not printed). The code skips these when Ollama is unreachable (observed conditions; two of the files also skip when Chroma is unreachable). `docker-compose.yml` only sets `OLLAMA_HOST` to `host.docker.internal:11434` and the CI workflow has no step that starts Ollama (observed), so the CI runner has none (inferred). The CI log lists no skip names, so that these are the same 6 is inferred from the matching count.
- Ruff file counts: **explained (observed)** for the current numbers, one residue accepted. `ruff format --check` counts 235 files = 198 `.py` + 7 `.ipynb` + 30 `.md` (ruff 0.16.0 puts Markdown files in the formatter's file list; the verbose log lists 30). `ruff check --show-files` lists 206 = 198 `.py` + 7 `.ipynb` + 1 `.toml` (`pyproject.toml`). The gap of 29 is the 30 Markdown files minus the one `.toml`. At 2.5.5 the same sums give 234 and 205. Residue: the 2.5.1 figure (204) is one lower than the sum from the files in `48b2588` (168 `.py` + 7 `.ipynb` + 30 `.md` = 205); that one file was not traced and is accepted. Two predictions made before the checks (29 Markdown files, 6 notebooks) were wrong; the figures above are what was counted.
- Analysis tools in 2.5.1 (the open line in the sub-task split): **open**. Whether analysis tools run as read-only findings was never checked, no tool is named in these notes, and whether any installs in the container is not known.

**Outcome:** every item has a recorded outcome above (items 1 to 5 and the marks of item 6); the analysis tools line is the one lead left open.

**Open leads from item 4 (not done):** the two offline checks still hold the cache folder names in `HF_MODELS` (Makefile) and `MODELS` (`scripts/vm-env.sh`), and both must match `config.yml`; the fill script imports the private `_load_cross_encoder` from `eai.retrieval.reranking`; the first VM's image is one commit behind `main`; a fill on a brand-new volume and after a failed download were not tested.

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
