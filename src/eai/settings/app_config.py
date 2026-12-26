"""AppConfig: the tunable, version-controlled settings loaded from config.yml."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

from eai.repo_paths import REPO_ROOT
from eai.settings.sections import (
    AgentConfig,
    ChunkingConfig,
    EmbeddingConfig,
    EvaluationConfig,
    HybridSearchConfig,
    LLMConfig,
    RerankerConfig,
    RetrievalConfig,
)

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
    agent: AgentConfig = Field(default_factory=AgentConfig)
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
