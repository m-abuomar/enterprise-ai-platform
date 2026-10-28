"""Deployment-level LLM override (Story 1.8.4).

config.yml holds the reviewed defaults (ollama on a laptop). A deployment that needs a
different provider, such as the OCI VM using a hosted model, sets EAI_LLM_PROVIDER and
EAI_LLM_MODEL_NAME. The override lives in AppConfig.load(), so every entry point
(rag_query, rag_eval, the pipeline) sees it and the results file records what actually ran.
"""

from eai.settings import DEFAULT_CONFIG_PATH, AppConfig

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
