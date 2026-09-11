"""Pgvector adapter, wrapping src/vector_store_pgvector.py behind the
common VectorDBAdapter interface.

NOTE: reset()'s table DROP is REQUIRED, not optional, whenever the
embedder changes — Postgres's vector(N) column size is fixed at table-
creation time, unlike Qdrant's collection config. See
src/vector_store_pgvector.py for detail.
"""

from __future__ import annotations

from src import vector_store_pgvector as pgvector_store
from src.chunking import Chunk
from src.vector_db_adapters import VectorDBAdapter, register_adapter


@register_adapter("pgvector")
class PgvectorAdapter(VectorDBAdapter):
    def connect(self) -> None:
        self.conn = pgvector_store.get_client()
        self.table_name = pgvector_store.get_or_create_collection(self.conn, self.embedder)

    def reset(self) -> None:
        with self.conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {self.table_name};")
        self.conn.commit()
        self.table_name = pgvector_store.get_or_create_collection(self.conn, self.embedder)

    def upsert(self, chunks: list[Chunk]) -> int:
        return pgvector_store.upsert_chunks(self.table_name, chunks, self.embedder, conn=self.conn)

    def query(self, query_text: str, k: int = 3) -> dict:
        return pgvector_store.query(self.table_name, query_text, self.embedder, k=k, conn=self.conn)
