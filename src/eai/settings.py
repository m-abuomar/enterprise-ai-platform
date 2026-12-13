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
from enum import Enum
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from eai.repo_root import find_repo_root

DEFAULT_CONFIG_PATH = find_repo_root(Path(__file__)) / "config.yml"
LLM_PROVIDER_ENV = "EAI_LLM_PROVIDER"
LLM_MODEL_NAME_ENV = "EAI_LLM_MODEL_NAME"
DEFAULT_MAX_RESULTS = 50  # most chunks a single vector DB query may request


class DeploymentSettings(BaseSettings):
    """Secrets and deployment-dependent values — sourced from .env /
    real environment variables. Field names match the existing
    .env/.env.example variable names exactly, so no renaming is
    needed anywhere else in the codebase.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    ollama_host: str = Field(default="http://localhost:11434", alias="OLLAMA_HOST")

    cloudflare_account_id: str = Field(default="", alias="CLOUDFLARE_ACCOUNT_ID")
    cloudflare_api_token: str = Field(default="", alias="CLOUDFLARE_API_TOKEN")

    chroma_host: str = Field(default="chroma", alias="CHROMA_HOST")
    chroma_port: int = Field(default=8000, alias="CHROMA_PORT")

    qdrant_host: str = Field(default="qdrant", alias="QDRANT_HOST")
    qdrant_port: int = Field(default=6333, alias="QDRANT_PORT")

    pgvector_host: str = Field(default="pgvector", alias="PGVECTOR_HOST")
    pgvector_port: int = Field(default=5432, alias="PGVECTOR_PORT")
    pgvector_user: str = Field(default="capstone", alias="PGVECTOR_USER")
    pgvector_password: str = Field(default="", alias="PGVECTOR_PASSWORD")
    pgvector_db: str = Field(default="capstone_vectors", alias="PGVECTOR_DB")


class ChunkingConfig(BaseModel):
    strategy: str = "recursive"
    chunk_size: int = 500
    chunk_overlap: int = 50


class EmbeddingConfig(BaseModel):
    provider: str = "sentence_transformers"
    # None -> let get_embedding_provider_from_config()'s per-provider
    # default table decide (see src/eai/embeddings/base.py) — an explicit value
    # here always overrides that default, same precedence rule
    # documented in .env.example for EMBEDDING_MODEL_NAME.
    model_name: str | None = None


DEFAULT_PROMPT_TEMPLATE = (
    "You are answering questions using only the provided context.\n"
    "Cite the source filename for any claim you make. If the context doesn't\n"
    "contain the answer, say so — do not guess.\n"
    "\n"
    "Context:\n"
    "{context}\n"
    "\n"
    "Question: {question}\n"
    "Answer:"
)
DEFAULT_SOURCE_FORMAT = "[Source: {source}]\n{text}"
DEFAULT_CONTEXT_SEPARATOR = "\n\n"


class PromptConfig(BaseModel):
    """The grounded prompt sent to the model. The golden-set evaluation measures it, so
    re-run `make rag-eval` after any edit. The defaults reproduce the original hard-coded
    prompt exactly (pinned by tests/llm/test_llm.py)."""

    template: str = DEFAULT_PROMPT_TEMPLATE  # needs {context} and {question}
    source_format: str = DEFAULT_SOURCE_FORMAT  # one chunk; needs {source} and {text}
    context_separator: str = DEFAULT_CONTEXT_SEPARATOR  # joins the formatted chunks

    @field_validator("template")
    @classmethod
    def check_template(cls, value: str) -> str:
        missing = [p for p in ("{context}", "{question}") if p not in value]
        if missing:
            raise ValueError(f"prompt template must contain {' and '.join(missing)}")
        return value

    @field_validator("source_format")
    @classmethod
    def check_source_format(cls, value: str) -> str:
        missing = [p for p in ("{source}", "{text}") if p not in value]
        if missing:
            raise ValueError(f"source_format must contain {' and '.join(missing)}")
        return value


class LLMConfig(BaseModel):
    provider: str = "ollama"
    model_name: str = "llama3.2"
    temperature: float = 0.0
    keep_alive: int | str = 0  # 0 = unload after each call; e.g. "10m" keeps the model loaded
    prompt: PromptConfig = Field(default_factory=PromptConfig)


class RetrievalMode(str, Enum):
    VECTOR = "vector"
    KEYWORD = "keyword"
    HYBRID = "hybrid"
    ALL = "all"  # bypasses vector/BM25 scoring entirely — reranker-only,
    # rejected by answer_question() unless reranker.enabled


class RetrievalConfig(BaseModel):
    top_k: int = Field(default=5, ge=1)
    doc_type: str | None = "primary"
    mode: RetrievalMode = RetrievalMode.VECTOR  # vector | keyword | hybrid | all
    # Upper bound on k for one adapter query; enforced by the adapters (see vector_db/base.py)
    # and checked against top_k and hybrid_search.candidate_depth in AppConfig.
    max_results: int = Field(default=DEFAULT_MAX_RESULTS, ge=1)


class RerankerConfig(BaseModel):
    enabled: bool = False
    model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class HybridSearchConfig(BaseModel):
    rrf_k: int = 60
    candidate_depth: int = Field(default=50, ge=1)


class EvaluationConfig(BaseModel):
    """RAG evaluation harness settings (Story 1.6)."""

    # Relative paths resolve from the repo root (never the working directory); absolute
    # paths are used as given. Lives outside notes/ because everything in notes/ is indexed.
    dataset: str = "eval/golden_set.yaml"
    repeats: int = Field(default=1, ge=1)  # runs per case (1.6.4 CLI); 1 = single run
    # k for Hit@k / Recall@k. None -> use retrieval.top_k, so the metrics judge exactly what
    # the pipeline retrieves.
    k: int | None = Field(default=None, ge=1)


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
