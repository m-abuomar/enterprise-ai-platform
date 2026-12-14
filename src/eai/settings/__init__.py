"""
Application settings, split into two objects matching two different
kinds of configuration:

- DeploymentSettings: secrets and deployment-dependent values (DB
  hosts/ports/credentials, API keys). Sourced from .env / real
  environment variables via pydantic-settings — never committed to
  git, varies per environment (host venv vs Dev Container vs a real
  deployment later).

- AppConfig: tunable defaults with sensible values, version-controlled
  in config.yml (chunking strategy/size/overlap, embedding provider,
  vector DB choice). These aren't secrets and aren't environment-
  specific — they're product behavior, meant to be reviewed and
  changed deliberately via a PR, not hidden in an untracked .env file.

Two objects rather than one merged settings object — see
notes/embeddings-chunking-overview.md, 1.2.6 Decisions, for the
two-vs-one tradeoff writeup. In short: at this project's scale (one
YAML file, one .env file, no CLI-arg overrides), a single merged
object's main advantage (uniform precedence across many sources)
isn't a problem this project has, while two objects map directly
onto the .env-vs-config.yml mental model and are easier to review.
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

from eai.repo_paths import REPO_ROOT
from eai.settings.deployment import DeploymentSettings
from eai.settings.sections import (
    DEFAULT_CONTEXT_SEPARATOR,
    DEFAULT_MAX_RESULTS,
    DEFAULT_PROMPT_TEMPLATE,
    DEFAULT_SOURCE_FORMAT,
    ChunkingConfig,
    EmbeddingConfig,
    EvaluationConfig,
    HybridSearchConfig,
    LLMConfig,
    PromptConfig,
    RerankerConfig,
    RetrievalConfig,
    RetrievalMode,
)

__all__ = [
    "DEFAULT_CONFIG_PATH",
    "DEFAULT_CONTEXT_SEPARATOR",
    "DEFAULT_MAX_RESULTS",
    "DEFAULT_PROMPT_TEMPLATE",
    "DEFAULT_SOURCE_FORMAT",
    "LLM_MODEL_NAME_ENV",
    "LLM_PROVIDER_ENV",
    "AppConfig",
    "ChunkingConfig",
    "DeploymentSettings",
    "EmbeddingConfig",
    "EvaluationConfig",
    "HybridSearchConfig",
    "LLMConfig",
    "PromptConfig",
    "RerankerConfig",
    "RetrievalConfig",
    "RetrievalMode",
]

DEFAULT_CONFIG_PATH = REPO_ROOT / "config.yml"
LLM_PROVIDER_ENV = "EAI_LLM_PROVIDER"
LLM_MODEL_NAME_ENV = "EAI_LLM_MODEL_NAME"


class AppConfig(BaseModel):
    """Tunable, version-controlled defaults — loaded from config.yml.
    Not secrets, not environment-specific; product behavior meant to
    be reviewed via a normal PR when changed."""

    vector_db: str = "chroma"
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    hybrid_search: HybridSearchConfig = Field(default_factory=HybridSearchConfig)
    reranker: RerankerConfig = Field(default_factory=RerankerConfig)
    evaluation: EvaluationConfig = Field(default_factory=EvaluationConfig)

    @model_validator(mode="after")
    def _validate_k_limits(self) -> AppConfig:
        self.check_k_limits()
        return self

    def check_k_limits(self) -> None:
        """top_k and hybrid_search.candidate_depth are passed to adapter.query() as k, so
        neither may exceed retrieval.max_results. Also called by apply_config_overrides(), because
        model_copy() skips model validators."""
        limit = self.retrieval.max_results
        for name, value in (
            ("retrieval.top_k", self.retrieval.top_k),
            ("hybrid_search.candidate_depth", self.hybrid_search.candidate_depth),
        ):
            if value > limit:
                raise ValueError(f"{name} ({value}) exceeds retrieval.max_results ({limit})")

    @classmethod
    def load(cls, path: Path | str = DEFAULT_CONFIG_PATH) -> AppConfig:
        """Load from config.yml. Missing file falls back to all
        defaults above, rather than raising — a fresh checkout without
        a config.yml should still run with sensible behavior."""
        path = Path(path)
        if not path.exists():
            config = cls()
        else:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            config = cls(**data)
        return config._with_llm_env_overrides()

    def _with_llm_env_overrides(self) -> AppConfig:
        """Apply EAI_LLM_PROVIDER / EAI_LLM_MODEL_NAME over the llm section (Story 1.8.4).

        A deployment (the OCI VM) can use a different provider than the laptop without
        editing the baked-in config.yml. Read at call time; unset or blank means no override.
        """
        updates = {}
        for field, variable in (
            ("provider", LLM_PROVIDER_ENV),
            ("model_name", LLM_MODEL_NAME_ENV),
        ):
            value = os.environ.get(variable, "").strip()
            if value:
                updates[field] = value
        if updates:
            self.llm = self.llm.model_copy(update=updates)
        return self
