"""Tests for src/eai/settings/overrides.py."""

import pytest
from pydantic import ValidationError

from eai.settings import AppConfig
from eai.settings.overrides import apply_config_overrides


def config_with(**sections):
    return AppConfig.model_validate(sections)


def test_apply_config_overrides_rejects_top_k_above_max_results():
    with pytest.raises(ValueError, match="retrieval.top_k"):
        apply_config_overrides(AppConfig(), top_k=80)


def test_apply_config_overrides_rejects_candidate_depth_above_max_results():
    with pytest.raises(ValueError, match="candidate_depth"):
        apply_config_overrides(AppConfig(), candidate_depth=80)


def test_apply_config_overrides_replaces_top_k_and_candidate_depth_on_a_copy():
    base = AppConfig()

    changed = apply_config_overrides(base, top_k=3, candidate_depth=12)

    assert (changed.retrieval.top_k, changed.hybrid_search.candidate_depth) == (3, 12)
    assert (base.retrieval.top_k, base.hybrid_search.candidate_depth) == (5, 50)


def test_apply_config_overrides_without_depth_values_keeps_the_config_values():
    base = AppConfig.model_validate(
        {"retrieval": {"top_k": 7}, "hybrid_search": {"candidate_depth": 30}}
    )

    same = apply_config_overrides(base, mode="hybrid")

    assert (same.retrieval.top_k, same.hybrid_search.candidate_depth) == (7, 30)


@pytest.mark.parametrize("field", ["top_k", "candidate_depth"])
def test_non_positive_depth_overrides_are_rejected(field):
    with pytest.raises(ValidationError):
        apply_config_overrides(AppConfig(), **{field: 0})


def test_apply_config_overrides_replaces_only_what_is_given_and_leaves_the_original_alone():
    base = config_with(retrieval={"mode": "vector", "top_k": 7}, reranker={"enabled": True})

    changed = apply_config_overrides(
        base, mode="hybrid", reranker=False, keep_alive="10m", k=3, repeats=2, dataset="x.yaml"
    )

    assert changed.retrieval.mode.value == "hybrid"
    assert changed.retrieval.top_k == 7
    assert changed.reranker.enabled is False
    assert changed.llm.keep_alive == "10m"
    assert (changed.evaluation.k, changed.evaluation.repeats) == (3, 2)
    assert changed.evaluation.dataset == "x.yaml"
    assert base.retrieval.mode.value == "vector"
    assert base.reranker.enabled is True
    assert base.llm.keep_alive == 0


def test_apply_config_overrides_accepts_falsy_values_and_no_arguments_changes_nothing():
    base = config_with(llm={"keep_alive": "10m"}, reranker={"enabled": True})

    changed = apply_config_overrides(base, keep_alive=0, reranker=False)

    assert changed.llm.keep_alive == 0
    assert changed.reranker.enabled is False
    assert apply_config_overrides(base) == base


def test_apply_config_overrides_validates_like_a_config_value():
    with pytest.raises(ValidationError):
        apply_config_overrides(config_with(), k=0)
    with pytest.raises(ValidationError):
        apply_config_overrides(config_with(), mode="fuzzy")


def test_agent_retrieval_is_overridden_without_touching_the_original():
    config = AppConfig()

    updated = apply_config_overrides(config, agent_retrieval="mcp")

    assert updated.agent.retrieval == "mcp"
    assert config.agent.retrieval == "direct"
