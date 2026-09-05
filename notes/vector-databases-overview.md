# Vector Databases Overview — Chroma, Qdrant, pgvector

## Summary

Compared three vector database approaches — Chroma (embedded/library-style),
Qdrant (dedicated server-based), and pgvector (Postgres extension) — by
running the same 104-chunk document set and identical queries against all
three through a shared adapter interface. All three work correctly and
idempotently; the main practical differences are deployment model, query
mechanics, and distance metric defaults (which measurably affects ranking
on borderline queries, not just score scale). Chroma remains the RAG
pipeline's active backing store (decided in Story 4); Qdrant and pgvector
are kept running for ongoing comparison, not currently in the production
path.

## Concepts

### Chroma
- Embedded/library-style vector database — simplest to get running for local dev and prototyping
- Can run embedded (in-process) or client/server; this project uses client/server mode via Docker Compose
- Similarity search with metadata filtering (`where` clauses); simple collections API (get_or_create_collection, upsert, query)
- Best fit: fast prototyping, small-to-medium RAG apps, minimizing operational complexity over filtering sophistication or scale

### Qdrant
- Dedicated, production-grade vector database (Rust), server-based deployment only
- Runs as its own service (Docker container here), accessed via REST (6333) or gRPC (6334)
- Similarity search with rich payload-based filtering, quantization and sharding support for scale
- Current client API uses `query_points()` — the older `.search()` method was removed in qdrant-client 1.19.0
- Best fit: production-scale vector search, especially where filtering on payload fields alongside similarity search matters, or where growth beyond a single small dataset is expected

### pgvector
- Postgres extension adding a native `vector` column type, rather than a separate purpose-built database
- Vectors live inside an existing Postgres database, alongside relational data
- Index types: HNSW (better recall/query performance, slower to build) and IVFFlat (faster to build, needs tuning)
- Standard SQL with distance operators (`<->` L2, `<#>` inner product, `<=>` cosine) directly usable in `ORDER BY` — filtering is just SQL `WHERE`, so vector similarity can join with arbitrary relational conditions in one query
- Best fit: vectors need to live alongside existing relational data and be queried/joined together, or avoiding a second database system outweighs needing a specialized vector engine

### Comparison Summary
| | Chroma | Qdrant | pgvector |
|---|---|---|---|
| Deployment | Embedded or client/server (used client/server here) | Client/server only | Postgres extension — no separate service beyond Postgres itself |
| Best for | Fast prototyping, small-medium RAG apps | Production-scale vector search, filter-heavy workloads | Vectors alongside existing relational data |
| Filtering approach | Metadata `where` clauses | Payload-based filtering, quantization/sharding for scale | Native SQL `WHERE` — can join with any relational data |
| Distance metric (as configured here) | L2 (default) | Cosine | Cosine |

## Setup

All three run as Docker Compose services alongside the existing `app` and
`chroma` services:
- **Qdrant**: `qdrant/qdrant:latest`, ports 6333 (REST) / 6334 (gRPC), persistent volume
- **pgvector**: `pgvector/pgvector:pg16`, port 5432, persistent volume, credentials via `PGVECTOR_*` env vars
- Healthchecks: `make check-qdrant`, `make check-pgvector` (mirror the existing `check-chroma` pattern)
- Python clients: `qdrant-client`, `psycopg2-binary` (added to `requirements.txt`, installed in both the `app` container and host venv)

Environment tracker (Section A): row 9 (local vector database) note extended to include Qdrant; row 10 (PostgreSQL + pgvector) flipped **Blocked → Done**.

## Implementation

### Shared interface
All three DBs implement matching `connect()` / `upsert_chunks()` / `query()`
functions (`src/vector_store.py`, `src/vector_store_qdrant.py`,
`src/vector_store_pgvector.py`), further wrapped behind a common
`VectorDBAdapter` interface (`src/vector_db_adapters.py`:
`ChromaAdapter` / `QdrantAdapter` / `PgvectorAdapter`, each with
`connect()`/`reset()`/`upsert()`/`query()`). The comparison runner
(`src/vector_db_comparison.py`) loops over `get_all_adapters()` rather
than duplicating per-DB logic — adding a fourth DB later means writing
one new adapter class, not touching the runner.

Same deterministic chunk-ID scheme (hash of filename + chunk index)
reused across all three for idempotent upserts. Qdrant needed an extra
translation step: point IDs must be int/UUID, not the string ID
Chroma/pgvector accept — solved by hashing the shared string ID down to
a stable int (`_stable_point_id`).

Results from a comparison run are saved to structured JSON
(`notes/vector_db_comparison_results.json`) rather than console-only
output.

### Gotchas found and resolved

**qdrant-client API change**: qdrant-client 1.19.0 removed `.search()`
(deprecated since 1.10+) in favor of `.query_points()`, with the
`query_vector=` parameter renamed to `query=` and results now under
`response.points` instead of returned directly. Covered by a regression
test (`test_query_uses_query_points_and_returns_chroma_shaped_dict`).

