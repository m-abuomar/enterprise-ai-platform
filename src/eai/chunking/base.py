"""
Chunking core: the ChunkingStrategy interface and a self-registering
strategy registry. Chunk and its ID are in eai.chunking.chunk.

Adding a new strategy is additive only — never requires editing this
file. See src/eai/chunking/strategies/ for the actual strategy
implementations and how they register themselves via @CHUNKING_STRATEGIES.register.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from eai.chunking.chunk import Chunk
from eai.registry import Registry
from eai.settings import AppConfig

if TYPE_CHECKING:
    from eai.loaders.document import LoadedDocument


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

    @classmethod
    def from_config(cls, config: AppConfig) -> ChunkingStrategy:
        """Build the strategy from config.yml. A strategy that needs something other than
        the chunk size and overlap overrides this."""
        return cls(
            chunk_size=config.chunking.chunk_size,
            chunk_overlap=config.chunking.chunk_overlap,
        )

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
            Chunk.from_text(piece, source_id, i, {**base_metadata, "strategy": self.name})
            for i, piece in enumerate(pieces)
        ]

    def chunk_documents(self, documents: list[LoadedDocument]) -> list[Chunk]:
        """The chunks of every document, under its source name. Document metadata is not
        copied to the chunks; call chunk() with it when it is needed."""
        return [
            chunk
            for document in documents
            for chunk in self.chunk(
                document.content, source_id=document.metadata.get("source", "unknown")
            )
        ]


# Filled on the first lookup, which imports the plugin modules (see eai.registry). Each one
# is decorated with @CHUNKING_STRATEGIES.register("<name>"). A duplicate name raises ValueError.
CHUNKING_STRATEGIES: Registry[type[ChunkingStrategy]] = Registry(
    "chunking strategy", set_name=True, plugins="eai.chunking.strategies"
)


def get_chunking_strategy(name: str, **kwargs) -> ChunkingStrategy:
    """Factory — resolve a strategy by name (e.g. read from .env /
    settings), so config drives which strategy runs.

    Raises ValueError on an unknown name rather than silently falling
    back to a default — a config typo should fail loudly at startup,
    not produce quietly-wrong chunking.
    """
    return CHUNKING_STRATEGIES.create(name, **kwargs)


def get_chunking_strategy_from_config(config: AppConfig) -> ChunkingStrategy:
    """Config-first convenience wrapper, mirroring
    get_embedding_provider_from_config()."""
    return CHUNKING_STRATEGIES.require(config.chunking.strategy).from_config(config)
