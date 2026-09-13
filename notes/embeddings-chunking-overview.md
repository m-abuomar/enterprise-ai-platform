# Embeddings & Chunking Strategies — Overview

## Summary
Built a config-selectable chunking (`recursive`/`token`) and embedding (`sentence_transformers`/`ollama`) layer behind self-registering plugin registries, replacing Story 1.1's hardcoded single-model pipeline. Content-hash chunk IDs and a `reconcile_source_chunks` helper fixed the stale-duplicate-chunk issue from 1.1.4 and added safe re-ingestion on document edit. The test suite (deliberately left broken across 1.2.3/1.2.4) is now fully fixed and substantially expanded — 98 tests, all passing live (97 passed, 1 documented `xfail`) against real Chroma/Qdrant/pgvector/Ollama services.

## Concepts

### Embeddings
- An embedding is a dense vector representation of text — semantically similar text maps to nearby vectors
- Similarity metrics: cosine vs L2 (Euclidean) vs dot product
  - Story 1.1.5's Chroma L2-vs-cosine ranking difference remains a documented `xfail`, confirmed still reproducing in 1.2.5's live test run

### Chunking strategies
- **Fixed-size (character) chunking** — simplest, ignores document structure
- **Token-based chunking** — splits by token count (`tiktoken`), more accurate for LLM context-window budgeting
- **Recursive/structure-aware chunking** — tries structural separators first, falls back gracefully; the project's default
- **Semantic chunking** — embedding-based breakpoints (not implemented in this project)
- **Sliding-window overlap** — typical starting point ~10-20% of chunk size
- **Important cross-strategy pitfall (found in 1.2.5):** `chunk_size`/`chunk_overlap` are NOT directly comparable across strategies — recursive counts characters, token counts tokens (~4 chars/token average in English). Using the same numeric value for both confounds any comparison with a granularity difference, not just a strategy difference.

## Model comparison

| Model | Library | Dimensions | Notes |
|---|---|---|---|
| `all-MiniLM-L6-v2` | sentence-transformers | 384 | **Production default** |
| `nomic-embed-text` | Ollama | 768 | Comparison/experimentation provider |
| `llama3.1` | Ollama | 4096 | Completion/tools model, not embedding-capable |

## Resources log

| Resource | Link | Takeaway |
|---|---|---|
| Ollama `OllamaEmbeddings` reference | https://reference.langchain.com/python/langchain-ollama/embeddings/OllamaEmbeddings | Confirmed the pull → embed workflow |
| Ollama model library | https://ollama.com/library | Source for pullable embedding models |
| MTEB Leaderboard | https://huggingface.co/spaces/mteb/leaderboard | Filter to Retrieval task, not overall average |
| LangChain Text Splitters docs | https://docs.langchain.com/oss/python/integrations/splitters/index | Reference for splitter classes |
| "Breaking up is hard to do" (Pinecone/Stack Overflow) | https://stackoverflow.blog/2024/06/06/breaking-up-is-hard-to-do-chunking-in-rag-applications | Chunk size trades off specificity vs context loss |
| Greg Kamradt — 5 Levels of Text Splitting (video) | https://youtu.be/8OJC21T2SL4 | Standard walkthrough of chunking approaches |
| ChunkViz | https://github.com/gkamradt/ChunkViz | Visual intuition-builder |
| Ollama Embeddings docs (`/api/embed`) | https://docs.ollama.com/capabilities/embeddings | Confirmed the genuine batch endpoint |

## Setup
Environment setup (Ollama pull, chunking libraries, kernel/localhost gotcha) — see git history for full 1.2.2 detail; condensed here to keep this file's size manageable.

## Implementation

**Chunking, Embeddings, Vector DB Adapters (1.2.3/1.2.4)** — self-registering plugin registries (`@register_strategy`, `@register_provider`, `@register_adapter`), content-hash chunk IDs, `reconcile_source_chunks` for re-chunking on document edit, real Ollama batching via `/api/embed`, centralized `get_embedding_provider_from_env()`. Full detail in git history for those sub-tasks.

**Test suite (1.2.5) — the bulk of this sub-task's work:**

