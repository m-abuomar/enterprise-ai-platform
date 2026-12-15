import socket

import pytest

from tests.support.production_guard import (
    PRODUCTION_COLLECTION,
    CollectionCounts,
    chroma_endpoint,
    describe_baseline,
    describe_change,
    reachable,
    snapshot,
)


class FakeCollection:
    def __init__(self, ids, primary_ids):
        self.ids = ids
        self.primary_ids = primary_ids
        self.get_calls = []

    def count(self):
        return len(self.ids)

    def get(self, where=None, include=None):
        self.get_calls.append((where, include))
        return {"ids": self.primary_ids if where else self.ids}


class FakeClient:
    def __init__(self, collections):
        self.collections = collections
        self.requested = []

    def get_collection(self, name):
        self.requested.append(name)
        if name not in self.collections:
            raise ValueError(f"Collection {name} does not exist.")
        return self.collections[name]


def test_snapshot_counts_total_and_primary_without_creating_anything():
    collection = FakeCollection(ids=["a", "b", "c"], primary_ids=["a"])
    client = FakeClient({PRODUCTION_COLLECTION: collection})

    counts = snapshot(client)

    assert counts == CollectionCounts(total=3, primary=1)
    assert collection.get_calls == [({"doc_type": "primary"}, [])]
    assert client.requested == [PRODUCTION_COLLECTION]


def test_snapshot_of_a_missing_collection_is_none():
    assert snapshot(FakeClient({})) is None


def test_identical_counts_are_not_a_change():
    counts = CollectionCounts(483, 98)

    assert describe_change(counts, CollectionCounts(483, 98)) is None
    assert describe_change(None, None) is None


def test_the_1_6_2_incident_is_reported_with_the_fix():
    message = describe_change(CollectionCounts(464, 98), CollectionCounts(451, 0))

    assert "464 total / 98 primary -> 451 total / 0 primary" in message
    assert "make rag-demo" in message
    assert PRODUCTION_COLLECTION in message


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (CollectionCounts(10, 5), None),
        (None, CollectionCounts(10, 5)),
        (CollectionCounts(10, 5), CollectionCounts(11, 5)),
        (CollectionCounts(10, 5), CollectionCounts(10, 4)),
    ],
)
def test_any_difference_is_a_change(before, after):
    assert describe_change(before, after) is not None


def test_a_missing_collection_is_described_as_absent():
    assert "absent" in describe_change(CollectionCounts(1, 1), None)


def test_the_header_tells_you_how_to_restore_an_absent_collection():
    message = describe_baseline(None)

    assert message.startswith("absent")
    assert "make rag-demo" in message


def test_the_header_shows_the_counts_when_the_collection_exists():
    assert describe_baseline(CollectionCounts(609, 98)) == "609 total / 98 primary"


def test_chroma_endpoint_defaults_and_env_overrides():
    assert chroma_endpoint({}) == ("chroma", 8000)
    assert chroma_endpoint({"CHROMA_HOST": "h", "CHROMA_PORT": "1234"}) == ("h", 1234)


def test_reachable_distinguishes_a_listening_port_from_a_closed_one():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        assert reachable("127.0.0.1", port, timeout=1.0)
    assert not reachable("127.0.0.1", port, timeout=1.0)  # closed again
