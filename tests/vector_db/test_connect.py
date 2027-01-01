"""Tests for src/eai/vector_db/connect.py."""

import pytest

from eai.settings import AppConfig
from eai.vector_db import connect


class Adapter:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.connected = False

    def connect(self):
        if self.error:
            raise self.error
        self.connected = True


def use(monkeypatch, adapter):
    seen = {}

    def get_adapter_from_config(config, embedder):
        seen.update(config=config, embedder=embedder)
        return adapter

    monkeypatch.setattr(connect, "get_embedding_provider_from_config", lambda config: "embedder")
    monkeypatch.setattr(connect, "get_adapter_from_config", get_adapter_from_config)
    return seen


def test_returns_the_configured_adapter_connected(monkeypatch):
    adapter = Adapter()
    seen = use(monkeypatch, adapter)

    config = AppConfig()

    assert connect.connect_from_config(config) is adapter
    assert adapter.connected
    assert seen == {"config": config, "embedder": "embedder"}


def test_a_failed_connection_is_one_line_and_keeps_the_cause(monkeypatch):
    cause = ValueError("Could not\n connect")
    use(monkeypatch, Adapter(cause))

    with pytest.raises(connect.VectorDBConnectionError) as excinfo:
        connect.connect_from_config(AppConfig())

    assert str(excinfo.value) == (
        "could not connect to the chroma vector database (ValueError: Could not connect). "
        "Is the stack running? Start it with `make up`."
    )
    assert excinfo.value.__cause__ is cause


def test_a_failing_embedding_setup_is_not_a_connection_error(monkeypatch):
    def broken(config):
        raise OSError("model missing")

    monkeypatch.setattr(connect, "get_embedding_provider_from_config", broken)

    with pytest.raises(OSError, match="model missing"):
        connect.connect_from_config(AppConfig())
