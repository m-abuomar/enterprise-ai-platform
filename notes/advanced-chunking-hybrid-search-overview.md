# Advanced Chunking & Hybrid Search — Study Notes + Outcome (Story 1.5)

Phase 1 (Enterprise RAG Foundation), Sprint 6. Sections 1-5 are the original 1.5.1 study notes (no code changes at that point); the closing sections at the end record what was built and the final outcome.

## Why this matters

Story 1.4 left one open limitation: for the `oci-compute-shape` query, ranking is affected by primacy bias (the wrong-but-similar chunk outranks the correct one). This story looks at two levers: how documents are chunked, and whether adding keyword (BM25) retrieval alongside vector retrieval fixes exact-term queries such as `E2.1.Micro` vs `A1.Flex`.

## 1. Advanced chunking

### Strategies covered
| Strategy | Idea | Notes |
|---|---|---|
| Fixed-size | Split every N characters/tokens with overlap | Baseline; cheap, ignores structure |
| Recursive | Split on paragraph, then sentence, then word boundaries until chunks fit | Good default; respects structure cheaply |
| Semantic | Split where embedding similarity between adjacent sentences drops | Extra embedding cost; see caveats below |
| Parent-child / hierarchical | Retrieve small chunks, return the larger parent for context | Candidate for short notes files |

### Caveats to weigh (from the reading)
- Semantic chunking costs extra compute and does not always beat simple recursive splitting on benchmarks.
- Our corpus is mostly short, structured notes files rather than long prose, which may reduce the benefit of semantic splitting.

**Decision (resolved in Story 1.5):** keep the existing default chunking strategy as the one in use. `SemanticChunkingStrategy` is implemented and tested but kept dormant: it is not used and not enabled by default. The lab (1.5.2) showed no measured benefit on this corpus of short, structured notes, which matches the caveats above. See Known Limitation at the end.

## 2. Hybrid search

### Components
- **Dense (vector) retrieval:** what we already have (Chroma / Qdrant / pgvector adapters).
- **Sparse (keyword) retrieval:** BM25 via `rank_bm25` (`BM25Okapi`, `get_scores()`, `get_top_n()`), or LangChain's `BM25Retriever` wrapper.
- **Fusion:** combine the two ranked lists into one.

### Reciprocal Rank Fusion (RRF)
```
score(doc) = sum over each ranked list of 1 / (k + rank(doc))
```
- Uses ranks only, so BM25 scores and cosine similarities never need normalizing.
- `k` controls how sharply top ranks are rewarded; larger `k` flattens differences between ranks.
- The video used **k = 60**, the common default from the original RRF paper. Start there and make it configurable (`hybrid_search:` config section).

### Reranker (optional third stage)
- A cross-encoder rescoring the top-N fused candidates.
- Small cross-encoders (MiniLM class) are generally CPU-viable for a modest candidate set; larger ones need a GPU or API.
- **Feasibility on this machine: untested at study time.** Treated as a stretch item then; it was later implemented (1.5.4) and became the production fix. See Outcome below.

## 3. Evaluation

- The video evaluated with **NDCG@10** (ranking quality in the top 10, weighting higher positions more).
- With our small known-answer set (one correct chunk per query) this reduces to a function of where that chunk lands. Pair it with hit rate and MRR.
- Plan: grow the labelled query set to roughly 10-20 queries before comparing pure-vector vs hybrid.

## 4. Relation to the Story 1.4 primacy-bias limitation

- BM25 should favour the exact keyword match (`E2.1.Micro`), which embeddings blur; hybrid is a plausible mitigation.
- Chunking may also matter if the shape names sit in the same chunk and dilute each other.
- Status: **confirmed in 1.5.3.** Tested via the real answer_question() pipeline
  (not just retrieval rank) at production top_k=5: pure vector consistently
  answers incorrectly (A1.Flex), hybrid consistently answers correctly
  (E2.1.Micro), across both real Story 1.4 test queries, temperature=0.0,
  repeated 3x. 1.5.2's lab notebook's rank-only comparison underestimated this —
  see notebook section 9 and 1.5.3's Jira comment.
- **Update (1.5.4):** reranking alone fixes the failure in every mode, including plain vector. The final production default is `reranker.enabled: true` with `mode: vector`; hybrid search is not needed on its own. See Outcome below.

## 5. Shortlist for 1.5.2 (Lab)