- **Fixed all 7 originally-broken files** (confirmed via fresh `pytest --collect-only`, zero `ImportError`s): `test_document_loader.py`, `test_retrieval_quality.py`, `test_vector_db_adapters.py`, `test_vector_db_comparison_quality.py`, `test_vector_store.py`, `test_vector_store_qdrant.py`, `test_vector_store_pgvector.py`.
- **Consolidated three files into one.** `test_vector_store.py`/`_qdrant.py`/`_pgvector.py` tested raw store modules that no longer exist separately from their adapters (1.2.4 merged them) — every test intent from all three was folded into `test_vector_db_adapters.py` (now ~40 tests across Chroma/Qdrant/pgvector/registry/`reconcile_source_chunks`), then the three original files deleted. Kept specific valuable assertions (literal SQL content checks, `qdrant-client` 1.19.0 API-change regression comment) rather than losing them in the consolidation.
- **Found and fixed a real regression**: 1.2.4's adapter consolidation had silently hardcoded every adapter to the production collection/table name, removing the test-isolation capability the original pre-1.2.3 code had (a dedicated `retrieval_quality_test` collection). Restored `collection_name`/`table_name` as an optional constructor parameter on all three adapters, defaulting to production so no existing caller breaks.
- **New test files** (zero coverage existed before, even pre-Story-1.2): `test_chunking.py` (Chunk/make_chunk_id semantics, both strategies, validation, registry), `test_embeddings.py` (both providers mocked at the library boundary, fail-fast wrapping, **and the regression test for the exact `EMBEDDING_MODEL_NAME`/`OLLAMA_EMBEDDING_MODEL` dead-config bug found in 1.2.4** — guards against it silently reappearing), `test_rag_pipeline_v0.py` (the pipeline's own orchestration logic — per-document reconciliation looping, embedder defaulting — never tested before this sub-task).
- **Live integration test, new**: `test_reconciliation_live.py` — the one item explicitly carried from 1.2.4. Edits a real document (changes one paragraph, leaves another untouched), re-ingests via `reconcile_source_chunks`, confirms via `get_ids_for_source()` against a real Chroma instance that the collection ends up with exactly the new chunk set. **Passed** when run inside the Dev Container.
- **Fixed a test-authoring bug found during a live run**: `test_reconcile_source_chunks_deletes_orphans_and_upserts` had an unconfigured `MagicMock` returned from `fake_adapter.delete()` instead of an explicit `return_value=2` — the production code (`reconcile_source_chunks`) was correct throughout; only the test's mock setup was wrong.
- **Fixed an unrelated deprecation warning** surfaced during a test run: `sentence_transformers`'s `get_sentence_embedding_dimension()` → renamed `get_embedding_dimension()`.
- **Filename typo caught and fixed**: `test_chuncking.py` → `test_chunking.py` (matching `src/chunking.py`'s spelling).

**Verification results:**
- Host venv (mocked/no live services): 88 passed, 10 skipped (all expected — live-service tests skip gracefully).
- **Dev Container (live services, full run): 97 passed, 1 xfailed, 0 failed, 0 errors.** All 6 `test_retrieval_quality.py` known-answer cases passed; `test_vector_db_comparison_quality.py`'s documented Chroma L2-vs-cosine `xfail` reproduced exactly as expected; both `test_reconciliation_live.py` tests passed.

**Measurement script (1.2.5, `scripts/measure_1_2_5.py`)** — not a pytest test, a one-off script logging real numbers for the two "softer" plan items:
- Uses dedicated test collections (`strategy_compare_recursive`/`_token`), doesn't touch production data.
- First run used the same numeric `chunk_size`/`chunk_overlap` for both strategies — confounded by the character-vs-token unit mismatch (see Concepts). Corrected to scale token's config by ~4 (500→125, 50→12) for roughly comparable granularity.

## Decisions

1. Dimensionality mismatch (1.2.2) resolved as Option (c): both providers, config-selectable, `sentence_transformers` default. *(carried from 1.2.3)*
2. Chroma volume wiped to migrate off the old chunk-ID scheme. *(carried from 1.2.3)*
3. General `src/` cleanup, possible `src/capstone/` rename — deferred to 1.2.6. *(carried)*
4. Vector store modules consolidated directly into adapters (1.2.4), not deferred. *(carried)*
5. Ollama's fake batching resolved via real `/api/embed`. *(carried from 1.2.4)*
6. `OLLAMA_EMBEDDING_MODEL` dead-config bug found and fixed; **now has a dedicated regression test** (`test_embeddings.py`) so it can't silently reappear.
7. README docs for the plugin pattern, and `rag_pipeline_v0.py`'s config-selectable DB choice — both reconsidered again during 1.2.5, still deferred to 1.2.6, no new reasoning to change either call.
8. **Test-file consolidation** (`test_vector_store*.py` → `test_vector_db_adapters.py`) done deliberately, matching 1.2.4's own production-code consolidation — one file per current architecture layer, not one file per historical module boundary.
9. **`EMBEDDING_MODEL_NAME` precedence clarified in `.env.example`**: an explicit value always overrides the per-provider default, even across a provider switch — documented explicitly after nearly re-triggering the exact bug it was meant to prevent, this time via a different path (an explicit `.env` value silently overriding an inline `EMBEDDING_PROVIDER` override).
10. **Chunking-strategy/batching measurements are a one-off script, not pytest tests** — they're numbers to log and interpret, not pass/fail assertions; kept clearly separate rather than forcing them into the test suite.

## Test results

**Full suite (Dev Container, live services): 97 passed, 1 xfailed, 111s runtime.**

**Chunking strategy comparison** (corrected methodology — token's `chunk_size`/`overlap` scaled to ~125/12 for comparable granularity to recursive's 500/50):

| Query | Recursive (312 chunks) | Token (266 chunks) |
|---|---|---|
| Docker Compose restarts | 0.27 — correct, precise | 0.50 — wrong excerpt |
| Supervised vs unsupervised | 0.43 — correct | **0.33 — better** |
| RAG existence | 0.33 — correct, precise | 0.57 — correct topic, less precise |

Not a clean "one strategy wins" result — recursive won 2/3 on precision, but token beat it on one query. Genuine, inconclusive-by-design finding at this sample size (3 queries, one small corpus) — not enough to generalize a universal recommendation from. An earlier, uncorrected run used the same numeric `chunk_size` for both strategies and showed recursive winning all 3 — that result is now known to be confounded by the character-vs-token granularity mismatch, not a clean strategy signal. Kept here for the record, but the corrected run above is the credible one.

**Batching performance** (real `/api/embed` vs. individual `embed_one()` calls, 312 chunks):

| Provider | Batched | Unbatched (looped) | Speedup |
|---|---|---|---|
| sentence_transformers | 7,495.6 ms | 11,071.6 ms | 1.5x |
| ollama (`nomic-embed-text`) | 36,343.2 ms | 53,212.7 ms | 1.5x |

The ollama row is the number that actually validates 1.2.4's fix (that provider had the loop-based workaround; sentence_transformers already batched internally via `.encode()` regardless of this Story's work). Real, meaningful ~1.5x speedup confirmed on the provider that mattered. Side finding, not originally asked for but worth noting: Ollama is ~5x slower overall than sentence_transformers for this workload at these settings — a real practical data point for future provider choice. Both providers landing on the identical 1.5x figure could be a real pattern or coincidental at this sample size — not claimed as more than an observation.

## Known limitations
- Cleanup candidates flagged but not actioned: `llm_first_call.py`, `rag_stack_hello.py`, other early-Story scratch files — for 1.2.6.
- `CharacterTextSplitter` produces oversized chunks (no fallback separator) when source text lacks the configured separator.
- `rag_pipeline_v0.py`'s vector DB choice hardcoded to Chroma — deliberate, still under consideration for 1.2.6.
- README doesn't document the self-registering plugin pattern (chunking strategy / embedding provider / vector DB adapter) — queued for 1.2.6.
- Chunking strategy comparison is inconclusive at 3 queries / one small corpus — a real finding (strategy choice measurably changes results) but not enough data to recommend one strategy over the other in general.
- Two new test collections (`strategy_compare_recursive`, `strategy_compare_token`) persist in Chroma from the measurement script — harmless, clearly named, low priority cleanup candidate.

## Status
**Complete** — Story 1.2.5 (Test). Test suite fully fixed, substantially expanded (98 tests), and verified live (97 passed, 1 documented xfail, 0 failures). Both remaining measurement items (chunking comparison, batching numbers) closed with honest methodology notes. Ready for Story 1.2.6 (Review).