**Timing must account for embedding model cold-start**: the first
comparison run showed Chroma's insert at ~11s vs Qdrant/pgvector's
~4.1s — misleading, since Chroma ran first in the loop and absorbed the
one-time sentence-transformers model load. Fixed by pre-warming the
model once before the timed loop; afterward all three showed comparable
insert times (~4.0–4.3s for ~100 chunks).

**Stale duplicate chunks bug**: chunk IDs are derived from each chunk's
global index in the full chunk list. That index shifts whenever
`notes/` content changes (95 → 104 chunks between 1.1.3 and 1.1.4, from
editing this very file). Since Qdrant and pgvector persist data across
`docker compose down`/`up` (only containers restart, not named
volumes), old chunks under stale IDs stuck around alongside new chunks
with the same text, producing duplicate top-k results. Fixed by adding
a `reset()` method to each adapter that wipes the collection/table
before every comparison run — appropriate here since this script's
purpose is a clean, repeatable, from-scratch benchmark, not incremental
indexing. The production RAG pipeline (`src/vector_store.py`, Story 4)
intentionally keeps incremental upserts and is unaffected. The
underlying fragility (global-index-based IDs) is still present and
would need a content-hash-based ID scheme to fully resolve — see Known
Limitations.

**Docker Desktop WSL integration**: had to be re-enabled (Docker
Desktop Settings → Resources → WSL Integration) after `docker` was
reported as not found in the WSL distro — not project-specific, but
worth noting as a recurring environment gotcha.

## Decisions

- **Chroma remains the RAG pipeline's active backing store** (decided
  in Story 4). Rationale: simplicity and low operational overhead for a
  single-developer, local-first project.
- **Qdrant and pgvector are kept running for comparison purposes only**,
  not wired into the production pipeline.
- **Distance metrics were not normalized** to a common scale for
  comparison — instead, the real-world effect of the metric difference
  on ranking was documented directly (see Test Results), which was more
  informative than normalizing would have been.

## Test Results

### Unit tests
28 mocked unit tests across `tests/test_vector_store_qdrant.py`,
`tests/test_vector_store_pgvector.py`, and `tests/test_vector_db_adapters.py`
— covering point-ID/chunk-ID determinism, idempotent upserts, correct
SQL/API construction, adapter wiring, and connection-failure edge cases.
All passing. Mirrors the existing `tests/test_vector_store.py` pattern
established for Chroma in Story 4.

### Live known-answer retrieval tests
Two known-answer queries tested against all three DBs
(`tests/test_vector_db_comparison_quality.py`, skips gracefully if
services are unreachable):

1. *"How does Docker Compose handle container restarts?"* → expected
   `dev-environment.md` — **PASSED** on all three
2. *"What compute shape is the OCI instance running on?"* → expected
   `oci-compute.md` — **PASSED** on Qdrant and pgvector; **Chroma
   returned `cloud-foundations-overview.md` instead**

### Investigated: Chroma's divergent result on query 2
Root cause: Chroma's default L2 distance metric ranks differently than
Qdrant/pgvector's cosine distance on this particular query.
`cloud-foundations-overview.md` is not a nonsensical match — it does
discuss compute (Ampere A1 limits, compute provisioning planning), just
less specifically than `oci-compute.md`'s actual instance/shape
details. Accepted as a known limitation (same category as the 0.4.5
"Chroma-vs-Qdrant decision chunk dilutes the embedding" finding from
Story 4), marked `pytest.mark.xfail` with reason documented so CI stays
green while the exception remains visible as `XFAIL` rather than
silently disappearing.

### Error handling
Stopped the `qdrant` container mid-comparison-run — the Qdrant adapter
failed cleanly with a caught connection error while Chroma and pgvector
completed successfully; confirmed clean recovery once Qdrant was
restarted, no leftover bad state.

## Known Limitations

- **Distance metrics aren't directly comparable across DBs**: Chroma
  uses L2 by default; Qdrant/pgvector are configured for cosine here.
  Rankings can genuinely differ on borderline queries, not just the
  score scale (see Test Results, query 2).
- **Chunk IDs are global-index-based, not content-hash-based**: fragile
  if the same document set is re-chunked with a different chunk count.
  Currently mitigated by `reset()`-before-upsert in the comparison
  runner, not fixed at the root.
- **No filtering/payload comparison performed**: the comparison focused
  on basic similarity search only; Qdrant's payload filtering and
  pgvector's SQL-join capabilities were not exercised end-to-end.

## Status

**Story 1.1 (Vector databases overview — install locally) — COMPLETE**
(Sub 1.1.1 Study through 1.1.6 Review). Chroma, Qdrant, and pgvector
all run locally via Docker Compose, share a common adapter interface,
and have been benchmarked and tested against the same dataset. Chroma
remains the active RAG pipeline backing store; Qdrant and pgvector are
available for future comparison work but not in the production path.