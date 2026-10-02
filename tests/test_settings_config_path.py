"""Regression tests for config.yml discovery (Story 1.5.6).

AppConfig.load() silently falls back to built-in defaults when its config
file is missing. After 1.2.7 moved settings.py from src/ to src/eai/,
DEFAULT_CONFIG_PATH pointed one directory too shallow (src/config.yml),
so config.yml was never read and no test noticed, because most of
config.yml's values equal the built-in defaults. reranker.enabled is the
one value that differs, which is how it surfaced.
"""

from eai.settings import DEFAULT_CONFIG_PATH, AppConfig


def test_default_config_path_points_at_a_real_file():
    assert DEFAULT_CONFIG_PATH.exists(), (
        f"{DEFAULT_CONFIG_PATH} does not exist — AppConfig.load() would "
        "silently fall back to built-in defaults and ignore config.yml"
    )


def test_load_reads_repo_config_yml_production_defaults():
    config = AppConfig.load()
    # Pins the documented production default (Story 1.5.4/1.5.5): the only
    # config.yml value that differs from the built-in default, so it proves
    # config.yml was actually read.
    assert config.reranker.enabled is True
