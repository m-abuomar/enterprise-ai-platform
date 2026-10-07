# RAG Evaluation Frameworks (RAGAS, DeepEval, custom metrics) — Story 1.6

> Written during 1.6.1 (Study) on 2026-10-03 and updated during 1.6.2 (Lab) with the
> environment findings and the judge-qualification results (2026-10-04). Implementation
> is completed in 1.6.3 and 1.6.4, and the final write-up in 1.6.6.

## Summary

Story 1.4 built a hand-rolled keyphrase-match harness (8-query known-answer set) and
tried RAGAS with a local Ollama judge, which failed on structured-output parsing.
Story 1.6 decides what a proper evaluation component should be. This sub-task
studied how RAG evaluation is structured, what changed in RAGAS v0.4, what an
alternative framework (DeepEval) offers, and which metrics need no judge model at all.

Tutorial video watched: "Best Practices for Building an LLM Evals Framework
(Metrics, Tests, LLM-as-a-Judge)", https://youtu.be/a3SMraZWNNs. Per its description
it builds on Hamel Husain's "Your AI Product Needs Evals".

Takeaways for this project (from the study as a whole):

- **Applies:** start with cheap deterministic checks. Our keyphrase harness plus
  Hit@k / Recall@k / MRR need no judge model and can run in CI. LLM-judged metrics
  are an optional second layer.
- **Applies:** an LLM judge must be qualified before its scores are trusted
  (structured-output success rate, agreement with known verdicts, repeat stability).
  This becomes the gate in 1.6.2.
- **Applies:** faithfulness measures grounding, not correctness, so it cannot
  replace the known-answer checks (hypothesis to test on the A1.Flex case in 1.6.2).
- **Applies:** RAGAS v0.4 moved off the LangChain wrapper route our 1.4 attempts
  used. The Instructor and LiteLLM adapters are the paths worth retesting.
- **Does not apply:** RAGAS synthetic test-set generation, multi-turn and agent
  metrics. At this scale the 8-query golden set is better expanded by hand.

## Concepts

**Retrieval vs generation.** Good RAG evaluation scores the retriever and the
generator separately so a failure can be located. Our known failures show why:
Story 1.4's `oci-compute-shape` problem was a generation-side primacy-bias failure
with correct retrieval, and Story 1.5's reranker fixed it.

**Metric catalogue** (RAGAS names unless noted):

| Metric | Layer | Needs reference answer | Needs LLM judge | Notes for our corpus |
|---|---|---|---|---|
| Faithfulness | generation | no | yes | Fraction of answer claims supported by retrieved context. Measures grounding, not correctness. |
| Response (answer) relevancy | generation | no | yes (+ embeddings) | Does the answer address the question. |
| Context precision | retrieval | yes (reference variant) | LLM variant; non-LLM and ID-based variants exist | Ranking-aware: relevant chunks should come first. |
| Context recall | retrieval | yes | yes by default | Did retrieval cover what the reference answer needs. |
| String Presence / Exact Match | generation | yes | no | Closest to our keyphrase-match harness. Verify the semantics match before relying on it. |
| Hit@k, Recall@k, MRR (custom) | retrieval | needs known-relevant doc/chunk per query | no | Plain IR metrics. Hit@k = any relevant result in top k. MRR = 1 / rank of first relevant. |
| Aspect critic / rubric (RAGAS general purpose) | either | optional | yes | Custom pass/fail or scored criteria. |

