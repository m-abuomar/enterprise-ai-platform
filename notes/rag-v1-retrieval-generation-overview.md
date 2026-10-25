# RAG v1 — Retrieval + Generation, Basic Evaluation

Story 1.4, Phase 1 / Sprint 5. Follows directly from Story 1.3 (document ingestion).
Covers Sub 1.4.1 through 1.4.5; 1.4.6 (this Review) and 1.4.7 (Buffer/Rest — RAGAS
retry + config-resolution-pattern standardization) are the remaining sub-tasks.

## Summary

Extends the ingestion pipeline with actual question-answering: retrieve relevant
chunks, build a grounded prompt, generate an answer via a local LLM (Ollama), and
evaluate the result. Adds the fifth self-registering plugin swap point
(`eai/llm/base.py` + `eai/llm/providers/`), matching the pattern used for
chunking, embeddings, vector-DB adapters, and document loaders.

Two significant findings came out of this Story, neither fully resolved and both
deliberately deferred:

1. **Corpus self-reference pollution** (Story 1.3.5's open question) — resolved via
   `doc_type` metadata tagging + query-time filtering.
2. **A generation-reliability limitation** — even with retrieval fully fixed,
   `llama3.2` answers a specific known-answer query incorrectly due to embedding-
   distance ordering and model primacy bias. Diagnosed thoroughly, not fixed; the
   real fix (reranking) is out of v1 scope.

RAGAS was evaluated as an eval framework and not adopted — a small local judge model
cannot reliably drive it. A hand-rolled keyphrase-match harness is the adopted eval
mechanism for v1.

## Concepts

**Retrieval strategy (1.4.1):** plain top-k similarity retained for v1 — no MMR,
hybrid/keyword search, or reranking. `VectorDBAdapter` wraps native Chroma/Qdrant/
pgvector clients directly, not LangChain's retriever abstraction. LangChain retriever
docs (MMR's `fetch_k`/`lambda` params) were read as concept reference only. Deferred
deliberately, same reasoning as declining `unstructured.partition()` in 1.3.1.

**Generation:** the existing Ollama Python client (from Story 2's `llm_first_call.py`)
is the generation path — no new dependency for generation itself.

**RAG evaluation, two axes:** retrieval quality (hit rate, MRR/NDCG) vs. generation
quality (faithfulness, answer relevancy, context precision/recall — RAGAS's four core
metrics). RAGAS's quickstart defaults to OpenAI as the judge model — flagged in 1.4.1,
confirmed as a real blocker in 1.4.2 (see Decisions).

**Prompt construction:** a pattern, not a documented API. Working shape: system
instructions + retrieved chunks tagged with normalized source filenames (per 1.3's
source-normalization fix) + explicit citation instruction + explicit instruction to
say so if the context doesn't contain the answer.

## Setup

**Models (Ollama):** `llama3.2` (2.0GB) — selected for generation and used throughout.
`qwen2.5:7b` (4.7GB) and `mistral` (4.4GB) were pulled, trialed, and uninstalled — see
Decisions for the hardware constraint. `nomic-embed-text` used for RAGAS's judge
embeddings.

**Dependencies added:** `ragas`, `langchain-ollama`, `langchain-community==0.4.1`
(pinned — see Decisions).

**Notebook:** `notebooks/04_retrieval_generation_eval.ipynb` — the full, execution-
verified record of 1.4.2's model comparison, the pollution investigation, the RAGAS
attempt, and 1.4.4's generation-reliability investigation (including two premature,
explicitly-retracted hypotheses, kept in the file rather than silently removed).

**Environment gotchas hit and resolved (host-venv notebook work only — the Dev
Container gets these for free):** `CHROMA_HOST=localhost`/`CHROMA_PORT=8001` (host-
published port, not the container-internal `chroma:8000`); `OLLAMA_HOST` was found
leaking the container-path `http://host.docker.internal:11434` into the host-venv
kernel, overridden to `http://localhost:11434`; `sys.path` insertion for `src/`.

**Adapter usage gotchas** (all resolved, documented so they aren't re-discovered):
`ChromaAdapter.connect()` must be called explicitly to set `self.collection`; `query()`'s
keyword arg is `k`, not `top_k`; its return shape is Chroma's native
`dict[str, list[list]]`, not a list of chunk objects.

## Implementation

**`eai/llm/base.py`** (interface/registry module) pairs with
**`eai/llm/providers/`** (plugin subpackage). In 1.4.3 the subpackage was named
to avoid a collision with the module name (same issue class as 1.3.3's
`document_loader.py` rename); Story 1.9 regrouped both under `eai/llm/`. `OllamaProvider`
(`eai/llm/providers/ollama.py`) wraps `ollama.Client`.

**`eai/llm/base.py::_build_grounded_prompt()`** (called by `LLMProvider.answer_from_context()`; it lived in `eai/llm/prompts.py` until 1.9.7) — lifted from the notebook's `build_prompt()`,
execution-verified there first, not a rewrite.

**`eai/loaders/base.py::infer_doc_type()`** — path-based classifier: any
`notes/*-overview.md` file, plus `capstone-progress-log.md`, is tagged `"meta"`;
everything else `"primary"`. Set on `doc.metadata` at load time.

**`ChromaAdapter.query()`** gained a `doc_type` param, translated to a Chroma `where`
clause when set. Base class and Qdrant/pgvector updated to accept the param; Qdrant/
pgvector raise `NotImplementedError` if it's ever passed non-`None` — Chroma-only
filtering for v1, matching the existing comparison-only scoping for those two adapters
from Story 1.1.

**`AppConfig` restructured** (supersedes 1.4.3's flat-field sketch, which never made it
past sketch stage): new nested `LLMConfig` (`provider`/`model_name`/`temperature`,
under `config.yml`'s `llm:` section) and `RetrievalConfig` (`top_k`/`doc_type`, under
`retrieval:`), matching `ChunkingConfig`/`EmbeddingConfig`'s existing convention.
`get_llm_provider_from_config()` reads `config.llm.*`.

**`eai/rag_pipeline.py::answer_question()`** — the real production entry point.
Accepts optional `k`/`doc_type`/`config`; falls back to `config.retrieval.*` only when
`k` or `doc_type` is actually `None` (not an unconditional `AppConfig.load()` call —
see Decisions for the bug this avoided).

**`eai/scripts/rag_query.py`** — CLI entry point, `argparse`-based (matching
`reset_vector_db.py`'s convention). `make rag-query QUESTION="..." [K=] [DOC_TYPE=]`.

## Decisions

**Model selected for generation: `llama3.2`.** `qwen2.5:7b`/`mistral` excluded —
loading either alongside the notebook's memory usage crashed/disconnected WSL2 (total
host RAM 13.85GB, of which WSL2 gets about 6.7GiB; WSL2's default allocation isn't enough headroom for a 7B-class
model plus Chroma + Jupyter kernel overhead). A `.wslconfig` memory override (16GB) was
attempted and reverted — exceeds available system RAM. Comparable to Story 7's
Ampere-capacity-driven compute-shape decision: a real hardware constraint.

**Evaluation approach: hand-rolled keyphrase-match harness adopted as primary. RAGAS
attempted twice, NOT adopted — root cause now precisely understood (1.4.7).** On a
clean, correctly-answered query, 3 of RAGAS's 4 metrics (`faithfulness`,
`answer_relevancy`, `context_precision`) failed outright with `OutputParserException:
Invalid json output` after exhausting `max_retries=10` (137-249s per attempt) — even at
`temperature=0`. Only `context_recall` succeeded, and separately, an earlier run on a
*deliberately polluted* context misleadingly scored `context_recall=1.0` despite the
context not containing the reference answer.

**1.4.7 retry, three further angles:** (1) raw Ollama JSON mode (`format="json"`) on an
isolated statement-extraction task — succeeded, valid JSON. (2) The same setting via
`ChatOllama(format="json")` — succeeded identically, confirming the LangChain wrapper
honors it correctly. (3) The same `judge_llm` invoked with RAGAS's actual internal
prompt (not the short isolated task) — returned `{}`: syntactically valid, semantically
empty JSON. **This is the real, precise root cause**: `format="json"` constrains JSON
*syntax* only, not schema-conformant *content* — `llama3.2` satisfies the constraint by
giving up on the actual task once the prompt is RAGAS's real, long, complex one, rather
than failing outright. (4) Attempted `llama3.1` (4.9GB, larger, same family) as judge —
crashed WSL2/the kernel before producing a result, the same memory limit (about 6.7GiB for WSL2 out of 13.85GB host RAM)
that ruled out `qwen2.5:7b`/`mistral` for generation in 1.4.2. Not retried further.

**Conclusion: RAGAS remains not viable in this environment.** A larger judge model
would very likely resolve it, but none fits this environment's hardware. Revisit only
with a genuine hardware upgrade or a cloud-hosted judge model — both explicitly out of
scope for this project. The keyphrase harness produced `{'hit_rate': 1.0, 'hits':
[...]}` on the same query — comparable signal, negligible cost, no external-model
dependency, and remains the adopted mechanism, unchanged by this retry.

**Dependency pin: `langchain-community==0.4.1`.** `ragas==0.4.3` unconditionally
imports `langchain_community.chat_models.vertexai` at module load — a module removed
in `langchain-community>=0.4.2`. Verified directly against both packages' source.

**Corpus self-reference pollution: RESOLVED via `doc_type` metadata tagging.** The
`oci-compute-shape` known-answer query surfaced `notes/*-overview.md` chunks
*discussing* the limitation ahead of `oci-compute.md`'s actual answer chunk. Content
restructuring (editing `vector-databases-overview.md`'s wording) was tried first and
worked — but proved insufficient on its own: `rag-v1-retrieval-generation-overview.md`
(this Story's own new notes file) became the new top polluter once it necessarily
documented the same facts. `doc_type` tagging fully supersedes content restructuring
for the default generation path — every `-overview.md`/progress-log file is excluded
regardless of wording. Real root-cause bug found along the way: `rag_pipeline.py`'s
`strategy.chunk()` call never passed `metadata=doc.metadata` through at all — chunk-
level metadata had always been limited to `source`/`chunk_index`/`strategy`. Fixed by
adding `metadata=doc.metadata` to the call. `doc_type="meta"` retrieval confirmed still
working (proves the filter is surgical, not accidentally hiding meta content
everywhere). File exclusion, re-chunking, and reranking were considered and declined/
deferred — see the ranked options list originally drafted in 1.4.2.

**`AppConfig.retrieval.top_k = 5`, `doc_type = "primary"`.** k=3-4 with filtering still
left `oci-compute.md`'s "shapes considered" chunk (`A1.Flex`) outranking its "actual
decision" chunk (`E2.1.Micro`) — k=5 reliably retrieves both. This is a retrieval-layer
decision only — see the Known Limitation below for the residual generation-reliability
gap it does NOT fix.

**`ChromaAdapter.query()`'s own signature defaults (`k=5`, `doc_type=None` — NOT
`"primary"`) are intentional, not a bug.** `doc_type=None` preserves pre-1.4.4
unfiltered behavior for any caller bypassing `AppConfig` (`vector_db_comparison.py`,
`measure_chunking_and_batching.py`, ad-hoc scripts) — `config.retrieval.doc_type =
"primary"` is the production-path default instead, applied explicitly in
`answer_question()`. These are plain hardcoded literals, not dynamically read from
`AppConfig` — Python evaluates default arguments once at function-definition time, so
`k: int = AppConfig.retrieval.top_k` both fails outright (pydantic model fields aren't
class-level attributes) and wouldn't track `config.yml` changes even if it somehow
worked. Two sources of truth now exist for the same numbers (hardcoded in `chroma.py`
vs. authoritative in `config.yml`) — flagged, not resolved.

**`eai/scripts/vector_db_comparison.py` and `measure_chunking_and_batching.py`
deliberately NOT routed through `AppConfig.retrieval`.** `doc_type` filtering is
Chroma-only — wiring `config.retrieval.doc_type` through `vector_db_comparison.py`
(which compares all three DBs) would break 2 of the 3 adapters it exists to compare.
`top_k` also left hardcoded in both — they serve comparison/measurement purposes with
their own `k` requirements, not the production generation path; coupling to
`config.retrieval.top_k` would let unrelated production tuning silently change
comparison/measurement behavior.

**`k` (adapter/query layer) vs. `top_k` (`AppConfig`): kept intentionally different.**
`k` matches existing adapter/IR convention across 4 already-tested files (predates this
Story); `top_k` is more self-documenting in `config.yml`. Connected via explicit
call-site translation, not a wrapper function — `vector_db/base.py` has no
`_from_config` wrapper (a genuine, pre-existing inconsistency — see below).

**Config-resolution pattern across plugin swap points — investigated in 1.4.7,
concluded NOT an inconsistency needing a fix.** Originally flagged in 1.4.3 as four
different, seemingly inconsistent conventions:
`chunking/base.py::get_chunking_strategy_from_config(config: AppConfig)` (required param,
module-level import); `embeddings/base.py::get_embedding_provider_from_config(config=None)`
(optional param, lazy import, internal `AppConfig.load()` fallback);
`vector_db/base.py` (no `_from_config` wrapper — callers resolve `config.vector_db`
inline); `loaders/base.py` (no `AppConfig` involvement — genuinely config-free by
design, loader selection is per-file/extension-based).

On closer inspection in 1.4.7: `chunking/base.py` and `embeddings/base.py`'s wrappers exist
because they do real work worth centralizing — `chunking/base.py` resolves
`strategy`/`chunk_size`/`chunk_overlap`; `embeddings/base.py` resolves the provider *and*
applies per-provider default model names when `model_name` is unset. `embeddings/base.py`'s
`config=None` optional-default behavior is also a deliberately tested contract
(`tests/test_embeddings.py`'s `fake_load.assert_called_once()` explicitly verifies it)
— not an oversight to remove. `vector_db/base.py` has no such wrapper because
`config.vector_db` needs no transformation or defaulting at all — `get_adapter(config.vector_db,
embedder)` is already exactly as simple as any wrapper could make it; adding one would
be pure indirection with no behavior to centralize. **Conclusion: each module's shape
is appropriate to its own resolution complexity, not inconsistent drift.** No code
change made. `llm/base.py`'s `chunking/base.py`-style wrapper (required param,
real defaulting logic) remains the right choice for its own situation, independent of
this finding.

**`eai/llm/base.py` naming: paired subpackage is `eai/llm/providers/`.**
In 1.4.3 the subpackage could not reuse the module's name (collision), so it got a
domain name rather than a redundant restatement of "provider". Story 1.9 later
regrouped the module and the subpackage under `eai/llm/`.

**`eai/rag_pipeline.py`'s `__main__` block (`make rag-demo`) left unchanged** — still
uses a Docker-Compose-restarts test query, unrelated to this Story's RAG-generation
testing. Not in scope for 1.4 to change.

## Known Limitations

**Generation-reliability limitation: embedding-distance order can work against
correct answers, even with correct retrieval — NOT fixed, deferred to a future Story.**
For the `oci-compute-shape` query, `doc_type` filtering + `top_k=5` correctly surfaces
the answer-containing chunk (`oci-compute.md`, chunk 13) — retrieval itself is correct
and stable, confirmed via repeated reruns. But Chroma's default nearest-first ordering
places chunk 13 LAST among retrieved chunks, because the "shapes considered" chunk
(index 2, `A1.Flex`) is more semantically similar to the query's wording despite being
the wrong answer. `llama3.2` exhibits primacy bias toward earlier-context chunks
regardless of correctness, and answers `A1.Flex` consistently — even at `temperature=0`,
even with an explicit "distinguish considered vs. actual" prompt instruction (both
tried and failed). Manually reordering chunk 13 to the front of context DOES fix it,
confirming the mechanism — but this requires oracle knowledge of which chunk is
correct, so it isn't a deployable fix. **Confirmed reproducing through the real
production path** (`make rag-query`), not just the notebook — including the same
"misattributes A1.Flex to the terraform configuration" behavior at k=6. The real fix is
**reranking** (a cross-encoder or LLM-based reranker reordering by actual relevance-to-
answering rather than raw embedding distance) — already deferred to a later Story as
out of v1 "basic evaluation" scope per 1.4.1's study notes. Formalized as a tracked
regression: `tests/test_generation_quality.py::oci-compute-shape-generation-primacy-bias`
(`xfail`), distinct from `tests/test_retrieval_quality.py`'s older
`oci-compute-shape-e2-micro` `xfail` (a different, k=1-ranking-only mechanism from 1.3.5).

**RAGAS is not usable with a small local judge model in this environment — confirmed
via a second, more targeted retry (1.4.7).** See Decisions above for the precise root
cause. Revisit only with a genuine hardware upgrade or a cloud-hosted judge model.

~~Config-resolution pattern inconsistency~~ — investigated in 1.4.7, concluded not a
real inconsistency (see Decisions above). No longer an open item.

**`make_fake_strategy`'s `**kw` signature** (`tests/test_rag_pipeline.py`) swallows
`metadata=` (and any other kwarg) without checking it — no existing test using this
helper could have caught the chunk-metadata bug even in principle. The regression test
added in 1.4.5 deliberately avoids this helper for that reason. Worth tightening
project-wide; not fixed in this Story.

**`eai/llm/providers/__init__.py`'s docstring** is copy-paste residue from
`eai/loaders/formats/__init__.py` — describes registering "loader" plugins via
`@register_loader` instead of LLM providers via `@register_llm_provider`. Cosmetic,
not fixed in this Story.

**`ragas.metrics`'s flat imports** (`faithfulness`, `answer_relevancy`, etc.) are
deprecated as of the installed version (`0.4.3`) — future use should migrate to
`ragas.metrics.collections` if RAGAS is ever revisited.

**CI coverage gap: generation-quality tests skip in CI (expected, by design).**
`tests/test_generation_quality.py` requires a live Ollama instance and skips cleanly
when unreachable, mirroring `test_retrieval_quality.py`'s existing Chroma-unreachable
skip pattern from 1.2.5. CI runs Chroma (`test_retrieval_quality.py`'s tests execute
there — confirmed via the CI run itself) but not Ollama — so all 3 generation-quality
cases (2 pass, 1 `xfail` locally) show as `skipped` in CI (128 passed, 3 skipped, 2
xfailed there, vs. 130 passed, 3 xfailed locally). Not a bug: running a local LLM in CI
is a deliberate cost/complexity tradeoff, not attempted in this Story. This means CI
alone does NOT verify generation quality or the primacy-bias regression — only a local
run with Ollama actually does. Worth flagging as a real gap if CI-only verification is
ever assumed sufficient for this pipeline going forward.

## Test Results

Final: **130 passed, 3 xfailed** locally (up from Story 1.3's 112 passed, 2 xfailed);
**128 passed, 3 skipped, 2 xfailed** in CI (Ollama unavailable — see Known Limitations
above).

Notable additions this Story: `ChromaAdapter.query()`'s `doc_type`→`where` clause
translation; Qdrant/pgvector's `NotImplementedError` guard for `doc_type`;
`infer_doc_type()`'s classification rule (7 table-driven cases); a regression test for
the chunk-metadata bug (`test_run_pipeline_passes_document_metadata_to_chunking_strategy`);
a new live test suite `tests/test_generation_quality.py` (real retrieval + real
generation via `answer_question()`, skips cleanly if Chroma/Ollama unreachable) with
the new `oci-compute-shape-generation-primacy-bias` `xfail`.

Bugs found and fixed via test-writing, independent of the main pollution/generation
work: `tests/test_document_loader.py` had no `eai.registrations` (or scoped
equivalent) import — passed only via full-suite execution-order side effects, failed
4/13 tests standalone. Swept all other test files; this was the only real gap (9
already have scoped registration imports; `test_rag_pipeline.py`/`test_llm.py`/
`test_loaders.py`/`test_prompts.py` confirmed fine standalone). `tests/test_retrieval_quality.py`'s
`indexed_adapter` fixture had the *same* `metadata=doc.metadata` omission independently
present — a second, separate occurrence of the exact 1.4.4 bug pattern, found and fixed
while building the new generation-quality fixture off the same shape.

## Gotchas

- **Same bug, independent occurrences, twice** — `metadata=doc.metadata` missing from
  a `strategy.chunk()` call happened in both `rag_pipeline.py` (production) and
  `test_retrieval_quality.py`'s test fixture, found separately in 1.4.4 and 1.4.5.
  Worth grepping for this specific call shape (`strategy.chunk(` without a `metadata=`
  kwarg) anywhere else chunks get built manually.
- **Registration-import omissions, recurring, now in a fourth location class** —
  after `rag_pipeline.py`/`measure_chunking_and_batching.py`/`vector_db_comparison.py`
  in 1.3.6, `tests/test_document_loader.py` was found missing the same class of import
  in 1.4.5. Worth a standing habit of running any new/modified test file standalone,
  not just as part of the full suite, before considering it done.
- **Python evaluates function default arguments once, at definition time** — a default
  like `k: int = AppConfig.retrieval.top_k` doesn't just fail (pydantic model fields
  aren't class attributes); even a version that somehow worked would freeze at import
  time and never track `config.yml` changes. Config-driven values must be resolved at
  call time, inside the function body, not baked into the signature.
- **Ollama isn't fully deterministic even at `temperature=0`** on some
  backends/models — contributed to (though wasn't the sole cause of) a confusing
  false-alarm investigation in 1.4.4 before the real primacy-bias mechanism was found.
  Worth pinning `temperature=0` for reproducible testing regardless, but don't assume
  it guarantees identical output run-to-run.
- **A truncated preview string is not evidence of absence** — an early notebook
  conclusion ("the decision chunk isn't in the top-8") was wrong because it was based
  on ~80-character previews rather than an explicit substring check on full chunk
  text. Retracted once checked properly. Always check full text with `in` before
  concluding a chunk doesn't contain something.
- **Container and host-venv Chroma state can silently diverge** — the container's
  indexed collection was found missing `doc_type` on all chunks even after the fix
  landed and was verified via the host-venv notebook path; a plain `make rag-demo`
  (full re-ingest) resolved it. Worth re-ingesting via whichever path you're about to
  test against, not assuming one path's state reflects the other's.
- **`make reset-vector-db` does not exist** — the actual reset target is
  `make reset-db DB=chroma` (or `qdrant`/`pgvector`).

## Status

Story 1.4 (Sub 1.4.1 through 1.4.5) complete. Retrieval+generation is production-wired
via `answer_question()` and the `make rag-query` CLI; corpus pollution is resolved via
`doc_type` tagging; evaluation uses a keyphrase-match harness, with RAGAS documented as
attempted-not-adopted. One significant Known Limitation remains open and documented
(generation-reliability primacy bias, needs reranking) — does not block this Story's
"v1, basic evaluation" scope. 1.4.6 (this Review) and 1.4.7 (Buffer/Rest — RAGAS retry +
config-resolution standardization) remain.
