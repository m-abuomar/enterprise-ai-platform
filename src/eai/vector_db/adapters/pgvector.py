"""
Pgvector adapter — implements VectorDBAdapter directly against a
Postgres connection, rather than wrapping a separate
vector_store_pgvector.py module. See vector_db/adapters/chroma.py's
docstring for why this consolidation happened in 1.2.4 rather than
being deferred to 1.2.6.

IMPORTANT pgvector-specific constraint: Postgres's vector(N) column
type is fixed at table-creation time — unlike Qdrant, switching
embedding providers against an EXISTING table isn't just a
differently-sized upsert, it's a hard dimension-mismatch error. The
table must be dropped and recreated (reset()) when changing providers.
"""

from __future__ import annotations

import psycopg2

from eai.chunking.base import Chunk
from eai.embeddings.base import EmbeddingProvider
from eai.settings import DEFAULT_MAX_RESULTS, DeploymentSettings
from eai.vector_db.base import VECTOR_DB_ADAPTERS, VectorDBAdapter

DEFAULT_TABLE = "capstone_docs"


@VECTOR_DB_ADAPTERS.register("pgvector")
class PgvectorAdapter(VectorDBAdapter):
    def __init__(
        self,
        embedder: EmbeddingProvider,
        table_name: str = DEFAULT_TABLE,
        max_results: int = DEFAULT_MAX_RESULTS,
    ):
        """table_name overridable for test isolation — see
        ChromaAdapter's __init__ docstring for why."""
        super().__init__(embedder, max_results=max_results)
        self.table_name = table_name

    def connect(self) -> None:
        """
        Connect to pgvector (Postgres) using DeploymentSettings
        (pgvector_host/port/user/password/db, sourced from .env —
        PGVECTOR_HOST/PORT/USER/PASSWORD/DB).

        Defaults match the Docker-internal address (pgvector:5432) set
        in .env.example. Override PGVECTOR_HOST=localhost when running
        from the host venv path outside Docker.
        """
        deployment = DeploymentSettings()
        self.conn = psycopg2.connect(
            host=deployment.pgvector_host,
            port=deployment.pgvector_port,
            user=deployment.pgvector_user,
            password=deployment.pgvector_password,
            dbname=deployment.pgvector_db,
        )
        self.table_name = self._get_or_create_table()

    def _get_or_create_table(self) -> str:
        """
        Idempotent IF the table doesn't already exist with a different
        embedding dimension — CREATE TABLE IF NOT EXISTS is a no-op
        against an existing table, so calling this with a different
        self.embedder.dimension than the table was originally created
        with does NOT resize the column; upsert() will then fail with
        a Postgres dimension-mismatch error. Use reset() to drop and
        recreate the table when switching providers.
        """
        with self.conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {self.table_name} (
                    chunk_id text PRIMARY KEY,
                    text text NOT NULL,
                    source text NOT NULL,
                    chunk_index integer NOT NULL,
                    embedding vector({self.embedder.dimension})
                );
                """
            )
        self.conn.commit()
        return self.table_name

    def reset(self) -> None:
        # Table DROP is REQUIRED here, not optional, when switching
        # embedders — vector(N) column size is fixed at creation time.
        with self.conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {self.table_name};")
        self.conn.commit()
        self.table_name = self._get_or_create_table()

    def upsert(self, chunks: list[Chunk]) -> int:
        """
        Idempotent: chunk.id is content-hash-derived, so re-running on
        unchanged content overwrites existing rows (ON CONFLICT)
        rather than duplicating them.
        """
        if not chunks:
            return 0

        texts = [c.text for c in chunks]
        embeddings = self.embedder.embed(texts)

        with self.conn.cursor() as cur:
            for chunk, emb in zip(chunks, embeddings):
                cur.execute(
                    f"""
                    INSERT INTO {self.table_name} (chunk_id, text, source, chunk_index, embedding)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (chunk_id) DO UPDATE SET
                        text = EXCLUDED.text,
                        source = EXCLUDED.source,
                        chunk_index = EXCLUDED.chunk_index,
                        embedding = EXCLUDED.embedding;
                    """,
                    (chunk.id, chunk.text, chunk.source_id, chunk.chunk_index, emb),
                )
        self.conn.commit()
        return len(chunks)

    def query(self, query_text: str, k: int = 3, doc_type: str | None = None) -> dict:
        """
        Retrieves the top-k nearest chunks via cosine distance (<=>
        operator). Returns a dict shaped like Chroma's query() return
        value, so comparison code can treat all three DBs uniformly.
        """
        self._check_k(k)
        if doc_type is not None:
            raise NotImplementedError(
                "doc_type filtering is Chroma-only for v1 (comparison-only adapters not "
                "extended — see notes/rag-v1-retrieval-generation-overview.md, 1.4.4 Decisions)"
            )

        query_embedding = self.embedder.embed([query_text])[0]

        with self.conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT text, source, chunk_index, embedding <=> %s::vector AS distance
                FROM {self.table_name}
                ORDER BY distance
                LIMIT %s;
                """,
                (query_embedding, k),
            )
            rows = cur.fetchall()

        return {
            "documents": [[r[0] for r in rows]],
            "metadatas": [[{"source": r[1], "chunk_index": r[2]} for r in rows]],
            "distances": [[r[3] for r in rows]],
        }

    def get_ids_for_source(self, source_id: str) -> set[str]:
        """pgvector's chunk_id column is already the content-hash
        chunk.id string (it's the primary key) — no translation
        needed, unlike Qdrant."""
        with self.conn.cursor() as cur:
            cur.execute(
                f"SELECT chunk_id FROM {self.table_name} WHERE source = %s;",
                (source_id,),
            )
            rows = cur.fetchall()
        return {r[0] for r in rows}

    def get_all_known_sources(self) -> set[str]:
        """SELECT DISTINCT is the natural fit here, unlike the other
        two adapters — Postgres does the dedup, not Python."""
        with self.conn.cursor() as cur:
            cur.execute(f"SELECT DISTINCT source FROM {self.table_name};")
            rows = cur.fetchall()
        return {r[0] for r in rows}

    def delete(self, ids: set[str]) -> int:
        if not ids:
            return 0
        with self.conn.cursor() as cur:
            cur.execute(
                f"DELETE FROM {self.table_name} WHERE chunk_id = ANY(%s);",
                (list(ids),),
            )
            n_deleted = cur.rowcount
        self.conn.commit()
        return n_deleted

    def get_all_chunks(self, doc_type: str | None = None) -> list[Chunk]:
        """Not implemented for pgvector in v1 (hybrid search comparison
        scoped to Chroma only — see doc_type guard on query() for the
        same precedent). If implemented later: SELECT chunk_id, text,
        source, chunk_index FROM {table}, filtered by a doc_type
        column if one gets added — no doc_type column exists in the
        current schema (see _get_or_create_table()'s CREATE TABLE)."""
        if doc_type is not None:
            raise NotImplementedError(
                "doc_type filtering is Chroma-only for v1 (see query()'s guard)"
            )
        raise NotImplementedError("get_all_chunks() not implemented for PgvectorAdapter")
