# RAG v1 — Document Ingestion Pipeline

> Story 1.3 (Phase 1 / Sprint 5). Reorganized in 1.3.6 from the original
> chronological (1.3.1 → 1.3.5) working notes into a topic-based
> reference, matching the structure used for `vector-databases-overview.md`
> and `embeddings-chunking-overview.md`. The full incident-by-incident
> history remains in git (this file's prior versions, and the PR
> descriptions/Jira comments for Sub 1.3.1–1.3.5) — this version
> describes final state plus the lessons worth carrying forward, not a
> rearranged version of the original blow-by-blow.

## Summary

The RAG pipeline's ingestion layer (`src/eai/loaders/base.py` +
`src/eai/loaders/formats/`) now supports four document formats — PDF, DOCX,
Markdown, and plain text — through a self-registering plugin
architecture, replacing the `.txt`/`.md`-only raw-text loading that
existed through Story 1.2. `load_documents()` walks a directory,
dispatches every file to its registered loader, isolates per-file
errors and unsupported extensions into a reported summary rather than
aborting the batch, and detects source files deleted from disk so their
orphaned chunks get cleaned up automatically. A new `eai.registrations`
bootstrap module centralizes the four plugin-registration imports
(chunking strategies, embedding providers, document loaders, vector DB
adapters) that every entry point needs.

## Concepts

**Loader plugin architecture** — `DocumentLoader` (ABC) + `@register_loader`
decorator + `get_loader_for_path()` registry, in `src/eai/loaders/base.py`,
mirroring the `ChunkingStrategy`/`EmbeddingProvider` pattern from 1.2.3.
Each format's loader lives in its own file under `src/eai/loaders/formats/`
(`pdf.py`, `docx.py`, `markdown.py`, `text.py`), a thin wrapper around a
LangChain loader (`PyPDFLoader`, `Docx2txtLoader`,
`UnstructuredMarkdownLoader`, `TextLoader` respectively), returning a
common `LoadedDocument` shape (`.content` + `.metadata`) so downstream
chunking code doesn't care which loader produced it.

**Loader library survey (1.3.1)** — considered LangChain's per-format
loaders vs. the `unstructured` library's single format-agnostic
`partition()` entry point. Chose per-format loaders, to match the
existing plugin pattern and keep the dependency footprint scoped per
format rather than pulling in `unstructured`'s full dependency tree
up front (`unstructured[md]` is still used, but only for
`UnstructuredMarkdownLoader`'s underlying parsing).

**Ingestion reporting** — `IngestionResult` (in `loaders/base.py`)
tracks what loaded, what was skipped as unsupported, and what errored
per run, returned alongside the document list:
`load_documents(dir) -> tuple[list[LoadedDocument], IngestionResult]`.

**Orphan cleanup for deleted sources** — `VectorDBAdapter.get_all_known_sources()`
(implemented per-adapter: Chroma via metadata scan, Qdrant via
unfiltered scroll, pgvector via `SELECT DISTINCT`) lets `run_pipeline()`
detect sources present in the vector DB but absent from the current
run's documents, and clean up their orphaned chunks via the existing
`get_ids_for_source()`/`delete()`. Closes a gap `reconcile_source_chunks()`
alone doesn't cover — it only reconciles sources it's explicitly handed,
never proactively checks for ones that vanished.

## Setup

Dependencies: `pypdf` (PDF), `docx2txt` (DOCX), `unstructured[md]`
(Markdown). Test fixtures live in `tests/fixtures/sample_docs/`,
generated via `tests/fixtures/generate_sample_docs.py` (pure-Python,
`fpdf2` + `python-docx`, no system dependencies) — includes one file per
format plus a deliberately corrupted PDF (`corrupted.pdf`, for
error-isolation testing) and a real-world public-domain PDF
(`real_world.pdf` — NISTIR 7136, a NIST Interagency Report, U.S.
government work, no licensing concern) to exercise genuine PDF
extraction quirks the synthetic fixture can't produce.

Run the pipeline: `make rag-demo` (Docker) or
`PYTHONPATH=src python -m eai.rag_pipeline` (host venv). Run the
chunking/batching measurement script: `make measure-chunking`. Run the
cross-DB comparison: `make compare-dbs`.

## Implementation

`load_documents(source_dir)` (in `loaders/base.py`) walks the
directory non-recursively, dispatches each file via
`get_loader_for_path()`, drops empty documents, and normalizes every
document's `source` metadata to the bare filename — **not** the literal
path string LangChain's loaders default to — so `source` stays stable
regardless of whether `source_dir` is passed relative or absolute (see
Gotchas: this was a real, found-and-fixed bug).

`run_pipeline()` (`src/eai/rag_pipeline.py`) now:
1. Loads via `load_documents()`, prints the `IngestionResult` summary.
2. Resolves `strategy`/`embedder`/`adapter` from `config` unless the
   caller passes them explicitly (all three now follow the same
   override pattern — previously only `embedder` did).
3. Reconciles each document's chunks via `reconcile_source_chunks()`.
4. Runs orphan cleanup: diffs `adapter.get_all_known_sources()` against
   the sources actually seen this run, deletes chunks for anything
   missing.
5. Runs the test query and returns results.

`eai.registrations` (`src/eai/registrations.py`) is a single module
that imports `eai.chunking.strategies`, `eai.embeddings.providers`,
`eai.loaders.formats`, and `eai.vector_db.adapters` for their registration
side effects — every script/entry point imports this one module now,
instead of remembering all four individually.

## Decisions

**Per-format LangChain loaders over `unstructured.partition()`** (1.3.1)
— matches the existing plugin pattern, smaller per-format dependency
footprint. `unstructured` remains a documented fallback if OCR or
table-structure extraction becomes a real need later.

**`.md` migrated to `MarkdownLoader`, not kept as raw text** (1.3.4) —
the whole point of the plugin architecture is one consistent path per
format; keeping `.md` as a permanent raw-text special case would have
undermined that. Accepted one-time re-indexing churn as the cost.

**Deleted-source-file cleanup via a lightweight `get_all_known_sources()`
diff, not LangChain's `index()`/`RecordManager`** (1.3.1, executed
1.3.4) — the only real gap vs. LangChain's indexing API is "detect
whole-source deletion," which doesn't justify standing up a new
persistent record-manager store or reworking `VectorDBAdapter` to fit
LangChain's `VectorStore` interface, especially given `reconcile_source_chunks()`
already covers per-source reconciliation correctly.

