"""retrieval.max_results: the config default, its validation, and the cross-field limit (2.2.3)."""

import pytest
from pydantic import ValidationError

from eai.settings import AppConfig
from eai.settings.overrides import apply_config_overrides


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
