# RAG Evaluation Frameworks (RAGAS, DeepEval, custom metrics) — Story 1.6

> Sub-task 1.6.1 (Study), written 2026-10-03. Study-stage notes: nothing has been
> installed or run yet. Sections for Setup / Implementation / Test Results are filled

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
"shapes considered" chunk, so faithfulness may not flag it. This is a hypothesis to
test in 1.6.2, not a finding.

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

Lab in progress (1.6.2). Existing pins from Story 1.4: `ragas==0.4.3`,
`langchain-community==0.4.1`. Baseline before the lab (2026-10-03): `openai==1.109.1`,
`instructor==1.3.2`, `litellm` not installed, suite 165 passed / 2 xfailed.

Memory constraint: WSL2 reports 6.7GiB total (about 4.2GiB available at idle),
well below the 13.85GB host RAM, so no 7B-class local judge (llama3.1 at 4.9GB as
judge crashed WSL2 in 1.4.7). llama3.2 (2.0GB) fits.

Dependency conflict found: a plain `pip install litellm` (1.104.0) upgraded `openai`
to 2.54.0, but `instructor 1.3.2` (pulled in by ragas) requires `openai<2`, so
`pip check` fails. Resolution is recorded below once settled.

## Implementation

Not started (1.6.3 and 1.6.4).

## Decisions (provisional, confirm before committing)

**Judge model options**

| Option | Pros | Cons / unknowns |
|---|---|---|
| A. Local llama3.2 through the v0.4 collections path | free, private, no new service | structured-output failure from 1.4 may persist; unqualified scores can mislead |
| B. Cloud judge (Ragas supports several providers through `llm_factory`) | far more capable structured output | cost, data leaves the machine, API key handling |
| C. No LLM judge | deterministic, fast, runs in CI | no faithfulness or relevancy scoring |

**Provisional recommendation.** Make a judge-free baseline the always-on layer:
the existing keyphrase harness plus Hit@k, Recall@k and MRR on retrieval, run through
the real pipeline at production `top_k`. Treat RAGAS LLM metrics as an optional layer,
enabled only if a judge passes qualification in 1.6.2.

**Judge qualification gate (1.6.2).** A judge is usable only if:
1. structured-output success rate is high over repeated runs (malformed output counts
   as an error, never as a score),
2. its scores agree with the known verdicts on the 8-query set, and
3. results are stable across repeats at `temperature=0`.

**1.6.2 test matrix.** {Instructor, LiteLLM} x {llama3.2, optionally one other model
that fits in RAM}. Start with Faithfulness and a tiny fixed-schema probe call before
running full metrics.

## Test Results

N/A for this sub-task (study only, no code run).

## Known Limitations / Open Questions

- The golden set is 8 queries. Expanding it by hand is more realistic than RAGAS
  synthetic test generation, which would need a capable generator model.
- Answer relevancy needs embeddings in addition to the judge. Wiring is unverified.
- Whether the LiteLLM adapter passes a stricter schema to Ollama is unverified.
- `litellm` would be another dependency to pin and verify in a fresh venv.

## Status

1.6.1 Study complete. Next: 1.6.2 Lab (`notebooks/06_rag_evaluation.ipynb`).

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