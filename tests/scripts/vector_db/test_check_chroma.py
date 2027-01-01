from types import SimpleNamespace

import pytest

from eai.scripts.vector_db import check_chroma


@pytest.fixture(autouse=True)
def no_env_file(tmp_path, monkeypatch):
    """The settings read .env from the current folder; run where there is none."""
    monkeypatch.chdir(tmp_path)


class FakeCollection:
    def __init__(self, client, count=1, add_error=None):
        self.client = client
        self.reported_count = count
        self.add_error = add_error

    def add(self, documents, ids):
        if self.add_error:
            raise self.add_error
        self.client.added.append((documents, ids))

    def count(self):
        return self.reported_count


class FakeClient:
    def __init__(self, heartbeat_error=None, count=1, add_error=None):
        self.heartbeat_error = heartbeat_error
        self.count = count
        self.add_error = add_error
        self.added, self.created, self.deleted = [], [], []

    def heartbeat(self):
        if self.heartbeat_error:
            raise self.heartbeat_error

    def get_or_create_collection(self, name):
        self.created.append(name)
        return FakeCollection(self, self.count, self.add_error)

    def delete_collection(self, name):
        self.deleted.append(name)


@pytest.fixture
def chroma(monkeypatch):
    """Install a fake chromadb whose HttpClient returns the given client."""
    connections = []

    def install(client):
        def http_client(host, port):
            connections.append((host, port))
            return client

        monkeypatch.setattr(check_chroma, "chromadb", SimpleNamespace(HttpClient=http_client))
        return connections

    return install


def test_healthy_chroma_returns_0_and_cleans_up_its_probe_collection(chroma, capsys):
    client = FakeClient()
    chroma(client)

    assert check_chroma.main() == 0

    assert "functional" in capsys.readouterr().out
    assert client.created == ["healthcheck"] and client.deleted == ["healthcheck"]


def test_host_and_port_come_from_the_environment_with_defaults(chroma, monkeypatch):
    connections = chroma(FakeClient())
    monkeypatch.delenv("CHROMA_HOST", raising=False)
    monkeypatch.delenv("CHROMA_PORT", raising=False)
    check_chroma.main()
    monkeypatch.setenv("CHROMA_HOST", "elsewhere")
    monkeypatch.setenv("CHROMA_PORT", "9001")
    check_chroma.main()

    assert connections == [("chroma", 8000), ("elsewhere", 9001)]


def test_unreachable_chroma_returns_1_without_touching_collections(chroma, capsys):
    client = FakeClient(heartbeat_error=ConnectionError("refused"))
    chroma(client)

    assert check_chroma.main() == 1

    assert "Could not reach Chroma" in capsys.readouterr().out
    assert client.created == []


def test_a_write_failure_returns_1(chroma, capsys):
    chroma(FakeClient(add_error=RuntimeError("disk full")))

    assert check_chroma.main() == 1

    assert "read/write check failed" in capsys.readouterr().out


def test_a_wrong_document_count_returns_1(chroma, capsys):
    client = FakeClient(count=2)
    chroma(client)

    assert check_chroma.main() == 1

    assert "read/write check failed" in capsys.readouterr().out
    assert client.deleted == ["healthcheck"]  # the probe collection is still cleaned up


def test_a_multi_line_error_is_printed_on_one_line(chroma, capsys):
    chroma(FakeClient(heartbeat_error=ConnectionError("first\n  second")))

    assert check_chroma.main() == 1

    assert "— first second\n" in capsys.readouterr().out


def test_host_and_port_are_read_from_an_env_file(chroma, tmp_path, monkeypatch):
    connections = chroma(FakeClient())
    monkeypatch.delenv("CHROMA_HOST", raising=False)
    monkeypatch.delenv("CHROMA_PORT", raising=False)
    (tmp_path / ".env").write_text("CHROMA_HOST=from-file\nCHROMA_PORT=9002\n")

    check_chroma.main()

    assert connections == [("from-file", 9002)]
