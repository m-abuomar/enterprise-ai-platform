"""
Regression test for retrieval quality (sub 0.4.5).

Known-answer queries against notes/ content — verifies retrieval keeps
working as expected as the corpus, chunking, or embedding model change.
Requires a live Chroma instance and indexed notes/ content; skipped if
Chroma isn't reachable (e.g. in CI without the service running).
"""

import pytest

from src.document_loader import chunk_documents, load_documents
from src.vector_store import get_client, get_or_create_collection, query, upsert_chunks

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
def indexed_collection():
    """Index notes/ into a dedicated test collection, skip if Chroma unreachable."""
    try:
        client = get_client()
        collection = get_or_create_collection(client, name="retrieval_quality_test")
    except Exception:
        pytest.skip("Chroma not reachable — skipping retrieval quality test")

    docs = load_documents("notes")
    chunks = chunk_documents(docs)
    upsert_chunks(collection, chunks)
    return collection


@pytest.mark.parametrize("question,expected_keyword", KNOWN_ANSWER_CASES)
def test_known_answer_retrieval(indexed_collection, question, expected_keyword):
    results = query(indexed_collection, question, k=1)
    top_doc = results["documents"][0][0]
    assert expected_keyword.lower() in top_doc.lower(), (
        f"Expected {expected_keyword!r} in top result for {question!r}, got: {top_doc[:150]!r}"
    )
