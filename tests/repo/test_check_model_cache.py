"""fill_model_cache --check, and the two scripts that call it."""

import subprocess
import sys

import pytest
from huggingface_hub import constants

from eai.scripts import fill_model_cache
from eai.settings import AppConfig
from eai.settings.sections import EmbeddingConfig
from tests.support.paths import REPO_ROOT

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
