# Vector Databases Overview — Chroma, Qdrant, pgvector

## Chroma
- What it is: An embedded/library-style vector database, simplest to get running for local dev and prototyping
- Storage model: Can run embedded (in-process) or as a client/server setup — this project uses client/server mode via Docker Compose, with the app container connecting over HTTP
- Query features / filtering: Similarity search with metadata filtering (`where` clauses); collections API is simple (get_or_create_collection, upsert, query)
- When I'd choose it: Fast prototyping, small-to-medium RAG apps, when minimizing operational complexity matters more than filtering sophistication or scale

## Qdrant
- What it is: A dedicated, production-grade vector database (written in Rust), designed for server-based deployment
- Storage model: Client/server only — runs as its own service (Docker container here), accessed via REST (6333) or gRPC (6334)
- Query features / filtering: Similarity search with rich payload-based filtering, quantization and sharding support for scale; newer client API uses `query_points()` (the older `.search()` method was removed in qdrant-client 1.19.0)
- When I'd choose it: Production-scale vector search, especially where filtering on payload fields alongside similarity search matters, or where growth beyond a single small dataset is expected

## pgvector
- What it is: A Postgres extension that adds a native `vector` column type, rather than a separate purpose-built vector database
- Storage model: Lives inside an existing Postgres database — vectors sit alongside relational data in the same system; index types available are HNSW (better recall/query performance, slower to build) and IVFFlat (faster to build, needs tuning)
- Query features / filtering: Standard SQL, with distance operators (`<->` L2, `<#>` inner product, `<=>` cosine) directly usable in `ORDER BY` clauses — filtering is just SQL `WHERE`, so it can join vector similarity with arbitrary relational conditions in one query
- When I'd choose it: When vectors need to live alongside existing relational data and be queried/joined together (e.g. per-user or per-tenant filtering tied to relational records), or when avoiding a second database system outweighs needing a specialized vector engine

## Comparison Summary
| | Chroma | Qdrant | pgvector |
|---|---|---|---|
| Deployment | Embedded or client/server (used client/server here) | Client/server only | Postgres extension — no separate service beyond Postgres itself |
| Best for | Fast prototyping, small-medium RAG apps | Production-scale vector search, filter-heavy workloads | Vectors alongside existing relational data |
| Filtering approach | Metadata `where` clauses | Payload-based filtering, quantization/sharding for scale | Native SQL `WHERE` — can join with any relational data |

## Decision (tentative)
- Current pick for this project: Chroma remains the RAG pipeline's active backing store (chosen in Story 4)
- Rationale: Simplicity and low operational overhead for a single-developer, local-first project; Qdrant and pgvector are kept running for comparison purposes only, not currently wired into the production pipeline

## Implementation Notes (from Sub 1.1.3 Build)

### Distance metrics aren't directly comparable across DBs
- Chroma's default distance metric is L2 (Euclidean) — returned distances like 0.41 / 0.92 / 1.02 for the same query
- Qdrant and pgvector were both configured for cosine distance — returned 0.20 / 0.46 / 0.51 for the identical query/chunks
- Ranking order matched across all three; absolute distance values did not
- Takeaway: any cross-DB comparison must either normalize to the same metric or compare rankings only, not raw scores

### Timing must account for embedding model cold-start
- First run without pre-warming: Chroma's insert time showed ~11s vs Qdrant/pgvector's ~4.1s — misleading, since Chroma ran first in the loop and absorbed the one-time sentence-transformers model load
- Fixed by pre-warming the model once before the timed comparison loop
- After the fix: all three showed comparable insert times (~4.0–4.3s for 95 chunks)

### qdrant-client API gotcha
- qdrant-client 1.19.0 has removed `.search()` (deprecated since 1.10+)
- Replaced with `.query_points()`; also renamed the `query_vector=` parameter to `query=`
- Response shape changed too — results are under `response.points`, not returned directly

