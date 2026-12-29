"""Build and connect the vector database adapter that config.yml names."""

from eai.embeddings.base import get_embedding_provider_from_config
from eai.settings import AppConfig
from eai.text import one_line
from eai.vector_db.base import VectorDBAdapter, get_adapter


class VectorDBConnectionError(RuntimeError):
    """The database could not be reached; the message is one line, __cause__ has the error."""


def connect_from_config(config: AppConfig) -> VectorDBAdapter:
    """A connected adapter. A failing embedding setup is not a connection error and passes
    through unchanged."""
    embedder = get_embedding_provider_from_config(config)
    adapter = get_adapter(config.vector_db, embedder, max_results=config.retrieval.max_results)
    try:
        adapter.connect()
    except Exception as error:
        # Each backend raises its own type (Chroma raises ValueError), some over several lines.
        raise VectorDBConnectionError(
            f"could not connect to the {config.vector_db} vector database "
            f"({type(error).__name__}: {one_line(error)}). "
            "Is the stack running? Start it with `make up`."
        ) from error
    return adapter
