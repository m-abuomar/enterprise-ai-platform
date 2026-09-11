"""
Sub 1.1.3 — pgvector connect/upsert/query, mirroring src/vector_store.py's
Chroma implementation so all three vector DBs share the same interface
for a fair comparison.

As of 1.2.3: embedding is via an explicit EmbeddingProvider passed by
the caller. IMPORTANT pgvector-specific constraint: Postgres's vector(N)
column type fixes N at table-creation time — unlike Qdrant/Chroma,
switching embedding providers against an EXISTING table isn't just a
different-sized upsert, it's a hard dimension-mismatch error. The table
must be dropped and recreated (see reset() in VectorDBAdapter) when
changing providers.
"""

import os

import psycopg2

from src.chunking import Chunk
from src.embeddings import EmbeddingProvider

DEFAULT_TABLE = "capstone_docs"


def get_client() -> psycopg2.extensions.connection:
    """
    Connect to pgvector (Postgres) using PGVECTOR_* env vars.

    Defaults match the Docker-internal address (pgvector:5432) set in
    .env.example. Override PGVECTOR_HOST=localhost when running from the
    host venv path outside Docker.
    """
    return psycopg2.connect(
        host=os.environ.get("PGVECTOR_HOST", "pgvector"),
        port=int(os.environ.get("PGVECTOR_PORT", "5432")),
        user=os.environ.get("PGVECTOR_USER", "capstone"),
        password=os.environ.get("PGVECTOR_PASSWORD"),
        dbname=os.environ.get("PGVECTOR_DB", "capstone_vectors"),
    )


def get_or_create_collection(
    conn: psycopg2.extensions.connection,
    embedder: EmbeddingProvider,
    name: str = DEFAULT_TABLE,
) -> str:
    """
    Get or create the pgvector table. Idempotent IF the table doesn't
    already exist with a different embedding dimension — CREATE TABLE
    IF NOT EXISTS is a no-op against an existing table, so calling this
    with a different embedder.dimension than the table was originally
    created with does NOT resize the column; upsert_chunks() will then
    fail with a Postgres dimension-mismatch error. Use reset() to drop
    and recreate the table when switching providers.

    Returns the table name (pgvector's "collection" is just a table
    with a vector column, unlike Chroma/Qdrant's dedicated collection
    concept).
    """
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {name} (
                chunk_id text PRIMARY KEY,
                text text NOT NULL,
                source text NOT NULL,
                chunk_index integer NOT NULL,
                embedding vector({embedder.dimension})
            );
            """
        )
    conn.commit()
    return name


def upsert_chunks(
    table_name: str,
    chunks: list[Chunk],
    embedder: EmbeddingProvider,
    conn: psycopg2.extensions.connection | None = None,
) -> int:
    """
    Embed and upsert chunks into the table.

    Idempotent: chunk.id is content-hash-derived, so re-running on
    unchanged content overwrites existing rows (ON CONFLICT) rather
    than duplicating them.
    """
    if not chunks:
        return 0
    if conn is None:
        conn = get_client()

    texts = [c.text for c in chunks]
    embeddings = embedder.embed(texts)

    with conn.cursor() as cur:
        for chunk, emb in zip(chunks, embeddings):
            cur.execute(
                f"""
                INSERT INTO {table_name} (chunk_id, text, source, chunk_index, embedding)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (chunk_id) DO UPDATE SET
                    text = EXCLUDED.text,
                    source = EXCLUDED.source,
                    chunk_index = EXCLUDED.chunk_index,
                    embedding = EXCLUDED.embedding;
                """,
                (chunk.id, chunk.text, chunk.source_id, chunk.chunk_index, emb),
            )
    conn.commit()
    return len(chunks)


def query(
    table_name: str,
    query_text: str,
    embedder: EmbeddingProvider,
    k: int = 3,
    conn: psycopg2.extensions.connection | None = None,
) -> dict:
    """
    Embed a query and retrieve the top-k nearest chunks via cosine
    distance (<=> operator).

    `embedder` must be the SAME provider used to index this table —
    a mismatched dimension will fail the query outright (Postgres
    rejects a vector literal of the wrong size), which is at least a
    loud failure rather than silently wrong results.

    Returns a dict shaped like Chroma's query() return value, so
    comparison code can treat all three DBs uniformly.
    """
    if conn is None:
        conn = get_client()

    query_embedding = embedder.embed([query_text])[0]

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT text, source, chunk_index, embedding <=> %s::vector AS distance
            FROM {table_name}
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


if __name__ == "__main__":
    import os
    from pathlib import Path

    import src.chunking_strategies  # noqa: F401
    import src.embedding_providers  # noqa: F401
    from src.chunking import get_chunking_strategy
    from src.document_loader import load_documents
    from src.embeddings import get_embedding_provider

    notes_dir = Path(__file__).parent.parent / "notes"

    documents = load_documents(str(notes_dir))
    print(f"Loaded {len(documents)} document(s)")

    strategy = get_chunking_strategy(
        os.environ.get("CHUNKING_STRATEGY", "recursive"),
        chunk_size=int(os.environ.get("CHUNK_SIZE", "500")),
        chunk_overlap=int(os.environ.get("CHUNK_OVERLAP", "50")),
    )
    chunks: list[Chunk] = []
    for doc in documents:
        source_id = doc.metadata.get("source", "unknown")
        chunks.extend(strategy.chunk(doc.page_content, source_id=source_id))
    print(f"Split into {len(chunks)} chunk(s) via '{strategy.name}' strategy")

    embedder = get_embedding_provider(
        os.environ.get("EMBEDDING_PROVIDER", "sentence_transformers"),
        model_name=os.environ.get("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2"),
    )

    conn = get_client()
    table_name = get_or_create_collection(conn, embedder)

    n_indexed = upsert_chunks(table_name, chunks, embedder, conn=conn)
    print(f"Indexed {n_indexed} chunk(s) into '{table_name}'")

    test_query = "How does Docker Compose handle container restarts?"
    results = query(table_name, test_query, embedder, k=3, conn=conn)

    print(f"\nQuery: {test_query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])
