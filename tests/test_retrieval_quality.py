"""
Regression test for retrieval quality (sub 0.4.5).

Known-answer queries against notes/ content — verifies retrieval keeps
working as expected as the corpus, chunking, or embedding model change.
Requires a live Chroma instance and indexed notes/ content; skipped if
Chroma isn't reachable (e.g. in CI without the service running).

As of 1.2.5: uses a DEDICATED test collection (via ChromaAdapter's
overridable collection_name — see src/vector_store_adapters/chroma.py),
not production capstone_docs. This was implicit in the pre-1.2.3
version of this test and got silently regressed by 1.2.4's
consolidation, which hardcoded the adapter to the production
collection name — restored here.
"""

import pytest

import eai.chunking_strategies  # noqa: F401 — registers chunking strategies
import eai.embedding_providers  # noqa: F401 — registers embedding providers
from eai.chunking import Chunk, get_chunking_strategy
from eai.document_loaders import load_documents
from eai.embeddings import get_embedding_provider_from_config
from eai.vector_store_adapters.chroma import ChromaAdapter

TEST_COLLECTION_NAME = "retrieval_quality_test"

KNOWN_ANSWER_CASES = [
    ("Why do I need extra_hosts host-gateway in docker-compose?", "host.docker.internal"),
    ("Git commands leave files owned by root", "chown"),
    ("Should I create a venv inside the Dev Container?", "redundant"),
    ("What is the difference between supervised and unsupervised learning?", "labeled data"),
    ("Why does RAG exist if we cannot retrain an LLM?", "RAG"),
    ("How does self-attention work in a transformer?", "attention"),
    # Known weak spot — documented limitation, not asserted here:
    # "Why was Chroma chosen over Qdrant?" doesn't reliably hit top-1,
    # see notes/rag-stack-overview.md Gotchas.
]


@pytest.fixture(scope="module")
def indexed_adapter():
    """Index notes/ into a dedicated test collection via ChromaAdapter,
    skip if Chroma unreachable. Returns the connected adapter, not a
    raw collection object — tests call adapter.query() directly."""
    embedder = get_embedding_provider_from_config()
    adapter = ChromaAdapter(embedder, collection_name=TEST_COLLECTION_NAME)

    try:
        adapter.connect()
    except Exception:
        pytest.skip("Chroma not reachable — skipping retrieval quality test")

    strategy = get_chunking_strategy("recursive", chunk_size=500, chunk_overlap=50)
    docs, _ingestion_result = load_documents("notes")
    chunks: list[Chunk] = []
    for doc in docs:
        source_id = doc.metadata.get("source", "unknown")
        chunks.extend(strategy.chunk(doc.content, source_id=source_id))

    adapter.upsert(chunks)
    return adapter


@pytest.mark.parametrize("question,expected_keyword", KNOWN_ANSWER_CASES)
def test_known_answer_retrieval(indexed_adapter, question, expected_keyword):
    results = indexed_adapter.query(question, k=1)
    top_doc = results["documents"][0][0]
    assert expected_keyword.lower() in top_doc.lower(), (
        f"Expected {expected_keyword!r} in top result for {question!r}, got: {top_doc[:150]!r}"
    )
