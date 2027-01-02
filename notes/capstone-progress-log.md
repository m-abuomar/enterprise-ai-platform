# Capstone Progress Log — AI Transformation Leader Plan

> Archived reference log for the enterprise-ai-platform capstone. Originally
> generated 2026-09-05, extended through Stories 1.1–1.2 on 2026-09-16, and
> compacted + extended with Story 1.3 on this update. Extended with
> Story 1.5 on 2026-10-03 and Story 1.6 on 2026-10-11 and Story 1.7 on 2026-10-22 and Story 1.9 on 2026-10-25. Stories 1–8 are
> summarized (not re-verified against current repo state); Stories 1.1
> onward are kept closer to full detail since they're recent/active.

- Project folder: `~/projects/enterprise-ai-platform`. GitHub:
  `m-abuomar/enterprise-ai-platform`, cloned via SSH (HTTPS fails — GitHub
  removed password auth).
- 12-stage "AI transformation leader" plan: (1) Foundations, (2) Cloud
  Foundations (OCI/Azure), (3) Data & RAG Foundations, (4) Enterprise RAG,
  (5) MCP, (6) Multi-Agent Orchestration, (7) Auth & Security, (8) API
  Gateway & Microservices, (9) Monitoring & Observability, (10) CI/CD &
  DevOps, (11) AI-103 Certification, (12) AZ-305 + Capstone Launch.
- Separate Phase/Sprint/Story structure layered on top: Phase 0 =
  Foundations, Phase 1 = "Enterprise RAG Foundation". Sprint 4 contains
  Story 1.1 (vector DBs) and Story 1.2 (embeddings & chunking); **Sprint 5
  contains Story 1.3** (Build RAG v1 locally — document ingestion pipeline).
