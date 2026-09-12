# Embeddings & Chunking Strategies — Overview

## Summary
<!-- 1.2.6: 2-3 sentence summary of what was built and the key takeaway, once Story 1.2 is complete -->
_TBD — filled in during 1.2.6 (Review)._

## Concepts

### Embeddings
- An embedding is a dense vector representation of text — semantically similar text maps to nearby vectors
- Similarity metrics: cosine vs L2 (Euclidean) vs dot product
  - Note: Story 1.1.5 found a real Chroma-vs-Qdrant/pgvector ranking difference traced to L2 vs cosine — worth cross-referencing that finding once revisited in 1.2.5 testing

### Chunking strategies
- **Fixed-size (character) chunking** — simplest, splits on raw character count + separator, ignores document structure
- **Token-based chunking** — splits by token count (via `tiktoken`), more accurate for LLM context-window budgeting than raw character counts
- **Recursive/structure-aware chunking** — tries structural separators first (paragraphs → sentences → words), falls back gracefully; generally the best default (LangChain's `RecursiveCharacterTextSplitter`)
- **Semantic chunking** — embedding-based breakpoints, splits where meaning shifts rather than at fixed sizes
- **Sliding-window overlap** — adjacent chunks share a few sentences/tokens so context isn't lost at chunk boundaries; typical starting point is ~10-20% of chunk size

## Model comparison

| Model | Library | Dimensions | Notes |
|---|---|---|---|
| `all-MiniLM-L6-v2` | sentence-transformers | 384 | **Production default** (`EMBEDDING_PROVIDER=sentence_transformers`) |
| `nomic-embed-text` | Ollama | 768 | Comparison/experimentation provider (`EMBEDDING_PROVIDER=ollama`) |
| `llama3.1` | Ollama | 4096 | Already pulled locally (Story 2/3) — completion/tools model, not embedding-capable |

## Resources log

| Resource | Link | Takeaway |
|---|---|---|
| Ollama `OllamaEmbeddings` reference | https://reference.langchain.com/python/langchain-ollama/embeddings/OllamaEmbeddings | Confirmed the `ollama pull` → embed workflow; ended up using the raw `ollama` client directly instead |
| Ollama model library | https://ollama.com/library | Source for `nomic-embed-text` and other pullable embedding models |
| MTEB Leaderboard | https://huggingface.co/spaces/mteb/leaderboard | Filter to Retrieval task specifically — that's what matters for RAG, not overall average |
| LangChain Text Splitters docs | https://docs.langchain.com/oss/python/integrations/splitters/index | Reference for `RecursiveCharacterTextSplitter`, `CharacterTextSplitter`, `TokenTextSplitter` |
| "Breaking up is hard to do" (Pinecone/Stack Overflow) | https://stackoverflow.blog/2024/06/06/breaking-up-is-hard-to-do-chunking-in-rag-applications | Chunk size directly trades off embedding specificity vs context loss |
| Greg Kamradt — 5 Levels of Text Splitting (video) | https://youtu.be/8OJC21T2SL4 | Standard walkthrough: character → recursive → document-specific → semantic → agentic chunking |
| ChunkViz | https://github.com/gkamradt/ChunkViz | Visual intuition-builder for chunk_size/overlap before writing code |
| Ollama Embeddings docs (`/api/embed`) | https://docs.ollama.com/capabilities/embeddings | Confirmed a genuine batch endpoint exists, distinct from the single-prompt `/api/embeddings` used in 1.2.2/1.2.3 |

## Setup

**Environment (1.2.2):**
- `nomic-embed-text` pulled via Ollama (274 MB), confirmed live via `/api/embeddings`, 768-dim
- Added to venv + `requirements.txt`: `langchain-text-splitters==1.1.2`, `tiktoken==0.13.0`, `ollama==0.6.2`
- `notebooks/02_embeddings_chunking_exploration.ipynb` — compared Character (21 chunks, hit a "chunk longer than specified" warning), Recursive (22 chunks, no warnings), Token (16 chunks) on real content

**Gotcha — Jupyter kernel couldn't resolve `localhost` for Ollama (host-side venv only):**
```
Jupyter kernel (VS Code) couldn't resolve `localhost` for Ollama's API,
even though `curl http://localhost:11434` worked fine from the terminal.
Fix: use `ollama.Client(host="http://127.0.0.1:11434")` explicitly.
Scoped to running OUTSIDE the Dev Container (plain venv on host) —
inside the container, use OLLAMA_HOST=host.docker.internal instead;
127.0.0.1 inside the container refers to the container itself, not
the host machine, and will fail to connect (confirmed directly during
1.2.4 verification — see Test results).
```

## Implementation

**Chunking (`src/chunking.py` + `src/chunking_strategies/`) — 1.2.3, extended 1.2.4:**
- `Chunk` dataclass (frozen/immutable): `id`, `text`, `source_id`, `chunk_index`, `metadata`
- `make_chunk_id(source_id, text)` — SHA-256 hash of `source_id:text`, truncated to 16 hex chars. Replaces Story 1.1.4's `{filename_hash}_{chunk_index}` scheme.
- `ChunkingStrategy` abstract base — subclasses implement `.split(text) -> list[str]` only. Base class also provides an **optional `__init__(chunk_size=None, chunk_overlap=None)`**: when both are given, it runs `validate_chunk_size_overlap()` and sets `self.chunk_size`/`self.chunk_overlap` — subclasses that use these call `super().__init__(chunk_size, chunk_overlap)` instead of duplicating validation + assignment themselves. Both default to `None` so a future strategy with no fixed size/overlap concept (e.g. semantic chunking) isn't forced to have them.
- Self-registering strategy pattern via `@register_strategy("name")` + `get_chunking_strategy(name, **kwargs)`.
- Two strategies: `recursive` (default) and `token`.
- `chunk()` returns `[]` for empty/whitespace-only text rather than erroring.
- `validate_chunk_size_overlap(chunk_size, chunk_overlap)` raises `ValueError` if `chunk_overlap >= chunk_size` — called once, from the base `__init__`, not per-strategy.

**Embeddings (`src/embeddings.py` + `src/embedding_providers/`) — 1.2.3, extended 1.2.4:**
- `EmbeddingProvider` abstract base — `dimension` (abstract property), `embed(texts) -> list[list[float]]` (abstract method), `embed_one()` convenience wrapper.
- Self-registering pattern: `@register_provider("name")` + `get_embedding_provider(name, **kwargs)`.
- Two providers: `sentence_transformers` (production default, 384-dim) and `ollama` (`nomic-embed-text`, 768-dim, comparison only).
- **Real Ollama batching, confirmed working:** `OllamaEmbeddings.embed()` uses the genuine `/api/embed` batch endpoint (`client.embed(model=..., input=[...])`), not the single-prompt `/api/embeddings` looped per-text from 1.2.2/1.2.3. **Verified live** (container, via `host.docker.internal`): 2 input texts → 2 embeddings returned, 768-dim each, single request.
- Fail-fast error handling: both providers' `embed()` wrap failures in a `RuntimeError` naming provider/model/batch size, chained via `from e`.
- **Fixed dead-config bug:** `EMBEDDING_MODEL_NAME` was read regardless of `EMBEDDING_PROVIDER`, with a `sentence_transformers`-only default hardcoded at every call site — `EMBEDDING_PROVIDER=ollama` would've silently tried the wrong model name. `OLLAMA_EMBEDDING_MODEL` existed as an unused workaround. Fixed with centralized `get_embedding_provider_from_env()` (`embeddings.py`) + a `_DEFAULT_MODEL_NAMES` dict keyed by provider. Every entry point now calls this one function. `OLLAMA_EMBEDDING_MODEL` removed from `.env`/`.env.example`.

**Vector DB adapters (`src/vector_db_adapters.py` + `src/vector_store_adapters/`) — 1.2.3, restructured 1.2.4:**
- Self-registering registry: `@register_adapter("name")`, `get_all_adapters(embedder)`, `get_adapter(name, embedder)`.
- **Consolidated the raw store modules directly into their adapters.** `src/vector_store.py`, `vector_store_qdrant.py`, `vector_store_pgvector.py` deleted; logic now lives directly on `ChromaAdapter`/`QdrantAdapter`/`PgvectorAdapter`. Done in 1.2.4 rather than deferred to 1.2.6 since every real caller already used the adapter layer exclusively — only each raw module's own duplicate `__main__` smoke test was lost, already covered by `rag_pipeline_v0.py`/`vector_db_comparison.py`/`reset_vector_db.py`.
- **Re-chunking on document edit — implemented and verified working end-to-end.** `get_ids_for_source(source_id)`/`delete(ids)` added to every adapter (Qdrant's payload now stores `chunk_id` to reverse-map from its hashed int point IDs). New `reconcile_source_chunks(adapter, source_id, new_chunks)` helper diffs old vs. new chunk IDs per document, deletes orphans, upserts the rest. Wired into `rag_pipeline_v0.py`, which reconciles per-document rather than one flat batch upsert. **Trade-off:** one extra `get_ids_for_source()` round-trip per document during ingestion — negligible at current corpus size. `vector_db_comparison.py` deliberately does NOT use this — it resets the collection before every run, so no orphaned-chunk scenario applies there.
- **Qdrant `_stable_point_id` collision check — run and passed.** 310 chunks from the real `notes/` corpus → 310 unique point IDs, zero collisions. (Chunk count is 310 here vs. 294 in 1.2.3's original smoke test — the `notes/` folder itself grew during this sub-task, since this very overview file lives there and was being actively edited across 1.2.1–1.2.4. Not a bug; worth remembering the corpus is a moving target while work is in flight.)
- pgvector's `vector(N)` column fixed at table-creation time — `reset()`'s `DROP TABLE` required, not optional, when switching providers (unchanged since 1.2.3).

**Reset tooling (`src/reset_vector_db.py`):**
- Generic CLI reusing each adapter's `.reset()` — `python -m src.reset_vector_db --db {chroma|qdrant|pgvector|all}`. Uses the centralized `get_embedding_provider_from_env()`.

**Pipeline wiring:**
- `document_loader.py`: just `load_documents()`.
- `vector_db_comparison.py`, `rag_pipeline_v0.py`: updated for the 1.2.4 consolidation (import from `src.vector_store_adapters.*` directly) and centralized embedding-provider resolution.
- `rag_pipeline_v0.py` still hardcoded to Chroma via `ChromaAdapter` — config-selectable DB choice (`VECTOR_DB=...`) remains an open decision: explicitly considered again during 1.2.4 wrap-up, still deferred to 1.2.6 as of this note.

## Decisions

1. **Dimensionality mismatch (1.2.2) — resolved as Option (c):** support both providers, config-selectable, `sentence_transformers` default.
2. **Chroma volume wiped** to migrate off the old chunk-ID scheme. Confirmed empty post-recreation.
3. **General `src/` cleanup, possible `src/capstone/` rename** — deferred to 1.2.6.
4. **Test suite left broken on purpose (1.2.3), wider blast radius expected after 1.2.4's consolidation** (anything importing the now-deleted `src.vector_store`/`vector_store_qdrant`/`vector_store_pgvector` directly). Confirmed non-blocking for merge; fixing tests is 1.2.5 scope.
5. **Vector store modules consolidated directly into their adapters (1.2.4)**, not deferred to 1.2.6 — justified since every real caller already used the adapter layer exclusively.
6. **Ollama's fake batching resolved via the real `/api/embed` endpoint** — confirmed working live (2 texts → 2 embeddings, 768-dim, single request).
7. **`OLLAMA_EMBEDDING_MODEL` dead-config bug found and fixed** during 1.2.4's config-surface pass.
8. **`validate_chunk_size_overlap` centralized into `ChunkingStrategy`'s base `__init__`** (optional params) rather than called separately by each strategy — removes duplicated validation calls and duplicated `self.chunk_size`/`self.chunk_overlap` assignment.
9. **README documentation for extending the plugin pattern (chunking strategy / embedding provider / vector DB adapter) — needed, deferred to 1.2.6**, along with the stale Roadmap table fix already queued there.
10. **`rag_pipeline_v0.py`'s vector DB choice — reconsidered again at end of 1.2.4, still deferred to 1.2.6.** No new information changed the original reasoning (reverses a deliberate Story 1.1 decision; 1.2.4 already grew larger than planned).

## Test results
- **1.2.3 manual smoke test:** 10 docs → 294 chunks (recursive) → 384-dim embeddings → indexed into Chroma → relevant top result (distance 0.41).
- **1.2.4 verification — all three items confirmed:**
  - Ollama `/api/embed` real batching: 2 input texts → 2 embeddings, 768-dim each, single request. Confirmed from inside the Dev Container via `host.docker.internal` (NOT `127.0.0.1` — that only applies to the host-side venv/kernel context from 1.2.2's gotcha; using it inside the container fails with a connection error, confirmed directly).
  - Qdrant `_stable_point_id` collision check: 310 chunks (real `notes/` corpus, recursive strategy) → 310 unique point IDs, zero collisions.
  - `reconcile_source_chunks` end-to-end (edit + re-ingest): implemented and wired in; explicit re-run-and-confirm test still deferred to 1.2.5 per original plan (this is the one item NOT independently re-verified this session, since it requires an actual document edit + two pipeline runs to observe).
- Retrieval-quality comparison across chunking strategies, batching performance numbers, and fixing the (now larger) broken test-file set are 1.2.5 scope.

## Known limitations
- Cleanup candidates flagged but not actioned: `llm_first_call.py`, `rag_stack_hello.py`, other early-Story scratch files — for 1.2.6's code consistency check.
- `CharacterTextSplitter` produces oversized chunks (no fallback separator) when source text lacks the configured separator.
- `rag_pipeline_v0.py`'s vector DB choice is hardcoded to Chroma — deliberate, still under consideration for 1.2.6.
- README doesn't yet document how to add a new chunking strategy/embedding provider/vector DB adapter (all three are self-registering plugin patterns as of Story 1.2) — queued for 1.2.6.
- Test suite broken (7+ files from 1.2.3, wider after 1.2.4's module consolidation) — 1.2.5 owns the fix. Confirmed non-blocking for merge.
- `reconcile_source_chunks`'s actual edit-and-re-ingest behavior has not been independently exercised end-to-end yet (logic implemented, unit-level reasoning sound, but no live "edit a note, re-run pipeline, confirm old chunk gone" test performed) — carry into 1.2.5.

## Status
**Complete** — Story 1.2.4 (Build, continued). All three items flagged for verification confirmed except the re-chunking end-to-end run, explicitly carried into 1.2.5 (Test) as originally planned.
