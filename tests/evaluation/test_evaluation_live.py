"""Live end-to-end run of the golden set (sub 1.6.5).

Indexes notes/ into a dedicated collection (never capstone_docs) and runs every golden case
through the real answer_question() with real Ollama generation. Slow (minutes), so it is
skipped when Chroma or Ollama is unreachable. The session-wide production guard in
conftest.py separately fails the run if capstone_docs changes.
"""

import pytest

import eai.chunking.strategies  # noqa: F401 — registers chunking strategies
import eai.embeddings.providers  # noqa: F401 — registers embedding providers
import eai.llm.providers  # noqa: F401 — registers LLM providers
from eai.chunking.base import Chunk, get_chunking_strategy
from eai.embeddings.base import get_embedding_provider_from_config
from eai.evaluation.from_config import evaluate
from eai.evaluation.runner import precheck_index
from eai.llm.base import get_llm_provider_from_config
from eai.loaders.base import load_documents
from eai.rag.pipeline import answer_question
from eai.settings import AppConfig
from eai.vector_db.adapters.chroma import ChromaAdapter

pytestmark = pytest.mark.live

TEST_COLLECTION_NAME = "evaluation_live_test"


@pytest.fixture(scope="module")
def live_pipeline():
    """Index notes/ into a dedicated test collection and build a real LLM provider.
    Skips if Chroma or Ollama is unreachable. Returns (adapter, llm_provider, config)."""
    config = AppConfig.load()
    embedder = get_embedding_provider_from_config(config)
    adapter = ChromaAdapter(embedder, collection_name=TEST_COLLECTION_NAME)

    try:
        adapter.connect()
    except Exception:
        pytest.skip("Chroma not reachable — skipping live evaluation test")

    strategy = get_chunking_strategy("recursive", chunk_size=500, chunk_overlap=50)
    docs, ingestion_result = load_documents("notes")
    assert docs, f"No documents loaded from 'notes'.\n{ingestion_result.summary()}"
    chunks: list[Chunk] = []
    for doc in docs:
        source_id = doc.metadata.get("source", "unknown")
        chunks.extend(strategy.chunk(doc.content, source_id=source_id, metadata=doc.metadata))
    assert adapter.collection_name != "capstone_docs"  # never reset production data
    adapter.reset()  # start empty so chunks from older notes cannot accumulate
    adapter.upsert(chunks)

    try:
        llm_provider = get_llm_provider_from_config(config)
        llm_provider.generate("connectivity check")
    except Exception:
        pytest.skip("Ollama not reachable — skipping live evaluation test")

    return adapter, llm_provider, config


def test_golden_set_passes_end_to_end(live_pipeline):
    """Every non-known-failing golden case passes and every known_failing case still fails.
    A failure or an xpass here is a real regression (or a stale known_failing marker)."""
    adapter, llm_provider, config = live_pipeline
    precheck_index(adapter, "connectivity", doc_type=config.retrieval.doc_type)

    report = evaluate(
        config,
        lambda question: answer_question(adapter, llm_provider, question, config=config),
    )

    problems = [
        f"{r.case.id}: {r.status}" + (f" ({r.error})" if r.error else "")
        for r in report.results
        if r.status in ("fail", "error", "xpass")
    ]
    assert report.ok, f"golden-set problems: {problems}; counts={report.counts}"
    assert report.counts["pass"] > 0
