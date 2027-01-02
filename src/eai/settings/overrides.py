"""Apply overrides to an AppConfig, validated like config.yml values."""

from __future__ import annotations

from eai.settings.app_config import AppConfig


def apply_config_overrides(
    config: AppConfig,
    *,
    mode: str | None = None,
    reranker: bool | None = None,
    keep_alive: int | str | None = None,
    k: int | None = None,
    top_k: int | None = None,
    candidate_depth: int | None = None,
    repeats: int | None = None,
    dataset: str | None = None,
    agent_retrieval: str | None = None,
) -> AppConfig:
    """A copy of config with the given values replaced (None = keep the config value).

    Nested models are rebuilt through validation, so an override is checked exactly like a
    config.yml value. The original config is not modified.
    """

    def rebuild(model, **changes):
        changes = {key: value for key, value in changes.items() if value is not None}
        return type(model).model_validate({**model.model_dump(), **changes}) if changes else model

    updated = config.model_copy(
        update={
            "retrieval": rebuild(config.retrieval, mode=mode, top_k=top_k),
            "hybrid_search": rebuild(config.hybrid_search, candidate_depth=candidate_depth),
            "reranker": rebuild(config.reranker, enabled=reranker),
            "agent": rebuild(config.agent, retrieval=agent_retrieval),
            "llm": rebuild(config.llm, keep_alive=keep_alive),
            "evaluation": rebuild(config.evaluation, k=k, repeats=repeats, dataset=dataset),
        }
    )
    updated.check_k_limits()
    return updated
