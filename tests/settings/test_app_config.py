"""AppConfig: finding config.yml, the deployment LLM override and the max_results limits.

Stories 1.5.6, 1.8.4 and 2.2.3.

config.yml discovery: AppConfig.load() silently falls back to built-in defaults when the file
is missing, and most of config.yml's values equal those defaults, so a wrong
DEFAULT_CONFIG_PATH once went unnoticed. reranker.enabled is the value that differs.

LLM override: config.yml holds the reviewed defaults. A deployment that needs another provider
sets EAI_LLM_PROVIDER and EAI_LLM_MODEL_NAME, and AppConfig.load() applies them, so every entry
point sees the same model and the results file records what ran.
"""

import pytest
from pydantic import ValidationError

from eai.settings import DEFAULT_CONFIG_PATH, AppConfig
from eai.settings.overrides import apply_config_overrides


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


PROVIDER = "EAI_LLM_PROVIDER"


MODEL = "EAI_LLM_MODEL_NAME"


def _clear(monkeypatch):
    monkeypatch.delenv(PROVIDER, raising=False)
    monkeypatch.delenv(MODEL, raising=False)


def test_both_variables_replace_the_yaml_values(monkeypatch):
    monkeypatch.setenv(PROVIDER, "cloudflare")
    monkeypatch.setenv(MODEL, "@cf/meta/llama-3.2-3b-instruct")

    config = AppConfig.load()

    assert config.llm.provider == "cloudflare"
    assert config.llm.model_name == "@cf/meta/llama-3.2-3b-instruct"


def test_provider_only_keeps_the_yaml_model_name(monkeypatch):
    _clear(monkeypatch)
    yaml_model = AppConfig.load().llm.model_name
    monkeypatch.setenv(PROVIDER, "cloudflare")

    config = AppConfig.load()

    assert config.llm.provider == "cloudflare"
    assert config.llm.model_name == yaml_model


def test_model_only_keeps_the_yaml_provider(monkeypatch):
    _clear(monkeypatch)
    yaml_provider = AppConfig.load().llm.provider
    monkeypatch.setenv(MODEL, "some-other-model")

    config = AppConfig.load()

    assert config.llm.provider == yaml_provider
    assert config.llm.model_name == "some-other-model"


def test_neither_variable_leaves_config_yml_untouched(monkeypatch):
    _clear(monkeypatch)

    config = AppConfig.load(DEFAULT_CONFIG_PATH)

    assert config.llm.provider == "ollama"
    assert config.llm.model_name == "llama3.2"


def test_empty_variables_count_as_unset(monkeypatch):
    monkeypatch.setenv(PROVIDER, "")
    monkeypatch.setenv(MODEL, "   ")

    config = AppConfig.load(DEFAULT_CONFIG_PATH)

    assert config.llm.provider == "ollama"
    assert config.llm.model_name == "llama3.2"


def test_override_applies_when_config_file_is_missing(monkeypatch, tmp_path):
    monkeypatch.setenv(PROVIDER, "cloudflare")

    config = AppConfig.load(tmp_path / "absent.yml")

    assert config.llm.provider == "cloudflare"


def test_override_is_read_at_call_time_not_import_time(monkeypatch):
    _clear(monkeypatch)
    assert AppConfig.load().llm.provider == "ollama"

    monkeypatch.setenv(PROVIDER, "cloudflare")
    assert AppConfig.load().llm.provider == "cloudflare"

    monkeypatch.delenv(PROVIDER)
    assert AppConfig.load().llm.provider == "ollama"


def test_recorded_config_shows_the_effective_provider_and_model(monkeypatch):
    monkeypatch.setenv(PROVIDER, "cloudflare")
    monkeypatch.setenv(MODEL, "@cf/meta/llama-3.2-3b-instruct")

    recorded = AppConfig.load().model_dump(mode="json")["llm"]

    assert recorded["provider"] == "cloudflare"
    assert recorded["model_name"] == "@cf/meta/llama-3.2-3b-instruct"


def test_max_results_defaults_to_50():
    assert AppConfig().retrieval.max_results == 50


def test_config_yml_sets_max_results_to_50():
    assert AppConfig.load().retrieval.max_results == 50


def test_max_results_below_one_is_rejected():
    with pytest.raises(ValidationError):
        AppConfig.model_validate({"retrieval": {"max_results": 0}})


def test_top_k_above_max_results_is_rejected():
    with pytest.raises(ValidationError, match="retrieval.top_k"):
        AppConfig.model_validate({"retrieval": {"top_k": 51}})


def test_candidate_depth_above_max_results_is_rejected():
    with pytest.raises(ValidationError, match="candidate_depth"):
        AppConfig.model_validate({"hybrid_search": {"candidate_depth": 51}})


def test_values_equal_to_max_results_are_accepted():
    config = AppConfig.model_validate(
        {"retrieval": {"top_k": 50}, "hybrid_search": {"candidate_depth": 50}}
    )
    assert config.retrieval.top_k == 50


def test_a_raised_max_results_allows_larger_values():
    config = AppConfig.model_validate(
        {"retrieval": {"top_k": 60, "max_results": 60}, "hybrid_search": {"candidate_depth": 55}}
    )
    assert (config.retrieval.top_k, config.hybrid_search.candidate_depth) == (60, 55)


def test_apply_config_overrides_rejects_top_k_above_max_results():
    with pytest.raises(ValueError, match="retrieval.top_k"):
        apply_config_overrides(AppConfig(), top_k=80)


def test_apply_config_overrides_rejects_candidate_depth_above_max_results():
    with pytest.raises(ValueError, match="candidate_depth"):
        apply_config_overrides(AppConfig(), candidate_depth=80)
