"""
Cross-encoder reranking — optional refinement stage applied after
candidate retrieval (any mode), or as the sole ranking mechanism when
mode="all" (see RetrievalMode.ALL). Lazy-imports sentence_transformers
so the model never loads into memory unless actually enabled — this
host has a 13.85GB RAM ceiling (see notes/rag-v1-retrieval-generation-
overview.md), same constraint that ruled out 7B-class LLMs in 1.4.2.
"""

from __future__ import annotations

from eai.chunking import Chunk


def rerank(question: str, candidates: list[Chunk], model_name: str, top_n: int) -> list[Chunk]:
    from sentence_transformers import CrossEncoder  # lazy — see module docstring

    ce = CrossEncoder(model_name)
    scored = ce.predict([(question, c.text) for c in candidates])
    ranked = [c for _, c in sorted(zip(scored, candidates), key=lambda p: p[0], reverse=True)]
    return ranked[:top_n]
