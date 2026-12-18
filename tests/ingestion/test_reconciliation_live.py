"""
Live integration test for re-chunking on document edit (1.2.4's
reconcile_source_chunks), explicitly carried forward as unverified
end-to-end until this sub-task. The unit tests in
test_vector_db.py already confirm reconcile_source_chunks'
logic against mocked adapters — this test confirms the real thing
actually works against a live Chroma instance, with a real deleted
chunk and a real replacement.

Uses a dedicated test collection (not production capstone_docs), same
pattern as test_retrieval_quality.py — skips gracefully if Chroma is
unreachable (e.g. running from host venv rather than the Dev Container,
or CI without the service running).
"""

import pytest

import eai.chunking.strategies  # noqa: F401 — registers chunking strategies
import eai.embeddings.providers  # noqa: F401 — registers embedding providers
from eai.chunking.base import get_chunking_strategy
from eai.embeddings.base import get_embedding_provider_from_config
from eai.settings import AppConfig
from eai.vector_db.adapters.chroma import ChromaAdapter
from eai.vector_db.base import reconcile_source_chunks

TEST_COLLECTION_NAME = "reconciliation_live_test"
SOURCE_ID = "reconciliation_test_doc.md"


@pytest.fixture
def adapter():
    """Fresh, reset test collection for each test — reset() rather
    than relying on prior state, so this test is repeatable and
    doesn't depend on what a previous run left behind."""
    embedder = get_embedding_provider_from_config(AppConfig.load())
    adapter = ChromaAdapter(embedder, collection_name=TEST_COLLECTION_NAME)

    try:
        adapter.connect()
        adapter.reset()
    except Exception:
        pytest.skip("Chroma not reachable — skipping live reconciliation test")

    return adapter


def test_editing_a_document_removes_orphaned_chunks(adapter):
    strategy = get_chunking_strategy("recursive", chunk_size=100, chunk_overlap=20)

    # Original content — index it.
    original_text = "A" * 80 + "\n\n" + "B" * 80
    original_chunks = strategy.chunk(original_text, source_id=SOURCE_ID)
    result_1 = reconcile_source_chunks(adapter, SOURCE_ID, original_chunks)

    assert result_1["upserted"] == len(original_chunks)
    assert result_1["deleted"] == 0  # nothing existed before this

    ids_after_first_ingest = adapter.get_ids_for_source(SOURCE_ID)
    assert ids_after_first_ingest == {c.id for c in original_chunks}

    # Edit the document — change the second paragraph's content, so
    # its chunk's content hash (and therefore its ID) changes, while
    # the first paragraph is untouched.
    edited_text = "A" * 80 + "\n\n" + "C" * 80
    edited_chunks = strategy.chunk(edited_text, source_id=SOURCE_ID)
    result_2 = reconcile_source_chunks(adapter, SOURCE_ID, edited_chunks)

    # The unchanged "A"*80 chunk's ID should be identical across both
    # runs (content-hash stability) — only the edited chunk's ID differs.
    unchanged_ids = {c.id for c in original_chunks} & {c.id for c in edited_chunks}
    assert len(unchanged_ids) >= 1, "expected at least one chunk ID to survive the edit unchanged"

    assert result_2["deleted"] >= 1, (
        "expected the old edited-paragraph chunk to be deleted, not orphaned"
    )

    ids_after_edit = adapter.get_ids_for_source(SOURCE_ID)
    assert ids_after_edit == {c.id for c in edited_chunks}, (
        "collection should contain EXACTLY the new chunk set after reconciliation — "
        "no leftover chunks from the pre-edit version"
    )


def test_reingesting_unchanged_document_is_a_pure_noop(adapter):
    """Re-running reconciliation on identical content should delete
    nothing and produce the same chunk IDs — confirms idempotency
    holds in practice, not just in the make_chunk_id unit tests."""
    strategy = get_chunking_strategy("recursive", chunk_size=100, chunk_overlap=20)
    text = "Some stable content that never changes between runs."

    chunks = strategy.chunk(text, source_id=SOURCE_ID)
    reconcile_source_chunks(adapter, SOURCE_ID, chunks)
    ids_first_run = adapter.get_ids_for_source(SOURCE_ID)

    result_2 = reconcile_source_chunks(adapter, SOURCE_ID, chunks)
    ids_second_run = adapter.get_ids_for_source(SOURCE_ID)

    assert result_2["deleted"] == 0
    assert ids_first_run == ids_second_run
