"""What both 3.1.2 prototypes share: the question, the instructions and the search tool.

The search reuses the project's retrieval (vector search, then the reranker when it is
enabled in config.yml). eai is imported inside build_search(), so a prototype can be tested
with a fake search and without the vector database.
"""

from collections.abc import Callable

QUESTION = "What compute shape is the OCI compute instance provisioned as?"
INSTRUCTIONS = (
    "Call the search_docs tool once to find information about the question. "
    "Then answer using only what it returned, and name the source file."
)
TOOL_DESCRIPTION = "Search the project's documents and return the most relevant passages."

Search = Callable[[str], str]


def build_search() -> Search:
    from eai.mcp.server.context import build_context
    from eai.rag.query import _resolve_candidates
    from eai.retrieval.reranking import rerank

    context = build_context()
    config = context.config
    top_k = config.retrieval.top_k
    use_reranker = config.reranker.enabled

    def search(query: str) -> str:
        chunks = _resolve_candidates(
            context.adapter,
            query,
            config.retrieval.mode,
            config.retrieval.doc_type,
            top_k,
            use_reranker,
            config.hybrid_search.candidate_depth,
            config.hybrid_search.rrf_k,
        )
        if use_reranker:
            chunks = rerank(query, chunks, config.reranker.model_name, top_n=top_k)
        return "\n\n".join(f"[Source: {c.source_id}]\n{c.text}" for c in chunks[:top_k])

    return search
