"""Retrieval-only evaluation check (Story 1.7.5, step 5).

Indexes a small fixture corpus into a dedicated Chroma collection, runs the real retrieval
path (answer_question with the production config) over a fixture golden set, and scores
Hit@k, Recall@k and MRR with the same metrics as `make rag-eval`. The LLM is replaced by a
stub, so the check needs Chroma and the embedding model but not Ollama, and it runs in CI.

It is a wiring and regression gate, not a benchmark: the corpus is tiny and every topic is
distinct, so a healthy pipeline finds every answer chunk. A miss means retrieval, chunking,
embedding or config broke. Quality on the real corpus stays with `make rag-eval`.

If Chroma is unreachable this FAILS instead of skipping: a skipped gate would let a broken
CI setup look green.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import eai.registrations  # noqa: F401 — registers chunking strategies, embedders, loaders, adapters
from eai.chunking.base import get_chunking_strategy
from eai.embeddings.base import get_embedding_provider_from_config
from eai.evaluation.from_config import evaluate, resolve_k
from eai.evaluation.golden_set import load_golden_set
from eai.evaluation.metrics import normalize_text
from eai.llm_providers import LLMProvider
from eai.loaders.base import load_documents
from eai.rag_pipeline import answer_question
from eai.settings import AppConfig
from eai.vector_db.adapters.chroma import ChromaAdapter

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "retrieval_eval"
CORPUS_DIR = FIXTURE_DIR / "corpus"
GOLDEN_FILE = FIXTURE_DIR / "golden_set.yaml"
TEST_COLLECTION_NAME = "retrieval_eval_fixture_test"

# Floors for a healthy run (every case hits). Set from the first real run, then keep them
# tight: loosen only with a written reason.
MIN_MEAN_RECALL = 1.0
MIN_MRR = 0.8


class StubLLM(LLMProvider):
    """Stands in for Ollama: the retrieval metrics never look at the answer."""

    def generate(self, prompt: str) -> str:
        return "Retrieval-only check: no answer generated."


def test_golden_set_matches_the_corpus():
    """Needs no services: catches a typo in the fixture before it looks like a retrieval bug."""
    cases = load_golden_set(GOLDEN_FILE)
    texts = {
        path.name: normalize_text(path.read_text(encoding="utf-8"))
        for path in sorted(CORPUS_DIR.glob("*.md"))
    }
    assert texts, f"no markdown files in {CORPUS_DIR}"
    assert not [name for name in texts if name.endswith("-overview.md")], (
        "the loader classifies *-overview.md as doc_type=meta, which retrieval filters out"
    )

    problems = []
    for case in cases:
        if case.expected_source not in texts:
            problems.append(f"{case.id}: expected_source {case.expected_source!r} not in corpus")
            continue
        for marker in case.chunk_markers:
            needle = normalize_text(marker)
            if needle not in texts[case.expected_source]:
                problems.append(f"{case.id}: marker {marker!r} not in {case.expected_source}")
            elsewhere = [n for n, t in texts.items() if n != case.expected_source and needle in t]
            if elsewhere:
                problems.append(f"{case.id}: marker {marker!r} also appears in {elsewhere}")
    assert not problems, "\n".join(problems)


@pytest.fixture(scope="module")
def adapter():
    """The corpus indexed into a dedicated collection (never production capstone_docs)."""
    adapter = ChromaAdapter(
        get_embedding_provider_from_config(), collection_name=TEST_COLLECTION_NAME
    )
    try:
        adapter.connect()
    except Exception as exc:
        pytest.fail(
            f"Chroma is not reachable ({type(exc).__name__}: {exc}). Start the stack with "
            "`make up`; this check must not be skipped.",
            pytrace=False,
        )

    # Start from an empty collection so chunks left by an older corpus cannot leak in.
    for source in adapter.get_all_known_sources():
        adapter.delete(adapter.get_ids_for_source(source))

    strategy = get_chunking_strategy("recursive", chunk_size=500, chunk_overlap=50)
    docs, ingestion_result = load_documents(str(CORPUS_DIR))
    assert docs, f"no documents loaded from {CORPUS_DIR}\n{ingestion_result.summary()}"
    chunks = []
    for doc in docs:
        source_id = doc.metadata.get("source", "unknown")
        chunks.extend(strategy.chunk(doc.content, source_id=source_id, metadata=doc.metadata))
    adapter.upsert(chunks)
    return adapter


@pytest.fixture(scope="module")
def report(adapter):
    config = AppConfig.load()
    cases = load_golden_set(GOLDEN_FILE)
    result = evaluate(
        config,
        lambda question: answer_question(adapter, StubLLM(), question, config=config),
        cases=cases,
    )
    summary = result.summary or {}
    figures = ", ".join(f"{name}={value:.3f}" for name, value in summary.items())
    print(f"\nretrieval-only evaluation: {len(cases)} cases, k={resolve_k(config)}: {figures}")
    return result


def test_no_case_raised_a_pipeline_error(report):
    errors = [f"{r.case.id}: {r.error}" for r in report.results if r.metrics is None]
    assert not errors, "\n".join(errors)


def test_every_case_finds_its_answer_chunk(report):
    missed = [
        f"{r.case.id}: top sources {list(r.sources)}"
        for r in report.results
        if r.metrics is not None and r.metrics.hit < 1.0
    ]
    assert not missed, "answer chunk not in the top k for:\n" + "\n".join(missed)


def test_recall_and_mrr_meet_the_floors(report):
    summary = report.summary
    assert summary is not None, "no scored cases"
    assert summary["mean_recall"] >= MIN_MEAN_RECALL, summary
    assert summary["mrr"] >= MIN_MRR, summary
