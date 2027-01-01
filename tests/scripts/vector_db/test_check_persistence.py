"""Tests for src/eai/scripts/vector_db/check_persistence.py: connection, seed and verify.

No Chroma server is used."""

from types import SimpleNamespace

import pytest

from eai.scripts.vector_db import check_persistence


def test_connect_uses_the_deployment_settings(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no .env here
    monkeypatch.setenv("CHROMA_HOST", "elsewhere")
    monkeypatch.setenv("CHROMA_PORT", "9001")
    monkeypatch.setattr(
        check_persistence, "chromadb", SimpleNamespace(HttpClient=lambda host, port: (host, port))
    )

    assert check_persistence.connect() == ("elsewhere", 9001)


class FakeCollection:
    def __init__(self):
        self.rows = {}

    def add(self, ids, documents, embeddings):
        self.rows.update(zip(ids, zip(documents, embeddings)))

    def count(self):
        return len(self.rows)

    def get(self, include):
        return {"ids": list(self.rows)}

    def query(self, query_embeddings, n_results, include):
        doc_id = next(i for i, (_, v) in self.rows.items() if v == query_embeddings[0])
        return {"ids": [[doc_id]], "documents": [[self.rows[doc_id][0]]]}


class FakeClient:
    def __init__(self):
        self.collections = {}

    def list_collections(self):
        return list(self.collections)

    def create_collection(self, name, embedding_function):
        self.collections[name] = FakeCollection()
        return self.collections[name]

    def get_collection(self, name, embedding_function):
        return self.collections[name]

    def delete_collection(self, name):
        del self.collections[name]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(check_persistence, "STATE_FILE", tmp_path / "state.json")
    fake = FakeClient()
    production = fake.create_collection(check_persistence.PRODUCTION_COLLECTION, None)
    production.add(["p1"], ["production note"], [[1.0]])
    monkeypatch.setattr(check_persistence, "connect", lambda: fake)
    return fake


def test_seed_then_verify_passes_and_cleans_up(client, capsys):
    assert check_persistence.main(["seed"]) == 0
    assert check_persistence.main(["verify"]) == 0

    assert client.list_collections() == [check_persistence.PRODUCTION_COLLECTION]
    assert not check_persistence.STATE_FILE.exists()
    assert "PASS (verify)" in capsys.readouterr().out


def test_verify_without_seed_fails(client):
    assert check_persistence.verify(client) == ["no state file: run the seed phase first"]


def test_verify_reports_a_lost_collection(client, capsys):
    check_persistence.main(["seed"])
    client.delete_collection(check_persistence.CHECK_COLLECTION)

    assert check_persistence.main(["verify"]) == 1
    assert "not persisted" in capsys.readouterr().out


def test_verify_reports_a_changed_production_collection(client):
    check_persistence.seed(client)
    client.collections[check_persistence.PRODUCTION_COLLECTION].add(["p2"], ["new"], [[0.5]])

    problems = check_persistence.verify(client)

    assert len(problems) == 1
    assert "changed: before 1 chunks" in problems[0]
    assert check_persistence.STATE_FILE.exists()