**Chunking**
1. Recursive (baseline)
2. Semantic or parent-document retrieval (challenger; decide after the caveats above)

**Hybrid search**
1. BM25 (`rank_bm25`) + vector, fused with RRF at k = 60
2. Same with different `k` / candidate depth (tuning)
3. Stretch: small cross-encoder reranker, only if hybrid alone does not fix the ranking

**Evaluation**
- NDCG@10, hit rate, MRR on an expanded labelled query set

## Outcome (Story 1.5 closing)

**Primacy-bias status: RESOLVED.** The Story 1.4 failure (llama3.2 answering
"A1.Flex" instead of "E2.1.Micro" despite correct retrieval) is fixed in
production by `reranker.enabled: true` with `retrieval.mode: vector`.

- **Reranking alone fixes it**, in every retrieval mode, including plain vector
  search. This is the simplest fix, and not the hybrid search the Story was
  originally scoped around.
- **Hybrid search (BM25 + RRF)** also fixes it through the real pipeline at
  production `top_k`, `temperature=0`, repeated. It is implemented and available, but
  on its own it is a wash: it helps one real query's rank and hurts another's, a
  known RRF equal-weighting trade-off that is regression-tested.
- **1.5.2's "inconclusive" verdict was corrected in 1.5.3.** Rank comparison alone
  missed what the end-to-end pipeline showed.
- **Bugs found and fixed:** BM25's tokenizer collapsing dotted compound strings such
  as `VM.Standard.E2.1.Micro` into one token (1.5.2); `mode`'s parameter default
  shadowing `config.retrieval.mode` and a stale test mock (both CI-caught, 1.5.4); a
  missing `eai.loaders.formats` import in `test_vector_db_comparison_quality.py`, the real
  cause of the earlier unexpected xpass (1.5.5); and, found late in 1.5.6 via live
  `make rag-query` checks, `DEFAULT_CONFIG_PATH` in `eai/settings.py` pointing one directory too
  shallow since the 1.2.7 reorg, so `config.yml` had never been read (fixed, with regression
  tests).
- **Production default:** `reranker.enabled: true`, `retrieval.mode: vector`
  (in `config.yml`, merged in 1.5.5).
- **Chroma only:** `VectorDBAdapter.get_all_chunks()` is implemented for Chroma;
  Qdrant and pgvector raise `NotImplementedError`.
- **Determinism:** generation tests and mode/reranker comparisons assume `llm.temperature: 0.0` (the `config.yml` default). Retrieval, BM25, RRF and reranking are deterministic for a fixed index, so any run-to-run variation comes from generation; results at higher temperatures are not comparable.
- **Final suite:** 165 passed, 2 xfailed, 0 xpassed.

## Known Limitation: SemanticChunkingStrategy

Semantic chunking showed no measured benefit in 1.5.2, and `langchain-experimental`
is confirmed sunset/unmaintained. **Decision: keep it, but do not use it or enable
it by default.** It is already implemented and tested, costs nothing to retain, and
may suit a future corpus. The
`DeprecationWarning` is suppressed only at its single import site in
`eai/chunking_strategies/semantic.py`, not globally, with a comment recording the
decision.

## Sources

Chunking
- Chunking walkthrough with code: https://oneuptime.com/blog/post/2026-01-30-document-chunking/view
- Semantic chunking: https://oxylabs.io/blog/semantic-chunking
- 2026 chunking benchmark guide: https://www.premai.io/blog/rag-chunking-strategies-the-2026-benchmark-guide/
- Advanced chunking techniques: https://futureagi.com/blog/advanced-chunking-techniques-for-rag/

Hybrid search
- EnsembleRetriever example (mirror of LangChain docs): https://developers.sber.ru/docs/ru/gigachain/modules/data-connection/retrievers/ensemble
- rank_bm25: https://github.com/dorianbrown/rank_bm25
- LangChain rank_bm25 integration: https://python.langchain.com/docs/integrations/providers/rank_bm25
- Hybrid search tutorial (LanceDB, with Colab): https://blog.lancedb.com/hybrid-search-combining-bm25-and-semantic-search-for-better-results-with-lan-1358038fe7e6
- RRF explained: https://denser.ai/blog/hybrid-search-for-rag/
- Video: The Complete Guide to Hybrid Search in RAG (BM25 + Embeddings + Reranker): https://www.youtube.com/watch?v=XvKiTfd6Xvo