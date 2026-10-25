# Package layout plan (Story 1.9)

Status: 1.9.1 Study in progress. Only the vector DB domain is decided so far.

## Baselines (tracked-file reference counts, 2026-10-23)
document_loaders 27, vector_db_adapters 25, chunking_strategies 21,
vector_store_adapters 19, llm_providers 17, embedding_providers 18,
eai.loaders 12, generation_providers 11.
(The Story figures were slightly lower; the difference is notes added after
they were taken. All matches are git-tracked files.)

## Current layout (src/eai/)
12 top-level modules plus 7 subpackages:
- modules: chunking, document_loaders, embeddings, hybrid_retrieval,
  keyword_search, llm_providers, prompts, rag_pipeline, registrations,
  reranking, settings, vector_db_adapters
- subpackages: chunking_strategies, embedding_providers, evaluation,
  generation_providers, loaders, scripts, vector_store_adapters

## Decision: vector DB is ONE domain
vector_db_adapters.py is the base and registry; vector_store_adapters/ holds
only the Chroma, pgvector and Qdrant implementations that import that base.
vector_db/__init__.py stays empty (avoids a circular import).

## Old-to-new path table
| Old | New |
|---|---|
| eai.vector_db_adapters | eai.vector_db.base |
| eai.vector_store_adapters | eai.vector_db.adapters |
| eai.vector_store_adapters.chroma | eai.vector_db.adapters.chroma |
| eai.vector_store_adapters.pgvector | eai.vector_db.adapters.pgvector |
| eai.vector_store_adapters.qdrant | eai.vector_db.adapters.qdrant |

| eai.chunking | eai.chunking.base |
| eai.chunking_strategies | eai.chunking.strategies |
| eai.embeddings | eai.embeddings.base |
| eai.embedding_providers | eai.embeddings.providers |
| eai.document_loaders | eai.loaders.base |
| eai.loaders (docx, markdown, pdf, text) | eai.loaders.formats (same submodules) |
| eai.llm_providers | eai.llm.base |
| eai.generation_providers | eai.llm.providers |

## Plugin domain rules
- Each domain: `<domain>/__init__.py` (empty), `<domain>/base.py`, and one plugin subpackage whose `__init__.py` holds the registration imports.
- llm_providers.py and generation_providers/ are one domain (base + Ollama implementation), so 1.9.3 is four commits: loaders, chunking, embeddings, llm.
- document_loaders.py moves whole to loaders/base.py. It mixes the loader registry with ingestion helpers (load_documents, IngestionResult, infer_doc_type); splitting them is an optional follow-up, not part of this Story.
- Stale paths in plugin __init__ docstrings (src/chunking_strategies/..., document_loader.py) are fixed during 1.9.3.


## Flat modules (1.9.4)
Stay at top level (core, many importers): settings (32 files), registrations (17), rag_pipeline (14; `python -m eai.rag_pipeline` in Makefile).
scripts/ and evaluation/ are already subpackages; Makefile `python -m eai.scripts.*` paths do not change.
Grouped (each imported only by rag_pipeline in src):
| Old | New |
|---|---|
| eai.hybrid_retrieval | eai.retrieval.hybrid |
| eai.keyword_search | eai.retrieval.keyword |
| eai.reranking | eai.retrieval.reranking |
| eai.prompts | eai.llm.prompts (merged into eai.llm.base in 1.9.7) |
retrieval/__init__.py stays empty.
registrations.py imports every plugin package, so each 1.9.3 move must update it.

## Risks and findings
- No references to old module names in config.yml, Makefile, Dockerfile, compose files, CI, pyproject.toml or .env.example.
- No importlib/import_module/__import__ in src: plugin registration is by plain imports, so import updates catch every reference.
- Notebooks needing import updates: 03_multi_format_ingestion_exploration, 04_retrieval_generation_eval, 05_advanced_chunking_hybrid_search, 06_rag_evaluation.
- Circular-import risk: domain `__init__.py` files stay empty; only plugin subpackage `__init__.py` files import implementations.
- Docs and notes mention old names in many files (counts above); the 1.9.5 grep covers them.

## Baselines (recorded 2026-10-24, before any move)
- make test-fast: 330 passed, 15 deselected (345 collected), 1m29s
- make rag-eval: pass 7 / fail 0 / xfail 2, kp 1.00, hit 1.00, recall 1.00, mrr 0.81, flaky 0
- Live golden-set test (tests/test_evaluation_live.py): passes on a fresh index (9m31s). Expected full `make test`: 343 passed, 2 xfailed (345 collected); re-verified in 1.9.5.
- capstone_docs guard: 724 total / 98 primary

## Finding: new notes can break the live golden-set test
A new primary-tagged note in notes/ (this file, before it was renamed) was retrieved into the context for why-rag-exists and changed llama3.2's wording, so the keyphrase check failed (4 of 4 runs). Naming the file *-overview.md makes infer_doc_type tag it meta, which fixed it. Rule for Story 1.9: every new note under notes/ ends in -overview.md.

