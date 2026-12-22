"""The model cache folder names written in the Makefile and vm-env.sh match config.yml."""

import re

import pytest

import eai.registrations  # noqa: F401 - registers the embedding providers
from eai.embeddings.base import get_embedding_provider_from_config
from eai.settings import AppConfig
from tests.support.paths import REPO_ROOT


def cache_folder(model_name):
    # sentence-transformers adds its own organisation to a bare model name
    if "/" not in model_name:
        model_name = f"sentence-transformers/{model_name}"
    return "models--" + model_name.replace("/", "--")


def expected_folders():
    config = AppConfig.load()
    embedder = get_embedding_provider_from_config(config)
    return {cache_folder(embedder.model_name), cache_folder(config.reranker.model_name)}


@pytest.mark.parametrize(
    ("path", "pattern"),
    [
        ("Makefile", r"^HF_MODELS := (.+)$"),
        ("scripts/vm-env.sh", r'^MODELS="(.+)"$'),
    ],
)
def test_the_listed_cache_folders_match_the_config(path, pattern):
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    listed = re.search(pattern, text, re.MULTILINE)

    assert listed, f"no model list found in {path}"
    assert set(listed.group(1).split()) == expected_folders()