- Each Story has 7 sub-tasks (#6 = Review, #7 = Buffer/Rest); Week/Day
  labels dropped in favor of relative per-parent numbering since progress
  outran the original plan.

## Stories 1–3 (Foundations, ML/LLM fundamentals, local dev env) — COMPLETE

- **Story 1**: WSL2/Ubuntu, Python 3.12.13, Git/GitHub, Docker Desktop, VS
  Code set up; Ruff/pytest/pre-commit tooling added; README/CHANGELOG
  established; full clean-clone reproducibility verified.
- **Story 2**: ML/LLM fundamentals (3Blue1Brown, Illustrated Transformer,
  HF course). `ml_pipeline.py` (sklearn) + `llm_first_call.py` (first
  Ollama call) built and tested. Notebooks committed to git as lab records
  (established convention). Gotcha: stale/future exact-pinned deps in
  `requirements.txt` needed loosening (`==`→`>=`) on a fresh venv.
- **Story 3**: Two interchangeable dev paths established — Docker/Dev
  Containers (recommended, multi-stage Dockerfile, `docker-compose.yml`)
  and plain venv (`scripts/setup-venv.sh`, pinned `python3.12`). Ollama
  reachable from the container via `host.docker.internal`. CI
  (`.github/workflows/dev-env.yml`) verified to catch real breakage.
  Pre-commit: Ruff + `check-env-sync`. **Documentation strategy set here**:
  repo (`notes/`, `docs/`, README) is the source of truth, not Confluence.

## Story 4 (Data & RAG Foundations) — COMPLETE

First RAG pipeline arc (0.4.1–0.4.7): `rag_stack_hello.py` smoke checks →
Chroma added as a Docker service → `document_loader.py`
(`DirectoryLoader`+`TextLoader`+`RecursiveCharacterTextSplitter`,
800/100 defaults) → `vector_store.py` + `rag_pipeline_v0.py` (full
load→chunk→embed→store→retrieve loop) → 8-query known-answer retrieval
test set (7/8 hit; one accepted limitation, a decision chunk diluting
embedding quality) → `notes/rag-stack-overview.md` reorganized, README
"RAG Pipeline (v0)" section added.

**Real bug found+fixed**: chunk IDs hashed the full source path, causing
duplicates when the same file was indexed from both container and host
venv paths (different absolute paths) — fixed by hashing filename only.

## Stories 5–8 (Cloud Foundations: OCI + Azure) — COMPLETE

- **Story 5 (OCI IAM foundations)**: `infra/oci/` Terraform module —
  dedicated compartment, IAM group, policy (narrowed from broad
  `manage all-resources` to scoped resource-family statements).
  `scripts/verify-oci-infra.sh` + `make oci-*` targets. First
  `docs/portfolio-highlights.md` entry.
- **Story 6 (OCI networking)**: VCN (10.0.0.0/16) + public subnet
  (10.0.1.0/24), Internet Gateway, route table, security list (SSH/22
  only). Gotcha: IGW delete fails with 409 if a route table still
  references it. Private subnet/NAT deferred until a real backend
  instance exists.
- **Story 7 (OCI compute)**: original target shape (VM.Standard.A1.Flex,
  Ampere) proved unavailable under Always Free capacity the entire
  Story — **deliberate final decision**: provisioned on
  VM.Standard.E2.1.Micro instead, Terraform kept A1-ready
  (commented-out config) for later. `scripts/wait-for-a1-capacity.sh`
  retry-loop launcher built for the capacity/rate-limit/timeout
  failures hit along the way (retired in Story 1.8.7; `scripts/launch-oci-instance.sh` replaced it). Dedicated SSH key pair, separate from the
  IAM signing key.
- **Story 8 (Azure, comparative/learning only)**: AZ-900 completed;
  `infra/azure/` — single tagged resource group via personal CLI auth
  (no Service Principal — no automation use case in scope). Matching
  `make azure-*` tooling mirrors the OCI pattern. OCI remains the sole
  deployment target.

**Cert tracker note**: AI-900/AI-102 retired 30 Jun 2026 → AI-901/AI-103
(beta). Renamed across all trackers + README.

## Story 1.1 (Vector databases — Chroma, Qdrant, pgvector) — COMPLETE

First Story under Phase 1/Sprint 4. Qdrant + pgvector added as Docker
services alongside Chroma; `vector_store_qdrant.py`/`vector_store_pgvector.py`
built matching the existing interface; `vector_db/base.py` — shared
`VectorDBAdapter` interface, comparison runner refactored to loop over
`get_all_adapters()`. 28 mocked unit tests + live known-answer tests.
`notes/vector-databases-overview.md` reorganized into the topic-based
structure (Summary/Concepts/Setup/Implementation/Decisions/Test
Results/Known Limitations/Status) — the template every subsequent
Story's notes file follows.

**Real bugs found+fixed**: qdrant-client 1.19.0 removed `.search()` →
`.query_points()`; Chroma insert timing inflated by absorbing the
one-time model-load cost (fixed by pre-warming); stale duplicate chunks
from global-index-based chunk IDs shifting whenever `notes/` changed
(mitigated via `reset()`-before-run in the comparison script only —
root cause not fixed until 1.2.3's content-hash IDs).

**Known limitation, documented not fixed**: Chroma's L2 distance
ranked one known-answer query differently than Qdrant/pgvector's
cosine metric — `xfail`'d with reasoning inline (this specific case,
`oci-compute-shape`, has an extensive further history — see Story 1.3
below).

## Story 1.2 (Embeddings & chunking strategies) — COMPLETE

Second Story, Phase 1/Sprint 4. Self-registering plugin pattern
established across three swap points — `chunking/base.py`/`chunking/strategies/`
(recursive, token), `embeddings/base.py`/`embeddings/providers/`
(sentence_transformers 384-dim default, ollama 768-dim comparison) —
mirrored later for vector DB adapters. Content-hash chunk IDs
(`make_chunk_id`) replace 1.1.4's fragile index-based scheme;
`reconcile_source_chunks()` diffs old/new chunk IDs per document on
re-ingestion, deleting orphans and upserting the rest.

**1.2.6 (Review)** resumed from an interrupted prior session's handoff
document — treated its "already done" claims as unverified rather than
trusted, and that discipline caught real drift: a test file claimed
migrated that wasn't, 3 more test files missing from the handoff's own
file list, a measurement script that would have broken on next manual
run, and a CI gap (missing `PGVECTOR_PASSWORD` + a container-startup
race condition) silently causing 2 tests to skip rather than fail.
Vector DB choice made genuinely config-selectable
(`get_adapter(config.vector_db, embedder)`, reversing 1.1's hardcoded
Chroma). Config split into `.env` (secrets/deployment) + `config.yml`
(version-controlled tunables), via new `settings.py`
(`DeploymentSettings`/`AppConfig`) — deliberate choice over one merged
settings object, matched to this project's actual scale.

**1.2.7** reorganized the entire codebase: `src/` → `src/eai/`
(importable as `eai.*` via `PYTHONPATH=src`, not `src.eai.*` — not a
real installable package, just a single containerized app), `eai/scripts/`
for CLI tools, top-level `labs/` for early learning scripts. An initial
VS Code GUI move only relocated files without fixing imports — reverted
cleanly and rebuilt via one deterministic, mock-tested script instead of
layering fixups. 5 unused `llama-index`/`openai` dependencies removed
after a grep confirmed they were unneeded. Final state: 89 passed, 1
xfailed, 0 errors — the cleanest result yet.

**Workflow pattern this Story cemented**: verify a handoff/resume
document's claims against actual file content and actual test runs,
never trust the summary at face value.

## Story 1.3 (Build RAG v1 locally — document ingestion pipeline) — COMPLETE

Phase 1/**Sprint 5**, following directly from Story 1.2. Extended
ingestion from `.txt`/`.md`-only raw-text loading to a genuine
multi-format architecture — the fourth self-registering plugin swap
point, matching chunking/embedding/vector-DB-adapter's pattern.

- **1.3.1 (Study)** — surveyed LangChain per-format loaders vs.
  `unstructured`'s `partition()`; chose per-format loaders (matches the
  existing plugin pattern, smaller dependency footprint per format).
  Compared `reconcile_source_chunks()` against LangChain's
  `index()`/`RecordManager` — kept the existing approach, flagged the
  one real gap (deleted-source-file detection) for later. Caught and
  fixed several stale LangChain doc links mid-research (a docs-site
  restructure had removed/moved multiple pages).
- **1.3.2 (Lab)** — built `tests/fixtures/generate_sample_docs.py`
  (pure-Python, `fpdf2`/`python-docx`, no system deps) generating one
  fixture per format; explored extraction quality/metadata across all
  four loaders plus Markdown `mode="single"` vs `mode="elements"` in a
  notebook. Gotchas: fpdf2's core fonts are Latin-1 only (em dash broke
  PDF generation — used a plain hyphen instead); an unresolvable
  `en_core_web_sm` pin broke the CI Docker build despite working
  locally (confirmed unused, removed).
- **1.3.3 (Build)** — `DocumentLoader` ABC + `@register_loader` +
  `get_loader_for_path()` registry (`document_loader.py`, renamed to
  `loaders/base.py` mid-Story to resolve a naming collision);
  `eai/loaders/` package (`pdf.py`, `docx.py`, `markdown.py`, `text.py`).
  The rewrite silently dropped the old `load_documents()` directory
  walker `rag_pipeline_v0.py` depended on, breaking the pipeline —
  restored via a scoped compatibility shim, surfacing 5 distinct root
  causes along the way (stale import path, the missing function itself,
  an initial shim that wrongly excluded `.md`, a `Path(__file__).parent`
  depth bug from the 1.2.7 reorg, and a stale Docker image masking an
  already-correct `PYTHONPATH` Dockerfile change).
- **1.3.4 (Build, continued)** — real multi-format `load_documents()`
  (`IngestionResult` reporting, per-file error isolation, all four
  formats dispatched via the registry); `.md` migrated from raw-text
  reading to the `MarkdownLoader` plugin; `VectorDBAdapter.get_all_known_sources()`
  (Chroma/Qdrant/pgvector) + orphan-cleanup wiring in `run_pipeline()`,
  closing the deleted-source-file gap flagged in 1.3.1;
  `get_chunking_strategy_from_config()` added for symmetry with the
  embedder's existing config-first resolution.

  **Found and fixed a genuinely data-loss-shaped bug**: initial orphan
  cleanup used each loader's raw, invocation-dependent `source` path
  string as identity — differing between a relative-path host run and
  an absolute-path container run of the same file, causing every
  previously-indexed document to look "deleted" on a differently-invoked
  run. No content was actually lost (re-ingestion happened in the same
  pass), but the mechanism could have silently destroyed real indexed
  content elsewhere. Fixed by normalizing `source` to the bare filename.

  **Process incident**: an entire fully-verified round of this work
  (confirmed via repeated `make rag-demo`/`make test` runs) was
  discovered, a session later, to have never actually been committed —
  `git log` showed only 1.3.3 commits. Root cause never conclusively
  pinned down. **Adopted practice going forward: commit immediately
  after each verified-working step, not after accumulating several** —
  a manual test pass is not durable, only a commit is.
- **1.3.5 (Test)** — `tests/test_loaders.py` (mocked per-loader unit
  tests), `tests/test_ingestion_e2e.py` (live multi-format ingestion +
  retrieval against real Chroma, including `real_world.pdf` — NISTIR
  7136, a public-domain NIST report, for genuine extraction-quirk
  testing beyond the synthetic fixtures), extended
  `test_document_loader.py` (unsupported-extension reporting, error
  isolation via `corrupted.pdf`, a source-normalization regression
  test) and `test_rag_pipeline.py` (dedicated orphan-cleanup-deletion
  coverage, previously manual-only). `pyproject.toml` `filterwarnings`
  added to suppress the known `langchain-community` sunset deprecation
  warning (flagged as a real dependency-health follow-up, not silently
  ignored — no standalone replacement exists yet for 3 of 4 loaders).

  **`oci-compute-shape` resolve → reopen, a genuinely interesting
  finding**: this known-answer test case (Chroma L2 ranking limitation,
  documented since 1.1.5) resolved after the `.md`→`MarkdownLoader`
  migration changed `oci-compute.md`'s chunk boundaries (confirmed
  across 4+ runs, `xfail` removed) — then reopened one round later for
  an *unrelated* reason: `notes/rag-v1-ingestion-overview.md` itself,
  part of the same indexed corpus, grew detailed content about this
  very limitation and began out-ranking the real answer document.
  Diagnosed as **corpus self-reference pollution** — a distinct failure
  mode from the original distance-metric issue, not a regression of it.
  `xfail` restored with an updated reason. Open question, not resolved:
  should process/meta documentation be excluded from a RAG system's own
  indexed corpus?
- **1.3.6 (Review)** — `run_pipeline()`'s `strategy`/`adapter` made
  override-able, matching the existing `embedder` pattern.
  `rag_pipeline_v0.py`→`rag_pipeline.py`, `measure_1_2_5.py`→
  `measure_chunking_and_batching.py` (both names had drifted from what
  the files do — same reasoning as dropping Week/Day labels earlier).
  New `eai/registrations.py` — single bootstrap import for all four
  plugin-registration packages, added after the same "forgot one
  registration import" mistake independently hit three separate files
  (`rag_pipeline.py`, `measure_chunking_and_batching.py`,
  `vector_db_comparison.py`) — a structural fix to the whole bug class,
  not three separate patches. Also found and fixed, while smoke-testing
  post-rename: two more `Path(__file__).parent`-depth errors in
  `vector_db_comparison.py` (its `notes_dir` and a separate
  `RESULTS_PATH` constant) left over from the 1.2.7 reorg — both
  scripts now assert a non-empty document count immediately after
  loading, so a similar regression fails loudly instead of silently
  producing empty output. `notes/rag-v1-ingestion-overview.md`
  reorganized into the topic-based structure. `ruff check`/`ruff format
  --check` clean. README, CHANGELOG, `docs/portfolio-highlights.md`
  all updated. Final verified state: `make test` → 112 passed, 2
  xfailed (Chroma-vs-Qdrant from 1.1.5, and `oci-compute-shape`), 0
  failed, 0 errors, 0 warnings.

**Story 1.3 summary**: document ingestion now supports PDF, DOCX,
Markdown, and plain text through the same self-registering plugin
pattern used for chunking/embeddings/vector-DB-adapters, with resilient
per-file error handling and automatic orphan-chunk cleanup for deleted
sources. Three findings worth carrying forward as lessons, not just
bug fixes: a data-loss-shaped bug caught before reaching production
data, a subtle and correctly-diagnosed RAG corpus-self-reference
failure mode, and a process failure (uncommitted verified work) that
led to an adopted practice change.

## Story 1.4 (RAG v1 — retrieval + generation, basic evaluation) — COMPLETE

Phase 1/Sprint 5, following directly from Story 1.3. Extends ingestion into a full
retrieve→generate loop, adding the fifth self-registering plugin swap point
(`eai/llm/base.py` + `eai/llm/providers/`), matching chunking/embeddings/
vector-DB-adapter/document-loader's established pattern.

- **1.4.1 (Study)** — retrieval strategy (plain top-k for v1, MMR/hybrid/reranking
  deliberately deferred), RAG evaluation metrics, RAGAS's OpenAI-default judge model
  flagged as a gotcha requiring a local-judge swap.
- **1.4.2 (Lab, `notebooks/04_retrieval_generation_eval.ipynb`)** — `llama3.2` selected
  for generation after `qwen2.5:7b`/`mistral` were ruled out by a genuine hardware
  constraint (WSL2 gets only about 6.7GiB of the 13.85GB host RAM, insufficient for 7B-class models alongside Chroma
  + Jupyter in WSL2 — both models uninstalled). Found and root-caused a corpus-self-
  reference retrieval issue on the `oci-compute-shape` known-answer query (embedding-
  space overlap between `oci-compute.md` and `notes/*-overview.md` files discussing the
  same limitation) — five mitigation options ranked, top two (content restructuring,
  metadata `doc_type` tagging) deferred to 1.4.4. Attempted RAGAS with a local Ollama
  judge — fixed a real `ragas==0.4.3`/`langchain-community` version conflict (pin
  `langchain-community==0.4.1`) — but 3 of 4 metrics failed outright with structured-
  output JSON parsing errors even on a clean, correct answer. Decision: hand-rolled
  keyphrase-match harness adopted as primary eval mechanism; RAGAS documented as
  attempted-not-adopted.
- **1.4.3 (Build)** — `eai/llm/base.py` (interface/registry) paired with
  `eai/llm/providers/` (plugin subpackage; in 1.4.3 it was named to avoid a
  collision with the module name, same issue class as 1.3.3's
  `document_loader.py` rename, and regrouped under `eai/llm/` in Story 1.9). `OllamaProvider`, prompt builder (lifted from the
  notebook), initial `AppConfig` tunables (later restructured in 1.4.4).
  Config-resolution pattern chosen (`chunking/base.py`'s style) after confirming the
  project's four existing plugin swap points use four genuinely different
  conventions — flagged for 1.4.7, not fixed here.
- **1.4.4 (Build, continued)** — Resolved the corpus-pollution question left open
  since 1.3.5: `doc_type` metadata tagging (`infer_doc_type()`, path-based) plus
  Chroma-only query-time filtering.

  **Found and fixed a genuine bug**: `doc_type` wasn't reaching stored chunks because
  `rag_pipeline.py`'s chunking call never passed document-level metadata through at
  all. Content restructuring (tried first, on `notes/vector-databases-overview.md`)
  worked but proved insufficient alone once this Story's own new notes file became
  the next polluter — confirmed `doc_type` tagging as the durable fix.

  `AppConfig` restructured with nested `LLMConfig`/`RetrievalConfig`
  (`config.yml`'s `llm:`/`retrieval:` sections), superseding 1.4.3's flat-field
  sketch. `answer_question()` wired end-to-end (a bug in the first fix attempt —
  unconditionally calling `AppConfig.load()` — caught by its own test). CLI shipped
  (`make rag-query`).

  **Found and thoroughly investigated a real generation-reliability limitation**:
  even with retrieval fully fixed (`doc_type` filtering + `top_k=5`), `llama3.2`
  answers the `oci-compute-shape` query incorrectly, because the correct chunk ranks
  last by embedding distance among retrieved chunks and the model shows primacy bias
  toward earlier, wrong context. Confirmed via both the notebook and the live
  production CLI. Tried and ruled out: `temperature=0`, explicit prompt
  disambiguation. Real fix (reranking) is out of v1 scope — documented as an open
  Known Limitation, not fixed (see `notes/rag-v1-retrieval-generation-overview.md`).
- **1.4.5 (Test)** — Unit coverage for `doc_type` filtering (Chroma where-clause
  translation, Qdrant/pgvector's Chroma-only `NotImplementedError` guards,
  `infer_doc_type()`'s classification rule). A real regression test for the
  chunk-metadata bug, deliberately built without the file's existing
  `make_fake_strategy` helper, since that helper's `**kw` signature would silently
  swallow the exact missing argument being tested for. New live test suite
  (`tests/test_generation_quality.py`) formalizing the generation-reliability
  limitation as a tracked `xfail`, distinct from `test_retrieval_quality.py`'s older,
  differently-caused `oci-compute-shape` `xfail` from 1.3.5.

  Found and fixed two more instances of pre-existing bug classes along the way: a
  second independent occurrence of the chunk-metadata omission (in
  `test_retrieval_quality.py`'s own fixture), and a missing plugin-registration
  import in `test_document_loader.py` (same bug class fixed project-wide in 1.3.6,
  now recurring in a test file).

**Story 1.4 summary**: retrieval + generation is production-wired end-to-end
(`answer_question()`, `make rag-query`), with the corpus-self-reference pollution
question left open since 1.3.5 finally resolved via `doc_type` metadata tagging.
RAGAS was evaluated and deliberately not adopted — a real, evidence-backed build-vs-
buy call, not an abandoned attempt. One significant, thoroughly-diagnosed generation-
reliability limitation (embedding-distance ordering + LLM primacy bias) remains open,
documented, and tracked as a regression test rather than silently accepted; the real
fix (reranking) is scoped to a future Story. Full design writeup, decisions, and known
limitations in `notes/rag-v1-retrieval-generation-overview.md`. Final verified state:
`make test` → 130 passed, 3 xfailed, 0 failed, 0 errors (128 passed, 3 skipped, 2
xfailed in CI — the 3 skips are `test_generation_quality.py`'s live Ollama-dependent
cases, which CI doesn't run).

## Story 1.5 (Advanced chunking + hybrid search) — COMPLETE

Phase 1/Sprint 6, following directly from Story 1.4. Originally scoped around
hybrid search (BM25 + vector) as the fix for the Story 1.4 primacy-bias limitation;
the actual fix turned out to be simpler (see summary).

- **1.5.1 (Study)** — reading list on chunking strategies and hybrid search;
  `notes/advanced-chunking-hybrid-search-overview.md` started.
- **1.5.2 (Lab, `notebooks/05_advanced_chunking_hybrid_search.ipynb`)** — built
  `SemanticChunkingStrategy`, BM25 (`rank_bm25`), and RRF fusion. Found and fixed a
  real bug: BM25's tokenizer collapsed dotted compound strings
  (`VM.Standard.E2.1.Micro`) into one token, so a bare `E2.1.Micro` query never
  matched. Initial verdict, from rank comparison alone on real Story 1.4 queries:
  inconclusive / no clear improvement. **Later corrected in 1.5.3.**
- **1.5.3 (Build)** — wired hybrid search into `answer_question()`
  (`eai/retrieval/keyword.py`, `eai/retrieval/hybrid.py`,
  `VectorDBAdapter.get_all_chunks()` — Chroma-only; Qdrant/pgvector raise
  `NotImplementedError`). **Corrected 1.5.2's verdict** by testing through the real
  pipeline at production `top_k`, `temperature=0`, repeated: hybrid search does fix
  the Story 1.4 primacy-bias failure (pure vector answered "A1.Flex", wrong; hybrid
  answered "E2.1.Micro", correct, consistently).
- **1.5.4 (Build, continued)** — generalized into `RetrievalMode` (`vector` |
  `keyword` | `hybrid` | `all`) plus an independent `config.reranker.enabled`
  (cross-encoder, `eai/retrieval/reranking.py`). **Bigger finding**: reranking alone fixes the
  primacy-bias failure in every mode, including plain vector — the simplest fix, not
  hybrid search as originally scoped. Two real bugs found and fixed (both caught by
  CI): `mode`'s parameter default silently shadowed `config.retrieval.mode` (dead
  config), and a stale test mock survived a config restructure and crashed with
  `NotADirectoryError`.
- **1.5.5 (Test)** — full unit coverage: chunking, keyword search, RRF, reranking,
  `get_all_chunks()` across all three adapters, `_resolve_candidates()` across all
  four modes. **Production default set**: `reranker.enabled: true`,
  `mode: vector`. Both `oci-compute-shape` xfails resolved: the original was pinned
  to its exact failing configuration so it stays a true regression marker, and
  fix-confirmation tests were added. Found and fixed an unrelated bug in
  `test_vector_db_comparison_quality.py` (missing `eai.loaders.formats` import, same class as
  a 1.4.5 finding) — this was the real cause of the earlier mysterious xpass, not the
  1.1.5 Chroma-vs-Qdrant xfail as 1.5.3/1.5.4's Jira comments had wrongly guessed.
  Final: 163 passed, 2 xfailed, 0 xpassed.
- **1.5.6 (Review)** — notes file closed out (outcome + known-limitation sections),
  `SemanticChunkingStrategy` kept with its `DeprecationWarning` suppressed only at its
  single import site, portfolio-highlights and this log updated.
  **Decision: keep `SemanticChunkingStrategy`, but dormant** (not used, not enabled by
  default) despite 1.5.2 finding no measured benefit and `langchain-experimental` being
  sunset/unmaintained — already implemented and tested, zero cost to retain, may suit a
  future corpus.
  Late 1.5.6 finding, via live `make rag-query` checks: `DEFAULT_CONFIG_PATH` in
  `eai/settings.py` was off by one directory since the 1.2.7 reorg, so `config.yml` had
  never been read — `AppConfig.load()` silently used built-in defaults. Hidden because every
  other config.yml value equals its default; `reranker.enabled: true` was the first to differ.
  Fixed, with regression tests.
- **1.5.7 (Buffer/Rest)**: repurposed as a path audit after the 1.5.6 config-path bug. Audited every Path(__file__) constant and hard-coded path string in src/ and tests/; all anchored paths resolve correctly. Found two live tests (test_retrieval_quality.py, test_generation_quality.py) loading notes/ relative to the working directory without checking the result; added a non-empty-load assertion to each. No other changes.

**Story 1.5 summary**: the Story's actual fix is `reranker.enabled=true` +
`mode=vector` — simpler than the hybrid-search pipeline it was named after. Hybrid
search (BM25 + RRF) is implemented and available but is a wash on its own: it helps
one real query's rank and hurts another's, a known RRF equal-weighting trade-off,
regression-tested. The Story 1.4 primacy-bias limitation is **resolved**. Two process
lessons: a rank-only lab comparison gave the wrong verdict and was overturned by an
end-to-end test (the verdict correction is recorded openly, not edited away), and an
earlier Jira attribution of the xpass was wrong and was corrected once the real cause
was found. 1.5.7 was repurposed as a path audit after the 1.5.6 config-path bug: every
`Path(__file__)` constant and hard-coded path string in `src/` and `tests/` was
checked and all resolve correctly, and two live tests that loaded `notes/` without
checking the result gained a non-empty-load assertion. Full writeup in `notes/advanced-chunking-hybrid-search-overview.md`. Final
verified state: 165 passed, 2 xfailed, 0 xpassed (163 after 1.5.5, +2 config-path regression
tests in 1.5.6).
Correction (found in 1.6.2): commit `aea6071` (1.5.5) replaced
`tests/test_generation_quality.py` with a near-copy of `test_retrieval_quality.py`,
so the generation-level tests (two known-answer cases and the
`oci-compute-shape-generation-primacy-bias` xfail) and the 1.5.5 pins were missing
until restored on `fix/1.6.2-restore-generation-quality-tests`. The 163/165 passed
figures above included the duplicated retrieval cases; the corrected suite is
161 passed, 2 xfailed, 0 xpassed.

## Story 1.6 (RAG evaluation) — COMPLETE

- **1.6.1 (Study)**: RAGAS v0.4 (moved off the LangChain wrapper route), DeepEval, a metric
  catalogue and which metrics need no judge model. Notes in `notes/rag-evaluation-overview.md`.
- **1.6.2 (Lab)**: `notebooks/06_rag_evaluation.ipynb`. A judge-qualification gate (structured
  output, agreement with known verdicts, stability at `temperature=0`) was set before running
  anything and **not met** by the local llama3.2 judge: the stock `instructor`/`litellm` routes
  failed, a custom schema-enforced route fixed parsing but correct answers scored 0.33 to 0.83,
  the wrong A1.Flex answer 0.50 against 0.67 for the right one, and repeats spread up to 0.50.
  Decision: no LLM judge, RAGAS not adopted. The lab also found: `make test` was resetting the
  production collection (98 `primary` chunks became 0), `import ragas` fails as pinned, the
  generation tests had been replaced, one test file only passed via import side effects, and the
  reranker reloaded its model on every call.
- **1.6.3 (Build)**: `eai/evaluation/` (golden-set loading, keyphrase/abstention/Hit@k/Recall@k/MRR
  metrics, runner with `pass`/`fail`/`xfail`/`xpass`/`error`, config binding); `answer_question()`
  now returns the retrieved chunk texts; `eval/golden_set.yaml` (9 cases, one `known_failing`).
- **1.6.4 (CLI + baseline)**: `eai.scripts.rag_eval` and `make rag-eval ARGS="..."` (mode/reranker
  overrides, `--compare`, `--repeats`, `--k`, `--strict`), `llm.keep_alive`, result JSON under
  `eval/results/` (git-ignored) and a committed `eval/baselines/baseline.json`.
- **1.6.5 (Test)**: a session-wide guard that fails the test run if `capstone_docs` changes
  (proved with a probe: 483/98 became 484/99), import smoke tests, fake-based tests for the
  untested scripts (small refactors so `check_ollama`, `reset_vector_db`, `check_env_sync` and
  `rag_query` are testable), metrics edge cases, and a live end-to-end golden-set test on its
  own collection. Full suite: 315 passed, 2 xfailed, about 20 minutes.
- **1.6.6 (Review)**: README "RAG Evaluation" section, CHANGELOG, the evaluation write-up with
  baseline/comparison/cutoff results, portfolio entry. The `python-version-local-dev`
  `known_failing` reason ("probably excludes") was checked and replaced: `infer_doc_type()` tags
  `capstone-progress-log.md` as `meta`, so the production `doc_type=primary` filter excludes it by
  design.
- **1.6.7 (Rest/buffer)**: removed `ragas` and the 18 packages only it needed from
  `requirements.txt` (`chore/remove-ragas`), added `requirements-lab.txt` and a note in
  `notebooks/04` and `notebooks/06` for re-running them in a separate venv. Other candidates
  moved to the backlog.

**Story 1.6 summary**: the evaluation is judge-free and deterministic. Baseline (production
config, 3 runs, k=5): 8 pass, 1 xfail, keyphrase 1.00, Hit@5 1.00, Recall@5 1.00, MRR 0.83. The
reranker decides the outcome: with it every mode passes 8 of 8; without it vector passes 2 of 8
and keyword/hybrid 6 of 8. Hit and Recall are already 1.00 at k=3, so on this 9-case set they
cannot detect finer retrieval changes. Removed in 1.6.7: `ragas` and the packages only it needed
(`chore/remove-ragas`). Backlog: a `--top-k` override and candidate-depth sweep, a `live` test marker with
`make test-fast`, and a clearer guard message when `capstone_docs` is absent. Full write-up in
`notes/rag-evaluation-overview.md`.

**Carried forward to Story 1.7 (containerize)** — still open at the end of Story 1.6, none of it
blocking. Grouped by where it fits:

Containerization (the natural home for these):
- **Chroma data is lost when the container is recreated.** `docker-compose.yml` mounts the named
  volume `chroma-data` at `/chroma/chroma`, but the `chromadb/chroma:latest` image starts with
  `run /config.yaml` and declares no volumes, so it may persist somewhere else (likely `/data`).
  Unverified: read `persist_path` from `/config.yaml` in the image and compare with the mount.
  Workaround until fixed: `docker compose up -d --build app` (rebuilds only the app) and
  `make rag-demo` to restore the index. Found in Story 1.6.5.
- **Pin the Chroma image tag** — `chromadb/chroma:latest` (image created 2026-05-05) can change under
  the project; pin a version once the persist path is confirmed.
- **Slow, fragile image build** — a full `pip install` took about 10 minutes (torch alone is
  ~500MB) and one build failed on a corrupted download (hash mismatch, no code change). Options:
  CPU-only torch, pip `--retries`/`--timeout`, and a layer order that keeps the install cached.
- **Runtime vs. lab dependencies** — `requirements.txt` is a full `pip freeze`. The ragas stack now
  lives in `requirements-lab.txt` (1.6.7); consider the same split for dev/test-only packages.

Evaluation and testing:
- **`--top-k` override and candidate-depth sweep** — `with_overrides` cannot change retrieval
  depth, so `--k` only changes scoring; generation always uses top_k=5.
- **`live` pytest marker and `make test-fast`** — the live end-to-end evaluation test takes ~12 min
  and the full suite ~20 min.
- **Clearer guard message when `capstone_docs` is absent** — print "absent — run `make rag-demo`"
  instead of the bare `absent`.
- **Retrieval-only evaluation check in CI** — Hit@k/Recall@k/MRR need no LLM, so they could run in
  CI against a small fixture index.
- **Friendlier connection errors in `rag_eval` `connect()`** when Chroma is not reachable.
- **Path-constant audit (optional)** — one test per relocated module that its file-path constants
  resolve to real files (lesson from 1.5.6).

## Story 1.7 (Containerize RAG app with Docker) - COMPLETE

- **1.7.1 (Study)**: read-only inspection of the Dockerfile, compose, Makefile, `.dockerignore`
  and requirements; provisional decisions; every open item mapped to a sub-task (PR #112).
- **1.7.2 (Lab)**: confirmed the Chroma persist path (`/data`, volume was at `/chroma/chroma`);
  found the CUDA torch bulk, that the spaCy model is required, the Hugging Face cache need, and
  build timings (baseline 43m30s, CPU torch 19m01s, with pip cache mounts 18m26s cold / 7m18s
  rebuild) (PR #113).
- **1.7.3 (Build)**: volume at `/data`; pins (`chromadb/chroma:1.5.9`, `qdrant/qdrant:v1.19.1`);
  multi-stage Dockerfile with CPU torch and `hf-cache`; requirements split (162 runtime
  packages); `.dockerignore` (context 414MB -> 5.3MB). Image 10.5GB -> 3.17GB / 3.29GB (merged
  to main, 6f71adf).
- **1.7.4 (Build, continued)**: healthchecks and `service_healthy`, `dbs` profile, ports on
  127.0.0.1, measured memory limits, non-root user, `make logs/ps/clean/check-mount` (PR #115).
- **1.7.5 (Test)**: `live` marker and `make test-fast` (130.34s against 11m26s),
  `make persistence-check`, image smoke test, path-constant audit, retrieval-only CI check,
  `HOST_UID` / `HOST_GID`, clean-clone run (`make up` 15.3s warm cache, `make rag-demo` 1m40s,
  `make test` 20m02s cold), root cause of the live golden-set failure (PR #116, CI 330 passed,
  5 skipped, 1 xfailed, no warnings, 145.18s).
- **1.7.6 (Review)**: documentation close-out: notes outcome section and carried-forward
  table, README "Running in containers" and troubleshooting, CHANGELOG, portfolio highlights,
  this log, and the 13.85GB vs 6.7GiB corrections. Final lint and full-suite figures are in the
  1.7.6 implementation log in `notes/containerization-overview.md`.

**Carried-forward outcome (Story 1.6 list):** done: Chroma persistence, image pin, build speed,
dependency split, `live` marker and `make test-fast`, retrieval-only CI check, path audit,
friendlier connection error, guard message. Deferred with reasons (see the notes table):
`--top-k` override and candidate-depth sweep (1.7.7, optional), the placeholder database
password, the `production` entrypoint, client-only Chroma, wording-tolerant live test. Full
write-up in `notes/containerization-overview.md`.

## Story 1.8 (Deploy to an OCI VM) - COMPLETE

- **1.8.1 (Study)** and **1.8.2 (Lab)**: Always Free limits read from Oracle's docs; Chroma and the app measured on the VM (VM.Standard.E2.1.Micro, 952 MB RAM, 2 GB swap, 45 GB disk). Conditional go for retrieval and reranking; the A1.Flex retry stayed optional.
- **1.8.3 (Build)**: `docker-compose.prod.yml`, `scripts/vm-bootstrap.sh`, `make deploy-*` targets, image sent over SSH, first index and query on the VM (PR #129).
- **1.8.4 (Build)**: `cloudflare` LLM provider and the `EAI_LLM_PROVIDER` / `EAI_LLM_MODEL_NAME` override; VM golden-set baseline over 3 runs (6 pass, 1 fail, 1 xfail, 1 xpass; hit and recall 1.00, mrr 0.81); `scripts/vm-smoke.sh` (PR #130, CI 371 passed, 5 skipped, 1 xfailed).
- **1.8.5 (Test)**: reboot passed (Docker, Chroma and swap came back, 819 chunks); the smoke check now catches a stopped Chroma; only port 22 answered from outside; a 256 MB container kill ended with exit 137; a simulated disk-full run left a partial index (600 of 819) (PR #131).
- **1.8.6 (Review)**: notes close-out (summary, known limitations, open questions, status), README "Deploying to OCI" section, CHANGELOG and portfolio entries, Jira and PR description corrections. Final checks: `make test` 375 passed, 2 xfailed (13m10s); `make rag-eval` 7/0/2, hit and recall 1.00, mrr 0.81, 0 flaky; `ruff check` and `ruff format --check` clean.
- **1.8.7 (Rest/buffer)**: closed. The A1 retry script fix was merged early (PR #128). A second VM was launched with the new `launch-oci-instance.sh`, `terminate-oci-instance.sh` and `vm-ip.sh` scripts and `make vm-*` targets; stack, index, smoke check and eval ran on it and matched the first VM; `make vm-env` added; the smoke check now loads both models; the offline-mode order was found and documented; README, CHANGELOG and notes updated; the old A1 retry script retired. Open at close, deferred to 2.2.7 (decided in 2.1.7): A1.Flex retry, OCIR, readable errors, partial-index recovery, close-out checks.

**Outcome:** the RAG app runs on Always Free VMs (two exist) as a CLI over SSH, with Chroma as the only permanent container and generation on Cloudflare Workers AI. Retrieval matches local; generation is weaker (6 pass, 1 fail against 7 pass, 0 fail). A clean redeployment on a second VM was run in 1.8.7 with scripts written during the run; the README alone is not yet shown to reproduce it.
**Lessons:** notes under `notes/` are part of the indexed corpus, so quoting a known-answer query word for word, or repeating one topic heavily, can outrank the real answer document (this failed CI in 1.8.4); a smoke check that starts what it checks hides the failure it exists to find (fixed with `--no-deps`); check what a test actually exercises before repeating its result (the 256 MB kill proved the per-container cap, not the 700 MB limit); do not state a cause that was not observed (the slow image send and the one Docker credentials error). **Deferred:** see the carried-forward table in `notes/oci-deployment-overview.md`.

## Story 1.9 (Package layout: plugin domains and module grouping) - COMPLETE

- **1.9.1 (Study)**: inventory of `src/eai/` (12 top-level modules and 7 subpackages, not the 17
  flat modules the Story assumed), reference counts per old module name, target layout and the
  old-to-new path table in `notes/package-layout-overview.md`. Decisions: the vector DB and the
  LLM each form one domain (a base module plus a plugin package); `settings`, `registrations`
  and `rag_pipeline` stay at the top level. Baselines recorded (`make test-fast` 330 passed,
  `make rag-eval` 7/0/2, mrr 0.81, `capstone_docs` 98 primary). Found: a new `primary` note broke
  the live golden-set test (4 of 4 runs) by changing llama3.2's wording; a name ending in
  `-overview.md` makes it `meta` and fixed it.
- **1.9.2 (Lab)**: vector DB pilot (`eai/vector_db/{base.py,adapters/}`), about 35 minutes of
  active work, no logic edits. Go decision for the rest.
- **1.9.3 (Build)**: loaders, chunking, embeddings and llm, one commit each (PR #121). Four
  embeddings tests broke because they patched a module alias that now pointed at the empty
  package; fixed by targeting the base module.
- **1.9.4 (Build)**: `eai/retrieval/{hybrid,keyword,reranking}.py` and `eai/llm/prompts.py` (merged into `eai/llm/base.py` in 1.9.7); no
  re-export shims were needed; `config.yml`, the Makefile and the Docker files are unchanged.
- **1.9.5 (Test)**: `make test` 343 passed, 2 xfailed (345 collected), 15m33s in the main repo and
  15m38s in a clean clone; `make rag-eval` 7/0/2, hit and recall 1.00, mrr 0.81 in both;
  `capstone_docs` 98 primary; final grep clean (PR #123). Found and fixed five stale paths that
  lacked the `eai` segment, which an old-name grep cannot see.
- **1.9.6 (Review)**: README Project Structure and plugin paths, the CHANGELOG entry, this log,
  the portfolio entry and the process notes.
- **1.9.7 (Rest)**: the deferred items that were worth doing. Test collections reset before
  indexing in the three tests that never did (each now holds exactly what `notes/` produces, 769
  chunks); the prompt builder merged into `eai/llm/base.py` as `LLMProvider.answer_from_context()`;
  the grounded prompt text and the citation format moved into `config.llm.prompt`
  (`PromptConfig`), with characterization tests written first, defaults pinned to the old text and
  the prompt recorded in every evaluation results file. 9 tests added; final `make test` 352
  passed, 2 xfailed (354 collected), 17m32s; `make rag-eval` 7/0/2, mrr 0.81; `capstone_docs` 98
  primary.

**Outcome:** every plugin domain follows `<domain>/base.py` plus a plugin subpackage
(`vector_db/adapters`, `loaders/formats`, `chunking/strategies`, `embeddings/providers`,
`llm/providers`); `retrieval/` holds the helper modules and the prompt builder lives in `llm/base.py`;
behaviour is unchanged, except that the prompt text is now configuration (`llm.prompt`) with
defaults pinned to the old text.
**Lessons:** verify the new layout as well as the absence of old names; `from eai import x as y`
aliases and monkeypatch targets are invisible to dotted-path greps; parse notebook imports with
`ast`; stop a clean-clone stack with `docker compose --profile dbs down`. **Deferred:** see the
list in `notes/package-layout-overview.md`.

## Story 2.1 (MCP protocol fundamentals) - COMPLETE

- **2.1.1 (Study)**: spec revision 2026-07-28 and Python SDK v2 documentation read; notes in `notes/mcp-overview.md` (PR #134).
- **2.1.2 (Lab)**: SDK exercised in a throwaway environment (in-memory, stdio and URL clients, the Inspector, curl); `notebooks/07_mcp_fundamentals.ipynb` (PR #135).
- **2.1.3 (Build)**: `mcp` 2.3.0 and 11 packages pinned in `requirements.txt`; import smoke test (PR #136).
- **2.1.4 (Build)**: `labs/mcp_hello_server.py`, `labs/mcp_hello_client.py`, `scripts/mcp-inspect.sh`, make targets (PR #137).
- **2.1.5 (Test)**: tests over real stdio and HTTP subprocesses, error paths, `/proc` leftover checks, Inspector script tests; `make test-fast` 388 passed (PR #138).
- **2.1.6 (Review)**: test files consolidated (`tests/mcp_test_helpers.py`, `tests/test_mcp_hello_shared_cases.py`, raw stdio and raw HTTP files); five deliberate breaks re-run per backend; README, CHANGELOG, portfolio and notes updated. `make test-fast` 385 passed; 22 MCP tests.
- **2.1.7 (Rest)**: added a raw HTTP case for an omitted `Mcp-Name` header and a smoke test for the hello client (`make test-fast` 387 passed; `capstone_docs` 886 total, 98 primary); closed or accepted the MCP open items (exit code -15 read in the installed uvicorn source, first-test setup traced to the production guard's `chromadb` import); wrote the 2.2 design in `notes/mcp-overview.md` (two tools and three resources); fixed the stale Story 1.8 status text and retargeted its open items to 2.2.7.

**Outcome:** the hello server is covered over in-memory, stdio and HTTP transports, with raw JSON-RPC tests on two of them, and the 2.2 server design is written down as provisional.
**Deferred to 2.2.7:** see the carried-forward table in `notes/oci-deployment-overview.md` and the deferred list in `notes/mcp-overview.md`. Finding which notes edit flipped the primacy-bias xpass was not isolated in 2.1.7; it is deferred to 2.2.7 (it needs a bisect of notes edits, about 10 minutes per eval run).

## Story 2.2 (First MCP server: tools and resources) - COMPLETE

- **2.2.1 (Study)**: probes and decisions; **2.2.2 (Lab)**: prototype in `labs/` with measurements and the eight-resource design (the "two tools and three resources" in the 2.1.7 entry was the earlier provisional design, superseded).
- **2.2.3 (Build)**: `eai.mcp_server` with `search`, `VectorDBAdapter.count()`, `retrieval.max_results` (PR #143).
- **2.2.4 (Build)**: `ask`, the eight resources, adapter lookups, HTTP verified by hand (PR #144).
- **2.2.5 (Test)**: live tests over memory, stdio and HTTP, raw HTTP rules, error cases; tests only (PR #145, CI 653 passed, 5 skipped, 1 xfailed).
- **2.2.6 (Review)**: test cleanup (one process scan helper, the duplicate live file folded into the shared cases, `tests/paths.py`, two renames), README, CHANGELOG, portfolio and notes (PR #146). Final checks: `make test` 641 passed, 1 xfailed, 1 xpassed in 813.18 s; the golden-set evaluation 7 pass, 0 fail, 2 xfail, MRR 0.81 before and after the index grew from 886 to 1112 chunks; CI on the PR 637 passed, 5 skipped, 1 xfailed in 480.69 s.
- **2.2.7 (Rest)**: the Inspector was run against the real server (CLI and web UI, stdio, both protocol eras; `make mcp-inspect MCP_INSPECT_SERVER=eai`), `mcp run` works in the runtime image and `mcp dev` cannot (no Node), the listChanged difference was explained from the SDK source, and the xpassed test was identified. On the VMs: both refreshed (foreground index 8m35s and 9m29s with offline mode on, so offline mode is not the cause of the 31 to 33 minute detached run), `make deploy-image` now prunes old images, the smoke check prints the collection error, indexing with swap off stalled the VM (not to be repeated), a bounded A1.Flex run found no capacity (the launch script gained `MAX_ATTEMPTS`), two larger Cloudflare models did not beat the 3B on the golden set, and partial-index recovery was shown on a throwaway collection. Final checks: ruff clean (171 files), `make test` 654 passed, 1 xfailed, 1 xpassed in 1255.00 s, the golden-set evaluation 7 pass, 0 fail, 2 xfail, MRR 0.81, and `capstone_docs` 1177 total and 98 primary; CI on PR #147 650 passed, 5 skipped, 1 xfailed in 452.43 s (656 collected). Left open with reasons: which hosts speak 2026-07-28, the extra POST line, wire format per mode, the bisect for the xpass, a successful A1 launch and the disk-full hint. A path-constants cleanup (six places in `src`, seven in `tests`) goes to the repository review story.

**Outcome:** the MCP server (`search`, `ask` and eight resources) runs over stdio and streamable HTTP and was exercised by a reference client for the first time; the VM items deferred from Story 1.8 are closed or recorded with a reason.
**Lessons:** a guard that matches text already present stops an edit script before it writes anything (twice in 2.2.7), so a guard must test text that only the finished state contains; a read-only check that hangs can mean the machine is unresponsive; check what a lookup depends on before trusting a polling loop built on it (the first wait after the soft reset only worked while the instance was running).

## Story 2.3 (Connect the MCP server to the pipeline as a tool) - COMPLETE

Sprint 9 (with Stories 2.4 and 2.5). Sub-tasks 2.3.1 to 2.3.4 were merged as PRs #148 to #151, 2.3.5 as PRs #152 and #153, 2.3.6 as PRs #154 and #155, and 2.3.7 as PR #156 (the refactor) and the close-out pull request #157 (`review/2.3.7-open-items-and-close-out`). Figures below are single local runs unless marked; the detail and the tags are in `notes/mcp-overview.md`.

- **2.3.1 (Study)**: Story 2.2 had already delivered most of what the Story names (`ask` and `search` call the pipeline, errors are readable, the tools were exercised in memory, over stdio and over HTTP). Open: the `ask` success path over a transport, a consumer other than the tests and the Inspector, a host argument for HTTP, a real host, and the Qdrant and pgvector backends. The decisions are in `notes/mcp-overview.md` (Story 2.3 scope).
- **2.3.2 (Lab)**: throwaway scripts in `labs/`. A stdio client entered in 26 to 38 s (the real server's start-up) and called `ask` in 81.65 s; a 5 s limit on `ask` raised an MCP error with code -32001 after 5.00 s. The local 3B model chose 4 unusable tool calls out of 4, so the consumer is a fixed sequence. A stub on `OLLAMA_HOST` made the first `ask` answer in 9.08 s. From the host, a server bound to 127.0.0.1 inside the container got no reply through a published port, and one bound to 0.0.0.0 answered. Host documentation (Goose, VS Code, Claude Code) was read, not tried. Decided: a fixed-sequence consumer (2.3.3), stub and real-model `ask` tests plus a localhost HTTP option (2.3.4), and reaching the server from other machines deferred.
- **2.3.3 (Build)**: `eai.mcp.client` (built as `eai.mcp_client`): a consumer that lists the tools and calls `ask` (and `search` with `--show-hits`), `python -m eai.mcp.client` and `make mcp-ask`; errors map to exit codes 1, 3 and 4. 29 tests (21 consumer, 8 stdio). On the fixture collection: success in 124 s, a bad `doc_type` exit 1 in 40 s, a missing collection exit 3 in 25 s, a 5 s `ask` limit exit 4 in 36 s. CI 691 passed, 5 skipped, 1 xfailed in 412.60 s.
- **2.3.4 (Build)**: an Ollama stub (`tests/ollama_stub.py`) and two stub-backed `ask` tests, one over stdio and one over HTTP, plus a real-model test that skips without Ollama; `--host` and `MCP_HOST`; the `app` service publishes `127.0.0.1:3001`; the consumer's `--url` and `MCP_URL`; every `httpx2.NetworkError` maps to `ServerUnreachable` (exit 3) and any other exception gives one `Error:` line and exit 4. `make test-fast` 645 passed, 84 deselected in 122.51 s; the errors file 5 passed in 176.33 s; CI 722 passed, 6 skipped, 1 xfailed in 362.26 s. Three estimates were wrong: the stdio stub test took 97.08 s against 40 to 70 s, the first real-model limit of 300 s was too tight, and the HTTP stub test took 57.76 s against about 100 s.
- **2.3.5 (Test)**: the packages became `eai.mcp.server` and `eai.mcp.client` (32 files edited, PR #152) and eight deliberate breaks were run. Break 1 (a wrong tool name in the consumer) failed 16 of 21 tests, and four of the passes were wrong passes: they asserted only the exception class, the code and a fragment of the message. PR #153 made them assert the full text, and the same break then fails 20 of 21. Checks: `make test-fast` 660 passed, 84 deselected in 149.07 s; the three live files 69 passed in 349.94 s; the full suite 742 passed, 1 xfailed, 1 xpassed in 1090.96 s; the golden-set evaluation 7 pass, 0 fail, 2 xfail, MRR 0.81 (6m58s); `capstone_docs` 1177 total and 98 primary throughout; CI 737 passed, 6 skipped, 1 xfailed in 479.61 s (#152) and in 511.40 s (#153). A measurement showed that `import mcp` reaches the SDK from the project folder and from `src/`, and is shadowed only for a script started from inside `src/eai/`.
- **2.3.6 (Review)**: the server module was renamed to `eai.mcp.server.app` (PR #154; `make test-fast` 661 passed, 84 deselected in 160.58 s; the three live files 69 passed in 360.81 s; CI 738 passed, 6 skipped, 1 xfailed in 271.02 s). The MCP notes were extended with the 2.3.3 to 2.3.6 sections, an outcome and the current limitations. The README, the CHANGELOG, the portfolio entry, this log, the corrected 2.3.4 Jira text and the duplication review were the rest of this sub-task, and 2.3.7 follows.
- **2.3.7 (Rest)**: the client's two transports became plugins (PR #156): `eai.mcp.client.transport` with a `Connection` base class and a registry, and the `stdio` and `http` connections in `connections/`. The shared flow is written once in `Connection.ask`, `main` takes a `connection_getter`, there is no `--transport` option, and a duplicate name raises `ValueError` (the `llm` registry overwrites silently; the other four were not read). 16 new tests; the non-live MCP tests went from 240 to 265 passed (69 deselected); `make test-fast` 686 passed, 84 deselected in 368.20 s (661 in 160.58 s before); the live errors file 5 passed in 188.19 s and in 414.13 s, 0 leftover server processes; CI 763 passed, 6 skipped, 1 xfailed in 492.33 s. One run of the errors file failed once after the stdio move: the server start waited 150 s while name resolution to huggingface.co failed (reported as a network problem; not explained, no control run). Close-out: the CI log of #156 was read (the stub `ask` tests passed in CI and the 6 skips add up); the errors file passed with `HF_HUB_OFFLINE=1` (233.21 s, single run); after Ctrl+C on `docker compose exec -T` the test process kept running in the container and ended by itself; twelve deliberate breaks of the new code were all caught by the non-live client tests. The README, the CHANGELOG (Added, Changed and three Known Issues entries), the notes and this log were updated. After #157 merged, the local index was refreshed (1177 to 1367 chunks, 98 primary before and after), the golden-set evaluation with three repeats was unchanged (7 pass, 0 fail, 2 xfail, MRR 0.81), and both VM indexes were refreshed (1367 chunks each, both smoke checks passed); single runs, no timings taken.
- **CI figures for the pull requests of this period**: #147 650 passed, 5 skipped, 1 xfailed in 452.43 s; #148 the same counts in 337.35 s; #149 the same counts in 533.03 s; #150 691 passed, 5 skipped, 1 xfailed in 412.60 s; #151 722 passed, 6 skipped, 1 xfailed in 362.26 s; #152 737 passed, 6 skipped, 1 xfailed in 479.61 s; #153 the same counts in 511.40 s; #154 738 passed, 6 skipped, 1 xfailed in 271.02 s; #155 738 passed, 6 skipped, 1 xfailed in 488.58 s; #156 763 passed, 6 skipped, 1 xfailed in 492.33 s; #157 763 passed, 6 skipped, 1 xfailed in 506.65 s; #158 763 passed, 6 skipped, 1 xfailed in 376.90 s; #159 763 passed, 6 skipped, 1 xfailed in 546.33 s; #160 763 passed, 6 skipped, 1 xfailed in 532.24 s; #161 808 passed, 6 skipped, 1 xfailed in 564.68 s; #162 820 passed, 6 skipped, 1 xfailed in 511.98 s; #163 831 passed, 6 skipped, 1 xfailed in 692.75 s; #164 869 passed, 6 skipped, 1 xfailed in 603.66 s; #165 873 passed, 6 skipped, 1 xfailed in 620.89 s; #166 873 passed, 6 skipped, 1 xfailed in 561.42 s; #167 874 passed, 6 skipped, 1 xfailed in 397.17 s; #168 874 passed, 6 skipped, 1 xfailed in 681.70 s; #169 874 passed, 6 skipped, 1 xfailed in 624.06 s; #170 874 passed, 6 skipped, 1 xfailed in 604.20 s; #171 874 passed, 6 skipped, 1 xfailed in 364.95 s; #172 874 passed, 6 skipped, 1 xfailed in 580.88 s. Why the time differs between runs was not investigated.

**Outcome:** the pipeline is used as an MCP tool by a client that is not a test of the server, over stdio and over streamable HTTP, and the `ask` success path is in the suite with a stub model (and with the real model where Ollama is present). A real MCP host was not used, and reaching the server from other machines or from a VM is planned as a follow-up story (no authentication yet; the VM setup publishes only SSH). In 2.3.7 the client's two transports became plugins with a shared base class.
**Lessons:** a test that asserts only an exception class, an exit code or a message fragment can pass for the wrong reason, and a deliberate break shows it (2.3.5); a grep for the dotted name misses `from eai import name` forms again (found in 2.3.5 as a collection error, the same class as in 1.9.3); an estimate is not a measurement, and three of the 2.3.4 time estimates and several 2.3.5 predictions were wrong, so figures come from the run and not from the guess; an edit script's own post-edit check can be wrong too: in 2.3.6 one counted a sentence that an older section also holds, refused and wrote nothing, so the check was narrowed to the current-state part; in 2.3.7 the same happened with a sentence that two lines repeated (the CI models question), the count check refused and nothing was written, and a longer anchor fixed it; the CI log, once read, confirmed the 2.3.4 inference that the stub `ask` tests run on CI.
**Deferred / open:** remote access is a new story after Story 2.5 (decided 2026-11-29; the split into two parts is a proposal); the duplicate-name behaviour of the older registries is planned for Story 2.5, in its own pull request, as an added feature (decided 2026-11-29); the two VM indexes were refreshed on 2026-11-30 after #157 merged (see the notes); the time spreads and the one start failure stay open and unexplained; the `-T` behaviour after Ctrl+C and the CI per-test list were checked in 2.3.7 (see above); the other open items from 2.3.4 and 2.3.5 (the fifth empty `/app` mount and others) are listed in `notes/mcp-overview.md` with their tags; the path-constants cleanup and the wording about three transports in the 2.2.2 prototype findings go to Story 2.5.

## Story 2.4 (Test and document the MCP integration end to end) - COMPLETE

- **2.4.1 (Study)**: baselines on `main` after #158 and the study of hosts and transports, recorded in `notes/mcp-overview.md` (PR #159).
- **2.4.2 (Lab)**: Goose 1.61.1 (WSL, Ollama), VS Code 1.148.0 and LM Studio 1.2.5 were tried against the real server between 2026-12-03 and 2026-12-06, with a logging pass-through for HTTP and one for stdio (scripts in `labs/`). Goose over stdio failed to start the server because the server answered `server/discover` only after its set-up; Goose sent an empty string as `doc_type`; about 32 Hugging Face requests per embedder load were observed (PR #160).
- **2.4.3 (Build)**: resource reading in the client (`--list-resources`, `--read-resource`) in PR #161, and the end-to-end check `make mcp-end-to-end` in PR #162. CI: #161 808 passed, #162 820 passed.
- **2.4.4 (Build)**: three server changes, each its own pull request: an empty `doc_type` counts as omitted (#163), the server answers `server/discover` before its set-up ends, with `--setup-wait` (#164), and `--offline` with `make mcp-server MCP_OFFLINE=true` and `make hf-cache-fill` (#165). The integration document is `notes/mcp-integration-overview.md`, linked from the README (PR #166). Host run, 2026-12-09, single runs: Goose 1.61.1 over stdio started the extension, `server/discover` was answered at 3.24 s while set-up ended at 40.73 s, and no fallback `initialize` was sent; with `--offline`, a call sent at 15.74 s during set-up was answered at 33.60 s; the empty `doc_type` search returned hits; the model's answers were wrong. Offline measurement, 5 alternating runs per setting, server started directly: embedder load 5.06 to 5.38 s without the flag and 0.25 to 0.31 s with it; 32 log lines naming huggingface.co without it and 0 with it; import time 7 to 14 s in both settings, cause not found. Client exit codes 1, 2, 3 (unreachable URL) and 4 (`--ask-timeout 1`) were each run once. Not tested: the reranker load time with `--offline`, a missing model with `--offline`, `make hf-cache-fill`, a failed set-up against a real server.
- **2.4.5 (Test)**: clean clone and six deliberate breaks, 2026-12-10, single runs. Clean clone (folder `eai-clean-clone`, empty `hf-cache` volume, working stack stopped meanwhile): `make up` 16.1 s (image layers probably reused, not a cold build); `make rag-demo` 1m30 s, 19 files loaded, 1480 chunks (the user says production has fewer because notes were added after it was indexed; not checked); `make hf-cache-fill` 1m29 s, printed `both models cached`, first run of that target; `make mcp-end-to-end` 237 s, all 8 steps passed, 0 leftover server processes. Differences between the text and the result: the README clone command creates a folder with the same name as the working copy (shared Docker project name); the README says `make up` starts all three databases but the target starts `app` and `chroma` only; the integration document's Setup section does not name `make rag-demo`, which fills the index on a clean clone; the README (17 to 47 s) and the document (13 to 43 s) give different start-up ranges. All four were left for 2.4.6 and are fixed there. Breaks (one file each, reverted after each): client output `Sources:` to `Source:` (caught by the end-to-end file and by the script, the script only in the full run); client final `return 0` to `return 1` (caught by both, the script even with `--skip-ask`); client catch-all `return 4` to `return 0` (not caught end to end, caught by 3 unit tests; deferred, because an end-to-end test would need a way to force an unmapped error); `ask` always passing `doc_type="meta"` (caught by the end-to-end file and 2 unit tests); `search` ignoring `doc_type` (not caught end to end, caught by 1 unit test that checks arguments only; fixed with a new end-to-end test, then caught); `eai://sources` returning `[]` (caught by the end-to-end file and 6 unit tests, not caught by the script because `check_json` accepted any JSON; fixed with `check_sources_json`, then caught). Fixes in commit `841709f`. Suites: `make test-fast` 780 passed, 101 deselected in 89.52 s (the extra deselected test is the new one, marked `live`); `make test` 879 passed, 1 xfailed, 1 xpassed in 2007.98 s; `ruff check .` clean; `ruff format --check .` 204 files (the earlier baseline said 203; tracked Python files are 168 on this branch and on `main`; cause not found). The xpass is the generation test that documents a wrong model answer; it passed in 2 of 2 runs today, so it is model-dependent (cause not found). Unexplained time spreads: the 12-test file took 218.58 s with Hugging Face retries and 46 to 53 s with `HF_HUB_OFFLINE=1`; one run took 351.55 s with DNS errors from the container; `make test` took 2007.98 s against 561.42 s in CI; `make test-fast` 89.52 s against 158.40 s. Final state: 0 leftover server processes; the clone's two volumes remain until removed. Merged as PR #167; CI 874 passed, 6 skipped, 1 xfailed in 397.17 s.
- **2.4.6 (Review)**: records, README, changelog and notes brought up to date with `main` after #167, 2026-12-10. Added the #167 CI figure (874 passed, 6 skipped, 1 xfailed in 397.17 s) to this log. The four differences from the clean clone are fixed: a README note on cloning into a differently named folder when a working copy exists; the README sentence on which services `make up` starts (it starts `app` and `chroma`; `make up-dbs` starts the rest); `make rag-demo` named in the integration document's Setup with the clean-clone figures (1480 chunks, 1m30 s); and the two start-up ranges recounted. The recount showed the old ranges mixed measures: set-up ended 16 to 43 s after the start in single starts outside the full test run, three set-ups inside the full test run took 32 to 50 s, imports alone 7 to 36 s, and the HTTP port opened after 13 to 47 s in runs of different server versions, so an open port is not proof of readiness. Only the lines the searches matched were counted, so a lower or higher run elsewhere is possible. The `eai://chunks` size is given with its chunk count (460 KB for 886 chunks, measured; about 0.7 MB printed for production, a rough reading). The README MCP section was shortened to run commands and a pointer; the resource errors, the output rules, the HTTP and offline details and the end-to-end checks moved into `notes/mcp-integration-overview.md`. The statements that no real host had been used were corrected in the README and the changelog (Goose, VS Code and LM Studio were tried by hand). New sections in `notes/mcp-overview.md` for 2.4.4 and 2.4.5, a changelog entry for the integration document and the 2.4.5 changes, and a Story 2.4 section in the portfolio highlights. The ranking test gave 7 passed, 1 xfailed after each edit to a notes file that changed words (84.76 to 99.17 s); the whitespace-only fixes were not re-run. The added lines of the README, the changelog, the progress log and the two notes files were read against the figures recorded in this work; the portfolio section was read when it was written, not again afterwards. The `1 xpassed` figure comes from the handoff and was not rechecked. Merged as PR #168; CI 874 passed, 6 skipped, 1 xfailed in 681.70 s.
- **2.4.7 (Rest)**: every open item from Story 2.3 was closed, accepted or deferred, with the evidence and its label in `notes/mcp-overview.md` (section Story 2.4 open items from Story 2.3). Closed: real MCP host for the protocol and for resources (Goose, VS Code); the abandoned `ask` (observed once in the server log: the server finishes an `ask` that the client left, so it goes to the remote-access story). Accepted: model-driven tool calls from a small local model (LM Studio, cause not isolated), the Inspector web UI 60 s limit, the first model call time, Qdrant and pgvector through the server, and the time spreads and the one start failure, which stay unexplained and go to Story 2.5 as leads. Two `make mcp-ask` runs took about 89 s and 181 s (single pair, whole command). Cleanup: the clean-clone stack and two leftover folders were removed, 0 leftover server processes, only `main` remained. Moved to Story 2.5 instead of being done here: the `NotImplementedError` handling and the Chroma-only messages, the VM cache-fill step, the notes on `scripts/vm-env.sh`, the Node.js 20 warning, the `normalize_doc_type` rename (not agreed). The remote-access story is to be created after Story 2.5. Merged as PR #169; CI 874 passed, 6 skipped, 1 xfailed in 624.06 s.

## Story 2.5 (Repository review) - COMPLETE

- **2.5.1 (Study)**: repository review, notes only, merged as PR #170 (CI 874 passed, 6 skipped, 1 xfailed in 604.20 s). `notes/repository-review-overview.md` records the baselines (single runs: `make test-fast` 780 passed, 101 deselected in 217.89 s; `make test` 879 passed, 1 xfailed, 1 xpassed in 2027.12 s; `ruff check` and `ruff format --check` clean; `capstone_docs` guard 1367 total / 98 primary before and after), the inventory (src 70 files, tests 79 py files, labs 19, notes 19), the target test layout (71 test files plus 3 MCP helpers, one folder each, with an old-to-new path table), the path findings, the decisions of 2026-12-11 and the leads. Decisions: folder grouping with file names kept; the MCP helpers move to `tests/mcp/`; the test-side path finder walks up the parent folders until one contains `src/eai`; the registry helper, the `with_overrides` rename and the required config for `get_*_from_config` are split between 2.5.3, 2.5.4 and 2.5.7, and each behaviour change is its own pull request. The time spread of `make test-fast` (217.89 s against 89.52 s last known) was not tested.
- **2.5.2 (Lab)**: the `tests/mcp` pilot on branch `lab/2.5.2-tests-mcp-pilot`, merged as PR #171 (CI 874 passed, 6 skipped, 1 xfailed in 364.95 s). The MCP tests and helpers moved into `tests/mcp/{client,hello,server,support}` (30 test files), each helper beside the tests that use it, which differs from the flat helper placement in the 2.5.1 plan; `make test-fast` 780 passed, 101 deselected in 122.52 s; all of `tests/mcp` with the live tests 447 passed in 512.79 s, none skipped, 0 leftover server processes (single runs). Decision: go for 2.5.3 with this layout. Details are in `notes/repository-review-overview.md`, section 2.5.2 Lab.
- **2.5.3 (Build)**: the remaining 41 test files moved into nine area folders (settings, repo, deploy, llm, ingestion, retrieval, rag, vector_db, evaluation), one commit per area, on branch `build/2.5.3-test-layout-and-config-overrides` (merged as PR #172; CI 874 passed, 6 skipped, 1 xfailed in 580.88 s; full `make test` 879 passed, 1 xfailed, 1 xpassed in 1381.28 s). Collected count 881 before and after every move; `make test-fast` 780 passed, 101 deselected after each, in 103.11 to 189.55 s. `FIXTURES_DIR` was added to `tests/paths.py`; `test_production_guard.py` stays at the top level; the post helper in `test_mcp_hello_http_raw.py` uses `decode_json_or_event_stream`; `with_overrides` is `apply_config_overrides` in `src/eai/config_overrides.py`; `actions/checkout@v4` became `@v6`; the README layout text was updated. Details, the deviation from the 2.5.1 table and the leads are in `notes/repository-review-overview.md`.
- **2.5.4 (Build)**: path constants, registries and package moves, on branch `build/2.5.4-path-constants-and-registries` (one commit per step, 25 when this was written). A repo root finder (`eai.repo_paths`) replaces the parent counting in six places; the 14 MCP labs moved to `labs/mcp`; one shared `Registry` helper serves the six registries; `settings.py` became a package; the pipeline module became `eai.rag.pipeline`; `normalize_doc_type` became `none_if_empty`; the test helpers moved to `tests/support` and `tests/core` was added. Collected 881 to 906, `make test-fast` 805 passed, 101 deselected. PR #173 merged; CI (observed): 899 passed, 6 skipped, 1 xfailed in 610.30 s. Details in `notes/repository-review-overview.md`.
- **2.5.5 (Test)**: full suite, ruff and a clean-clone run against the 2.5.1 baselines, on branch `test/2.5.5-full-suite-and-clean-clone`, notes only. Collected 906, `make test-fast` 805 passed, 101 deselected, `make test` 904 passed, 1 xfailed, 1 xpassed in 1051.65 s (exit 0, no leftover server processes), ruff clean, `capstone_docs` guard unchanged (1367 total / 98 primary). The +25 tests are explained (22 counted in `tests/core`, 3 from the 2.5.4 notes); the ruff file counts (204 to 234) are not traced. Clean clone: both image stages built, 795 passed, 7 skipped, 3 errors, all 10 caused by Chroma not being reachable (left out on purpose). PR #174 merged; CI (observed): 899 passed, 6 skipped, 1 xfailed in 695.42 s. Details in `notes/repository-review-overview.md`.
- **2.5.6 (Review)**: documentation pass on branch `review/2.5.6-documentation-pass`; documents, comments and docstrings only (six code lines, all comments or docstrings). Stale statements about `src/settings.py`, the VM cache-fill wording that pointed to 2.4.7 (the step was moved to Story 2.5 and is not built), the server command, the README tree and timings, the hello client test and the prototype's three transports were fixed or annotated; history was left as written. CHANGELOG entries for Story 2.5 and the `scripts/vm-env.sh` notes were added. Re-index (`make rag-demo`, 1m28s): 1635 chunks upserted, 32 orphaned removed, live counts 1635 total / 98 primary. Golden set (3 repeats): 7 pass, 0 fail, 2 xfail, MRR 0.81, 0 flaky; the baseline file of 2026-10-09 (8 pass, 1 xfail, MRR 0.83) was re-recorded because a case became known_failing on 2026-10-21. New 2.5.7 leads: split `src/eai/rag/pipeline.py`, a VM cache-fill step, a `--compare` re-run. PR #175 merged; CI (observed): 899 passed, 6 skipped, 1 xfailed in 698.53 s. Details in `notes/repository-review-overview.md`.
- **2.5.7 (Rest)**: deferred items and the analysis-tool leads; four behaviour changes as separate pull requests, and a notes-only review branch `review/2.5.7-deferred-items-and-analysis-leads`. (1) All six registries raise `ValueError` on a duplicate name, one test per registry, and `Registry` defaults to `duplicates="error"` (PR #176; CI 906 passed, 6 skipped, 1 xfailed in 636.23 s). (2) One shared `VectorDBAdapter._reject_doc_type` guard, with a message that names the class and the method (PR #177; CI 910 passed, 6 skipped, 1 xfailed in 700.27 s). (3) `get_embedding_provider_from_config` takes the config as a required argument (PR #178; CI 910 passed, 6 skipped, 1 xfailed in 519.35 s); the first `make test-fast` run failed 4 tests because two stand-ins took no argument, which my sizing search had missed, and it was fixed. (4) The VM cache-fill step: `make deploy-cache-fill` and `make hf-cache-fill` run one module that takes the model names from `config.yml`, with an `EmbeddingProvider.uses_hf_cache` flag (PR #179; CI 915 passed, 6 skipped, 1 xfailed in 734.73 s); run on both VMs, including a fill after the cache folders were moved aside (3m25.2s); not tested on a brand-new volume. Exit-4 experiment: a 200 reply with a non-MCP body gave exit 4 in all three variants (single runs). Leads: the `make test-fast` and CI time spreads accepted (user), the six CI skips explained (inferred: no Ollama on the runner), the ruff file counts explained with a one-file residue accepted, the analysis tools line open. Details in `notes/repository-review-overview.md`.

## Story 2.6 (Remote access to the MCP server) - COMPLETE (Part 1)

- **2.6.1 (Study)**: remote access study, notes only, on branch `study/2.6.1-remote-access-study`, merged as PR #181 (CI 915 passed, 6 skipped, 1 xfailed in 672.89 s). `notes/remote-access-overview.md` records, all read from code and files and not tested: how `--host`, `MCP_HOST`, the compose mapping (`127.0.0.1:3001:3001`) and `make mcp-server` interact; that in SDK mcp 2.3.0 the Host check is on only for `--host` 127.0.0.1, localhost or ::1 (a rejected Host gets 421, a bad Origin 403) and off for 0.0.0.0; that a client disconnect cancels the handler on the modern protocol path and not on the 2025-era path, and that `run_ask`, a plain `def` run in a worker thread, probably keeps going; the state of the VM stack (`docker-compose.prod.yml`, project `eai-prod`, only Chroma permanent, no MCP server, port rules not read); and the plan for 2.6.2. Open at the end of the study: the Part 1 topology (a proxy on the VM, or the server on the VM), which second machine to use, whether `eai-app:prod` contains the server module, and the OCI security list and firewall rules. Part 2 (authentication in front) waits for the security stage.
- **2.6.2 (Lab)**: Part 1 measurements on branch `lab/2.6.2-remote-access-measurements`, merged as PR #182 (CI 915 passed, 6 skipped, 1 xfailed in 781.94 s); notes and lab scripts only, nothing under `src/` and no change to `docker-compose.prod.yml`. The results are in `notes/remote-access-overview.md`, all single runs, each with how it was measured. (1) Bind and publish: with the container bind at 127.0.0.1 nothing answered (a reset or an empty reply) whatever the publish address; with 0.0.0.0 the server answered from the same host and from a Windows program, and answered a phone on the Wi-Fi only when the publish address was also 0.0.0.0 (WSL networking mode `nat`). (2) Host header: with a 127.0.0.1 bind a foreign Host got 421 `Invalid Host header`; with a 0.0.0.0 bind it reached the server. (3) Abandoned ask: with `--ask-timeout 1` the client exited 4 and the server went on to the model call, which returned 200 OK at least 51.6 s after the client command had returned (wall clock, ready server). The real `ask` request carries `mcp-protocol-version: 2026-07-28` (measured through the proxy lab). A disconnect cancelled an async stand-in tool after 1.00 s but did not stop a plain `def` stand-in running in a worker thread, which ran its full 20 s; `run_ask` runs that way. Two processes from earlier runs were found still running in the app container. (4) SSH tunnel: a tunnel from the laptop to a loopback listener on the VM worked, and so did the real client on the host against the server on the VM through the tunnel, with no new open port; ports 111 and 3001 on the VM did not answer from the laptop, and which layer filters them was not read. (5) VM start-up memory (952 MB RAM, cgroup v2): the server ran under the 700m limit in two runs with no OOM kill, with a RAM peak of 493.9 and 476.3 MiB and about 390 to 400 MiB of its memory in swap; VM swap was 154.2 MiB with only Chroma, 560 and 574 MiB with the server up, and about 168 MiB after removal. Set-up took 66 to 81 s on the VM against 15.7 to 28.8 s in three local runs the same day (cause not found). `--offline` produced no Hugging Face lines. Unexplained, recorded as such: `sock_throttled` in `memory.events`, the slow imports on the VM, the swap that stays about 14 MiB above the baseline, and a Windows `Empty reply` against a WSL `Connection reset` on the same setup. Not measured: the proxy variant of the Part 1 topology. The OCI security list and the VM firewall were not read. New lab scripts: `labs/mcp/mcp_disconnect_lab.py`, `labs/mcp/mcp_raw_call_lab.py` and `labs/mcp/vm_memory_reading.sh`.
- **2.6.3 (Build: Part 1)**: on branch `build/2.6.3-remote-access-part-1`, merged as PR #183 (CI 939 passed, 6 skipped, 1 xfailed in 761.30 s, as predicted). Two behaviours from the 2.6.2 results, built test first, with the decisions and their reasons in `notes/remote-access-overview.md` ("2.6.3 Build results"). (1) The Host and Origin check stays on for a 0.0.0.0 bind: `app.py` passes fixed loopback lists to the SDK; on the real server a foreign Host got 200 before and 421 after, a foreign Origin 200 before and 403 after (single runs). (2) The abandoned ask: `AskLimiter` answers the client at `--ask-time-limit` (default 240 s, chosen not measured) or at a disconnect, and refuses a second ask until the first thread has ended; it cannot stop the thread, so `llm.timeout` (default 120 s, chosen not measured) now bounds the model call in both providers. An end-to-end test with a model stub holding answers for 8 s passed, and failed with the limiter call reverted (single runs). Checks: `make test-fast` 840 passed, 104 deselected (122.49 s); full run 944 passed, 1 xfailed, 1 xpassed (1553.93 s, Ollama reachable, so the six real-model tests ran; CI gave 939 passed, 6 skipped, 1 xfailed); ruff clean on 245 files. Unexplained: one failure of the hello scan test in one fast run, and the xpass of `test_known_answer_generation[oci-compute-shape-generation-primacy-bias]` (model dependent). Not tested: `llm.timeout` against a real stalled call, a real ask time on the VM. Leads for 2.6.7 are in the notes.
- **2.6.4 (Build: VM service)**: on branch `build/2.6.4-remote-access-vm-service`, merged as PR #184 (CI 950 passed, 6 skipped, 1 xfailed in 681.40 s). An `mcp` service in `docker-compose.prod.yml` (no profile, `restart: unless-stopped`, `mem_limit: 700m`, published only as `127.0.0.1:3001:3001`, healthcheck on the listening port) with a test that parses the file (11 tests), and `make deploy-mcp-up` / `deploy-mcp-down`. Measured on the VM, all single runs, details in `notes/remote-access-overview.md` ("2.6.4 Build results"): the real client through a tunnel answered from the laptop and from a second VM; `deploy-smoke` passed with the server up; no OOM kill in any run. The 240 s and 120 s defaults were kept.
- **2.6.5 (Test: Part 1)**: on branch `test/2.6.5-remote-access-part1`. Added 7 tests for the `deploy-mcp-up` / `deploy-mcp-down` make targets; all 7 failed with the Makefile broken on purpose. `make test-fast` 859 passed, 105 deselected in 136.97 s; ruff clean on 247 files; one ask from the laptop through the tunnel returned the correct answer in 33.778 s (all single runs). Details in `notes/remote-access-overview.md` ("2.6.5 Test results"). Merged as PR #185 (CI 957 passed, 6 skipped, 1 xfailed in 782.25 s).
- **2.6.6 (Review: Part 1)**: on branch `review/2.6.6-remote-access-part1`. 12 findings: 10 fixed, 2 deferred to 2.6.7 (`deploy-status` memory lines, server version). Full suite 962 passed, 1 xfailed, 1 xpassed; golden set as the baseline; 98 primary (single runs). Details in `notes/remote-access-overview.md` ("2.6.6 Review results"). Merged as PR #186 (CI 957 passed, 6 skipped, 1 xfailed in 752.71 s).
- **2.6.7 (Rest)**: every open item is fixed, accepted, dropped or deferred, with the outcome table in `notes/remote-access-overview.md` ("2.6.7 open items and outcomes"). PRs #187 to #201, each behaviour change on its own: server version 1.0.0, `mcp` memory in `deploy-status`, plugin loading on first lookup, `rag` split into ingestion and query, lab, script and test layouts, a new VM model, a readiness file for the healthcheck, and a queued, time-limited `ask` and `search`. Last CI: 1001 passed, 6 skipped, 1 xfailed in 495.72 s. VM 1 redeployed and smoke passed. Part 2 (authentication) waits for the security stage. Close-out docs merged as PR #202 (CI 1001 passed, 6 skipped, 1 xfailed in 443.97 s).

## Story 3.1 (Agent framework selection) - COMPLETE

- **3.1.1 (Study)**: LangGraph, CrewAI and Microsoft Agent Framework were surveyed, AutoGen was ruled out and the 3.1.2 experiments were set. PR #203, CI 1001 passed, 6 skipped, 1 xfailed in 464.39 s.
- **3.1.2 (Lab)**: Microsoft Agent Framework chosen. PR #204 (the #203 record), CI 1001 passed, 6 skipped, 1 xfailed in 413.85 s. PR #205 (prototypes), CI 1001 passed, 6 skipped, 1 xfailed in 540.57 s. PR #206 (X2 and X3), CI 1001 passed, 6 skipped, 1 xfailed in 417.14 s. PR #207 (X4 and X5), CI 1001 passed, 6 skipped, 1 xfailed in 445.20 s. PR #208 (decision), CI 1001 passed, 6 skipped, 1 xfailed in 548.52 s.
- **3.1.3 (Build)**: Agent Framework added, with a minimal agent that has one search tool. PR #209, CI 1008 passed, 6 skipped, 1 xfailed in 395.68 s.
- **3.1.4 (Build)**: agent model and step-limit settings. PR #210, CI 1012 passed, 6 skipped, 1 xfailed in 385.32 s. A failed model request then became one error line. PR #211, CI 1015 passed, 6 skipped, 1 xfailed in 449.52 s.
- **3.1.5 (Test)**: PR #212 (the #211 record), CI 1015 passed, 6 skipped, 1 xfailed in 425.77 s. PR #213 (a run whose searches return nothing raises `AgentError`), CI 1017 passed, 6 skipped, 1 xfailed in 428.91 s. PR #214 (a failed tool call is reported on one line), CI 1018 passed, 6 skipped, 1 xfailed in 459.26 s. Then invalid tool call tests, a live test, and memory and response time measured locally and on the redeployed VM (`notes/agent-framework-overview.md`, "Agent tests and measurements"). PR #215, CI 1023 passed, 7 skipped, 1 xfailed in 577.61 s. PR #216 (the tests and measurements record), CI 1023 passed, 7 skipped, 1 xfailed in 334.69 s.
- **3.1.6 (Review)**: PR #217 (the #216 record and the agreed review list), CI 1023 passed, 7 skipped, 1 xfailed in 389.03 s. PR #218 (the prototypes and `fix_response` removed, Cloudflare workaround tests), CI 1030 passed, 7 skipped, 1 xfailed in 608.91 s. PR #219 (shared base URL, renamed workarounds, run checks split out), CI 1030 passed, 7 skipped, 1 xfailed in 489.38 s. PR #220 (the agent formats search results like the plain query), CI 1031 passed, 7 skipped, 1 xfailed in 420.05 s. Then the notes, README, CHANGELOG and portfolio; open items for 3.2 are in `notes/agent-framework-overview.md`. PR #221 (the documents), CI 1031 passed, 7 skipped, 1 xfailed in 361.87 s.
- **3.1.7 (Open points)**: PR #222 (a stopped vector database at agent start-up is reported as one error line), CI 1032 passed, 7 skipped, 1 xfailed in 468.43 s. PR #223 (the shared `one_line` helper), CI 1034 passed, 7 skipped, 1 xfailed in 607.32 s. The first VM was then redeployed: smoke test passed and one agent run completed (`notes/agent-framework-overview.md`, "Open points closed"). PR #224 (the 3.1.7 notes), CI 1034 passed, 7 skipped, 1 xfailed in 507.71 s.

## Story 3.2 (Multi-agent design) - COMPLETE

- **3.2.1 (Study)**: an own `WorkflowBuilder` graph with a planner, a retriever and an executor was agreed, to be confirmed in 3.2.2. PR #225, CI 1034 passed, 7 skipped, 1 xfailed in 557.22 s.
- **3.2.2 (Lab)**: prototype in `labs/agents/multi_agent_prototype.py`. The design is confirmed, with a fixed response format for the planner. Results and open points are in `notes/multi-agent-overview.md`. PR #226, CI 1034 passed, 7 skipped, 1 xfailed in 554.11 s.
- **3.2.3 (Build)**: the planner and the retriever in `src/eai/agents/multi_agent.py`, tested with a fake model. PR #227, CI 1048 passed, 7 skipped, 1 xfailed in 384.26 s.
- **3.2.4 (Build)**: the executor, `make multi-agent-ask` and `agent.max_queries`; tested with a fake model. PR #229, CI 1059 passed, 7 skipped, 1 xfailed in 319.81 s.
- **3.2.5 (Test)**: the multi-agent graph searches the question first, then the planner's queries; golden set results are in `notes/multi-agent-overview.md`. PR #231, CI 1061 passed, 7 skipped, 1 xfailed in 471.36 s. PR #232, CI 1075 passed, 7 skipped, 1 xfailed in 391.16 s. PR #233, CI 1106 passed, 7 skipped, 1 xfailed in 388.95 s. Failure checks, the comparison with the single agent and the VM run are recorded there; each open defect is listed with a reason. PR #234, CI 1106 passed, 7 skipped, 1 xfailed in 634.41 s.
- **3.2.6 (Refactor)**: review, refactor and documentation. The agents share `eai.agents.common` and one database connect helper, and the ask scripts are in `scripts/agents/`. PR #235, CI 1126 passed, 7 skipped, 1 xfailed in 578.97 s. The agent model clients are plugins in `eai.agents.clients.providers`: PR #236, CI 1136 passed, 7 skipped, 1 xfailed in 443.68 s. A stopped database and other errors are reported on one line: PR #237, CI 1145 passed, 7 skipped, 1 xfailed in 348.14 s. The output limit is the setting `llm.max_tokens`: PR #238, CI 1150 passed, 7 skipped, 1 xfailed in 554.34 s. Every model client has one default timeout of 120 s: PR #239, CI 1154 passed, 7 skipped, 1 xfailed in 401.31 s. Agent test gaps closed, a live graph test added and the answer check moved to `eai.llm.answer_check`: PR #240, CI 1159 passed, 8 skipped, 1 xfailed in 461.96 s. Setup failures of the four ask commands are one error line: PR #241, CI 1169 passed, 8 skipped, 1 xfailed in 552.72 s. A failed `rag_query` is one error line: PR #242, CI 1170 passed, 8 skipped, 1 xfailed in 384.40 s. `make mcp-end-to-end` imports its helper from the right place again: PR #243, CI 1171 passed, 8 skipped, 1 xfailed in 475.95 s. `rag-eval` runs the plain query, the agent or the graph: PR #244, CI 1180 passed, 8 skipped, 1 xfailed in 561.34 s. Baselines for the agent and the graph: PR #245, CI 1180 passed, 8 skipped, 1 xfailed in 418.16 s. The test files follow the `src` folders and file names: PR #246, CI 1180 passed, 8 skipped, 1 xfailed in 439.47 s. Open gaps are listed with reasons, and the leads for 3.2.7 are in `notes/multi-agent-overview.md`. The documents were brought up to date: PR #247, CI 1180 passed, 8 skipped, 1 xfailed in 548.88 s. The VM was redeployed after it, the smoke test passed and one MCP `ask` answered. The smoke test also checks the agents and the MCP server: PR #248, CI 1190 passed, 8 skipped, 1 xfailed in 555.75 s, passed on the VM. VM ask targets and `make smoke`: PR #249, CI 1209 passed, 8 skipped, 1 xfailed in 2753.96 s.
- **3.2.7 (Rest and buffer)**: `eai/loaders/base.py` is split by job: PR #250, CI 1213 passed, 8 skipped, 1 xfailed in 387.97 s. The prompt formatting moved to `eai/llm/prompt.py`: PR #251, CI 1215 passed, 8 skipped, 1 xfailed in 471.95 s. `Chunk` and its ID moved to `eai/chunking/chunk.py`: PR #252, CI 1215 passed, 8 skipped, 1 xfailed in 584.98 s. `Chunk.from_text` builds a new chunk with its ID: PR #253, CI 1217 passed, 8 skipped, 1 xfailed in 504.91 s. The semantic strategy's query embedding no longer fails: PR #254, CI 1218 passed, 8 skipped, 1 xfailed in 543.56 s. The semantic strategy can be built from the config: PR #255, CI 1222 passed, 8 skipped, 1 xfailed in 466.29 s. `Chunk.from_text` takes `doc_type`: PR #256, CI 1223 passed, 8 skipped, 1 xfailed in 445.20 s. Plugins and adapters are built with `from_config`: PR #257, CI 1225 passed, 8 skipped, 1 xfailed in 448.31 s. `reconcile_source_chunks` moved to `eai/vector_db/reconcile.py`: PR #258, CI 1225 passed, 8 skipped, 1 xfailed in 395.44 s. Chunk and MCP helpers are shared: PR #259, CI 1233 passed, 8 skipped, 1 xfailed in 404.57 s. Repeated constants are defined once: PR #260, CI 1234 passed, 8 skipped, 1 xfailed in 488.39 s. The measurement script loads `notes` from the repo: PR #261, CI 1236 passed, 8 skipped, 1 xfailed in 491.64 s. The check scripts read `DeploymentSettings`: PR #262, CI 1238 passed, 8 skipped, 1 xfailed in 562.09 s. One default for `k`: PR #263, CI 1243 passed, 8 skipped, 1 xfailed in 447.57 s. CI runs ruff and builds the production image: PR #264, CI 1243 passed, 8 skipped, 1 xfailed in 483.95 s. Tests for the measurement, comparison and persistence scripts: PR #265, CI 1252 passed, 8 skipped, 1 xfailed in 435.91 s. The local smoke test passed, VM 1 was redeployed, its smoke test passed and one MCP `ask` answered. The outcome of every open item is in `notes/multi-agent-overview.md`. The close-out: PR #266, CI 1252 passed, 8 skipped, 1 xfailed in 320.16 s.

## Story 3.3 (Agent orchestration with MCP tools) - IN PROGRESS

- **3.3.1 (Study)**: sources, options and the design are in `notes/mcp-orchestration-overview.md`. PR #267, CI 1252 passed, 8 skipped, 1 xfailed in 390.57 s.
- **3.3.2 (Lab)**: `labs/agents/mcp_search_prototype.py` calls the MCP `search` tool from code; results are in `notes/mcp-orchestration-overview.md`. PR #268, CI 1252 passed, 8 skipped, 1 xfailed in 407.08 s.
- **3.3.3 (Build)**: the agents' retrieval is async, so it can also come from the MCP `search` tool. PR #269, CI 1253 passed, 8 skipped, 1 xfailed in 395.87 s. `agent.retrieval: mcp` takes the graph's passages from the MCP server. PR #270, CI 1265 passed, 8 skipped, 1 xfailed in 441.13 s.
- **3.3.4 (Build)**: an MCP server that cannot be used or an unexpected search result ends in one error line; `make multi-agent-mcp-ask` and `deploy-multi-agent-mcp-ask` (a `mcp-client` service on the server's network) run the MCP path. PR #271, CI 1285 passed, 8 skipped, 1 xfailed in 553.48 s.
- **3.3.5 (Test and debug)**: `rag-eval` takes `--retrieval direct|mcp`, so an MCP run needs no edit of `config.yml`. PR #272, CI 1296 passed, 8 skipped, 1 xfailed in 337.59 s. The MCP `search` tool reranks by default, and the graph's MCP retrieval follows `reranker.enabled`. PR #273, CI 1304 passed, 8 skipped, 1 xfailed in 414.93 s. MCP with reranking matched direct on the golden set, a broken connection ends in one error line, and the VM answered in 186 s after an `mcp` restart; figures in `notes/mcp-orchestration-overview.md`.

## Workflow patterns established (apply going forward)

- Daily Dev Workflow (Confluence) covers branch→commit→push→PR→cleanup;
  repo/notes/docs/README are the source of truth, not Confluence (Story 3).
- Notebooks committed to git as lab records, never gitignored.
- New Python packages: install → `pip freeze > requirements.txt`; watch
  for stale/future exact pins breaking a fresh clone; verify a
  `requirements.txt` change against a **fresh venv install**, not just
  the local venv it was frozen from (bit twice: Story 2's dependency
  pins, 1.3.2's `en_core_web_sm`).
- `notes/` = personal learning notes; `docs/` = user-facing docs;
  README/CHANGELOG stay at repo root.
- Always `deactivate` before activating a different project's venv.
- Run git operations from the **host terminal**, never inside a Dev
  Container (root-owned `.git/` files on the WSL2 bind mount otherwise
  block later host-side git commands).
- Branch naming: `<type>/<story>.<subtask>-<short-description>` —
  `study/`, `lab/`, `build/`, `test/`, `review/`, `fix/`. Commit
  messages keep the sub-task ID. Fixes found while still on a
  sub-task's branch go in that same branch.
- **Commit immediately after each verified-working step** — a manual
  test pass or `make test` confirmation is not durable; only a commit
  is (adopted after Story 1.3.4's uncommitted-work incident).
- **A prior session's handoff/resume document can overclaim
  completeness** — verify each "already done" claim against actual
  file content and an actual test run before building on top of it
  (established 1.2.6, reinforced throughout 1.3).
- **After any file/module relocation** (e.g. the 1.2.7 `src/`→`src/eai/`
  reorg), grep the whole repo for stale references, not just the files
  under active development — this class of bug (wrong `Path(__file__).parent`
  depth, missing registration imports, stale import paths) recurred
  independently across multiple files in both 1.2.6 and Story 1.3.
- A public function's **return-shape change** (e.g. `load_documents()`
  going from a bare list to a `(docs, result)` tuple) needs a
  deliberate repo-wide grep for every call site — pytest only catches
  call sites it actually collects; standalone scripts need a manual
  smoke test.
- LangChain 1.x moved `PromptTemplate` etc. out of the top-level
  `langchain` package into `langchain_core`/`langchain-classic` —
  expect import-path mismatches following older guides. LangChain's
  docs site itself has since been restructured at least once
  (1.3.1) — verify links live before finalizing notes.
- Docker Desktop's WSL integration can silently disable — check Docker
  Desktop Settings → Resources → WSL Integration before assuming a
  reinstall is needed.
- Ruff's `--fix` silently removes unused imports (F401) — a syntax
  error is a more reliable way to force a real CI failure for testing.
- Container's PID 1 doesn't respond reliably to `SIGTERM`/`kill` in
  WSL2/Docker Desktop — prefer `docker inspect`-level verification over
  live crash simulation for a dev-only container.
  - **Python evaluates function default arguments once, at definition time** — a
  default like `k: int = AppConfig.retrieval.top_k` doesn't just fail (pydantic model
  fields aren't class attributes); even a version that somehow worked would freeze at
  import time and never track `config.yml` changes. Config-driven values must be
  resolved at call time, inside the function body. Found in Story 1.4.
- **A truncated preview string is not evidence of absence** — a notebook conclusion
  based on ~80-character chunk previews was wrong; retracted once an explicit
  substring check on full text was run. Always check full text before concluding
  something is missing. Found in Story 1.4.
- **The same bug can recur independently in more than one place** — the
  `metadata=doc.metadata` omission (Story 1.4) hit both `rag_pipeline.py` and a test
  fixture separately; worth grepping for the same call shape elsewhere once one
  instance is found, not assuming a single fix covers it.
- **Evaluate a retrieval change through the real pipeline, not rank comparison
  alone** — 1.5.2's rank-only comparison called hybrid search inconclusive; testing via
  `answer_question()` at production `top_k`, `temperature=0`, repeated, showed it fixed
  the failure. Test at the level where the failure was actually observed. Found in
  Story 1.5.
- **A parameter default can silently shadow config** — `mode`'s default hid
  `config.retrieval.mode`, leaving the config setting dead. Related to the
  defaults-evaluated-at-definition-time lesson from Story 1.4; check that every
  config-driven parameter actually reaches the code path. Found in Story 1.5.4.
- **After a config restructure, sweep the test mocks** — a stale mock survived one
  and failed with `NotADirectoryError`, caught only by CI. Found in Story 1.5.4.
- **Check the cause of an unexpected xpass before editing xfail markers or Jira
  notes** — the 1.5 xpass was a missing import in an unrelated test file, not the
  xfail it was first blamed on. Found in Story 1.5.5.
- **A silent fallback can hide a broken path for months** — `AppConfig.load()`'s "missing file ->
  defaults" behavior hid a wrong `DEFAULT_CONFIG_PATH` from the 1.2.7 reorg until a config value
  differed from its default. After relocating a module, test that its file-path constants resolve
  to real files, and verify config-driven behavior end to end, not just via explicit arguments.
  Found in Story 1.5.6.
- **Qualify a judge model before trusting its scores** — define the gate (parses reliably, agrees
  with verdicts you already know, stable across repeats) first, and let a failed gate end the
  idea instead of tuning until it passes. Found in Story 1.6.2.
- **A test run must never share a collection with production** — a comparison test quietly reset
  the production index, and the only symptom was answers turning into "the context does not
  contain it". A before/after guard catches this, but prove it with a probe that actually changes
  the data, and remember it cannot see an index that was already missing (after `make down` the
  guard reports `absent`; restore with `make rag-demo`). Found in Story 1.6.2 and 1.6.5.
- **An empty index must abort an evaluation, not score 0.00** — a zero that looks like a result
  is worse than an error. Errors are never scored. Found in Story 1.6.3.
- **Check what a metric can detect before drawing a conclusion** — Hit@k and Recall@k were 1.00
  at k=3 and k=5, so they could separate "reranker on" from "off" but nothing finer; and the
  `--k` flag changes only the scoring window, not what the model sees. Found in Story 1.6.4.
- **Verify a guess before it stays in the record** — "probably excludes" in a `known_failing`
  reason was checked against how `doc_type` is assigned and replaced with the confirmed cause.
  Likewise, check what a figure measures when it is repeated across files: 13.85GB is the
  host's RAM, but WSL2 only gets about 6.7GiB. Found in Story 1.6.6.
- **A pinned package no test imports can break silently** — `ragas` was pinned but could not be
  imported and nobody noticed; an import smoke test turns that into a failing test. Found in Story 1.6.2.
- **A grep of repo code is not evidence that an installed dependency is unused** - the spaCy
  model (needed by `unstructured` for Markdown) and `tiktoken` (imported lazily) were both
  invisible to import greps; the full test suite and a non-root run were the real check. Found in
  Story 1.7.2 and 1.7.3.
- **A volume only protects data if it is mounted where the service writes** - Chroma wrote to
  `/data` while the volume sat at `/chroma/chroma`, so the index died with the container. Prove
  persistence with a recreate test (`make persistence-check`), not by reading the compose file.
  Found in Story 1.7.2 and 1.7.5.
- **A stale index can make an evaluation look better than a fresh clone** - refresh with
  `make rag-demo` before judging results, and verify from a clean clone. Found in Story 1.7.5.
- **pytest truncates the middle of its assertion report, and the `metrics=` at the end belongs
  to the last case** - for per-case figures use `make rag-eval ARGS="--repeats 3 --no-output"`.
  Judge a generation change on the whole golden set with repeats; one run per case passed
  prompt wordings that regressed other cases. Found in Story 1.7.5.
- **Check what a figure measures before repeating it** - per-image size (`docker image ls`) and
  host-wide `docker system df` differ, and `capstone_docs` chunk counts (607, 609, 634, 660, 676)
  are different index states. Found in Story 1.7.6.
- **A smoke check that never loads a model can pass while a real query fails** - the VM check passed with offline mode on, but the first query failed loading the reranker, which had not been cached. The check now loads the reranker and builds the embedding provider, and was shown to fail with a model name that is not cached. Found in Story 1.8.7.
