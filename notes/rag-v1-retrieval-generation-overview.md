# RAG v1 — Retrieval + Generation, Basic Evaluation

Story 1.4, Phase 1 / Sprint 5. Follows directly from Story 1.3 (document ingestion).
**Status as of this draft: 1.4.1-1.4.2 complete, 1.4.3 in progress (design decisions
made, implementation not yet written), 1.4.4-1.4.6 not started.** This file will be
finalized in 1.4.6 (Review) — treat as a living draft until then.

## Summary

Extends the ingestion pipeline (Story 1.3) with actual question-answering: retrieve
relevant chunks, build a grounded prompt, generate an answer via a local LLM, and
evaluate the result. Adds the fifth self-registering plugin swap point
(`eai/llm_providers.py` + `eai/generation_providers/`), matching the pattern used for
chunking, embeddings, vector-DB adapters, and document loaders.

Along the way, surfaced and diagnosed (but did not yet fix — deferred to 1.4.4) a real
corpus-self-reference retrieval issue, and ran RAGAS far enough to conclude it isn't
viable with a small local judge model — leading to a hand-rolled keyphrase harness as
the adopted evaluation approach for v1.

## Concepts

**Retrieval strategy (1.4.1):** plain top-k similarity retained for v1 — no MMR,
hybrid/keyword search, or reranking. `VectorDBAdapter` wraps native Chroma/Qdrant/
pgvector clients directly, not LangChain's retriever abstraction, so LangChain retriever
docs (MMR's `fetch_k`/`lambda` params) were read as concept reference only, not an
interface being adopted. Deferred deliberately, same reasoning as declining
`unstructured.partition()` in 1.3.1.

**Generation:** the existing Ollama Python client (from Story 2's `llm_first_call.py`)
is the generation path — no new dependency. `langchain_ollama`'s `ChatOllama` was
considered and declined for the generation path itself (only used for RAGAS's judge
role, where a LangChain-compatible LLM is required by the library).

**RAG evaluation, two axes:** retrieval quality (hit rate, MRR/NDCG) vs. generation
quality (faithfulness, answer relevancy, context precision/recall — RAGAS's four core
metrics). RAGAS's quickstart defaults to OpenAI as the judge model
(`OPENAI_API_KEY` expected) — flagged in 1.4.1 as a gotcha requiring a manual
LangChain-compatible-LLM swap (`ChatOllama`) to run fully local.

**Prompt construction:** no single canonical doc — a pattern, not an API. Working
shape: system instructions + retrieved chunks tagged with normalized source filenames
(per 1.3's source-normalization fix) + explicit citation instruction + explicit
instruction to say so if the context doesn't contain the answer.

## Setup

**Models (Ollama):** `llama3.2` (2.0GB) pulled and used throughout. `qwen2.5:7b`
(4.7GB) and `mistral` (4.4GB) were pulled, trialed, and subsequently uninstalled
(`ollama rm`) — see Decisions.

**Dependencies added:** `ragas`, `langchain-ollama`, `langchain-community==0.4.1`
(pinned — see Decisions). Added to `requirements.txt`.

**Environment overrides required for host-venv notebook work** (the Dev Container gets
these for free):
- `CHROMA_HOST=localhost`, `CHROMA_PORT=8001` (host-published port; `.env`'s
  `chroma`/`8000` are Dev-Container-only values, per `docker-compose.yml`'s
  `"8001:8000"` mapping)
- `OLLAMA_HOST=http://localhost:11434` (was found leaking the container-path
  `http://host.docker.internal:11434` into the host-venv kernel)
- `sys.path` insertion for `src/` (Dev Container gets this via `PYTHONPATH=src`;
  host-venv notebooks don't)

**Adapter usage gotchas hit while building the notebook** (all resolved, documented
here so they aren't re-discovered): `ChromaAdapter.connect()` must be called explicitly
to set `self.collection` — not called automatically by `get_adapter()`; `query()`'s
keyword arg is `k`, not `top_k`; its return shape is Chroma's native
`dict[str, list[list]]` (`documents`, `metadatas`, etc., each a list-of-lists), not a
list of chunk objects.

## Implementation

**Notebook:** `notebooks/04_retrieval_generation_eval.ipynb` — retrieval, prompt
building, model comparison, RAGAS attempt, keyphrase check. Fully execution-verified
with real outputs preserved.

**`eai/llm_providers.py` (interface/registry module) — design finalized, code not yet
written (1.4.3, in progress):**
```python
from __future__ import annotations
from abc import ABC, abstractmethod
from eai.settings import AppConfig


class LLMProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> str: ...


_REGISTRY: dict[str, type[LLMProvider]] = {}


def register_llm_provider(name: str):
    def decorator(cls):
        _REGISTRY[name] = cls
        return cls

    return decorator


def get_llm_provider(name: str, **kwargs) -> LLMProvider:
    if name not in _REGISTRY:
        raise ValueError(f"Unknown LLM provider '{name}'. Available: {list(_REGISTRY)}")
    return _REGISTRY[name](**kwargs)


def get_llm_provider_from_config(config: AppConfig) -> LLMProvider:
    return get_llm_provider(
        config.llm_provider, model=config.llm_model, temperature=config.temperature
    )
```

**Plugin subpackage:** `eai/generation_providers/` (not `eai/llm_providers/` — would
collide with the module name above; see Decisions). First provider:
`eai/generation_providers/ollama.py`, an `OllamaProvider` wrapping `ollama.Client`.

**Prompt builder:** `eai/prompts.py::build_grounded_prompt()`, lifted from the
notebook's `build_prompt()` — execution-verified there, not a rewrite.

**`AppConfig` additions:**
```python
llm_provider: str = "ollama"
llm_model: str = "llama3.2"
top_k: int = 3  # NOT 8 — see Decisions
temperature: float = 0.0
```

## Decisions

**Model selected for generation: `llama3.2`.** `qwen2.5:7b`/`mistral` excluded —
loading either alongside the notebook's other memory usage crashed/disconnected WSL2.
Total system RAM is 13.85GB; WSL2's default allocation isn't enough headroom for a
7B-class model plus Chroma + Jupyter kernel overhead. A `.wslconfig` memory override
(16GB) was attempted and reverted — exceeds available system RAM. Comparable in spirit
to Story 7's Ampere-capacity-driven compute-shape decision: a real hardware constraint,
not a workaround to revisit lightly.

**Retrieval `top_k`: 3 (not 8).** k=8 reliably surfaced the correct answer chunk during
diagnosis of the pollution issue below, but was a diagnostic workaround, not a
permanent default — impractical at RAGAS/eval-time cost, and masks rather than fixes
the actual retrieval problem. `AppConfig.top_k` defaults to 3; revisit once 1.4.4's
pollution mitigation lands.

**Corpus-self-reference pollution: confirmed, root-caused, NOT fixed in 1.4.1-1.4.3.**
The `oci-compute-shape` known-answer query surfaces `notes/*-overview.md` chunks that
*discuss* the limitation (mentioning "compute shape," `E2.1.Micro`, the test case name
itself) ahead of `oci-compute.md`'s actual answer chunk — root cause is embedding-space
topical overlap, not a retrieval bug. Five mitigation options considered and ranked:
1. **Content restructuring** (edit meta-docs to reference, not restate, the specific
   facts) — highest priority, lowest cost. Deferred to 1.4.4.
2. **Metadata `doc_type` tagging + query-time filter** — high value, moderate cost.
   Deferred to 1.4.4; gives 1.4.5 a concrete regression-test target.
3. File exclusion — fallback only; loses legitimate content, declined as primary fix.
4. Re-chunking (smaller chunk size) — postponed; doesn't target the actual root cause
   (topical overlap, not chunk-boundary noise) and reopens Story 4's deliberately-tuned
   800/100 chunking defaults.
5. Reranking — later Story; explicitly out of this Story's "v1, basic" scope (matches
   1.4.1's deliberate deferral of MMR/hybrid search).

**Evaluation approach: hand-rolled keyphrase-match harness adopted as primary. RAGAS
attempted, NOT adopted.** On a clean, correctly-answered query (`llama3.2` correctly
answered and cited "3.12.13" for a Python-version question), 3 of RAGAS's 4 metrics
(`faithfulness`, `answer_relevancy`, `context_precision`) failed outright with
`OutputParserException: Invalid json output` after exhausting `max_retries=10`
(137-249s per attempt) — even at `temperature=0`. Only `context_recall` succeeded.
Separately, an earlier run on a *deliberately polluted* context misleadingly scored
`context_recall=1.0` despite the context not containing the reference answer — a
reliability concern independent of the parsing failures. Conclusion: `llama3.2` cannot
reliably produce the structured JSON output RAGAS's judge role requires — a small-local-
model capability limitation, not a config/tuning issue. The keyphrase harness produced
`{'hit_rate': 1.0, 'hits': ['3.12.13']}` on the same query — comparable signal,
negligible cost, no external-model dependency. RAGAS documented as a future option only
if a larger/cloud-hosted judge model becomes available.

**Dependency pin: `langchain-community==0.4.1`.** `ragas==0.4.3` unconditionally
imports `langchain_community.chat_models.vertexai` at module load — a module removed in
`langchain-community>=0.4.2`. Verified directly against both packages' source (not just
a search result). Kept in `requirements.txt` in case RAGAS is revisited later.

**`llm_providers.py` naming: paired subpackage is `eai/generation_providers/`, not
`eai/llm_providers/`.** A module and a same-named subpackage in the same parent package
collide — the same class of issue that forced `document_loader.py` →
`document_loaders.py` in 1.3.3. Follows the established interface-module/plugin-
subpackage naming split (`chunking.py`↔`chunking_strategies/`,
`embeddings.py`↔`embedding_providers/`, `vector_db_adapters.py`↔
`vector_store_adapters/`, `document_loaders.py`↔`eai/loaders/`). "generation_providers"
chosen over a literal "llm_provider_providers" for the same reason
`chunking_strategies` works — a domain name, not a redundant restatement of "provider."

**Noted inconsistency (flagged, not fixed): config-resolution pattern across plugin
swap points.** Four existing swap points use four different approaches:
- `chunking.py`: `get_chunking_strategy_from_config(config: AppConfig)` — required
  param, module-level import.
- `embeddings.py`: `get_embedding_provider_from_config(config=None)` — optional param,
  lazy import + internal `AppConfig.load()` fallback.
- `vector_db_adapters.py`: no `_from_config` wrapper — callers resolve
  `config.vector_db` inline.
- `document_loaders.py`: no `AppConfig` involvement — loader selection is per-file
  (extension-based), structurally nothing to resolve from config.

`llm_providers.py` follows `chunking.py`'s pattern (most testable — explicit required
param, no hidden `AppConfig.load()`). Not retroactively applied to `embeddings.py`/
`vector_db_adapters.py` — real, harmless drift, not a bug; flagged as a candidate for a
future Buffer/Rest slot to standardize on `chunking.py`'s pattern, not fixed here to
avoid unrelated scope creep.

## Test Results

- Keyphrase check (clean query): `{'hit_rate': 1.0, 'hits': ['3.12.13']}`.
- RAGAS per-metric (clean query, `max_workers=1`, `timeout=900`, `temperature=0`):
  - `faithfulness`: FAILED (`OutputParserException`), 213.8s
  - `answer_relevancy`: FAILED (`OutputParserException`), 248.7s
  - `context_precision`: FAILED (`OutputParserException`), 137.4s
  - `context_recall`: `1.0` (succeeded), 91.1s
- Generation, pollution query at k=8: correct, cited answer — *"The compute shape
  provisioned for the OCI instance was VM.Standard.E2.1.Micro."*
- Formal unit tests for `eai/llm_providers.py`/`eai/prompts.py`: not yet written
  (1.4.3 in progress — planned: mocked `OllamaProvider.generate()`, prompt-builder
  citation-format assertions).

## Known Limitations

- **Corpus-self-reference pollution** (see Decisions) — not fixed as of this draft.
  Default `top_k=3` will likely still surface this on the `oci-compute-shape` query
  until 1.4.4's mitigation lands.
- **RAGAS is not usable with a small local judge model** in this environment — see
  Decisions. Revisit only with a larger/cloud-hosted judge.
- **Config-resolution pattern inconsistency** across the four existing plugin swap
  points — harmless, documented, not fixed (see Decisions).
- `ragas.metrics`'s flat imports (`faithfulness`, `answer_relevancy`, etc.) are
  deprecated as of the installed version (`0.4.3`) — future use should migrate to
  `ragas.metrics.collections` if RAGAS is ever revisited.

## Status

- 1.4.1 (Study) — COMPLETE
- 1.4.2 (Lab) — COMPLETE. `notebooks/04_retrieval_generation_eval.ipynb`
  execution-verified.
- 1.4.3 (Build) — IN PROGRESS. Design decisions finalized (naming, config-resolution
  pattern, `AppConfig` fields); `eai/llm_providers.py`, `eai/generation_providers/`,
  `eai/prompts.py`, and unit tests not yet written.
- 1.4.4 (Build, continued) — NOT STARTED. Scope: wire retrieval+generation into
  `rag_pipeline.py`, implement the corpus-pollution mitigation (content restructuring +
  metadata `doc_type` tagging), finalize `top_k`.
- 1.4.5 (Test) — NOT STARTED.
- 1.4.6 (Review) — NOT STARTED. This file to be finalized here.