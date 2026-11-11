"""Bind the evaluation harness to AppConfig.

Every value is resolved here, at call time, from the config object passed in. Nothing is
frozen into a default argument (the 1.5.4 lesson).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

from eai.evaluation.golden_set import REPO_ROOT, GoldenCase, load_golden_set
from eai.evaluation.runner import AnswerFn, CaseResult, EvaluationReport, run_evaluation
from eai.settings import AppConfig


def resolve_dataset_path(config: AppConfig) -> Path:
    """The golden-set path from config: absolute as given, relative from the repo root."""
    path = Path(config.evaluation.dataset)
    return path if path.is_absolute() else REPO_ROOT / path


def resolve_k(config: AppConfig) -> int:
    """k for the retrieval metrics: evaluation.k, else retrieval.top_k."""
    configured = config.evaluation.k
    return configured if configured is not None else config.retrieval.top_k


def evaluate(
    config: AppConfig,
    answer_fn: AnswerFn,
    *,
    cases: Iterable[GoldenCase] | None = None,
    on_result: Callable[[CaseResult], None] | None = None,
) -> EvaluationReport:
    """Run the golden set named in config (or the given cases) with config's k."""
    case_list = list(cases) if cases is not None else load_golden_set(resolve_dataset_path(config))
    return run_evaluation(case_list, answer_fn, k=resolve_k(config), on_result=on_result)


def with_overrides(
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
            "llm": rebuild(config.llm, keep_alive=keep_alive),
            "evaluation": rebuild(config.evaluation, k=k, repeats=repeats, dataset=dataset),
        }
    )
    updated.check_k_limits()
    return updated