## Deferred (outside Story 1.9)
- tests/test_evaluation_live.py, test_generation_quality.py and test_retrieval_quality.py never reset their collection before indexing, so stale chunks accumulate (evaluation_live_test held 781 vs 735 expected; the other two 783). Fix: call adapter.reset() before upsert in each fixture. Not the cause of the live failure (a rebuilt index still failed until the file was renamed).

## 1.9.2 Pilot results (vector DB domain) -- GO
- Moved with git mv: vector_db_adapters.py -> vector_db/base.py, vector_store_adapters/ -> vector_db/adapters/; vector_db/__init__.py is empty. Tests file renamed test_vector_db_adapters.py -> test_vector_db.py.
- Verified: make test-fast 330 passed (345 collected); make rag-eval pass 7 / fail 0 / xfail 2, hit and recall 1.00, mrr 0.81; live golden-set test passes on a fresh index; make rag-demo retrieves; capstone_docs guard 738 total / 98 primary (total grew with notes, primary unchanged); notebook imports run in the container.
- Time: about 35 minutes of active work, no logic edits needed. Decision: go for 1.9.3 and 1.9.4.
- Final grep exceptions: CHANGELOG.md, this file's path table, and notes/containerization-overview.md lines 972-973 (the Story 1.9 record of the old reference counts).

### Pattern for the other domains
1. git mv the base module and the plugin package, then rm -rf the old package folder (git mv leaves an importable empty __pycache__ folder behind).
2. sed the dotted paths (eai.old -> eai.new) and src/ paths in src, tests, README, notebooks and notes; most specific path first.
3. ruff check --fix: the new names change import sort order (I001), which is expected.
4. make test-fast, then rag-eval; run the live test at the end of the Story, on a fresh index.
5. Grep for the old names, and check tests for string patch targets and file names.

### Problems hit in the pilot
- Ruff I001 import-order errors after the rename (fixed with --fix, order only).
- One test_reranking network error (httpx) in a single run; passed alone and on re-run, unrelated.
- Notebook imports are not covered by the tests, so they are checked by running their eai.vector_db import lines in the container.

### Risks for 1.9.3 (different from the pilot)
- Name clashes: `eai.loaders`, `eai.chunking` and `eai.embeddings` already exist as a plugin package or a module and become the domain package. Move the plugin package into its `formats/`, `strategies/` or `providers/` subfolder first, then move the base module in.
- A bare sed of `eai.chunking` -> `eai.chunking.base` would also rewrite `eai.chunking_strategies` and the new paths. Use a word boundary and run the most specific rules first.

## 1.9.3 Results (plugin domains) -- DONE
- Four domain commits, one each: loaders, chunking, embeddings, llm. Layout now: eai/loaders/{base.py,formats/}, eai/chunking/{base.py,strategies/}, eai/embeddings/{base.py,providers/}, eai/llm/{base.py,providers/}, eai/vector_db/{base.py,adapters/}.
- make test-fast 330 passed (15 deselected, 345 collected) after each domain; make rag-eval pass 7 / fail 0 / xfail 2, hit and recall 1.00, mrr 0.81; notebook imports (03-06) run in the container.
- Test files renamed: test_vector_db_adapters.py -> test_vector_db.py, test_llm_providers.py -> test_llm.py. test_document_loader.py kept (it tests load_documents in loaders/base.py).
- Final-grep exceptions: CHANGELOG.md, the path table in this file, notes/containerization-overview.md lines 972-974 (Story 1.9 record of old counts), and `langchain_community.document_loaders` (third-party library, unrelated).

### Lessons
- A move needs the base module out of the way first when the new package reuses its name (loaders, chunking, embeddings): make the package folder, git mv the base in, git mv the plugin package in.
- `from eai import embeddings as embeddings_module` is invisible to dotted-path greps and broke 4 tests (they patched the empty package, not the base module). Grep for `from eai import` and `import eai.<pkg> as` forms, and read module aliases used with monkeypatch.
- Bare `eai.loaders` used to be the registration import; it must become `eai.loaders.formats` or loaders silently stop registering. test_import_smoke and a get_supported_extensions() check catch it.
- Parse notebook imports with ast (multi-line forms break line-based extraction) and make the check print success only if the run succeeded.
- History notes that described the old names were reworded, not rewritten to the new names, when the new name would make the sentence wrong.

