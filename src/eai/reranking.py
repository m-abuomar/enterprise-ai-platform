"""
Cross-encoder reranking — optional refinement stage applied after
candidate retrieval (any mode), or as the sole ranking mechanism when
mode="all" (see RetrievalMode.ALL). Lazy-imports sentence_transformers
so the model never loads into memory unless actually enabled. The host
has 13.85GB of RAM but WSL2 is limited to about 6.7GiB of it (see
notes/rag-v1-retrieval-generation-overview.md), the same constraint that
ruled out 7B-class LLMs in 1.4.2.
"""

from __future__ import annotations

from functools import lru_cache

from eai.chunking.base import Chunk


@lru_cache(maxsize=2)
def _load_cross_encoder(model_name: str):
    """Load the cross-encoder once per model name for the life of the process.

    Without the cache, every rerank() call rebuilt the model (16 loads for 8 questions
    in the 1.6.2 lab). The import stays lazy — see the module docstring."""
    from sentence_transformers import CrossEncoder

    return CrossEncoder(model_name)


def rerank(question: str, candidates: list[Chunk], model_name: str, top_n: int) -> list[Chunk]:
    ce = _load_cross_encoder(model_name)
    scored = ce.predict([(question, c.text) for c in candidates])
    ranked = [c for _, c in sorted(zip(scored, candidates), key=lambda p: p[0], reverse=True)]
    return ranked[:top_n]
