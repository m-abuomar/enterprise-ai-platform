"""
Sub 1.1.5 — Live known-answer retrieval quality tests across all three
vector DBs, extending the approach from tests/retrieval/test_retrieval_quality.py
(0.4.5). Skips gracefully if any DB is unreachable, so this doesn't break
CI or a machine without Docker running.

As of 1.2.5: uses eai.chunking.base/eai.embeddings.base instead of the removed
document_loader.chunk_documents(), and get_all_adapters() now requires
an explicit embedder (dimension varies by provider).

As of 1.3.4: the "oci-compute-shape" case's xfail marker (Chroma's L2
distance previously ranking cloud-foundations-overview.md above
oci-compute.md — documented in notes/vector-databases-overview.md)
was removed. Migrating .md ingestion from raw-text TextLoader to the
MarkdownLoader plugin (1.3.4 Decision 1, see
notes/rag-v1-ingestion-overview.md) changed chunk boundaries enough to
flip this query to the correct top-1 result under Chroma too —
confirmed consistently across 4+ repeated live runs, not a flake. This
is now a normal passing assertion for all three DBs.

As of 1.5.5: reopened again — resolved. The IndexError investigated
during Story 1.5 testing turned out to be unrelated to ranking: this
test file was missing an `eai.loaders.formats` import, so `load_documents()`
silently returned 0 documents when run standalone (same bug class as
1.4.5's test_document_loader.py gap — it only ever worked via
full-suite import-order side effects). Fixed by adding the missing
import. Once fixed, the oci-compute-shape query passed consistently
across 4 repeated runs with --runxfail, so the xfail is removed. Given
this metric's history (resolved 1.3.4, reopened 1.3.5), don't be
surprised if corpus growth reopens it again later — the underlying
self-reference risk is structural, not actually eliminated.

NOTE: as of 1.6.2 this test uses DEDICATED test collections/tables
(comparison_quality_test) in every DB. Before that it reset and reused each
DB's PRODUCTION collection/table (the original 1.1.5 design), which left the
production Chroma collection without its chunks' doc_type metadata after every
full `make test` run.
"""

import pytest

import eai.chunking.strategies  # noqa: F401 — registers chunking strategies
import eai.embeddings.providers  # noqa: F401 — registers embedding providers
import eai.loaders.formats  # noqa: F401 — registers document loader plugins via @register_loader
import eai.vector_db.adapters  # noqa: F401 — registers vector DB adapters
from eai.chunking.base import Chunk, get_chunking_strategy
from eai.embeddings.base import get_embedding_provider_from_config
from eai.loaders.base import load_documents
from eai.settings import AppConfig
from eai.vector_db.adapters.chroma import ChromaAdapter
from eai.vector_db.adapters.pgvector import PgvectorAdapter
from eai.vector_db.adapters.qdrant import QdrantAdapter

KNOWN_ANSWER_QUERIES = [
    pytest.param(
        "How does Docker Compose handle container restarts?",
        "dev-environment.md",
        id="docker-compose-restarts",
    ),
    pytest.param(
        "What compute shape is the OCI instance running on?",
        "oci-compute.md",
        id="oci-compute-shape",
    ),
]


def _build_chunks() -> list[Chunk]:
    strategy = get_chunking_strategy("recursive", chunk_size=500, chunk_overlap=50)
    documents, _ingestion_result = load_documents("notes/")
    chunks: list[Chunk] = []
    for doc in documents:
        source_id = doc.metadata.get("source", "unknown")
        chunks.extend(strategy.chunk(doc.content, source_id=source_id))
    return chunks


TEST_COLLECTION_NAME = "comparison_quality_test"
TEST_TABLE_NAME = "comparison_quality_test"


def _test_adapters(embedder):
    """One adapter per DB, each pointed at a dedicated test collection/table."""
    return [
        ChromaAdapter(embedder, collection_name=TEST_COLLECTION_NAME),
        QdrantAdapter(embedder, collection_name=TEST_COLLECTION_NAME),
        PgvectorAdapter(embedder, table_name=TEST_TABLE_NAME),
    ]


def _adapters_reachable():
    try:
        embedder = get_embedding_provider_from_config(AppConfig.load())
        for adapter in _test_adapters(embedder):
            adapter.connect()
        return True
    except Exception:
        return False


pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not _adapters_reachable(), reason="Vector DB services not reachable"),
]


@pytest.fixture(scope="module")
def indexed_adapters():
    chunks = _build_chunks()
    embedder = get_embedding_provider_from_config(AppConfig.load())

    adapters = _test_adapters(embedder)
    for adapter in adapters:
        adapter.connect()
        adapter.reset()
        adapter.upsert(chunks)
    return adapters


@pytest.mark.parametrize("query_text,expected_source_fragment", KNOWN_ANSWER_QUERIES)
def test_top_result_matches_expected_source(indexed_adapters, query_text, expected_source_fragment):
    for adapter in indexed_adapters:
        result = adapter.query(query_text, k=1)
        top_source = result["metadatas"][0][0].get("source", "")
        assert expected_source_fragment in top_source, (
            f"{adapter.name} failed known-answer query {query_text!r}: "
            f"expected source containing {expected_source_fragment!r}, got {top_source!r}"
        )
