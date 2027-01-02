"""The tunable sections of config.yml: small validated models that AppConfig groups."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

DEFAULT_COLLECTION = "capstone_docs"  # the production collection or table
DEFAULT_TOP_K = 5  # chunks returned when the caller gives no k
DEFAULT_MAX_RESULTS = 50  # most chunks a single vector DB query may request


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
    prompt exactly (pinned by tests/llm/test_base.py)."""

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


# The limit for one answer. Without one, Workers AI stops granite micro at 256 tokens.
DEFAULT_MAX_TOKENS = 512
# Seconds one model call may take: llm.timeout, and every model client built without one.
DEFAULT_MODEL_TIMEOUT = 120
# Seconds one request to the MCP server may take: agent.mcp_timeout.
DEFAULT_MCP_TIMEOUT = 120


class LLMConfig(BaseModel):
    provider: str = "ollama"
    model_name: str = "llama3.2"
    temperature: float = 0.0
    keep_alive: int | str = 0  # 0 = unload after each call; e.g. "10m" keeps the model loaded
    # Seconds one model call may take. The Ollama client has no limit without it, and
    # the Cloudflare provider applies it to each blocking socket operation.
    timeout: float = Field(default=DEFAULT_MODEL_TIMEOUT, gt=0)
    # The most tokens one reply may have. Sent to Cloudflare only; Ollama keeps its own limit.
    max_tokens: int = Field(default=DEFAULT_MAX_TOKENS, gt=0)
    prompt: PromptConfig = Field(default_factory=PromptConfig)


class AgentConfig(BaseModel):
    """The search agent (Story 3.1.4). The provider, temperature and timeout come from llm."""

    model_name: str | None = None  # None -> llm.model_name
    # The run fails when the model uses this many tool rounds; one search is required, so 2 is
    # the lowest value that can succeed.
    max_tool_rounds: int = Field(default=3, ge=2)
    # Searches per question of the multi-agent graph: the question and the planner's queries.
    max_queries: int = Field(default=3, ge=1, le=3)
    # Where the multi-agent graph gets its passages: the project's search, or the MCP `search` tool.
    retrieval: Literal["direct", "mcp"] = "direct"
    mcp_url: str = "http://127.0.0.1:3001/mcp"  # used when retrieval is "mcp"
    # Seconds for each request; the server's first search also waits for its set-up.
    mcp_timeout: int = Field(default=DEFAULT_MCP_TIMEOUT, gt=0)


class RetrievalMode(str, Enum):
    VECTOR = "vector"
    KEYWORD = "keyword"
    HYBRID = "hybrid"
    ALL = "all"  # bypasses vector/BM25 scoring entirely — reranker-only,
    # rejected by answer_question() unless reranker.enabled


class RetrievalConfig(BaseModel):
    top_k: int = Field(default=DEFAULT_TOP_K, ge=1)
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
