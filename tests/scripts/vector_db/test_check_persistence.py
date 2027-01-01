"""Tests for src/eai/scripts/vector_db/check_persistence.py: the connection settings."""

from types import SimpleNamespace

from eai.scripts.vector_db import check_persistence


def test_connect_uses_the_deployment_settings(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no .env here
    monkeypatch.setenv("CHROMA_HOST", "elsewhere")
    monkeypatch.setenv("CHROMA_PORT", "9001")
    monkeypatch.setattr(
        check_persistence, "chromadb", SimpleNamespace(HttpClient=lambda host, port: (host, port))
    )

    assert check_persistence.connect() == ("elsewhere", 9001)
