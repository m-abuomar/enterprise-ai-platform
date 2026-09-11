"""Chroma adapter, wrapping src/vector_store.py behind the common
VectorDBAdapter interface."""

from __future__ import annotations

from src import vector_store as chroma_store
from src.chunking import Chunk
from src.vector_db_adapters import VectorDBAdapter, register_adapter


@register_adapter("chroma")
class ChromaAdapter(VectorDBAdapter):
    def connect(self) -> None:
        self.client = chroma_store.get_client()
        self.collection = chroma_store.get_or_create_collection(self.client)

    def reset(self) -> None:
        self.client.delete_collection(self.collection.name)
        self.collection = chroma_store.get_or_create_collection(self.client)

    def upsert(self, chunks: list[Chunk]) -> int:
        return chroma_store.upsert_chunks(self.collection, chunks, self.embedder)

    def query(self, query_text: str, k: int = 3) -> dict:
        return chroma_store.query(self.collection, query_text, self.embedder, k=k)
