"""Helpers for the session guard in conftest.py: detect a test run that changes the
PRODUCTION Chroma collection.

Background (1.6.2): test_vector_db_comparison_quality reset the production collection from
metadata-less chunks, so every full `make test` left capstone_docs without doc_type=primary
chunks (464 total / 98 primary before, 451 / 0 after) until `make rag-demo` re-indexed. A
green suite hid it. The guard turns that class of damage into a failing run.
"""

from __future__ import annotations

import os
import socket
from collections.abc import Mapping
from dataclasses import dataclass

# The collection the app reads at request time (make rag-demo / rag-query / rag-eval).
PRODUCTION_COLLECTION = "capstone_docs"
PRIMARY_FILTER = {"doc_type": "primary"}


@dataclass(frozen=True)
class CollectionCounts:
    total: int
    primary: int

    def __str__(self) -> str:
        return f"{self.total} total / {self.primary} primary"


def chroma_endpoint(env: Mapping[str, str] | None = None) -> tuple[str, int]:
    """Host and port from CHROMA_HOST and CHROMA_PORT, with the defaults of DeploymentSettings."""
    env = os.environ if env is None else env
    return env.get("CHROMA_HOST", "chroma"), int(env.get("CHROMA_PORT", "8000"))


def reachable(host: str, port: int, timeout: float = 2.0) -> bool:
    """A quick TCP check, so a missing Chroma never makes the suite wait."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def snapshot(client, name: str = PRODUCTION_COLLECTION) -> CollectionCounts | None:
    """Counts for an existing collection; None if it does not exist. Never creates it."""
    try:
        collection = client.get_collection(name)
    except Exception:
        return None
    primary = collection.get(where=PRIMARY_FILTER, include=[])["ids"]
    return CollectionCounts(total=collection.count(), primary=len(primary))


def describe_change(before: CollectionCounts | None, after: CollectionCounts | None) -> str | None:
    """A message if the production collection changed during the run, else None."""
    if before == after:
        return None
    return (
        f"the production collection {PRODUCTION_COLLECTION!r} changed during the test run: "
        f"{before if before is not None else 'absent'} -> "
        f"{after if after is not None else 'absent'}. A test is writing to or resetting "
        "production data (use a dedicated test collection). Run `make rag-demo` to restore "
        "the index."
    )


def describe_baseline(counts: CollectionCounts | None) -> str:
    """How the pytest header describes the production collection's starting state."""
    if counts is None:
        return "absent - run `make rag-demo` to create it"
    return str(counts)
