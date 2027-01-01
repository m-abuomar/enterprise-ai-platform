"""Persistence check for the Chroma volume (Story 1.7.5, step 1).

Two phases, run by `make persistence-check` on either side of a Chroma container recreate:

  seed    write a small throwaway collection with known vectors, and record a fingerprint
          (chunk count plus a hash of all ids) of the production collection
  verify  after the recreate: the throwaway collection and its query answers are intact and
          the production fingerprint is unchanged; then the throwaway collection is deleted

The production collection is only ever read. Vectors are supplied explicitly, so no
embedding model is downloaded or loaded.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

import chromadb

from eai.settings import DEFAULT_COLLECTION

CHECK_COLLECTION = "persistence_check"
PRODUCTION_COLLECTION = DEFAULT_COLLECTION
STATE_FILE = Path(tempfile.gettempdir()) / "eai_persistence_check_state.json"

# id -> (text, vector). Orthogonal unit vectors, so each query has exactly one nearest hit.
DOCS = {
    "persist-a": ("Alpha note, written before the Chroma recreate.", [1.0, 0.0, 0.0]),
    "persist-b": ("Bravo note, written before the Chroma recreate.", [0.0, 1.0, 0.0]),
    "persist-c": ("Charlie note, written before the Chroma recreate.", [0.0, 0.0, 1.0]),
}


def connect():
    return chromadb.HttpClient(
        host=os.environ.get("CHROMA_HOST", "chroma"),
        port=int(os.environ.get("CHROMA_PORT", "8000")),
    )


def collection_names(client) -> set[str]:
    # Older clients return names, newer ones return Collection objects.
    return {getattr(item, "name", item) for item in client.list_collections()}


def production_snapshot(client) -> dict | None:
    if PRODUCTION_COLLECTION not in collection_names(client):
        return None
    collection = client.get_collection(PRODUCTION_COLLECTION, embedding_function=None)
    ids = sorted(collection.get(include=[])["ids"])
    digest = hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()
    return {"count": collection.count(), "ids_sha256": digest}


def describe(snapshot: dict | None) -> str:
    if snapshot is None:
        return "not present"
    return f"{snapshot['count']} chunks, ids sha256 {snapshot['ids_sha256'][:12]}"


def nearest(collection, vector) -> tuple[str, str]:
    result = collection.query(
        query_embeddings=[vector], n_results=1, include=["documents", "distances"]
    )
    return result["ids"][0][0], result["documents"][0][0]


def check_answers(collection) -> list[str]:
    problems = []
    for doc_id, (text, vector) in DOCS.items():
        hit = nearest(collection, vector)
        if hit != (doc_id, text):
            problems.append(f"query for {doc_id} returned {hit!r}")
    return problems


def seed(client) -> list[str]:
    if CHECK_COLLECTION in collection_names(client):
        client.delete_collection(CHECK_COLLECTION)
    collection = client.create_collection(CHECK_COLLECTION, embedding_function=None)
    collection.add(
        ids=list(DOCS),
        documents=[text for text, _ in DOCS.values()],
        embeddings=[vector for _, vector in DOCS.values()],
    )
    problems = check_answers(collection)
    snapshot = production_snapshot(client)
    STATE_FILE.write_text(json.dumps({"production": snapshot}), encoding="utf-8")
    print(f"seeded {collection.count()} documents into '{CHECK_COLLECTION}'")
    print(f"{PRODUCTION_COLLECTION} before recreate: {describe(snapshot)}")
    return problems


def verify(client) -> list[str]:
    if not STATE_FILE.exists():
        return ["no state file: run the seed phase first"]
    before = json.loads(STATE_FILE.read_text(encoding="utf-8"))["production"]
    if CHECK_COLLECTION not in collection_names(client):
        return [f"collection '{CHECK_COLLECTION}' is gone after the recreate: not persisted"]

    collection = client.get_collection(CHECK_COLLECTION, embedding_function=None)
    problems = []
    if collection.count() != len(DOCS):
        problems.append(f"expected {len(DOCS)} documents, found {collection.count()}")
    problems += check_answers(collection)

    after = production_snapshot(client)
    print(f"{PRODUCTION_COLLECTION} after recreate:  {describe(after)}")
    if after != before:
        problems.append(
            f"{PRODUCTION_COLLECTION} changed: before {describe(before)}, after {describe(after)}"
        )

    if not problems:
        client.delete_collection(CHECK_COLLECTION)
        STATE_FILE.unlink()
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chroma volume persistence check")
    parser.add_argument("phase", choices=["seed", "verify"])
    args = parser.parse_args(argv)

    client = connect()
    problems = seed(client) if args.phase == "seed" else verify(client)
    if problems:
        print(f"FAIL ({args.phase}):")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(f"PASS ({args.phase})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