### Consistent interface achieved
- All three DBs implemented with matching connect()/upsert_chunks()/query() functions (src/vector_store.py, src/vector_store_qdrant.py, src/vector_store_pgvector.py)
- Same deterministic chunk-ID scheme (hash of filename + chunk index) reused across all three for idempotent upserts
- Qdrant needed an extra translation step: point IDs must be int/UUID, not the string ID Chroma/pgvector accept — solved by hashing the shared string ID down to a stable int

## Implementation Notes (from Sub 1.1.4 Build, continued)

### Comparison runner refactored behind a shared adapter interface
- src/vector_db_adapters.py introduces a VectorDBAdapter base class with connect()/reset()/upsert()/query(), implemented by ChromaAdapter/QdrantAdapter/PgvectorAdapter
- src/vector_db_comparison.py now loops over get_all_adapters() instead of three near-duplicate functions — adding a fourth DB later means writing one new adapter class, not touching the runner
- Results saved to structured JSON (notes/vector_db_comparison_results.json) rather than console-only output

### Stale duplicate chunks bug (found + fixed)
- Chunk IDs are derived from each chunk's global index in the full chunk list (see 1.1.3 notes) — this index shifts whenever notes/ content changes (95 chunks in 1.1.3, grew to 104 by 1.1.4 after editing this very file)
- Qdrant and pgvector both persist data across `docker compose down`/`up` (only the containers restart, not the named volumes) — Chroma does too, but the bug didn't surface there in testing
- Net effect: after editing notes/ content, old chunks (under their old global-index IDs) stuck around alongside new chunks that happened to contain the same text, producing duplicate top-k results
- Fixed by adding a reset() method to each adapter that wipes the collection/table before every comparison run — appropriate here since this script's purpose is a clean, repeatable, from-scratch benchmark, not incremental indexing
- Note: the production RAG pipeline (src/vector_store.py, Story 4) intentionally keeps incremental upserts — this bug and fix are scoped to the comparison script only
- Underlying fragility (global-index-based IDs) is still present and would need a content-hash-based ID scheme to fully resolve — logged as an open question below

### Error handling verified
- Stopped the qdrant container mid-comparison-run — Qdrant adapter failed cleanly with a caught connection error, Chroma and pgvector still completed successfully
- Confirmed clean recovery once Qdrant was restarted, no leftover bad state

## Test Results (from Sub 1.1.5)

### Known-answer retrieval test set
Two known-answer queries tested against all three DBs (tests/test_vector_db_comparison_quality.py):
1. "How does Docker Compose handle container restarts?" → expected dev-environment.md — **PASSED** on all three
2. "What compute shape is the OCI instance running on?" → expected oci-compute.md — **PASSED** on Qdrant and pgvector; **Chroma returned cloud-foundations-overview.md instead**

### Investigated: Chroma's divergent result on query 2 (accepted, not fixed)
- Root cause: Chroma's default L2 distance metric ranks differently than Qdrant/pgvector's cosine distance on this particular query
- Confirmed cloud-foundations-overview.md is not a wrong/nonsensical match — it does discuss compute (Ampere A1 limits, compute provisioning planning), just less specifically than oci-compute.md's actual instance/shape details
- Accepted as a known limitation rather than fixed — same category as the 0.4.5 "Chroma-vs-Qdrant decision chunk dilutes the embedding" finding from Story 4
- Marked with pytest.mark.xfail (not skip) so CI stays green while the exception remains visible in test output as XFAIL rather than silently disappearing
- Takeaway for the overall comparison: distance metric choice measurably affects top-1 ranking on borderline/ambiguous queries, not just the raw score scale documented earlier

### Update (1.3.4) — briefly resolved, xfail marker removed (see 1.3.5 update below — reopened)
- Migrating `.md` ingestion from raw-text `TextLoader` to the
  `MarkdownLoader` plugin (Story 1.3.4, part of the multi-format
  document loader architecture) changed how `oci-compute.md`'s content
  gets extracted and chunked — structural markdown syntax is parsed
  and stripped by `unstructured` rather than passed through as literal
  text.
