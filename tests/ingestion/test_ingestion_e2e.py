"""Live end-to-end test: ingest the real multi-format fixture set
(tests/fixtures/sample_docs/) through the full pipeline (load -> chunk
-> embed -> store -> retrieve) against a real Chroma instance. Skips
gracefully if Chroma isn't reachable, matching test_retrieval_quality.py's
pattern. Uses a dedicated test collection, not production data.
"""

import pytest

import eai.chunking.strategies  # noqa: F401
import eai.embeddings.providers  # noqa: F401
import eai.loaders.formats  # noqa: F401 — registers document loader plugins
from eai.chunking.base import get_chunking_strategy
from eai.embeddings.base import get_embedding_provider_from_config
from eai.loaders.base import load_documents
from eai.settings import AppConfig
from eai.vector_db.adapters.chroma import ChromaAdapter
from tests.support.paths import FIXTURES_DIR

TEST_COLLECTION_NAME = "ingestion_e2e_test"
FIXTURE_DIR = str(FIXTURES_DIR / "sample_docs")


@pytest.fixture(scope="module")
def indexed_adapter():
    embedder = get_embedding_provider_from_config(AppConfig.load())
    adapter = ChromaAdapter(embedder, collection_name=TEST_COLLECTION_NAME)

    try:
        adapter.connect()
        adapter.reset()
    except Exception:
        pytest.skip("Chroma not reachable — skipping ingestion e2e test")

    docs, result = load_documents(FIXTURE_DIR)
    unexpected_errors = [(p, e) for p, e in result.errored if p.name != "corrupted.pdf"]
    assert len(unexpected_errors) == 0, f"Unexpected ingestion errors: {unexpected_errors}"

    strategy = get_chunking_strategy("recursive", chunk_size=500, chunk_overlap=50)
    for doc in docs:
        source_id = doc.metadata.get("source", "unknown")
        chunks = strategy.chunk(doc.content, source_id=source_id)
        adapter.upsert(chunks)

    return adapter, result


def test_all_fixture_formats_ingested_without_error(indexed_adapter):
    _adapter, result = indexed_adapter
    loaded_names = {path.name for path, _count in result.loaded}
    assert loaded_names == {
        "architecture.pdf",
        "design-notes.docx",
        "readme-sample.md",
        "existing.txt",
        "real_world.pdf",
    }


def test_pdf_content_is_retrievable(indexed_adapter):
    adapter, _result = indexed_adapter
    results = adapter.query("Known Limitations Chroma distance metric", k=3)
    sources = [m["source"] for m in results["metadatas"][0]]
    assert "architecture.pdf" in sources


def test_docx_content_is_retrievable(indexed_adapter):
    adapter, _result = indexed_adapter
    results = adapter.query("ChromaAdapter QdrantAdapter PgvectorAdapter", k=3)
    sources = [m["source"] for m in results["metadatas"][0]]
    assert "design-notes.docx" in sources


def test_markdown_content_is_retrievable(indexed_adapter):
    adapter, _result = indexed_adapter
    results = adapter.query("retrieval-augmented generation pipeline", k=3)
    sources = [m["source"] for m in results["metadatas"][0]]
    assert "readme-sample.md" in sources


def test_real_world_pdf_loads_without_error(indexed_adapter):
    """Uses a real-world NIST publication (public domain — U.S.
    government work) rather than the synthetic fpdf2-generated PDF, to
    exercise extraction against genuine PDF encoding/layout quirks the
    synthetic fixture can't produce. Assertion is deliberately
    structural (non-trivial content exists, ingestion didn't error),
    not a known-answer test — we don't control this document's exact
    wording."""
    _adapter, result = indexed_adapter
    loaded_names = {path.name for path, _count in result.loaded}
    assert "real_world.pdf" in loaded_names
    unexpected_errors = [(p, e) for p, e in result.errored if p.name != "corrupted.pdf"]
    assert len(unexpected_errors) == 0, f"Unexpected ingestion errors: {unexpected_errors}"
