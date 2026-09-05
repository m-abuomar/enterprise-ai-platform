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

## Open questions for Lab/Build
- Should the comparison runner (src/vector_db_comparison.py) be refactored into a shared adapter interface (planned for Sub 1.1.4)?
- Worth normalizing distance scores to a common metric before Test (1.1.5) so cross-DB result quality can be judged fairly, not just ranking order?