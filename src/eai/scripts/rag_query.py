"""
Sub 1.4.4 — CLI entry point for the retrieval + generation pipeline
(eai.rag_pipeline.answer_question()). Reads k/doc_type/llm settings
from AppConfig (config.yml) by default — see notes/
rag-v1-retrieval-generation-overview.md, 1.4.4 Decisions — with
optional --k/--doc-type/--mode/--reranker overrides for ad-hoc testing
(Story 1.5: compare retrieval modes and reranking without editing config.yml).
"""

import argparse
from collections import Counter

import eai.registrations  # noqa: F401 — registers chunking strategies, embedding providers, loaders, vector DB adapters
from eai.embeddings import get_embedding_provider_from_config
from eai.llm_providers import get_llm_provider_from_config
from eai.rag_pipeline import answer_question
from eai.settings import AppConfig
from eai.vector_db_adapters import get_adapter

RETRIEVAL_MODES = ["vector", "keyword", "hybrid", "all"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask a question against the indexed RAG corpus.")
    parser.add_argument("--question", required=True, help="The question to ask.")
    parser.add_argument(
        "--k",
        type=int,
        default=None,
        help="Number of chunks to retrieve. Defaults to config.retrieval.top_k.",
    )
    parser.add_argument(
        "--doc-type",
        choices=["primary", "meta"],
        default=None,
        help="Filter by doc_type. Defaults to config.retrieval.doc_type.",
    )
    parser.add_argument(
        "--mode",
        choices=RETRIEVAL_MODES,
        default=None,
        help="Retrieval mode. Defaults to config.retrieval.mode.",
    )
    parser.add_argument(
        "--reranker",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Force the cross-encoder reranker on/off (--reranker / --no-reranker). "
        "Defaults to config.reranker.enabled.",
    )
    args = parser.parse_args()

    config = AppConfig.load()
    # Rebuild the nested config models (rather than assigning attributes) so
    # pydantic validates/coerces the override exactly like a config.yml value.
    if args.mode is not None:
        config = config.model_copy(
            update={
                "retrieval": type(config.retrieval)(
                    **{**config.retrieval.model_dump(), "mode": args.mode}
                )
            }
        )
    if args.reranker is not None:
        config = config.model_copy(
            update={
                "reranker": type(config.reranker)(
                    **{**config.reranker.model_dump(), "enabled": args.reranker}
                )
            }
        )
    embedder = get_embedding_provider_from_config(config)
    adapter = get_adapter(config.vector_db, embedder)
    adapter.connect()
    llm_provider = get_llm_provider_from_config(config)

    result = answer_question(
        adapter, llm_provider, args.question, k=args.k, doc_type=args.doc_type, config=config
    )
    print(result["answer"])
    # Collapse repeated sources (several chunks often come from one file).
    counts = Counter(result["sources"])
    print(
        "Sources:",
        ", ".join(f"{name} (x{n})" if n > 1 else name for name, n in counts.items()),
    )


if __name__ == "__main__":
    main()
