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

## Setup

**Environment (1.2.2):**
- `nomic-embed-text` pulled via Ollama (274 MB), confirmed live via `/api/embeddings`, 768-dim (confirmed both via raw API response and Ollama's `/api/tags` metadata)
- Added to venv + `requirements.txt`: `langchain-text-splitters==1.1.2`, `tiktoken==0.13.0`, `ollama==0.6.2`
- `notebooks/02_embeddings_chunking_exploration.ipynb` — compared Character (21 chunks, hit a "chunk longer than specified" warning), Recursive (22 chunks, no warnings), Token (16 chunks) on real content; all 22 recursive chunks embedded successfully at 768 dims

**Gotcha — Jupyter kernel couldn't resolve `localhost` for Ollama:**
```
Jupyter kernel (VS Code) couldn't resolve `localhost` for Ollama's API,
even though `curl http://localhost:11434` worked fine from the terminal
and the kernel confirmed the correct .venv interpreter. Fix: use
`ollama.Client(host="http://127.0.0.1:11434")` explicitly instead of
the default client. Scoped to running outside the Dev Container (plain
venv on host) — inside the container, OLLAMA_HOST=host.docker.internal
resolves correctly as normal.
```

## Implementation (1.2.3)

**Chunking (`src/chunking.py` + `src/chunking_strategies/`):**
- `Chunk` dataclass (frozen/immutable): `id`, `text`, `source_id`, `chunk_index`, `metadata`
- `make_chunk_id(source_id, text)` — SHA-256 hash of `source_id:text`, truncated to 16 hex chars. Same content → same ID (idempotent re-ingestion); changed content → different ID. Replaces the old `{filename_hash}_{chunk_index}` scheme from Story 1.1.4, fixing the stale-duplicate-chunk issue at the root.
- `ChunkingStrategy` abstract base — subclasses implement `.split(text) -> list[str]` only; `.chunk()` (ID/metadata assembly) is implemented once in the base class, shared by all strategies.
- Self-registering strategy pattern via `@register_strategy("name")` decorator + `get_chunking_strategy(name, **kwargs)` factory — adding a new strategy means adding one new file + one import line in `chunking_strategies/__init__.py`, never editing `chunking.py`.
- Two strategies implemented: `recursive` (default — `RecursiveCharacterTextSplitter`) and `token` (`TokenTextSplitter`).

**Embeddings (`src/embeddings.py` + `src/embedding_providers/`):**
- `EmbeddingProvider` abstract base — `dimension` (abstract property) and `embed(texts) -> list[list[float]]` (abstract method); `embed_one()` convenience wrapper provided.
- Same self-registering pattern as chunking: `@register_provider("name")` + `get_embedding_provider(name, **kwargs)`.
- Two providers: `sentence_transformers` (production default, `all-MiniLM-L6-v2`, 384-dim, explicit instance attribute — no lazy module-level global, retiring `document_loader.py`'s old `get_embedding_model()` pattern) and `ollama` (`nomic-embed-text`, 768-dim, explicit `ollama.Client(host=...)`, host resolved from `OLLAMA_HOST` config — comparison/experimentation only).
- **Known limitation, not fixed here:** Ollama's `/api/embeddings` has no native batch endpoint — `OllamaEmbeddings.embed()` loops one call per text under the same batched-looking interface `sentence_transformers` genuinely batches via. Documented honestly rather than claimed as true batching; revisit in 1.2.4.

**Vector DB adapters (`src/vector_db_adapters.py` + `src/vector_store_adapters/`):**
- Same self-registering registry pattern extended to the vector DB layer (previously hardcoded in a list) — `@register_adapter("name")`, `get_all_adapters(embedder)`, `get_adapter(name, embedder)`.
- `VectorDBAdapter.__init__` now takes `embedder: EmbeddingProvider` explicitly — needed since `embedder.dimension` varies by provider (384 vs 768), no longer a fixed constant.
- `vector_store.py`/`vector_store_qdrant.py`/`vector_store_pgvector.py` all rewired: `get_embedding_model()` calls replaced with an explicit `embedder` parameter on `upsert_chunks()`/`query()`; old `_chunk_id()` replaced by `Chunk.id`.
- Qdrant's `get_or_create_collection()` now sizes `VectorParams(size=embedder.dimension)` from the embedder, not a hardcoded 384.
- **pgvector-specific constraint documented:** Postgres's `vector(N)` column type is fixed at table-creation time — unlike Qdrant, switching embedding providers against an *existing* table isn't just a differently-sized upsert, it's a hard dimension-mismatch error. `reset()`'s `DROP TABLE` is required, not optional, when switching providers.

**Reset tooling (`src/reset_vector_db.py`, new):**
- Generic CLI reusing each adapter's existing `.reset()` — `python -m src.reset_vector_db --db {chroma|qdrant|pgvector|all}`. Avoided duplicating a `--reset` flag into three separate `__main__` blocks (an earlier draft of this did exactly that in `vector_store.py`, removed once this existed).

**Pipeline wiring:**
- `document_loader.py` trimmed to just `load_documents()` — chunking/embedding logic fully superseded.
- `vector_db_comparison.py` updated to use the new chunking/embeddings modules; results JSON now includes a `_meta` block recording which chunking strategy + embedding provider (+ dimension) produced the run, since both are config-selectable now (weren't in Story 1.1).
- `rag_pipeline_v0.py` updated to use `ChromaAdapter` (via `src.vector_store_adapters.chroma`) instead of calling `vector_store.py`'s functions directly — consistent with the adapter interface. **Deliberately still hardcoded to Chroma**, not config-selectable: Story 1.1 decided Chroma is the production backing store, Qdrant/pgvector are comparison-only. Making the pipeline's DB choice itself config-selectable (`VECTOR_DB=...` via `get_adapter()`) was considered and explicitly deferred — candidate for 1.2.6, not done as a side effect of this cleanup.

## Decisions

1. **Dimensionality mismatch (flagged in 1.2.2) — resolved as Option (c): support both providers, config-selectable, `sentence_transformers` stays default.** Avoids forced re-index with no proven quality gain; `nomic-embed-text` stays available for 1.2.5's retrieval-quality comparison "for free."
2. **Chroma volume wiped via `docker volume rm enterprise-ai-platform_chroma-data`** to migrate off the old index-based chunk-ID scheme, rather than the (also-built, since removed) `vector_store.py --reset` flag — Docker access needed re-enabling via WSL integration anyway, so the volume route was equally convenient in the moment. Confirmed empty (count=0) post-recreation via a container-side check; host-side venv checks need `CHROMA_HOST=localhost`/`CHROMA_PORT=8001` override since `chroma` only resolves on Docker's internal network.
3. **`src/`, `vector_store_adapters/` file layout, and a possible `src/capstone/` package rename were all considered and explicitly deferred to 1.2.6** (or later) — general tidiness, not blocking 1.2.3, and better done as one deliberate pass with full visibility rather than piecemeal mid-Build.
4. **Test suite left broken on purpose.** Confirmed via repo-wide grep: `rag_pipeline_v0.py` (now fixed) plus six test files (`test_document_loader.py`, `test_vector_store.py`, `test_vector_store_qdrant.py`, `test_vector_store_pgvector.py`, `test_vector_db_comparison_quality.py`, `test_retrieval_quality.py`) reference now-removed functions (`chunk_documents`, `get_embedding_model`, `_chunk_id`). Updating them is explicitly 1.2.5 (Test) scope — CI will show red in the interim; this is a known, deliberate state, not an oversight.
5. **CI confirmed red as expected** (`build-and-smoke-test` on PR #72) — **and surfaced one file not caught by the earlier grep**: `tests/test_vector_db_adapters.py` imports `ChromaAdapter`/`QdrantAdapter`/`PgvectorAdapter` directly from `src.vector_db_adapters`, which no longer exports them (moved to `src/vector_store_adapters/` during this sub-task's registry refactor — missed by the grep since it doesn't reference `get_embedding_model`/`chunk_documents`/`_chunk_id`). Same 1.2.5 fix scope, just an addition to the known list. Confirmed `build-and-smoke-test` is **not a required/blocking status check** on `main`, so the PR can merge with this red state as planned.

## Test results
<!-- 1.2.5: retrieval-quality comparison, batching performance numbers -->
_TBD — filled in during 1.2.5 (Test). Manual end-to-end smoke test passed: 10 docs → 294 chunks (recursive) → 384-dim embeddings → indexed into Chroma → query "How does Docker Compose handle container restarts?" returned a clearly relevant top result (distance 0.41)._

## Known limitations
- Ollama's embedding provider loops one call per text (no native batch endpoint as of the version tested) — genuine batching is sentence_transformers-only for now. Revisit in 1.2.4.
- Re-chunking on document edit (old chunks becoming orphaned when content changes) is not yet handled — deferred to 1.2.4 per the original plan.
- Cleanup candidates flagged but not actioned: whether `llm_first_call.py`, `rag_stack_hello.py`, and other early-Story scratch files are still needed — for 1.2.6's code consistency check.
- `CharacterTextSplitter` produces oversized chunks (no fallback separator) when source text lacks the configured separator — informs preferring `RecursiveCharacterTextSplitter` as default.
- `rag_pipeline_v0.py`'s vector DB choice is hardcoded to Chroma (via `ChromaAdapter`), not config-selectable like chunking/embedding — deliberate, candidate for 1.2.6.
- Test suite currently broken (see Decisions #4, #5) — 7 files total (6 from the original grep + `test_vector_db_adapters.py`, found via actual CI run). Production code is unaffected. 1.2.5 owns the fix. Confirmed non-blocking for merge.

## Status
**In Progress** — Story 1.2.3 (Build) complete, starting 1.2.4