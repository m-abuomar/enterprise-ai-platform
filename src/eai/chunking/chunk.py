"""
The Chunk data model and its content-hash IDs.

Chunk IDs are content-hash-derived (source_id + chunk text), not
global-index-based. Fixes the root cause behind the stale-duplicate-
chunk issue from Story 1.1.4: same content on re-ingestion produces
the same ID (idempotent), changed content produces a different ID
(old chunk becomes orphaned rather than silently stale — cleanup on
document edit is handled in 1.2.4, not here).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Chunk:
    """A single chunk of a source document, ready for embedding."""

    id: str
    text: str
    source_id: str
    chunk_index: int
    metadata: dict = field(default_factory=dict)


def make_chunk_id(source_id: str, text: str) -> str:
    """Deterministic chunk ID from source document ID + chunk content.

    Same content -> same ID (idempotent re-ingestion, no duplicate
    upserts). Changed content -> different ID.
    """
    digest = hashlib.sha256(f"{source_id}:{text}".encode()).hexdigest()
    return f"{source_id}::{digest[:16]}"
