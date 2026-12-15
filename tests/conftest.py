"""Session-wide test safeguards."""

from __future__ import annotations

import functools

import pytest

from tests.support.production_guard import (
    PRODUCTION_COLLECTION,
    CollectionCounts,
    chroma_endpoint,
    describe_baseline,
    describe_change,
    reachable,
    snapshot,
)


@functools.lru_cache(maxsize=1)
def _connect():
    """A Chroma client, or None when Chroma is not reachable (the guard is then inactive)."""
    host, port = chroma_endpoint()
    if not reachable(host, port):
        return None
    try:
        import chromadb

        return chromadb.HttpClient(host=host, port=port)
    except Exception:
        return None


@functools.lru_cache(maxsize=1)
def _baseline() -> CollectionCounts | None:
    """Production counts before any test ran (taken once, when pytest starts)."""
    client = _connect()
    return snapshot(client) if client is not None else None


def pytest_report_header(config):
    if _connect() is None:
        return "production-data guard: inactive (Chroma not reachable)"
    return f"production-data guard: {PRODUCTION_COLLECTION} = {describe_baseline(_baseline())}"


@pytest.fixture(scope="session", autouse=True)
def production_collection_guard():
    """Fail the run if any test changed the production collection."""
    before = _baseline()
    yield
    client = _connect()
    if client is None:
        return
    problem = describe_change(before, snapshot(client))
    if problem:
        pytest.fail(problem, pytrace=False)
