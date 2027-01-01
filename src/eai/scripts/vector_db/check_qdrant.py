"""Verify the Qdrant vector DB is reachable and functional."""

import sys

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from eai.settings import DeploymentSettings
from eai.text import one_line


def main() -> int:
    settings = DeploymentSettings()
    host, port = settings.qdrant_host, settings.qdrant_port

    try:
        client = QdrantClient(host=host, port=port)
        client.get_collections()
    except Exception as e:
        print(f"❌ Could not reach Qdrant at {host}:{port} — {one_line(e)}")
        return 1

    try:
        collection_name = "healthcheck"
        if client.collection_exists(collection_name):
            client.delete_collection(collection_name)
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=4, distance=Distance.COSINE),
        )
        client.upsert(
            collection_name=collection_name,
            points=[PointStruct(id=1, vector=[0.1, 0.2, 0.3, 0.4], payload={})],
        )
        count = client.count(collection_name=collection_name).count
        client.delete_collection(collection_name=collection_name)
        assert count == 1
    except Exception as e:
        print(f"❌ Qdrant reachable but read/write check failed — {one_line(e)}")
        return 1

    print(f"✅ Qdrant reachable and functional at {host}:{port}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
