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
    python -m src.reset_vector_db --db chroma
    python -m src.reset_vector_db --db qdrant
    python -m src.reset_vector_db --db pgvector
    python -m src.reset_vector_db --db all
"""

from __future__ import annotations

import argparse
import os

import src.chunking_strategies  # noqa: F401 — registers chunking strategies
import src.embedding_providers  # noqa: F401 — registers embedding providers
import src.vector_store_adapters  # noqa: F401 — registers vector DB adapters
from src.embeddings import get_embedding_provider
from src.vector_db_adapters import get_adapter, get_all_adapters


def reset(db_name: str) -> None:
    """Reset one adapter by name, or every registered adapter if
    db_name == 'all'. Each adapter's own reset() already knows the
    right destructive operation for its DB (delete_collection,
    DROP TABLE, etc.) — this function doesn't need to know the
    difference."""
    embedder = get_embedding_provider(
        os.environ.get("EMBEDDING_PROVIDER", "sentence_transformers"),
        model_name=os.environ.get("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2"),
    )

    adapters = get_all_adapters(embedder) if db_name == "all" else [get_adapter(db_name, embedder)]

    for adapter in adapters:
        print(f"Resetting {adapter.name}...")
        adapter.connect()
        adapter.reset()
        print(f"  {adapter.name} reset complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reset one or all vector DB adapters.")
    parser.add_argument(
        "--db",
        required=True,
        choices=["chroma", "qdrant", "pgvector", "all"],
        help="Which vector DB to reset, or 'all' for every registered adapter.",
    )
    args = parser.parse_args()
    reset(args.db)
