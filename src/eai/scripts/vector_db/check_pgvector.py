"""Verify the pgvector (Postgres) database is reachable and functional."""

import os
import sys

import psycopg2

from eai.text import one_line


def main() -> int:
    host = os.environ.get("PGVECTOR_HOST", "pgvector")
    port = int(os.environ.get("PGVECTOR_PORT", "5432"))
    user = os.environ.get("PGVECTOR_USER", "capstone")
    dbname = os.environ.get("PGVECTOR_DB", "capstone_vectors")
    password = os.environ.get("PGVECTOR_PASSWORD")

    try:
        conn = psycopg2.connect(host=host, port=port, user=user, password=password, dbname=dbname)
        conn.autocommit = True
        cur = conn.cursor()
    except Exception as e:
        print(f"❌ Could not reach pgvector at {host}:{port} — {one_line(e)}")
        return 1

    try:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        cur.execute(
            "CREATE TABLE IF NOT EXISTS healthcheck (id serial PRIMARY KEY, embedding vector(4));"
        )
        cur.execute("INSERT INTO healthcheck (embedding) VALUES ('[0.1,0.2,0.3,0.4]');")
        cur.execute("SELECT count(*) FROM healthcheck;")
        count = cur.fetchone()[0]
        cur.execute("DROP TABLE healthcheck;")
        assert count == 1
    except Exception as e:
        print(f"❌ pgvector reachable but read/write check failed — {one_line(e)}")
        return 1
    finally:
        cur.close()
        conn.close()

    print(f"✅ pgvector reachable and functional at {host}:{port}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