**`run_pipeline()`'s `strategy`/`adapter` made override-able, matching
`embedder`** (1.3.6) — closes an inconsistency where only the embedder
could be swapped in directly by a caller/test without monkeypatching.

**`rag_pipeline_v0.py` → `rag_pipeline.py`, `measure_1_2_5.py` →
`measure_chunking_and_batching.py`** (1.3.6) — both names had drifted
from what the files actually do; "v0" and a Sub-task number are both
the kind of version/number-coupled naming that goes stale as scope
grows. Renamed to plain, descriptive names instead.

## Test Results

`tests/test_loaders.py` — mocked unit tests per loader plugin (dispatch
correctness, `.content`/`.metadata` mapping), isolated from real
PDF/DOCX parsing libraries.

`tests/test_ingestion_e2e.py` — live end-to-end test (dedicated Chroma
test collection, skips gracefully if unreachable) ingesting the full
`sample_docs/` fixture set and confirming each format's content is
genuinely retrievable, not just loadable.

`tests/test_document_loader.py` — extended with unsupported-extension
reporting, per-file error isolation (using the shared `corrupted.pdf`
fixture), the source-normalization regression test (relative vs.
absolute `source_dir` produce identical `source` metadata), and a
full-four-format test.

`tests/test_rag_pipeline.py` — extended with dedicated coverage for the
orphan-cleanup deletion path (previously exercised only by manual
`make rag-demo` runs, not the test suite) and the new `strategy`/`adapter`
override parameters.

`tests/test_retrieval_quality.py`, `tests/test_vector_db_comparison_quality.py`
— updated for the `.md` → `MarkdownLoader` migration; see Known
Limitations for the `oci-compute-shape` case's resolve/reopen history.

**Final verified state**: `make test` → 112 passed, 2 xfailed
(`Chroma-vs-Qdrant` from 1.1.5, and `oci-compute-shape` — see below),
0 failed, 0 errors, 0 warnings.

## Known Limitations

**Chroma vs. Qdrant/pgvector L2-vs-cosine ranking divergence** (1.1.5,
still open) — Chroma's default L2 distance metric occasionally ranks a
different, topically-related-but-less-precise chunk above the correct
one on borderline queries. Documented, not fixed — a property of the
distance metric, not a bug.

**`oci-compute-shape` — resolved, then reopened as a different problem**
(1.1.5 → 1.3.4 → 1.3.5) — originally the same L2-ranking issue as
above. Briefly and genuinely resolved in 1.3.4 when the `.md` →
`MarkdownLoader` migration changed `oci-compute.md`'s chunk boundaries
enough to fix the ranking (confirmed across 4+ runs). Reopened in 1.3.5
for an entirely different reason: `notes/rag-v1-ingestion-overview.md`
itself — part of the same indexed corpus — grew detailed content
*about* this very limitation, and that content began out-ranking the
real answer document. This is **corpus self-reference pollution**, not
a metric or loader issue: writing extensively about a retrieval
limitation, inside the corpus being retrieved from, can make the
writing itself the top match for the query it describes. Currently
`xfail` again, with an updated reason. Open question, not resolved:
should process/meta documentation be excluded from whatever corpus a
RAG system indexes? Worth a real design decision in a later Story.