**Faithfulness is not correctness.** A wrong answer that repeats text from a retrieved
chunk can still score as faithful. Our known A1.Flex answer is grounded in a retrieved
"shapes considered" chunk. Observed in 1.4.2 (notebook 04, Step 4) and again in 1.6.2:
the local judge scored the wrong A1.Flex answer 0.50 and the right E2.1.Micro answer
0.67 on the same context (see Test Results). A non-answer ("the context does not
mention...") also scored 0.67.

**ID-based metrics.** RAGAS has ID-based context precision that compares retrieved
context IDs with reference IDs, with no judge. Our chunk IDs are content hashes
(Story 1.2), which change when chunk text or chunking changes, so references may need
to be keyed by source document or key phrase instead. Open question for 1.6.3.

## Frameworks compared

| | RAGAS (v0.4) | DeepEval |
|---|---|---|
| Core RAG metrics | faithfulness, response relevancy, context precision / recall | RAG triad (answer relevancy, faithfulness, contextual relevancy) plus contextual precision / recall |
| Reference needed | only for some metrics (e.g. context recall) | triad is referenceless; contextual precision / recall need an expected output |
| Style | experiment-centric; metrics in `ragas.metrics.collections`, scored with `ascore()` / `score()` | pytest-style test cases |
| Judge model | required for LLM metrics; configured via `llm_factory` | required for LLM metrics |

RAGAS v0.4 notes:
- The metrics-centric `evaluate()` + `LangchainLLMWrapper` route is the legacy path
  and is marked deprecated. New code uses `llm_factory(model, client=...)` and the
  collections metrics. Our Story 1.4 attempts used the LangChain / ChatOllama route
  (and needed the `langchain-community==0.4.1` pin).
- Two structured-output adapters: **Instructor** (schema validation with retries) and
  **LiteLLM**. The Ollama example in the adapters page uses Instructor through
  Ollama's OpenAI-compatible endpoint, while the selection guide lists local models
  under LiteLLM. Both are documented paths to try.
- The metric docs are versioned. If `pip show ragas` differs from the page being
  read, use the matching docs version.

## Setup

Lab in progress (1.6.2).

**Baseline before the lab (2026-10-03):** `ragas==0.4.3`, `openai==1.109.1`,
`instructor==1.3.2`, `langchain-community==0.4.2` (as pinned in `requirements.txt`),
`litellm` not installed. `make test`: 165 passed, 2 xfailed (234.81s).

**Memory constraint:** WSL2 reports 6.7GiB total (about 4.2GiB available at idle),
well below the 13.85GB host RAM, so no 7B-class local judge (llama3.1 at 4.9GB as
judge crashed WSL2 in 1.4.7). llama3.2 (2.0GB) fits.

**Lab venv (host `.venv`) after setup:** `ragas 0.4.3`, `litellm 1.80.0`,
`openai 1.109.1`, `instructor 1.3.2`, `langchain-community 0.4.1`. `import ragas`,
`from ragas.llms import llm_factory` and `import eai.registrations` all succeed.
`requirements.txt` and the app container are unchanged.

**Finding 1: litellm vs instructor.** A plain `pip install litellm` (1.104.0)
upgraded `openai` to 2.54.0, but `instructor 1.3.2` requires `openai<2`, so
`pip check` failed. Rolled back and resolved with `pip install litellm "openai<2"`
(litellm 1.80.0; `openai` and `instructor` unchanged). ragas 0.4.3 calls
`instructor.from_openai` and `instructor.from_litellm`, both in JSON mode and both
present in instructor 1.3.2, so no instructor bump was needed.

**Finding 2: `import ragas` is broken in the repo as pinned.** `requirements.txt`
pins `langchain-community==0.4.2`, but `ragas==0.4.3` imports
`langchain_community.chat_models.vertexai` at import time and that module was removed
in 0.4.2, so `import ragas` fails in both the host venv and the app container. The
1.4.2 fix was `langchain-community==0.4.1`. `pip` shows what likely moved the pin:
`langchain-experimental 0.4.2` (used by the dormant `SemanticChunkingStrategy`)
requires `langchain-community>=0.4.2`. Nothing caught it because no test imports
ragas. ragas 0.4.3 is the newest release on PyPI (checked 2026-10-03), so there is no
upgrade path. The lab venv runs the 0.4.1 pin with the `langchain-experimental`
conflict knowingly left in place; `langchain_experimental.text_splitter` still imports
(with its sunset warning).

**LiteLLM with Ollama:** use the `ollama_chat/` model prefix (not `ollama/`) and set
the `OLLAMA_API_BASE` environment variable. Pass `litellm.completion` (the function,
not the module) as the client to `llm_factory(..., provider="litellm")`.

**Finding 3: ragas routes on this stack.** The `instructor` route (ragas
`llm_factory` with an async OpenAI-compatible client against Ollama) passes the tiny
probe but fails every Faithfulness call with `1 validation error for
StatementGeneratorOutput ... Field required`: llama3.2 returns the JSON schema itself
instead of data, in Instructor's JSON mode. The `litellm` route returns an un-awaited
coroutine, because `instructor 1.3.2`'s `from_litellm` only treats a client as async if
`inspect.isawaitable()` is true, which it is not for `litellm.acompletion`; a sync
`litellm.completion` client works only with `generate()`, while the metrics call
`agenerate()`. A small subclass of ragas's `InstructorBaseRagasLLM` that asks Ollama for
schema-enforced output (`format` = JSON schema) works with the unchanged Faithfulness
metric (`NativeOllamaLLM`, in `notebooks/06_rag_evaluation.ipynb`).

## Environment and repo findings (found during 1.6.2)

- **`make test` damages the production collection.** `tests/test_vector_db_comparison_quality.py`
  resets and rebuilds the production collection or table of each vector DB (its own
  docstring says so) from chunks built without metadata. Measured 2026-10-04: after the
  file ran, `capstone_docs` went from 464 total / 98 `doc_type=primary` to 451 / 0, so the
  pipeline's `doc_type="primary"` filter matches nothing and answers become "the context
  does not contain it". `make rag-demo` restores it. Before the restore, the known-answer
  run passed 2 of 8 (only the two weak keyphrases); after it, 7 of 8. Run `make rag-demo`
  after any `make test` and before any evaluation. The test is skipped when Qdrant and
  pgvector are down, which hides the problem. A fix on its own branch would give the
  test dedicated collections and tables (all three adapters accept a name override).
- **`tests/test_generation_quality.py` had been replaced** by a near-copy of the retrieval
  tests in commit `aea6071` (1.5.5); restored on `fix/1.6.2-restore-generation-quality-tests`.
- **`tests/test_ingestion_e2e.py` failed in isolation** (5 failed, nothing loaded from the
  fixtures) but passed inside the full suite. Confirmed cause: the file never imports
  `eai.loaders`, which registers the loader plugins, so it only worked through other test
  modules' import side effects. With `import eai.loaders  # noqa: F401` added, all 5 pass
  alone (80s) and the full suite passes (165 passed, 2 xfailed on the lab branch). The fix
  is on its own branch, `fix/test-isolation`.
- **The reranker model is reloaded on every `rerank()` call** (16 "Loading weights"
  progress bars for 8 questions in the first notebook version, which ran the reranker
  twice per question). The notebook now captures the pipeline's own reranked chunks, and
  with the cross-encoder cached in `eai/reranking.py` (separate branch,
  `perf/cache-cross-encoder`) Step 4 loaded it once for all 8 questions: one progress
  bar, against 16 before.
- **Memory:** WSL2 sat at 1.2 to 2.0GiB of swap during runs; 20 tiny judge calls took
  about 100 seconds.

## Implementation

Not started (1.6.3 and 1.6.4).

## Decisions

**Judge model options**

| Option | Pros | Cons / unknowns |
|---|---|---|
| A. Local llama3.2 through the v0.4 collections path | free, private, no new service | structured-output failure from 1.4 may persist; unqualified scores can mislead |
| B. Cloud judge (Ragas supports several providers through `llm_factory`) | far more capable structured output | cost, data leaves the machine, API key handling |
| C. No LLM judge | deterministic, fast, runs in CI | no faithfulness or relevancy scoring |

**Recommendation (confirmed by the 1.6.2 gate result below).** Make a judge-free
baseline the always-on layer: the existing keyphrase harness plus Hit@k, Recall@k and
MRR on retrieval, run through the real pipeline at production `top_k`. RAGAS LLM
metrics stay an optional layer, enabled only with a judge that passes qualification.

**Judge qualification gate (1.6.2).** A judge is usable only if:
1. structured-output success rate is high over repeated runs (malformed output counts
   as an error, never as a score),
2. its scores agree with the known verdicts on the 8-query set, and
3. results are stable across repeats at `temperature=0`.

**Gate outcome (llama3.2, 2026-10-04): not met. Do not adopt RAGAS LLM metrics with
the local judge.**
- Structured output: met only through a custom route. The `instructor` and `litellm`
  routes fail (Finding 3). `NativeOllamaLLM` gave 20/20 on the probe and 0 errors in 24
  Faithfulness calls.
- Agreement with the known verdicts: not met. Correct answers scored 0.33 (OCI), 0.67
  (supervised vs unsupervised, RAG) and 0.83 (extra_hosts), and the wrong A1.Flex answer
  scored 0.50 against 0.67 for the right one, so the judge barely separates them.
- Stability: not met. Run-to-run spread reached 0.50 at `temperature=0`.
The variant check (`seed=0`, `num_ctx=4096`, Step 6b) gave identical scores, so this
outcome stands.

**Options if an LLM judge is wanted later:** a cloud judge (cost, data leaves the
machine, API key handling), or a stronger local model, which the 6.7GiB WSL2 limit
rules out for now.

**Inputs for 1.6.3:** return the retrieved chunk text from `answer_question()` (it
returns only the answer and source filenames today); build the golden dataset with
keyphrases written for answer wording, not chunk text; add the retrieval metrics;
treat the "RAG" and "attention" keyphrases as weak.

**Repo dependency decision.** Because RAGAS LLM metrics are not adopted, the
recommended path is to remove `ragas` from `requirements.txt` (it cannot be imported as
pinned) and not add `litellm`. If a cloud judge is adopted later, add ragas back in an
optional evaluation requirements file and resolve the conflict then. Background: ragas 0.4.3 needs
`langchain-community<0.4.2`, while `langchain-experimental 0.4.2` (dormant
`SemanticChunkingStrategy`) needs `>=0.4.2`, and no newer ragas exists. Options: drop
`langchain-experimental` and the dormant strategy, keep evaluation dependencies out of
the main requirements, or wait for an upstream ragas fix. If RAGAS is not adopted,
remove `ragas` from `requirements.txt`, since it is pinned today but cannot be
imported. Whichever path is chosen, any pinned package the project keeps should have an
import smoke test so pin drift fails loudly.

## Test Results

All runs: llama3.2 as judge, production config (vector mode, reranker on, `top_k=5`,
`doc_type=primary`), production collection re-indexed with `make rag-demo` first.

**Judge probe** (20 calls per route, tiny schema, known correct verdict `False`):

| Route | Valid | Correct verdict | Time | Note |
|---|---|---|---|---|
| instructor | 20/20 | 20/20 | about 100s | passes the tiny schema |
| litellm | 0/20 | 0/20 | 16s | returns an un-awaited coroutine |
| native Ollama (control) | 20/20 | 20/20 | about 106s | schema-enforced output |
| native-ollama (ragas-compatible) | 20/20 | 20/20 | about 106s | `NativeOllamaLLM` |

**Known-answer run through the real pipeline:** keyphrase pass 7 of 8. The failing case
is "What Python version is used for local development?" (answer: the context does not
mention it); whether `3.12.13` is still in `notes/` has not been checked. Answers and
sources for the other seven read correctly, including OCI (`VM.Standard.E2.1.Micro`
from five `oci-compute.md` chunks).

**Faithfulness** (8 queries x 3 repeats): the `instructor` route produced 24 errors out
of 24 (schema echoed), the `litellm` route a `TypeError` (synchronous client). The
`native-ollama` route produced 0 errors:

| Query | Keyphrase | Mean | Spread |
|---|---|---|---|
| extra_hosts | pass | 0.83 | 0.25 |
| git files owned by root | pass | 1.00 | 0.00 |
| venv in the Dev Container | pass | 1.00 | 0.00 |
| supervised vs unsupervised | pass | 0.67 | 0.00 |
| why RAG exists | pass | 0.67 | 0.00 |
| self-attention | pass | 1.00 | 0.00 |
| OCI compute shape | pass | 0.33 | 0.00 |
| Python version | fail | 0.67 | 0.50 |

Gate: zero errors met; spread at most 0.1 not met (max 0.50); mean at least 0.8 on
keyphrase-pass rows not met (min 0.33).

**Faithful but wrong (OCI):** wrong answer (A1.Flex) mean 0.50 (0.5 x 3), right answer
(E2.1.Micro) mean 0.67 (0.67 x 3), against the same retrieved context.

**Variant check** (`seed=0`, `num_ctx=4096`, Step 6b): identical scores. The correct OCI
answer scored 0.33 in all 3 repeats, the wrong A1.Flex answer 0.50 and the right
E2.1.Micro answer 0.67. A fixed seed and a larger context window changed nothing, so
these errors are systematic and not run-to-run noise. Whether Ollama's default context
window was already 4096 was not checked.

**Reproducibility:** a second notebook session after re-indexing reproduced every
Faithfulness mean and spread in the table above, including the spread on the
extra_hosts and Python-version rows.

## Known Limitations / Open Questions

- The lab's golden set is 8 queries: the 7 cases in `tests/test_retrieval_quality.py`
  plus the Python-version query from notebook 04. Their keyphrases were written for
  chunk text, not answer wording. Expanding it by hand is more realistic than RAGAS
  synthetic test generation, which would need a capable generator model.
- `NativeOllamaLLM` has only been exercised with Faithfulness; other metrics use other
  schemas.
- Answer relevancy needs embeddings in addition to the judge. Wiring is unverified.
- `litellm` is an extra dependency. At 1.80.0 it coexists with the pinned `openai` and
  `instructor` only because of the `openai<2` bound; newer releases (1.104.0 observed)
  require `openai` 2.x. It must be pinned and verified in a fresh venv if kept.
- Adopting ragas hits the repo-level `langchain-community` conflict described under
  Setup (Finding 2) and Decisions.

## Status

1.6.1 Study complete. 1.6.2 Lab: results in and the gate decision recorded (local
llama3.2 judge not adopted). Remaining: the `requirements.txt` cleanup, and the
repo fixes found along the way, each on its own branch (generation tests restored, e2e
loader import, comparison-test isolation, cross-encoder cache). Next: 1.6.3 Build
(judge-free harness).

## Sources (docs as read 2026-10-03)

RAGAS
- https://docs.ragas.io/en/stable/concepts/metrics/overview/
- https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/
- https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/
- https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_precision/
- https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_recall/
- https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/answer_relevance/
- https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/traditional/
- https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/general_purpose/
- https://docs.ragas.io/en/stable/concepts/datasets/
- https://docs.ragas.io/en/stable/concepts/experimentation/
- https://docs.ragas.io/en/stable/tutorials/rag/
- https://docs.ragas.io/en/stable/getstarted/quickstart/
- https://docs.ragas.io/en/stable/howtos/migrations/migrate_from_v03_to_v04/
- https://docs.ragas.io/en/stable/howtos/llm-adapters/
- https://docs.ragas.io/en/stable/howtos/customizations/customize_models/
- https://docs.ragas.io/en/stable/howtos/applications/align-llm-as-judge/

Other
- DeepEval RAG triad: https://www.deepeval.com/guides/guides-rag-triad
- Recall@K and MRR: https://www.pinecone.io/learn/offline-evaluation/
- Hit Rate and MRR: https://docs.evidentlyai.com/metrics/explainer_recsys
- Faithfulness vs accuracy: https://redis.io/blog/get-better-rag-responses-with-ragas/
- Local judge reliability (blog, secondary): https://oneuptime.com/blog/post/2026-08-31-ragas-local-llm-invalid-json/view
- LiteLLM Ollama provider: https://docs.litellm.ai/docs/providers/ollama
- `ollama_chat` prefix and `OLLAMA_API_BASE`: https://google.github.io/adk-docs/agents/models/ollama
- ragas 0.4.3 / `langchain-community` 0.4.2 import break (third-party reports): https://github.com/decko/raki/pull/337 and https://pypi.org/project/ragas-openttt/
