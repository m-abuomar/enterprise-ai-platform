"""
Live end-to-end generation-quality regression tests (sub 1.4.5).

Extends tests/retrieval/test_retrieval_quality.py's known-answer approach one
level further: retrieves via a real Chroma instance AND generates a
real answer via Ollama, asserting on the generated answer's content —
not just which chunk was retrieved. Requires a live Chroma instance
and a live Ollama instance with llama3.2 pulled; skipped if either
isn't reachable.
"""

import pytest

import eai.chunking.strategies  # noqa: F401 — registers chunking strategies
import eai.embeddings.providers  # noqa: F401 — registers embedding providers
import eai.llm.providers  # noqa: F401 — registers LLM providers
from eai.chunking.base import Chunk, get_chunking_strategy
from eai.embeddings.base import get_embedding_provider_from_config
from eai.llm.base import get_llm_provider_from_config
from eai.loaders.base import load_documents
from eai.rag_pipeline import answer_question
from eai.settings import AppConfig
from eai.vector_db.adapters.chroma import ChromaAdapter

pytestmark = pytest.mark.live

TEST_COLLECTION_NAME = "generation_quality_test"

KNOWN_ANSWER_GENERATION_CASES = [
    ("Why do I need extra_hosts host-gateway in docker-compose?", "host.docker.internal", {}),
    ("What is the difference between supervised and unsupervised learning?", "labeled data", {}),
    pytest.param(
        "What compute shape did we provision for the OCI instance?",
        "E2.1.Micro",
        {"mode": "vector", "use_reranker": False},
        marks=pytest.mark.xfail(
            reason=(
                "Retrieval is correct at k=5/doc_type=primary (oci-compute.md's "
                "decision chunk is reliably present) but llama3.2 answers "
                "VM.Standard.A1.Flex (the 'shapes considered' chunk) instead — "
                "the correct chunk ranks last by embedding distance among "
                "retrieved chunks, and llama3.2 shows primacy bias toward "
                "earlier context regardless of correctness. Confirmed via both "
                "notebooks/04_retrieval_generation_eval.ipynb and the live "
                "make rag-query CLI. Tried and failed: temperature=0, explicit "
                "'considered vs actual' prompt instruction. FIXED via reranking "
                "(1.5.4); this xfail pins mode=vector, use_reranker=False to "
                "document the unassisted weakness. See "
                "notes/rag-v1-retrieval-generation-overview.md, "
                "1.4.4 Known Limitations. NOTE: distinct from the "
                "oci-compute-shape-e2-micro xfail in test_retrieval_quality.py "
                "— that one is a retrieval-ranking issue at k=1 with no "
                "doc_type filtering; this one is a generation-reliability "
                "issue that appears even with correct retrieval."
            ),
        ),
        id="oci-compute-shape-generation-primacy-bias",
    ),
]


@pytest.fixture(scope="module")
def generation_pipeline():
    """Index notes/ into a dedicated test collection (with doc_type
    metadata) and build a real LLM provider, skip if Chroma or Ollama
    unreachable. Returns (adapter, llm_provider, config)."""
    config = AppConfig.load()
    embedder = get_embedding_provider_from_config(config)
    adapter = ChromaAdapter(embedder, collection_name=TEST_COLLECTION_NAME)

    try:
        adapter.connect()
    except Exception:
        pytest.skip("Chroma not reachable — skipping generation quality test")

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
        pytest.skip("Ollama not reachable — skipping generation quality test")

    return adapter, llm_provider, config


@pytest.mark.parametrize("question,expected_keyword,answer_kwargs", KNOWN_ANSWER_GENERATION_CASES)
def test_known_answer_generation(generation_pipeline, question, expected_keyword, answer_kwargs):
    adapter, llm_provider, config = generation_pipeline
    result = answer_question(adapter, llm_provider, question, config=config, **answer_kwargs)
    assert expected_keyword.lower() in result["answer"].lower(), (
        f"Expected {expected_keyword!r} in generated answer for {question!r}, "
        f"got: {result['answer'][:200]!r}"
    )


def test_oci_compute_shape_generation_fixed_by_reranking(generation_pipeline):
    """Production default (reranker enabled, mode vector, k=5) resolves the
    generation primacy-bias limitation pinned by the xfail above, through the
    real answer_question() path."""
    adapter, llm_provider, config = generation_pipeline
    assert config.reranker.enabled, "this test assumes reranking is on by default"
    question = "What compute shape did we provision for the OCI instance?"
    result = answer_question(adapter, llm_provider, question, config=config)
    assert "e2.1.micro" in result["answer"].lower(), (
        f"Expected 'E2.1.Micro' in generated answer for {question!r}, "
        f"got: {result['answer'][:200]!r}"
    )