**Real-world PDF extraction is only lightly tested** — `real_world.pdf`
(NISTIR 7136) confirms ingestion doesn't error against genuine
multi-page, non-synthetic PDF encoding, but no known-answer assertions
are made against it (its exact wording isn't controlled). Multi-column
layouts, embedded tables, and scanned/OCR'd content remain unexercised.

**`langchain-community` is sunset/archived** — all four loader plugins
depend on it; no official standalone replacement exists yet for
`PyPDFLoader`, `Docx2txtLoader`, or `TextLoader` (only
`UnstructuredMarkdownLoader` has one, via `langchain-unstructured`).
Pinned versions continue to work; no further upstream fixes will land.
The deprecation warning is suppressed in `pyproject.toml`'s
`filterwarnings` (scoped to this one message only), not silenced
blanket-wide. Revisit opportunistically.

## Gotchas

- **Registration-import omissions, recurring** — `eai.loaders.formats` (and
  its siblings) only take effect if actually imported somewhere at
  startup; this was missed independently in `rag_pipeline.py`,
  `measure_chunking_and_batching.py`, and `vector_db_comparison.py`
  across this Story, each surfacing as "everything silently skipped as
  unsupported" rather than a clear error. Fixed structurally via
  `eai.registrations` — one import replaces remembering four.
- **`Path(__file__).parent`-count errors after the 1.2.7 reorg** — every
  script that computes a path relative to its own file location needed
  re-counting after files moved deeper into `src/eai/scripts/`. Hit
  multiple times (`rag_pipeline.py`'s `notes_dir`, `vector_db_comparison.py`'s
  `notes_dir` *and* its separate `RESULTS_PATH` constant). No
  structural fix applied here beyond care and a "verify the path
  resolves and exists before re-running the whole script" habit — both
  scripts' entry points now assert on their own document count instead
  of silently proceeding with zero, which would have caught this
  faster.
- **`source` metadata instability caused false-positive orphan
  deletion** — a genuinely data-loss-shaped bug: initial orphan-cleanup
  logic used each loader's raw (path-dependent) `source` metadata,
  which differed between a relative-path host-venv run and an
  absolute-path container run for the identical file — causing every
  previously-indexed file to look "deleted" on a differently-invoked
  run. No content was actually lost (re-ingestion happened in the same
  pass), but the mechanism could have silently destroyed real indexed
  content on a read-only pipeline. Fixed by normalizing `source` to the
  bare filename at load time, regardless of invocation form. Now has
  dedicated regression test coverage.
- **`load_documents()`'s return shape changed from a bare list to a
  `(docs, IngestionResult)` tuple** partway through this Story, and
  several call sites (`rag_pipeline.py`, two test files, two scripts)
  needed updating each time it did — worth remembering that a public
  function's return-shape change needs a deliberate, repo-wide grep for
  every call site, not just the ones under active development.
- **A fully verified, working implementation was never actually
  committed** during 1.3.4 — an entire round of work (multi-format
  ingestion, orphan cleanup) was manually confirmed working via
  `make rag-demo` and `make test`, then discovered, a session later, to
  have never been committed at all (`git log` showed only 1.3.3
  commits). Root cause never conclusively identified. **Adopted
  practice going forward**: commit immediately after each
  verified-working step, rather than accumulating several verified
  stages before committing — a manual test pass is not durable; only a
  commit is.
- **fpdf2's core fonts are Latin-1 only** — an em dash in synthetic
  fixture content raised `FPDFUnicodeEncodingException`; fixed by using
  a plain hyphen in fixture text rather than registering a Unicode TTF
  font.
- **CI-only dependency failures don't always reproduce locally** — a
  stray `en_core_web_sm==3.8.0` pin (unresolvable outside a direct wheel
  URL) broke the Docker build in CI despite passing on a local venv
  where it happened to already be installed from an unrelated prior
  step. Confirmed unused via grep, removed outright.

## Status

Story 1.3 (Sub 1.3.1 through 1.3.6) complete. Multi-format ingestion is
production-wired into `run_pipeline()`; orphan cleanup runs
automatically; test coverage spans unit, live end-to-end, and
regression tests for every bug found along the way. Two known
limitations remain open and documented (Chroma L2 ranking,
`oci-compute-shape`'s corpus self-reference reopening) — neither
blocks Story 1.4.