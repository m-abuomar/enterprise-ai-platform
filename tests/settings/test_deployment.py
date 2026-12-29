"""Tests for src/eai/settings/deployment.py."""

import pytest

from eai.settings import DeploymentSettings

DEFAULTS = {
    "APP_ENV": "development",
    "LOG_LEVEL": "INFO",
    "OLLAMA_HOST": "http://localhost:11434",
    "CLOUDFLARE_ACCOUNT_ID": "",
    "CLOUDFLARE_API_TOKEN": "",
    "CHROMA_HOST": "chroma",
    "CHROMA_PORT": 8000,
    "QDRANT_HOST": "qdrant",
    "QDRANT_PORT": 6333,
    "PGVECTOR_HOST": "pgvector",
    "PGVECTOR_PORT": 5432,
    "PGVECTOR_USER": "capstone",
    "PGVECTOR_PASSWORD": "",
    "PGVECTOR_DB": "capstone_vectors",
}


@pytest.fixture(autouse=True)
def no_environment(monkeypatch):
    for name in DEFAULTS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_without_environment_or_env_file():
    settings = DeploymentSettings(_env_file=None)

    assert settings.model_dump(by_alias=True) == DEFAULTS


@pytest.mark.parametrize("name", DEFAULTS)
def test_each_variable_is_read_from_the_environment(monkeypatch, name):
    value = "1234" if isinstance(DEFAULTS[name], int) else "from-env"
    monkeypatch.setenv(name, value)

    read = DeploymentSettings(_env_file=None).model_dump(by_alias=True)[name]

    assert read == type(DEFAULTS[name])(value)


def test_reads_an_env_file_and_ignores_unknown_names(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("CHROMA_HOST=from-file\nUNKNOWN=1\n")

    assert DeploymentSettings(_env_file=env_file).chroma_host == "from-file"
