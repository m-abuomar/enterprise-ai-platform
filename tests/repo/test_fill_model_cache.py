"""eai.scripts.fill_model_cache: the names come from AppConfig; nothing is downloaded here."""

from types import SimpleNamespace

import pytest
from huggingface_hub import constants

from eai.embeddings.base import EMBEDDING_PROVIDERS
from eai.scripts import fill_model_cache
from eai.settings import AppConfig
from eai.settings.sections import EmbeddingConfig, RerankerConfig


@pytest.fixture
def loads(monkeypatch):
    """Replace the two loaders with recorders and switch offline mode off; returns the calls."""
    calls = []

    def fake_embedder(config):
        calls.append(("embedder", config))
        return SimpleNamespace(model_name=config.embedding.model_name)

    def fake_reranker(name):
        calls.append(("reranker", name))

    monkeypatch.setattr(fill_model_cache, "get_embedding_provider_from_config", fake_embedder)
    monkeypatch.setattr(fill_model_cache, "_load_cross_encoder", fake_reranker)
    monkeypatch.setattr(constants, "HF_HUB_OFFLINE", False)
    return calls


def use_config(monkeypatch, config):
    monkeypatch.setattr(fill_model_cache, "AppConfig", SimpleNamespace(load=lambda: config))


def test_loads_both_models_with_the_names_from_the_config(loads, monkeypatch, capsys):
    config = AppConfig(
        embedding=EmbeddingConfig(model_name="my-embedder"),
        reranker=RerankerConfig(enabled=False, model_name="org/my-reranker"),
    )
    use_config(monkeypatch, config)

    assert fill_model_cache.main() == 0

    assert loads == [("embedder", config), ("reranker", "org/my-reranker")]
    out = capsys.readouterr().out
    assert "embedding model cached: my-embedder" in out
    assert "reranker cached: org/my-reranker" in out
    assert "both models cached" in out


def test_offline_mode_stops_before_loading_anything(loads, monkeypatch, capsys):
    use_config(monkeypatch, AppConfig())
    monkeypatch.setattr(constants, "HF_HUB_OFFLINE", True)

    assert fill_model_cache.main() == 1

    assert loads == []
    assert "HF_HUB_OFFLINE" in capsys.readouterr().err


def test_another_embedding_provider_loads_only_the_reranker(loads, monkeypatch, capsys):
    config = AppConfig(embedding=EmbeddingConfig(provider="ollama"))
    use_config(monkeypatch, config)

    assert fill_model_cache.main() == 0

    assert loads == [("reranker", config.reranker.model_name)]
    out = capsys.readouterr().out
    assert "both models cached" not in out
    assert "embedding provider is ollama" in out


def test_only_the_hugging_face_provider_has_the_flag():
    assert EMBEDDING_PROVIDERS.get("sentence_transformers").uses_hf_cache is True
    assert EMBEDDING_PROVIDERS.get("ollama").uses_hf_cache is False


def test_an_unknown_embedding_provider_stops_with_the_available_names(loads, monkeypatch, capsys):
    use_config(monkeypatch, AppConfig(embedding=EmbeddingConfig(provider="nope")))

    assert fill_model_cache.main() == 1

    assert loads == []
    err = capsys.readouterr().err
    assert "unknown embedding provider 'nope'" in err
    assert "sentence_transformers" in err