## 1.9.4 Results (module grouping) -- DONE
- Moved: hybrid_retrieval.py -> eai/retrieval/hybrid.py, keyword_search.py -> eai/retrieval/keyword.py, reranking.py -> eai/retrieval/reranking.py, prompts.py -> eai/llm/prompts.py. retrieval/__init__.py is empty. settings, registrations and rag_pipeline stay at top level.
- No re-export shims were needed: no notebook or documented command used the old paths. config.yml, the Makefile and the Docker files are unchanged; `python -m eai.rag_pipeline` and the `python -m eai.scripts.*` targets work as before.
- make test-fast 330 passed (15 deselected, 345 collected); make rag-eval pass 7 / fail 0 / xfail 2, hit and recall 1.00, mrr 0.81; notebook imports run in the container.
- No string patch targets or `from eai import` forms referred to the four modules. tests/test_reranking.py and tests/test_prompts.py keep their names (they describe what they test).
- History note in containerization-overview.md (Story 1.7 prompt experiments) reworded to name build_grounded_prompt instead of the old path.

## 1.9.5 Results (layout verification) -- DONE
- ruff check and format: clean on the whole repo.
- make test: 343 passed, 2 xfailed (345 collected), 15m33s in the main repo (stale evaluation_live_test collection deleted first) and 15m38s in a clean clone built from branch test/1.9.5-layout-verification (own compose project, fresh volumes, .env copied from .env.example).
- make rag-eval: pass 7 / fail 0 / xfail 2, kp 1.00, hit 1.00, recall 1.00, mrr 0.81, in the main repo and in the clean clone.
- capstone_docs guard: 98 primary in both (751 total in both: the main index read 738 before a make rag-demo re-index and 751 after, the same as the freshly built clean-clone index; the total grows with notes, so only primary is compared).
- make rag-demo retrieves in the container and in the clean clone.
- Final grep for all old module names (notebooks included): clean apart from the named exceptions (CHANGELOG.md, the path table above, notes/containerization-overview.md lines 972-974, langchain_community.document_loaders).

### Found and fixed in 1.9.5
- Five stale `src/chunking/base.py` paths in comments, docstrings and one note: my chunking rule had turned `chunking.py` into `chunking/base.py` without the `eai/` segment, and the old-name grep could not see it because it matches old names, not half-updated paths. Fixed to `src/eai/chunking/base.py`.

### Lesson
- Verify the new layout as well as the absence of old names: grep for bare `src/<new package>/` paths (without `eai/`) and `from eai import <package>` forms, not just for the old names.

## Process note: clean-clone teardown
`make test` starts the pgvector and Qdrant containers under the `dbs` profile, so a plain `docker compose down` in a clean clone leaves them running (and blocks the network removal, which then also blocks the main stack's cleanup). Use `docker compose --profile dbs down -v` in the clone, then delete the folder.

## Deferred items (Story 1.9 close-out)
- Placeholder pgvector password (`changeme`) and the placeholder `production` Docker entrypoint (from Story 1.7).
- Client-only Chroma and a wording-tolerant live golden-set test (from Story 1.7).

## Transient failure seen in 1.9.6
- One `make test-fast` run ended 1 failed, 329 passed, right after the live golden-set test; the traceback ended in a model config loading error (unrecognized model_type / invalid config text). The failing test's name was not captured because the output was filtered with grep. Re-running the failed test passed, and a full `make test-fast` then gave 330 passed. Second transient model-loading failure in this Story (the first was a network error in test_reranking.py). Unexplained; docs-only branch, so not caused by it.
- Process lesson: do not filter test output down to summary lines on a failing run; keep the FAILED lines.

## 1.9.7 Results (open items and prompt) -- DONE
- Test collections reset before indexing in test_evaluation_live, test_generation_quality and test_retrieval_quality (with an assertion that the name is not capstone_docs). After a full `make test` all three hold 769 chunks, exactly what notes/ produces (generation_quality_test was at 858 before).
- Prompt: two characterization tests written first and passed against the old code; prompts.py merged into llm/base.py (`_build_grounded_prompt` helper, `LLMProvider.answer_from_context()` method, `answer_question` calls it); then moved into config as `llm.prompt` (`PromptConfig`: template, source_format, context_separator). Defaults pinned: the two tests stayed unchanged throughout, and a test requires config.yml to equal the Python default. Placeholders are filled in one regex pass (a chunk containing `{question}` is not substituted); AppConfig.load reads config.yml as UTF-8; every evaluation results file records the prompt through the existing config dump (baseline.json untouched).
- Method vs function: the test doubles were inspected first; StubLLM already subclassed LLMProvider, the bare MagicMock never reached the provider and rag_query replaces answer_question, so only FakeLLM and two MagicMock sites changed.
- Final numbers: make test-fast 339 passed (15 deselected, 354 collected); make test 352 passed, 2 xfailed (354 collected), 17m32s; make rag-eval pass 7 / fail 0 / xfail 2, hit and recall 1.00, mrr 0.81; capstone_docs 98 primary (751 total). Final grep clean; remaining mentions of llm/prompts are history lines (this file, the progress log, the portfolio entry) and the retrieval-generation note, which says the module lived there until 1.9.7.
- Lessons: pin the exact text before refactoring anything the evaluation measures; count the test doubles before choosing an interface; templating by repeated replace rescans inserted text.