- This shifted chunk boundaries enough that Chroma's L2-ranked query 2
  ("What compute shape is the OCI instance running on?") now correctly
  returned `oci-compute.md` as the top-1 result, matching Qdrant and
  pgvector.
- Confirmed consistently across 4+ repeated live test runs at the time —
  not a one-off or a flake, by the evidence available then.
- `pytest.mark.xfail` removed from `tests/test_vector_db_comparison_quality.py`'s
  `"oci-compute-shape"` case at that point — treated as a normal passing
  assertion for all three DBs, no longer a documented known limitation.
- **This did not hold** — see "Update (1.3.5)" immediately below. Original
  finding (Sub 1.1.5, above) and this 1.3.4 update are both left as-is
  for historical accuracy — each was a genuine, correctly-diagnosed
  finding at the time it was made.

### Update (1.3.5) — reopened: a different, harder version of the same problem
The 1.3.4 resolution above held for several verified runs, but broke
again once `notes/rag-v1-ingestion-overview.md` (part of the same
`notes/` corpus this test indexes) grew extensive content *about* this
very limitation — see `oci-compute.md` and
`notes/rag-v1-retrieval-generation-overview.md`'s 1.4.2 Decisions for
the specific facts involved and the full resolve/reopen history. That
documentation now out-ranks `oci-compute.md` for the query under
Chroma's L2 metric.

This is a **different mechanism** from the original 1.1.5 finding
(distance-metric choice affecting borderline rankings) — it's **corpus
self-reference pollution**: writing detailed notes about a retrieval
limitation, inside the same corpus being retrieved from, can make the
notes themselves become the top match for the query they describe. A
realistic, recurring risk for any RAG system whose own documentation
lives inside its indexed corpus — not fixed, `xfail` marker restored
with an updated reason. Worth a real design decision later (exclude
meta/process docs from the indexed corpus?) rather than a quick fix now.

**Current status (as of 1.3.5)**: `xfail`, reason updated to describe
the corpus-self-reference mechanism rather than the original
distance-metric one. Two possible future outcomes worth watching for:
this could resolve again on its own as the corpus keeps changing (as it
did briefly in 1.3.4), or it could recur indefinitely as long as this
kind of meta-documentation keeps living inside `notes/`. Either way,
don't treat a future pass as permanently resolved without re-checking
for the same self-reference dynamic.

### Unit test coverage
- tests/test_vector_store_qdrant.py, tests/test_vector_store_pgvector.py: direct mocked tests of connect/upsert/query logic for each DB (point-ID/chunk-ID determinism, idempotency, correct SQL/API usage) — mirrors the existing tests/test_vector_store.py pattern for Chroma
- tests/test_vector_db_adapters.py: tests the shared adapter wiring (connect/reset/upsert/query delegate correctly to each underlying module), plus connection-failure edge cases
- All 28 unit tests + 1 live known-answer test passing, 1 live known-answer test xfailed (documented above) — see the 1.3.4/1.3.5 updates above for this case's subsequent resolve/reopen history

## Open questions for Lab/Build
- ~~Should the comparison runner be refactored into a shared adapter interface?~~ Done in 1.1.4 (src/vector_db_adapters.py)
- ~~Should chunk IDs move from global-index-based to content-hash-based (e.g. hash of source + page_content) to avoid the stale-duplicate issue more fundamentally, rather than relying on reset() to paper over it?~~ Done in 1.2.3 (content-hash chunk IDs, see notes/embeddings-chunking-overview.md)
- ~~Worth normalizing distance scores to a common metric before Test (1.1.5) so cross-DB result quality can be judged fairly, not just ranking order?~~ Not normalized — instead documented the metric difference's real-world effect on ranking (see Test Results above), which was arguably more informative than normalizing would have been
- **New (1.3.5)**: should process/meta documentation (progress logs, notes files that describe the RAG pipeline's own known limitations) be excluded from whatever corpus gets indexed for retrieval-quality testing or production use? The `oci-compute-shape` resolve→reopen cycle is direct evidence this isn't just theoretical. Not decided — flagged for a later Story.