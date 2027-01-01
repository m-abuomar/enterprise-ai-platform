"""Verify the Chroma vector DB is reachable and functional."""

import sys

import chromadb

from eai.settings import DeploymentSettings
from eai.text import one_line


def main() -> int:
    settings = DeploymentSettings()
    host, port = settings.chroma_host, settings.chroma_port

    try:
        client = chromadb.HttpClient(host=host, port=port)
        client.heartbeat()
    except Exception as e:
        print(f"❌ Could not reach Chroma at {host}:{port} — {one_line(e)}")
        return 1

    try:
        collection = client.get_or_create_collection("healthcheck")
        collection.add(documents=["healthcheck"], ids=["1"])
        count = collection.count()
        client.delete_collection("healthcheck")
        assert count == 1
    except Exception as e:
        print(f"❌ Chroma reachable but read/write check failed — {one_line(e)}")
        return 1

    print(f"✅ Chroma reachable and functional at {host}:{port}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
