"""
Sub 1.4.4 — CLI entry point for the retrieval + generation pipeline
(eai.rag.query.answer_question()). Reads k/doc_type/llm settings
from AppConfig (config.yml) by default — see notes/
rag-v1-retrieval-generation-overview.md, 1.4.4 Decisions — with
optional --k/--doc-type/--mode/--reranker overrides for ad-hoc testing
(Story 1.5: compare retrieval modes and reranking without editing config.yml).
"""

import argparse
import sys
from collections import Counter

from eai.llm.answer_check import answer_problem
from eai.llm.base import get_llm_provider_from_config
from eai.llm.providers.cloudflare import CloudflareError
from eai.loaders.doc_type import DOC_TYPES
from eai.rag.query import answer_question
from eai.scripts.setup_errors import SetupError, setup_step
from eai.settings import AppConfig, RetrievalMode
from eai.settings.overrides import apply_config_overrides
from eai.text import one_line
from eai.vector_db.connect import VectorDBConnectionError, connect_from_config

RETRIEVAL_MODES = [mode.value for mode in RetrievalMode]


def build_parser() -> argparse.ArgumentParser:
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
        choices=DOC_TYPES,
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
    return parser


def main(argv: list[str] | None = None, *, config: AppConfig | None = None) -> None:
    args = build_parser().parse_args(argv)

    # Overrides are validated like config.yml values (see apply_config_overrides).
    try:
        with setup_step("load the configuration"):
            config = apply_config_overrides(
                config or AppConfig.load(), mode=args.mode, reranker=args.reranker
            )
        with setup_step("set up the search"):
            adapter = connect_from_config(config)
        with setup_step("set up the model"):
            llm_provider = get_llm_provider_from_config(config)
    except (SetupError, VectorDBConnectionError) as error:
        sys.exit(f"Error: {error}")

    try:
        result = answer_question(
            adapter, llm_provider, args.question, k=args.k, doc_type=args.doc_type, config=config
        )
    except CloudflareError as error:
        sys.exit(f"Error: {one_line(error)}")
    except Exception as error:
        # Ollama stopped or without the model, a reranker that will not load, a failed search.
        sys.exit(f"Error: the query failed ({type(error).__name__}: {one_line(error)})")
    if problem := answer_problem(result["answer"]):
        sys.exit(f"Error: {problem}")
    print(result["answer"])
    # Collapse repeated sources (several chunks often come from one file).
    counts = Counter(result["sources"])
    print(
        "Sources:",
        ", ".join(f"{name} (x{n})" if n > 1 else name for name, n in counts.items()),
    )


if __name__ == "__main__":
    main()
