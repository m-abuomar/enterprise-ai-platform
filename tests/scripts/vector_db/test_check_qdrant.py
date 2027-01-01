from types import SimpleNamespace

import pytest

from eai.scripts.vector_db import check_qdrant


@pytest.fixture(autouse=True)
def no_env_file(tmp_path, monkeypatch):
    """The settings read .env from the current folder; run where there is none."""
    monkeypatch.chdir(tmp_path)


class FakeQdrant:
    def __init__(self, *, unreachable=None, leftover=False, count=1, upsert_error=None):
        self.unreachable = unreachable
        self.leftover = leftover
        self.reported_count = count
        self.upsert_error = upsert_error
        self.log = []

    def get_collections(self):
        if self.unreachable:
            raise self.unreachable

    def collection_exists(self, name):
        return self.leftover

    def delete_collection(self, collection_name=None, **kwargs):
        self.log.append(("delete", collection_name or kwargs))

    def create_collection(self, collection_name, vectors_config):
        self.log.append(("create", collection_name, vectors_config.size))

    def upsert(self, collection_name, points):
        if self.upsert_error:
            raise self.upsert_error
        self.log.append(("upsert", collection_name, len(points)))

    def count(self, collection_name):
        return SimpleNamespace(count=self.reported_count)


@pytest.fixture
def qdrant(monkeypatch):
    connections = []

    def install(client):
        def factory(host, port):
            connections.append((host, port))
            return client

        monkeypatch.setattr(check_qdrant, "QdrantClient", factory)
        return connections

    return install


def test_healthy_qdrant_returns_0_and_removes_its_probe_collection(qdrant, capsys):
    client = FakeQdrant()
    qdrant(client)

    assert check_qdrant.main() == 0

    assert "functional" in capsys.readouterr().out
    assert client.log == [
        ("create", "healthcheck", 4),
        ("upsert", "healthcheck", 1),
        ("delete", "healthcheck"),
    ]


def test_a_leftover_probe_collection_is_deleted_first(qdrant):
    client = FakeQdrant(leftover=True)
    qdrant(client)

    assert check_qdrant.main() == 0

    assert client.log[0] == ("delete", "healthcheck")


def test_host_and_port_come_from_the_environment_with_defaults(qdrant, monkeypatch):
    connections = qdrant(FakeQdrant())
    monkeypatch.delenv("QDRANT_HOST", raising=False)
    monkeypatch.delenv("QDRANT_PORT", raising=False)
    check_qdrant.main()
    monkeypatch.setenv("QDRANT_HOST", "elsewhere")
    monkeypatch.setenv("QDRANT_PORT", "7001")
    check_qdrant.main()

    assert connections == [("qdrant", 6333), ("elsewhere", 7001)]


def test_unreachable_qdrant_returns_1_without_creating_anything(qdrant, capsys):
    client = FakeQdrant(unreachable=ConnectionError("refused"))
    qdrant(client)

    assert check_qdrant.main() == 1

    assert "Could not reach Qdrant" in capsys.readouterr().out
    assert client.log == []


def test_a_write_failure_returns_1(qdrant, capsys):
    qdrant(FakeQdrant(upsert_error=RuntimeError("disk full")))

    assert check_qdrant.main() == 1

    assert "read/write check failed" in capsys.readouterr().out


def test_a_wrong_point_count_returns_1_but_still_cleans_up(qdrant, capsys):
    client = FakeQdrant(count=2)
    qdrant(client)

    assert check_qdrant.main() == 1

    assert "read/write check failed" in capsys.readouterr().out
    assert client.log[-1] == ("delete", "healthcheck")


def test_a_multi_line_error_is_printed_on_one_line(qdrant, capsys):
    qdrant(FakeQdrant(unreachable=ConnectionError("first\n  second")))

    assert check_qdrant.main() == 1

    assert "— first second\n" in capsys.readouterr().out
