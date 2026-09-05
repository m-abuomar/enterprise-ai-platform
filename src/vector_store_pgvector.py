"""
Sub 1.1.3 — pgvector connect/upsert/query, mirroring src/vector_store.py's
Chroma implementation so all three vector DBs share the same interface
for a fair comparison.

Uses the same sentence-transformers embedding model and deterministic
chunk-ID scheme as src/vector_store.py.
"""

import os

import psycopg2
from langchain_core.documents import Document

from src.document_loader import get_embedding_model
from src.vector_store import _chunk_id

DEFAULT_TABLE = "capstone_docs"
EMBEDDING_DIM = 384  # all-MiniLM-L6-v2 output dim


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
    name: str = DEFAULT_TABLE,
) -> str:
    """
    Get or create the pgvector table. Idempotent — safe to call
    repeatedly. Returns the table name (pgvector's "collection" is just
    a table with a vector column, unlike Chroma/Qdrant's dedicated
    collection concept).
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
                embedding vector({EMBEDDING_DIM})
            );
            """
        )
    conn.commit()
    return name


def upsert_chunks(
    table_name: str,
    chunks: list[Document],
    conn: psycopg2.extensions.connection | None = None,
) -> int:
    """
    Embed and upsert chunks into the table.

    Idempotent: re-running on the same chunks overwrites existing rows
    (same deterministic chunk_id via ON CONFLICT) rather than duplicating
    them — same guarantee as src/vector_store.py's Chroma upsert.
    """
    if not chunks:
        return 0
    if conn is None:
        conn = get_client()

    model = get_embedding_model()
    texts = [c.page_content for c in chunks]
    embeddings = model.encode(texts).tolist()

    with conn.cursor() as cur:
        for i, (chunk, emb) in enumerate(zip(chunks, embeddings)):
            source = chunk.metadata.get("source", "unknown")
            chunk_id = _chunk_id(source, i)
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
                (chunk_id, chunk.page_content, source, i, emb),
            )
    conn.commit()
    return len(chunks)


def query(
    table_name: str,
    query_text: str,
    k: int = 3,
    conn: psycopg2.extensions.connection | None = None,
) -> dict:
    """
    Embed a query and retrieve the top-k nearest chunks via cosine
    distance (<=> operator).

    Returns a dict shaped like Chroma's query() return value, so
    comparison code can treat all three DBs uniformly.
    """
    if conn is None:
        conn = get_client()

    model = get_embedding_model()
    query_embedding = model.encode([query_text]).tolist()[0]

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
    from pathlib import Path

    from src.document_loader import chunk_documents, load_documents

    notes_dir = Path(__file__).parent.parent / "notes"

    documents = load_documents(str(notes_dir))
    print(f"Loaded {len(documents)} document(s)")

    chunks = chunk_documents(documents)
    print(f"Split into {len(chunks)} chunk(s)")

    conn = get_client()
    table_name = get_or_create_collection(conn)

    n_indexed = upsert_chunks(table_name, chunks, conn=conn)
    print(f"Indexed {n_indexed} chunk(s) into '{table_name}'")

    test_query = "How does Docker Compose handle container restarts?"
    results = query(table_name, test_query, k=3, conn=conn)

    print(f"\nQuery: {test_query!r}")
    for i, (doc, meta, dist) in enumerate(
        zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
    ):
        print(f"\n--- Result {i} (distance={dist:.4f}, source={meta['source']}) ---")
        print(doc[:200])
