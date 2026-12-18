"""
Generic vector DB reset CLI — one entry point for clearing any (or all)
registered vector DB adapters, reusing VectorDBAdapter.reset() (already
implemented per adapter for src/vector_db_comparison.py) rather than
duplicating reset logic into each vector_store_*.py's own __main__ block.

Needed whenever the chunk-ID scheme or embedding provider changes —
old entries won't be overwritten by new-scheme upserts, they'll sit
alongside them (Chroma/Qdrant) or fail outright (pgvector's vector(N)
column is fixed-size at creation time; reset() drops and recreates it).

Usage:
    python -m eai.scripts.reset_vector_db --db chroma
    python -m eai.scripts.reset_vector_db --db qdrant
    python -m eai.scripts.reset_vector_db --db pgvector
    python -m eai.scripts.reset_vector_db --db all
"""

from __future__ import annotations

import argparse

import eai.chunking.strategies  # noqa: F401 — registers chunking strategies
import eai.embeddings.providers  # noqa: F401 — registers embedding providers
import eai.vector_db.adapters  # noqa: F401 — registers vector DB adapters
from eai.embeddings.base import get_embedding_provider_from_config
from eai.settings import AppConfig
from eai.vector_db.base import get_adapter, get_all_adapters

DB_CHOICES = ["chroma", "qdrant", "pgvector", "all"]


def reset(db_name: str) -> None:
    """Reset one adapter by name, or every registered adapter if
    db_name == 'all'. Each adapter's own reset() already knows the
    right destructive operation for its DB (delete_collection,
    DROP TABLE, etc.) — this function doesn't need to know the
    difference."""
    embedder = get_embedding_provider_from_config(AppConfig.load())

    adapters = get_all_adapters(embedder) if db_name == "all" else [get_adapter(db_name, embedder)]

    for adapter in adapters:
        print(f"Resetting {adapter.name}...")
        adapter.connect()
        adapter.reset()
        print(f"  {adapter.name} reset complete.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Reset one or all vector DB adapters.")
    parser.add_argument(
        "--db",
        required=True,
        choices=DB_CHOICES,
        help="Which vector DB to reset, or 'all' for every registered adapter.",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    reset(args.db)


if __name__ == "__main__":
    main()
