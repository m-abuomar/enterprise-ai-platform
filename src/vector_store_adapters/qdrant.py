"""Qdrant adapter, wrapping src/vector_store_qdrant.py behind the
common VectorDBAdapter interface."""

from __future__ import annotations

from src import vector_store_qdrant as qdrant_store
from src.chunking import Chunk
from src.vector_db_adapters import VectorDBAdapter, register_adapter


@register_adapter("qdrant")
class QdrantAdapter(VectorDBAdapter):
    def connect(self) -> None:
        self.client = qdrant_store.get_client()
        self.collection_name = qdrant_store.get_or_create_collection(self.client, self.embedder)

    def reset(self) -> None:
        if self.client.collection_exists(self.collection_name):
            self.client.delete_collection(self.collection_name)
        self.collection_name = qdrant_store.get_or_create_collection(self.client, self.embedder)

    def upsert(self, chunks: list[Chunk]) -> int:
        return qdrant_store.upsert_chunks(
            self.collection_name, chunks, self.embedder, client=self.client
        )

    def query(self, query_text: str, k: int = 3) -> dict:
        return qdrant_store.query(
            self.collection_name, query_text, self.embedder, k=k, client=self.client
        )
