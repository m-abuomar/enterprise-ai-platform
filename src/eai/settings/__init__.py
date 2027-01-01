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

from eai.settings.app_config import (
    DEFAULT_CONFIG_PATH,
    LLM_MODEL_NAME_ENV,
    LLM_PROVIDER_ENV,
    AppConfig,
)
from eai.settings.deployment import DeploymentSettings
from eai.settings.sections import (
    DEFAULT_COLLECTION,
    DEFAULT_CONTEXT_SEPARATOR,
    DEFAULT_MAX_RESULTS,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL_TIMEOUT,
    DEFAULT_PROMPT_TEMPLATE,
    DEFAULT_SOURCE_FORMAT,
    DEFAULT_TOP_K,
    AgentConfig,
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
    "DEFAULT_COLLECTION",
    "DEFAULT_MAX_RESULTS",
    "DEFAULT_MAX_TOKENS",
    "DEFAULT_MODEL_TIMEOUT",
    "DEFAULT_PROMPT_TEMPLATE",
    "DEFAULT_SOURCE_FORMAT",
    "DEFAULT_TOP_K",
    "LLM_MODEL_NAME_ENV",
    "LLM_PROVIDER_ENV",
    "AgentConfig",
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
