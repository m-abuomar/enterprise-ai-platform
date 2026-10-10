from pathlib import Path

import pytest

from eai.scripts import check_env_sync
from eai.scripts.check_env_sync import (
    COMPOSE_FILE,
    ENV_EXAMPLE,
    REPO_ROOT,
    documented_variables,
    main,
    missing_variables,
    referenced_variables,
)

COMPOSE = """
services:
  app:
    environment:
      OLLAMA_HOST: ${OLLAMA_HOST}
      CHROMA_PORT: ${CHROMA_PORT:-8000}
      PLAIN: $NOT_COUNTED
"""
ENV_EXAMPLE_TEXT = """
# CHROMA_HOST=commented-out
OLLAMA_HOST=http://host.docker.internal:11434
CHROMA_PORT=8000
  INDENTED=1
"""


def test_referenced_variables_include_defaults_and_ignore_plain_dollars():
    assert referenced_variables(COMPOSE) == {"OLLAMA_HOST", "CHROMA_PORT"}


def test_documented_variables_ignore_comments_and_indented_lines():
    assert documented_variables(ENV_EXAMPLE_TEXT) == {"OLLAMA_HOST", "CHROMA_PORT"}


def test_missing_variables_are_the_referenced_but_undocumented_ones():
    assert missing_variables(COMPOSE, ENV_EXAMPLE_TEXT) == set()
    assert missing_variables(COMPOSE + "      X: ${QDRANT_HOST}\n", ENV_EXAMPLE_TEXT) == {
        "QDRANT_HOST"
    }


def write_pair(tmp_path, compose, env):
    compose_file, env_file = tmp_path / "docker-compose.yml", tmp_path / ".env.example"
    compose_file.write_text(compose)
    env_file.write_text(env)
    return compose_file, env_file


def test_main_returns_0_when_in_sync(tmp_path, capsys):
    assert main(*write_pair(tmp_path, COMPOSE, ENV_EXAMPLE_TEXT)) == 0
    assert "in sync" in capsys.readouterr().out


def test_main_returns_1_and_names_the_missing_variables_sorted(tmp_path, capsys):
    compose = COMPOSE + "      A: ${ZETA}\n      B: ${ALPHA:-x}\n"

    assert main(*write_pair(tmp_path, compose, ENV_EXAMPLE_TEXT)) == 1

    assert "missing: ALPHA, ZETA" in capsys.readouterr().out


def test_default_paths_are_anchored_on_the_repo_root():
    assert COMPOSE_FILE == REPO_ROOT / "docker-compose.yml"
    assert ENV_EXAMPLE == REPO_ROOT / ".env.example"
    assert (REPO_ROOT / "src" / "eai").is_dir()  # parents[3] really is the repo root
    assert Path(check_env_sync.__file__).resolve().is_relative_to(REPO_ROOT)


def test_the_real_files_are_in_sync_from_any_working_directory(tmp_path, monkeypatch):
    if not (COMPOSE_FILE.exists() and ENV_EXAMPLE.exists()):
        pytest.skip("docker-compose.yml / .env.example are not part of this checkout")
    monkeypatch.chdir(tmp_path)  # the old relative paths only worked from the repo root

    assert main() == 0
