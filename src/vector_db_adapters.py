"""
Sub 1.1.4 — Shared adapter interface wrapping the three vector DB
implementations (src/vector_store.py, src/vector_store_qdrant.py,
src/vector_store_pgvector.py) behind a common connect/upsert/query
shape, so the comparison runner treats all three uniformly.
"""

from langchain_core.documents import Document

from src import vector_store as chroma_store
from src import vector_store_pgvector as pgvector_store
from src import vector_store_qdrant as qdrant_store


class VectorDBAdapter:
    """Common interface all three DB adapters implement."""

    name: str

    def connect(self) -> None:
        raise NotImplementedError

    def reset(self) -> None:
        raise NotImplementedError

    def upsert(self, chunks: list[Document]) -> int:
        raise NotImplementedError

    def query(self, query_text: str, k: int = 3) -> dict:
        raise NotImplementedError


class ChromaAdapter(VectorDBAdapter):
    name = "chroma"

    def connect(self) -> None:
        self.client = chroma_store.get_client()
        self.collection = chroma_store.get_or_create_collection(self.client)

    def reset(self) -> None:
        self.client.delete_collection(self.collection.name)
        self.collection = chroma_store.get_or_create_collection(self.client)

    def upsert(self, chunks: list[Document]) -> int:
        return chroma_store.upsert_chunks(self.collection, chunks)

    def query(self, query_text: str, k: int = 3) -> dict:
        return chroma_store.query(self.collection, query_text, k=k)


class QdrantAdapter(VectorDBAdapter):
    name = "qdrant"

    def connect(self) -> None:
        self.client = qdrant_store.get_client()
        self.collection_name = qdrant_store.get_or_create_collection(self.client)

    def reset(self) -> None:
        if self.client.collection_exists(self.collection_name):
            self.client.delete_collection(self.collection_name)
        self.collection_name = qdrant_store.get_or_create_collection(self.client)

    def upsert(self, chunks: list[Document]) -> int:
        return qdrant_store.upsert_chunks(self.collection_name, chunks, client=self.client)

    def query(self, query_text: str, k: int = 3) -> dict:
        return qdrant_store.query(self.collection_name, query_text, k=k, client=self.client)


class PgvectorAdapter(VectorDBAdapter):
    name = "pgvector"

    def connect(self) -> None:
        self.conn = pgvector_store.get_client()
        self.table_name = pgvector_store.get_or_create_collection(self.conn)

    def reset(self) -> None:
        with self.conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {self.table_name};")
        self.conn.commit()
        self.table_name = pgvector_store.get_or_create_collection(self.conn)

    def upsert(self, chunks: list[Document]) -> int:
        return pgvector_store.upsert_chunks(self.table_name, chunks, conn=self.conn)

    def query(self, query_text: str, k: int = 3) -> dict:
        return pgvector_store.query(self.table_name, query_text, k=k, conn=self.conn)


def get_all_adapters() -> list[VectorDBAdapter]:
    """Factory returning a fresh instance of every registered adapter —
    fresh instances avoid any accidental state leaking between runs."""
    return [ChromaAdapter(), QdrantAdapter(), PgvectorAdapter()]
