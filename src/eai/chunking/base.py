"""
Chunking core: the Chunk data model, content-hash chunk IDs, the
ChunkingStrategy interface, and a self-registering strategy registry.

Adding a new strategy is additive only — never requires editing this
file. See src/eai/chunking/strategies/ for the actual strategy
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

from eai.settings import AppConfig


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


def validate_chunk_size_overlap(chunk_size: int, chunk_overlap: int) -> None:
    """Shared validation for any strategy taking chunk_size/chunk_overlap
    constructor args (not every strategy necessarily will — e.g. a
    future semantic strategy might not use these at all, hence this
    isn't baked into ChunkingStrategy's constructor itself).

    Fails loudly at construction, not silently at split time — an
    overlap >= size either infinite-loops or produces degenerate
    chunking depending on the underlying splitter's handling. A config
    typo should be caught immediately, not discovered from confusing
    chunk output later.
    """
    if chunk_overlap >= chunk_size:
        raise ValueError(
            f"chunk_overlap ({chunk_overlap}) must be smaller than chunk_size ({chunk_size})"
        )


class ChunkingStrategy(ABC):
    """Common interface every chunking strategy implements.

    Subclasses only implement split() — chunk() below handles ID and
    metadata assembly so every strategy produces Chunk objects the
    same way, and can't accidentally diverge in how IDs get built.
    """

    name: str

    def __init__(self, chunk_size: int | None = None, chunk_overlap: int | None = None):
        """Optional base __init__ for the common chunk_size/chunk_overlap
        case — NOT every strategy necessarily has these (e.g. a future
        semantic strategy might split on meaning shifts with no fixed
        size at all), so both default to None and validation only runs
        when both are actually provided.

        Subclasses that DO use chunk_size/chunk_overlap should call
        super().__init__(chunk_size, chunk_overlap) instead of
        re-validating and re-assigning these themselves — centralizes
        both the validation call and the attribute assignment, so a
        new strategy can't forget one or the other."""
        if chunk_size is not None and chunk_overlap is not None:
            validate_chunk_size_overlap(chunk_size, chunk_overlap)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    @abstractmethod
    def split(self, text: str) -> list[str]:
        raise NotImplementedError

    def chunk(self, text: str, source_id: str, metadata: dict | None = None) -> list[Chunk]:
        if not text or not text.strip():
            # Empty/whitespace-only text produces zero chunks rather
            # than erroring — load_documents() already filters
            # zero-byte files, but this guards any other caller that
            # might pass empty text directly (e.g. a future
            # preprocessing step). A document smaller than one chunk
            # is NOT an error case — the underlying splitters already
            # handle that correctly, returning a single chunk.
            return []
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
    (see chunking/strategies/__init__.py)."""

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

    Requires eai.chunking.strategies to have been imported first (so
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


def get_chunking_strategy_from_config(config: AppConfig) -> ChunkingStrategy:
    """Config-first convenience wrapper, mirroring
    get_embedding_provider_from_config()."""
    return get_chunking_strategy(
        config.chunking.strategy,
        chunk_size=config.chunking.chunk_size,
        chunk_overlap=config.chunking.chunk_overlap,
    )
