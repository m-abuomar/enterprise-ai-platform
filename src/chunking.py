"""
Chunking core: the Chunk data model, content-hash chunk IDs, the
ChunkingStrategy interface, and a self-registering strategy registry.

Adding a new strategy is additive only — never requires editing this
file. See src/chunking_strategies/ for the actual strategy
implementations and how they register themselves via @register_strategy.

Chunk IDs are content-hash-derived (source_id + chunk text), not
global-index-based. Fixes the root cause behind the stale-duplicate-
chunk issue from Story 1.1.4: same content on re-ingestion produces
the same ID (idempotent), changed content produces a different ID
(old chunk becomes orphaned rather than silently stale — cleanup on
document edit is handled in 1.2.4, not here).
"""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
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


class ChunkingStrategy(ABC):
    """Common interface every chunking strategy implements.

    Subclasses only implement split() — chunk() below handles ID and
    metadata assembly so every strategy produces Chunk objects the
    same way, and can't accidentally diverge in how IDs get built.
    """

    name: str

    @abstractmethod
    def split(self, text: str) -> list[str]:
        raise NotImplementedError

    def chunk(self, text: str, source_id: str, metadata: dict | None = None) -> list[Chunk]:
        pieces = self.split(text)
        base_metadata = metadata or {}
        return [
            Chunk(
                id=make_chunk_id(source_id, piece),
                text=piece,
                source_id=source_id,
                chunk_index=i,
                metadata={**base_metadata, "strategy": self.name},
            )
            for i, piece in enumerate(pieces)
        ]


# Populated by side effect when strategy modules are imported via
# @register_strategy — never edited directly, never hardcoded here.
_STRATEGIES: dict[str, type[ChunkingStrategy]] = {}


def register_strategy(name: str):
    """Decorator — any ChunkingStrategy subclass using this registers
    itself under `name`. New strategies never require editing this
    file; they just need their module imported once
    (see chunking_strategies/__init__.py)."""

    def decorator(cls: type[ChunkingStrategy]) -> type[ChunkingStrategy]:
        if name in _STRATEGIES:
            raise ValueError(f"Chunking strategy '{name}' already registered")
        cls.name = name
        _STRATEGIES[name] = cls
        return cls

    return decorator


def get_chunking_strategy(name: str, **kwargs) -> ChunkingStrategy:
    """Factory — resolve a strategy by name (e.g. read from .env /
    settings), so config drives which strategy runs.

    Raises ValueError on an unknown name rather than silently falling
    back to a default — a config typo should fail loudly at startup,
    not produce quietly-wrong chunking.

    Requires src.chunking_strategies to have been imported first (so
    registration has happened) — callers should import that package,
    not just this module, when they need the factory to actually find
    anything.
    """
    try:
        strategy_cls = _STRATEGIES[name]
    except KeyError:
        raise ValueError(
            f"Unknown chunking strategy '{name}'. Available: {list(_STRATEGIES)}"
        ) from None
    return strategy_cls(**kwargs)
