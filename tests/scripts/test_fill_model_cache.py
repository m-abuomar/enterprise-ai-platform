"""eai.scripts.fill_model_cache: the download, --check and the two scripts that call it.

The names come from AppConfig; nothing is downloaded here.
"""

import subprocess
import sys
from types import SimpleNamespace

import pytest
from huggingface_hub import constants

from eai.embeddings.base import EMBEDDING_PROVIDERS
from eai.scripts import fill_model_cache
from eai.settings import AppConfig
from eai.settings.sections import EmbeddingConfig, RerankerConfig
from tests.support.paths import REPO_ROOT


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
    monkeypatch.setattr(fill_model_cache, "load_cross_encoder", fake_reranker)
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


EMBEDDER = "models--sentence-transformers--all-MiniLM-L6-v2"


RERANKER = "models--cross-encoder--ms-marco-MiniLM-L-6-v2"


@pytest.fixture
def hub(tmp_path, monkeypatch):
    monkeypatch.setattr(constants, "HF_HUB_CACHE", str(tmp_path))
    return tmp_path


def test_the_default_config_needs_both_models():
    assert fill_model_cache.required_folders(AppConfig()) == [EMBEDDER, RERANKER]


def test_a_configured_model_name_replaces_the_default():
    config = AppConfig(embedding=EmbeddingConfig(model_name="org/other"))

    assert fill_model_cache.required_folders(config)[0] == "models--org--other"


def test_another_embedding_provider_needs_only_the_reranker():
    config = AppConfig(embedding=EmbeddingConfig(provider="ollama"))

    assert fill_model_cache.required_folders(config) == [RERANKER]


def test_check_is_silent_when_both_folders_exist(hub, capsys):
    (hub / EMBEDDER).mkdir()
    (hub / RERANKER).mkdir()

    assert fill_model_cache.main(["--check"]) == 0
    assert capsys.readouterr() == ("", "")


def test_check_names_each_missing_folder_on_stderr_only(hub, capsys):
    (hub / EMBEDDER).mkdir()

    assert fill_model_cache.main(["--check"]) == 1

    out, err = capsys.readouterr()
    assert out == ""
    assert RERANKER in err
    assert EMBEDDER not in err


def test_check_does_not_import_the_model_library():
    code = (
        "import sys\n"
        "from eai.scripts.fill_model_cache import main\n"
        "main(['--check'])\n"
        "print('sentence_transformers' in sys.modules)\n"
    )

    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )

    assert result.stdout.strip() == "False", result.stderr


@pytest.mark.parametrize("path", ["Makefile", "scripts/vm-env.sh"])
def test_the_caller_uses_the_check_and_lists_no_model_folder(path):
    text = (REPO_ROOT / path).read_text(encoding="utf-8")

    assert "eai.scripts.fill_model_cache --check" in text
    assert "models--" not in text
