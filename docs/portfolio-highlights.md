## Cloud Infrastructure Foundations (Oracle Cloud Infrastructure)

Provisioned a secure, dedicated cloud environment for the Enterprise AI
Platform capstone using Infrastructure-as-Code (Terraform) on Oracle
Cloud Infrastructure (OCI).

**What was built:**
- A dedicated OCI compartment isolating all project resources from the
  tenancy root, following cloud governance best practice
- A scoped IAM group and policy applying least-privilege access —
  narrowed from an initial broad grant to specific resource-type
  permissions (compute, networking, object storage, block storage) plus
  read-only visibility elsewhere
- A reusable Terraform module (`infra/oci/`) with outputs for downstream
  consumption by future infrastructure components
- A verification script and Makefile-driven workflow (`make oci-plan`,
  `make oci-apply`, `make oci-verify`) enabling repeatable, auditable
  infrastructure changes

**Skills demonstrated:** Infrastructure-as-Code (Terraform), OCI IAM
and compartment design, least-privilege policy authoring, CLI-based
verification and drift detection, technical documentation.

## OCI Networking (Story 0.6)

Designed and implemented core networking for the capstone cloud
environment on Oracle Cloud Infrastructure: a VCN with a public subnet,
Internet Gateway, route table, and security list — all as Terraform,
following an incremental study → lab → build → test → review workflow.
Verified via automated checks and drift-detection testing (manual
console/CLI changes are detected and reverted by Terraform).

## OCI Compute Provisioning (Story 0.7)

Provisioned and Terraform-managed the capstone project's first compute
resource on Oracle Cloud Infrastructure, and navigated a real-world
Always Free capacity constraint end-to-end rather than around it.

**What was built:**
- An Always Free compute instance, fully managed via a parameterized
  `oci_core_instance` Terraform resource — shape, boot image, and SSH
  key are all config-driven rather than hardcoded, so the instance
  definition can be re-targeted (e.g. to a different shape) with a
  variable change, not a rewrite
- Dedicated SSH key-pair access, kept intentionally separate from the
  IAM API signing key used for infrastructure automation — a clean
  separation between "access to manage the cloud" and "access to the
  running system"
- A retry-loop provisioning script handling three distinct transient
  failure modes (capacity, rate-limiting, network timeouts) encountered
  organically while working through Oracle's Always Free Ampere A1
  capacity constraints — reusable for any future retry scenario
- Automated verification (instance state, shape, IP) integrated into the
  existing infrastructure verification script, plus confirmed
  idempotency and self-healing drift correction (a manual console change
  was detected and reverted by Terraform)

**A real infrastructure trade-off, made and documented:** the original
target shape (Ampere A1, ARM) proved unavailable under Oracle's Always
Free capacity limits throughout this work. Rather than block on it
indefinitely, the decision was made to provision on an alternative
Always Free shape instead — with the original shape preserved as a
fully-specified, ready-to-activate configuration option. This kind of
call — recognizing when to stop chasing an ideal-but-blocked path and
ship a documented, working alternative — is a routine part of real
infrastructure work.

**Skills demonstrated:** Infrastructure-as-Code (Terraform), cloud
compute provisioning, SSH key management, resilient automation design
(retry/backoff logic), infrastructure verification and drift testing,
pragmatic trade-off decision-making under real platform constraints.

## Story 0.8 — Azure Foundations: Multi-Cloud Literacy

Completed Microsoft's AZ-900 Azure Fundamentals path and built a small,
Terraform-managed Azure footprint specifically to compare against this
project's actual OCI-based production infrastructure — not to duplicate
it.

**What this demonstrates:** the ability to pick up a second cloud
provider's core concepts quickly by actively mapping them against ones
already deeply understood, rather than learning Azure "from scratch" as
if OCI experience didn't exist. Concretely:

- Recognized that OCI compartments, Azure resource groups, and Azure
  subscriptions all solve the same organizational-boundary problem, just
  with different granularity defaults
- Applied the same "start functional, harden later" IaC discipline
  already used for OCI's IAM policy (broad → scoped) to a different kind
  of decision on Azure — the auth-strategy choice (CLI auth now, Service
  Principal deferred until there's an actual automation need), rather
  than reflexively over-engineering a learning-only environment
- Built matching tooling on both clouds — `make oci-*` / `make azure-*`,
  `verify-oci-infra.sh` / `verify-azure-infra.sh` — reinforcing that
  once IaC discipline is established once, it transfers cleanly to a new
  provider

**Scope discipline:** explicitly kept Azure resources to a single
throwaway resource group rather than mirroring the full OCI build
(networking, compute) — a deliberate choice to avoid scope creep on a
comparative-learning exercise, documented as a scope note directly in
`notes/azure-foundations.md` and the README.

**Skills demonstrated:** cross-cloud conceptual mapping, Infrastructure-
as-Code discipline applied to a second provider, pragmatic scope control
on a learning task, technical documentation.

## Story 1.1 — A Shared Interface Across Three Vector Databases

Built and benchmarked Chroma, Qdrant, and pgvector locally behind a
single common interface, turning "which vector DB should this project
use" from a one-time guess into a hands-on, evidence-backed comparison.

**What was built:**
- A shared `VectorDBAdapter` interface (`connect()`/`reset()`/`upsert()`/
  `query()`) implemented once per backend — an embedded/library-style
  store (Chroma), a dedicated server-based store (Qdrant), and a
  Postgres-extension-based store (pgvector) — so the comparison runner
  and every downstream caller treat all three uniformly despite very
  different underlying architectures
- A structured comparison tool (`vector_db_comparison.py`) that indexes
  the same document set into all three and reports timing and
  top-k results side by side, with per-adapter error isolation so one
  backend failing doesn't abort the run for the other two
- 28 mocked unit tests plus live known-answer retrieval tests run
  against all three real, running services

**Real bugs found and fixed along the way, not just theoretical
coverage:** a benchmark timing artifact where Chroma's insert time
looked misleadingly slow because it happened to absorb the one-time
embedding-model load cost first in the loop (fixed by pre-warming the
model before timing); a stale-duplicate-chunk bug caused by
index-based chunk IDs shifting whenever the source corpus changed,
combined with two of the three DBs persisting data across container
restarts; and a breaking `qdrant-client` API change (`.search()`
removed in favor of `.query_points()`) caught and handled correctly.

**An honest, not swept-under-the-rug finding:** one known-answer query
returned a different, topically-related-but-less-precise result on
Chroma than on Qdrant/pgvector — root-caused to a genuine distance-metric
difference (Chroma's default L2/Euclidean vs. the other two's cosine),
not a bug. Rather than hide or force-fix this, it was marked
`pytest.mark.xfail` with the reasoning documented inline, so the test
suite stays green while the finding stays visible in test output rather
than silently disappearing.

**Skills demonstrated:** adapter/interface design across heterogeneous
systems, vector database internals (indexing approaches, distance
metrics and their practical effect on ranking), benchmarking
methodology (catching and correcting a measurement artifact),
disciplined bug triage, honest documentation of a genuine limitation
rather than a forced fix.

## Story 1.2 — A Self-Registering Plugin Architecture, and the Config Refactor It Enabled

Rebuilt the chunking and embedding layer around a self-registering
plugin pattern, then used that new foundation to reverse an earlier
architectural decision — closing out a limitation that had been
carried since Story 1.1 in the process.

**What was built:**
- **A consistent plugin pattern applied across three separate swap
  points** — chunking strategy, embedding provider, and vector DB
  adapter. Adding a new implementation of any of the three is always
  the same three steps (new file, implement the interface, one
  decorator + one import line) and never requires editing the core
  resolution code that picks between them by name.
- **Content-hash chunk IDs, closing a limitation carried since Story
  1.1.4.** The earlier index-based ID scheme was fragile by design — an
  ID shifted whenever the source corpus changed, silently producing
  duplicate or stale entries. The new scheme derives each chunk's ID
  from its own content, and a new `reconcile_source_chunks()` helper
  diffs old vs. new ID sets per document on re-ingestion, deleting
  exactly the chunks an edit orphaned and upserting the rest — the
  fragility is actually closed, not just worked around with a
  reset-before-write pattern the way the Story 1.1 comparison script
  had to.
- **A deliberate architecture reversal, enabled by the plugin work
  above:** the RAG pipeline's vector DB choice, originally hardcoded to
  Chroma as Story 1.1's production default, is now genuinely
  config-selectable. This wasn't possible to do cleanly until the
  adapter-registry pattern existed to select from — a concrete example
  of infrastructure work paying forward into a better answer for an
  earlier decision, not just decorating new features onto the surface.
- **A deliberate config-design trade-off:** configuration split into
  two objects rather than one merged settings object — `.env` for
  secrets/deployment values, `config.yml` for version-controlled
  tunables (chunking strategy/size/overlap, embedding provider/model,
  vector DB choice). The call was made on this project's actual scale
  (one YAML file, one `.env`, no CLI-arg overrides), not on a
  textbook ideal — the same "match the solution to the problem's real
  complexity" judgment already applied to infrastructure decisions in
  earlier Stories, this time applied to config management.

**Review-sub-task rigor worth calling out on its own:** this Story's
review pass picked up mid-flight from an interrupted prior session's
handoff document, and treated that document's "already done" claims as
a starting hypothesis to verify rather than a source of truth — which
caught a real chain of drift: a test file the handoff doc claimed was
already migrated but still referenced a removed function; three
additional test files an earlier migration pass had missed from its own
file list entirely; a one-off measurement script broken by the same
removed function that no test suite run would ever catch; and a CI gap
(a missing environment secret plus an unrelated container-startup race
condition) that had been silently causing two tests to skip rather than
run, for long enough that it read as a passing suite. Every one of
these was found by checking actual file contents and actual test runs
against what documentation claimed, not by trusting the documentation.

**Skills demonstrated:** plugin/extension architecture design, config
management discipline (secrets vs. tunables), deliberate architectural
iteration (reversing an earlier decision with clear justification once
better infrastructure made it possible), rigorous verification
practice under a resumed/handed-off task, CI and container
orchestration debugging (startup race conditions, missing secrets).

## Story 1.3 — Multi-Format Document Ingestion, and Three Findings Worth More Than the Feature Itself

Extended the RAG pipeline's ingestion layer from single-format raw-text
loading to a genuine multi-format architecture (PDF, DOCX, Markdown,
plain text) — and along the way, surfaced and correctly diagnosed three
findings that say more about engineering discipline than the feature
itself does.

**What was built:**
- **A fourth self-registering plugin swap point, extending the pattern
  from Story 1.2.** Document loaders now follow the exact same
  `DocumentLoader` ABC + `@register_loader` decorator pattern already
  established for chunking strategies, embedding providers, and vector
  DB adapters — one file per format, zero edits to shared resolution
  code to add a new one.
- **Resilient batch ingestion by design, not by accident.** A single
  corrupted or unreadable file no longer aborts an entire ingestion
  run — errors and unsupported extensions are isolated per-file and
  reported in a structured summary, so a 40-file batch with one bad PDF
  still successfully ingests the other 39 and tells you exactly which
  one failed and why.
- **Automatic cleanup for deleted source documents**, closing a gap
  flagged but deliberately deferred back in the original chunk-
  reconciliation design (Story 1.2.4): the pipeline now detects when a
  previously-indexed source file has been removed from disk and cleans
  up its orphaned chunks on the next run, without needing a separate
  persistent record-manager store to do it.
- **`eai.registrations`** — a single-import bootstrap replacing four
  separate registration imports at every entry point, introduced after
  the same "forgot one registration import" mistake independently hit
  three different files. A structural fix to an entire bug class,
  not a patch to each instance of it.

**A genuinely data-loss-shaped bug, caught before it mattered.** The
first version of the orphan-cleanup logic used each document loader's
raw, invocation-dependent path string as its identity key — which
differs between a relative-path run and an absolute-path run of the
identical file. The first real run under this logic treated every
single previously-indexed document as "deleted," because the path
format simply didn't match. No content was actually lost — re-ingestion
happened in the same pass — but the *mechanism* was exactly the shape
of a bug that could silently destroy real indexed data on a
differently-configured or read-only pipeline elsewhere. Root-caused,
fixed by normalizing to a stable identity key, and given dedicated
regression test coverage so it can't silently regress again.

**A subtle RAG failure mode, correctly diagnosed and named — not just
noticed.** A known-answer retrieval test flipped from passing to
failing on a routine re-run, with a different top-ranked result than
the original limitation it was testing. Rather than assume it was the
same known issue recurring, the actual new top result was checked —
and it turned out to be this project's own documentation, growing
detailed enough about a *previous* retrieval limitation that it began
out-ranking the real answer for the query it was describing.
**Corpus self-reference pollution**: writing extensively about a
retrieval problem, inside the very corpus being retrieved from, can
make the writing itself the top match. This is a real, generalizable
RAG design consideration (should process documentation live inside a
production corpus at all?), correctly distinguished from an unrelated
prior finding it superficially resembled, and left as an honestly
open question rather than a rushed fix.

**A process failure, turned into a process improvement.** An entire
round of fully implemented, repeatedly-verified work was discovered, a
session later, to have never actually been committed — `git log` showed
none of it, despite multiple successful manual test runs confirming it
worked. Rather than just quietly redo the work, the root lesson was
made explicit and adopted going forward: a verified-working manual test
is not durable, only a commit is — commit immediately after each
verified step, not after accumulating several.

**Skills demonstrated:** plugin architecture extension to a new domain,
resilient batch-processing design (error isolation over fail-fast),
root-cause diagnosis under a misleading initial hypothesis (the
self-reference case), recognizing and structurally eliminating a
recurring bug class rather than patching each instance of it, catching a
data-integrity bug before it reached production data, and converting a
personal process failure into an adopted team practice rather than a
one-off apology.

## Story 1.4 — Retrieval + Generation, and a Limitation Diagnosed All the Way Down

Turned the ingestion pipeline into a working question-answering system —
retrieve, build a grounded prompt, generate with a local LLM, and a CLI
to run it (`make rag-query`) — entirely on local infrastructure (Chroma +
Ollama). The more valuable output was the set of findings along the way,
including one that was diagnosed thoroughly and deliberately left unfixed.

**What was built:**
- **A fifth self-registering plugin swap point: LLM providers.** Generation
  runs through the same registry pattern used for chunking, embeddings,
  vector DB adapters, and document loaders — Ollama first, a new provider
  is one file plus one import. A naming collision between the interface
  module and its plugin subpackage was spotted before it became a bug (the
  same class of issue that had forced a rename in Story 1.3).
- **Config restructured as nested, typed sections.** `LLMConfig` and
  `RetrievalConfig` (`top_k`, `doc_type`) now sit in `config.yml` alongside
  the chunking and embedding sections, replacing a flat-field first draft
  before it ever reached real code. A tempting shortcut — reading config
  values as function default arguments — was rejected after working out
  that Python evaluates defaults once at import time, so it could never
  track config changes.
- **`doc_type` metadata tagging, resolving the open question from Story
  1.3.** Process documentation is tagged `meta` at load time and excluded
  from generation queries by default, but stays in the index and remains
  searchable on request — a surgical fix rather than deleting content.
- **A live CLI and 13 new tests**, including a regression test for the bug
  below and a new live end-to-end suite that exercises real retrieval and
  real generation (final: 130 passed, 3 xfailed).

**A silent bug found by following a symptom to its real cause.** `doc_type`
wasn't reaching stored chunks, and the obvious explanation was in the new
tagging code. It wasn't: the pipeline's chunking call had never passed
document-level metadata through at all, so every chunk had always been
stored with only three fields regardless of what the loader attached. The
same omission turned up independently in a test fixture, a reminder to
search for the call shape once one instance is found rather than assume a
single fix covers it. The regression test deliberately avoids an existing
test helper whose loose signature would have swallowed the exact missing
argument being tested for.

**A build-vs-buy call made on evidence.** RAGAS was evaluated as the
automated evaluation framework and not adopted. Getting there meant
reading the library's source to find a version conflict (it imports a
module its own dependency had removed), then two rounds of investigation
into why its metrics failed. The second round found the actual mechanism:
Ollama's JSON mode guarantees valid syntax, not schema-conformant content,
so a small local model returns a valid but empty object when handed
RAGAS's real, complex prompt. A larger judge model would probably work, but
none fits the available RAM (the same limit, WSL2's roughly 6.7GiB share of the 13.85GB host RAM, that had already
ruled out 7B-class generation models). A lightweight keyphrase-match
harness was adopted instead, sized to the project rather than to the
framework.

**A limitation diagnosed all the way down, and deliberately left open.**
With retrieval fully fixed, the model still answered one known-answer
question wrongly. The investigation went through two hypotheses that were
formed, tested, and explicitly retracted in the record rather than quietly
deleted — first index instability, then sampling temperature — before
printing what was actually retrieved at each `k` showed the real picture:
retrieval was correct and stable, but the answer-bearing chunk ranked last
by embedding distance, and the model favored earlier context regardless of
correctness. Ruling out `temperature=0` and an explicit prompt instruction
narrowed it further, and a diagnostic reorder (which fixed it, but only by
using knowledge unavailable at real inference time) confirmed the mechanism
without being a deployable fix. The real remedy, reranking, was already out
of scope, so the limitation was reproduced through the live CLI and tracked
as a regression test rather than forced into the release.

**Judgment about when not to refactor.** A suspected inconsistency in how
four plugin modules resolve their configuration was flagged, then
investigated properly in the final sub-task. Reading the code and tests
showed each module's shape matched its own complexity, and one apparent
"inconsistency" was a deliberately tested contract. The outcome was no code
change and a corrected note, rather than a refactor that would have added
indirection for its own sake.

**Skills demonstrated:** LLM application design (retrieval, prompt
grounding, generation), plugin architecture extension, retrieval-quality
diagnosis through to root cause, disciplined hypothesis testing including
retracting wrong ones openly, reading third-party source to resolve a
dependency conflict, evidence-based build-vs-buy evaluation, resource-
constrained engineering (hardware limits shaping model and tooling
choices), regression-test design, and knowing when a documented, tracked
limitation is a better outcome than an incomplete fix.

## Story 1.5 — Hybrid Retrieval, and a Fix Simpler Than the Feature It Was Named After

Added advanced chunking, keyword search, rank fusion, and cross-encoder
reranking to the RAG pipeline, then tested each through the real
end-to-end path rather than trusting isolated metrics. The headline
result was not the one the Story was scoped around: the generation
failure left open in Story 1.4 was fixed by the simplest component,
reranking, not by hybrid search.

**What was built:**
- **`SemanticChunkingStrategy`**, a second chunking strategy behind the
  existing plugin interface, alongside BM25 keyword search
  (`rank_bm25`) and Reciprocal Rank Fusion (RRF) in
  `eai/retrieval/keyword.py` and `eai/retrieval/hybrid.py`.
- **`RetrievalMode`** (`vector` | `keyword` | `hybrid` | `all`) and an
  independent `config.reranker.enabled` switch for a cross-encoder
  reranker (`eai/retrieval/reranking.py`), so each technique can be measured alone
  and in combination. `VectorDBAdapter.get_all_chunks()` supports this
  on Chroma; Qdrant and pgvector raise `NotImplementedError`, matching
  the earlier comparison-only scoping.
- **Production default chosen on evidence:** `reranker.enabled: true`
  with `mode: vector`.
- **Full unit coverage** for chunking, keyword search, RRF, reranking,
  `get_all_chunks()` across all three adapters, and candidate resolution
  across all four modes (final: 165 passed, 2 xfailed, 0 xpassed).

**A wrong verdict, corrected by testing at the right level.** The lab
compared ranks on real Story 1.4 queries and concluded hybrid search was
inconclusive. Rebuilding the test through the real pipeline, at
production `top_k`, `temperature=0`, and repeated runs, showed the
opposite: pure vector search answered "A1.Flex" (wrong) while hybrid
answered "E2.1.Micro" (correct), consistently. The earlier verdict was
corrected openly, in the record, rather than left standing.

**A bigger finding that reframed the Story.** Generalizing into
independent switches showed that reranking alone fixes the primacy-bias
failure in every mode, including plain vector search. Hybrid search is
implemented and available but is a wash on its own: it improves one real
query's rank and worsens another's, a known RRF equal-weighting
trade-off, pinned with a regression test. The Story was named after the
feature that turned out not to be the answer.

**Real bugs found and fixed:**
- **A tokenizer that silently broke exact-match search.** BM25's
  tokenizer collapsed dotted compound strings such as
  `VM.Standard.E2.1.Micro` into a single token, so a bare `E2.1.Micro`
  query never matched. Exactly the kind of identifier keyword search
  exists to catch.
- **Dead configuration.** A parameter default for `mode` silently
  shadowed `config.retrieval.mode`, so the config setting had no effect.
  Caught by CI.
- **A stale test mock** that survived a config restructure and crashed
  with `NotADirectoryError`, also caught by CI.
- **A configuration file that had silently never been read.** `DEFAULT_CONFIG_PATH` pointed one
  directory too shallow after an earlier package reorg, so `AppConfig.load()` quietly fell back
  to built-in defaults and ignored `config.yml`. It stayed invisible because every other value
  matched its default; the reranker, the one value that differed, exposed it during final live
  verification of the Story's own fix. Fixed, with regression tests that assert the path resolves
  to a real file and the production default is actually loaded.
- **A missing `eai.loaders.formats` import** in the vector-DB comparison quality
  test, the same bug class as an earlier Story 1.4 finding. It was the
  real cause of a mysterious unexpected pass, which earlier notes had
  wrongly attributed to a different known failure; the attribution was
  corrected rather than left in the record.

**Evidence-based handling of known failures.** Two xfail markers for the
same known-answer query were resolved properly: the original was pinned
to its exact failing configuration so it stays a true regression marker,
and separate tests confirm the fix in the production configuration.

**Keeping a feature that didn't earn its place, deliberately.**
Semantic chunking showed no measured benefit and its upstream package is
unmaintained. It was kept anyway, but left dormant (not used, not enabled by
default): it is already implemented and tested, costs nothing to retain, and may suit a
different corpus. Its deprecation
warning is suppressed only at the single import site, with a comment
recording the decision, so no other warning is hidden.

**Skills demonstrated:** hybrid retrieval design (BM25, rank fusion,
cross-encoder reranking), evaluating techniques independently and in
combination, correcting an earlier conclusion when end-to-end testing
contradicted it, root-causing a tokenizer bug that defeated exact-match
search, finding dead configuration, regression-test design for known
trade-offs, and choosing the simplest effective solution over the
feature the work was scoped around.

## Story 1.6 — RAG Evaluation: Measuring the Pipeline Without Trusting a Judge

Story 1.4 had a hand-rolled keyphrase check and a failed attempt at RAGAS.
Story 1.6 asked what a proper evaluation should be, tested whether a local
judge model could be trusted to score answers, and built the harness the
evidence supported.

**A judge had to qualify before its scores counted.** The lab set a gate
before running anything: structured output that reliably parses, agreement
with verdicts already known from the known-answer set, and stable scores
across repeats at `temperature=0`. The local llama3.2 judge failed all three.
The stock integration routes failed outright (one echoed the schema back, the
other returned an un-awaited coroutine), and a custom route that forced
schema-enforced output fixed the parsing but not the scoring: correct answers
scored anywhere from 0.33 to 0.83, the wrong A1.Flex answer scored 0.50
against 0.67 for the right one, and repeats spread by up to 0.50. A fixed seed
and a larger context window changed nothing, so the errors were systematic, not
noise. The decision was recorded with the numbers: no LLM judge.

**A judge-free harness instead.** The golden set runs through the real
pipeline with deterministic metrics: a keyphrase check, an abstention flag,
Hit@k, Recall@k and MRR. Because chunk IDs are content hashes that change with
the text, relevance is keyed by source file plus marker text. Statuses mirror
pytest (`pass`, `fail`, `xfail`, `xpass`), so a known failure is tracked with a
reason and a stale marker is surfaced instead of silently kept. A pipeline
error is never scored, and an empty index aborts the run, so a broken setup
cannot masquerade as a result. A CLI compares every retrieval mode with the
reranker on and off, repeats runs to measure stability, and a committed
baseline records the production configuration.

**What the numbers said.** With the reranker on, every retrieval mode passes
8 of 8 scored cases and the modes are indistinguishable. Without it, plain
vector search passes 2 of 8 even though a relevant chunk is in the top 5 for 7
of 8: the problem is ordering and surrounding context, not recall. Hit@k and
Recall@k are already 1.00 at k=3, so on a set this size they cannot detect a
retrieval regression at the production setting. The harness separates "reranker
on" from "off" and nothing finer, and the notes say so.

**Real bugs found and fixed:**
- **The test suite was destroying the production index.** A comparison test
  reset and rebuilt the production collection from chunks without metadata:
  after it ran, the `primary` chunk count went from 98 to 0 and every answer
  became "the context does not contain it". It surfaced because the lab's
  known-answer run passed 2 of 8 until the index was rebuilt. Fixed with
  dedicated test collections and a session-wide guard that fails any test run
  that changes production data, proved by a probe that added one chunk and
  failed at teardown (483/98 became 484/99).
- **A test file silently replaced.** The generation-quality tests had been
  overwritten by a near-copy of the retrieval tests in an earlier commit, and
  the suite stayed green. Found by reading the file, restored.
- **Tests that passed only by accident.** One file worked only through other
  modules' import side effects and failed alone; the fix was one missing
  import. An import smoke test now checks every script and every third-party
  import in `src/`.
- **A dependency that could not be imported.** `ragas` was pinned but failed to
  import because of a version conflict with another pinned package, and nothing
  noticed because no test imported it.
- **A reranker reloaded on every call**, cached after the lab showed 16 model
  loads for 8 questions.
- **Scripts with no tests.** Reset, env-sync, healthchecks and the query CLI got
  fake-based tests; two needed a small refactor to return an exit code and read
  their environment at call time so they could be tested at all.

**Keeping a known failure honest.** One golden case stays `known_failing`: its
only source is a process document the production filter excludes on purpose.
The first reason written for it said the filter "probably excludes" the
document; the review checked how documents are tagged and replaced the guess
with the confirmed cause.

**Skills demonstrated:** designing an evaluation with a qualification gate
before trusting a model-based judge, choosing deterministic metrics when the
evidence ruled the judge out, retrieval metrics keyed to a corpus whose IDs
change, protecting production data from the test suite and proving the
protection works, reading comparison results critically (what a metric can and
cannot detect), and verifying a guess before leaving it in the record.

## Story 1.7 — Containerizing the RAG App: A Data-Loss Bug, an Image a Third the Size, and Tests That Stay Honest

Story 1.7 turned a dev-oriented Docker setup into a reproducible, durable runtime for the
RAG app and then proved it, including from a clean clone.

**A volume that did not hold the data.** After `make down`, the index was gone. The compose file
mounted the `chroma-data` volume at `/chroma/chroma`, but the Chroma image writes to `/data` and
declares no volumes, so the index lived in the container's writable layer. The fix was one path,
and the proof was a recreate test: `make persistence-check` seeds Chroma, recreates the
container and compares a hash of every chunk ID before and after (identical, healthy again in
7.9s).

**An image a third the size.** The pinned requirements carried the CUDA build of torch (15
`nvidia-*` packages, `triton`) while compose passes no GPU. CPU-only torch, a split of the single
`pip freeze` into runtime, dev and notebook files, and a multi-stage Dockerfile cut the
per-image size from 10.5GB to 3.17GB (production) and 3.29GB (dev), and the content size from
3.43GB to 695MB / 727MB. In throwaway builds the cold build went from 43m30s to about 19m, and
a rebuild after a requirements change from 17m to 7m with pip cache mounts; a source-only
rebuild now takes seconds, because the dev stage does not copy source. Those timings depend on
the network, so the notes compare ratios, not absolute times.

**Hardening that was measured, not guessed.** Chroma and Qdrant images have no curl, wget or
Python, so their healthchecks read `/proc/net/tcp` for a listening socket, and the app check was
proven able to fail by stopping Qdrant. Memory limits come from `docker stats` peaks, ports bind
to `127.0.0.1`, the app runs as a non-root user, and the comparison databases sit behind a
Compose profile so the default stack is just the app and Chroma.

**Fast feedback and a CI gate.** A `live` marker splits the tests that need Ollama from the
rest: `make test-fast` takes 130s against 11m26s for `make test`. A retrieval-only check scores
Hit@k, Recall@k and MRR on a small fixture corpus with a stub LLM, runs in CI in about 17s, and
fails rather than skips when Chroma is unreachable. It is a regression gate, not a benchmark; the
notes say so.

**Real findings:**
- **A grep is not proof a dependency is unused.** The spaCy model looked unused (no repo code
  imports spaCy), but `unstructured` needs it for Markdown and silently tries to download it at
  runtime. `tiktoken` was imported lazily and fell out of the first dependency split; the full
  suite caught it.
- **A stale index hid a failure.** The live golden-set test passed in the original repo and
  failed in a clean clone. The original repo's index was out of date; after refreshing it, the
  same case failed there too. The cause was the model paraphrasing a literal config line, not
  retrieval (hit 1.0, the right chunk ranked first).
- **A misread assertion report.** pytest truncates the middle of its report and the metrics shown
  belong to the last case, not the failing one, which produced a wrong "retrieval missed" claim.
  Per-case figures now come from `make rag-eval ARGS="--repeats 3 --no-output"`.
- **Prompt changes that looked like fixes.** Two prompt wordings were tried and neither was kept:
  one fixed the failing case but cost two others (6 of 8 passing), the other left 4 of 8 failing
  with two cases flipping between repeats. A one-run-per-case check had passed the second. The
  case is marked `known_failing` with its cause instead of weakening what it checks.
- **A CI warning with a real cause.** The container user was fixed at UID 1000 while the runner
  is 1001, so pytest could not write its cache; the ids now come from build arguments.

**Honest limits.** The pgvector password is still a placeholder (ports are localhost-only), the
`production` stage has no entrypoint yet, client-only Chroma was never evaluated, and the clean
clone was not re-run after the final test fix. Each is recorded with a reason in the notes.

**Skills demonstrated:** diagnosing a data-loss bug from configuration, reducing an image by
measurement, writing healthchecks for images with no tooling, separating fast from slow tests,
building a CI regression gate without an LLM, verifying from a clean clone, and refusing to
weaken a test or trust a one-run result.

## Story 1.8 — Deploying to a 1 GB Free VM: What Held, What Did Not, and What Was Never Tested

Story 1.8 put the RAG app on one Oracle Cloud Always Free VM with 952 MB of RAM and checked it end to end. It is a CLI over SSH, not a public service, and the deployment was repeated on a second VM in 1.8.7 (below).

**A shape chosen by what was available.** The Always Free A1 instance (12 GB) never had capacity: 15 retry attempts over about 2.5 hours (7 "Out of capacity", 6 "Rate limited", 1 network error, 1 interrupted) created nothing. The project runs on VM.Standard.E2.1.Micro (952 MB RAM, 2 GB permanent swap, 45 GB disk). Indexing and querying completed inside RAM-capped containers (Chroma 512 MB, app 700 MB), and Chroma peaked at 71 MiB with 819 chunks indexed.

**An LLM that is not on the VM.** Generation uses Cloudflare Workers AI (`@cf/meta/llama-3.2-3b-instruct`) through a new `cloudflare` provider. It was chosen over Groq because the free plan stops at 10,000 Neurons a day (HTTP 429) instead of billing, and Cloudflare's documentation says customer content is not used for training. The provider and an `EAI_LLM_PROVIDER` / `EAI_LLM_MODEL_NAME` override added 23 tests (`make test-fast` went from 339 to 362 passed).

**What the VM measured.** Retrieval matches local (hit 1.00, recall 1.00, MRR 0.81). Generation is weaker: 6 pass, 1 fail, 1 xfail, 1 xpass against 7 pass, 0 fail, 2 xfail locally (3 runs, 0 flaky). A query takes 2m36s to 2m52s, and each one starts a fresh process, so that includes start-up. Indexing took 8m35s (798 chunks, cold) and 7m36s (819 chunks, warm), and the roughly 660 MB image send took 4m24s, 5m39s and 10m32s.

**A second VM (1.8.7).** Oracle's Always Free page allows a second micro VM. It was launched with a new script that takes the instance name, reads the compartment, subnet, availability domain and image from the existing setup, and refuses a name already in use. `make deploy-stack`, indexing (7m39s cold, 886 chunks), the smoke check and the golden-set eval then ran on it, and the eval matched the first VM's counts and metrics (6 pass, 1 fail, 1 xfail, 1 xpass; hit 1.00, recall 1.00, MRR 0.81, 0 flaky). It was not a redeployment from the README alone: the launch scripts, the lookup of a VM by name and the `.env` helper were written during the run.

**Real findings:**
- **A smoke check that starts what it checks hides the failure it exists to find.** `make deploy-smoke` ran the app with its dependencies, so a stopped Chroma was started instead of reported. The check now runs the app with `--no-deps`, and the stopped-Chroma case fails it (1.8.5).
- **A test result is only as wide as what the test exercises.** The 256 MB container kill (exit 137) proved the per-container cap works. It did not validate the 700 MB app limit, and host memory exhaustion is untested: the container limits add up to 1,212 MB on 952 MB of RAM.
- **Notes are part of the indexed corpus.** Quoting a known-answer query verbatim, or heavy restart-policy wording, let a notes file outrank the real answer document. It failed CI in 1.8.4 and nearly did again in 1.8.5. Every notes edit now runs the ranking test before the commit.
- **A failed run can leave a partial result.** In the simulated disk-full test, indexing ended with exit 1 and a compaction error that never mentioned disk space. The index held 600 of 819 chunks. Recovery was not tested.
- **A retry script's safety stop never fired.** The unknown-error streak in the A1 retry script was reset on every pass, so the stop after 3 unrecognised errors in a row could not trigger (1.8.7).
- **A smoke check that never loads a model can pass while a real query fails.** On the second VM the check passed with offline mode on, but the first query failed loading the reranker. With offline mode removed for one query it passed, and the cache then held both models; whether indexing alone skips the reranker was not checked. The check now loads the reranker and builds the embedding provider, and it fails when a model that is not cached is named (1.8.7).
- **Three causes were not found, and the notes say so.** One `make deploy-image` failed with a Docker credentials error that cleared by itself, and the third image send was slower than the first two. A detached indexing run on the second VM took about 31 to 33 minutes against 7m39s in the foreground. None has an observed cause.

**Honest limits.** Generation on the VM is weaker than local and the golden set was deliberately left unchanged. The free daily allowance is an HTTP 429 cliff, and the figure of about 900 queries a day is an estimate from assumed token counts. Only port 22 answered from outside, from a bash TCP probe and not a full scan. The setup is partly hand-made (Cloudflare token, `~/eai/.env`, results folder ownership, `HF_HUB_OFFLINE` timing), there is one VM with no redundancy, and the second-VM deployment used scripts written during the run, so a redeployment from the README alone is not yet proven, and the launch script's A1 path and retry loop were never exercised. Each limit is tagged measured, single run, estimate, untested or third-party in the notes.

**Skills demonstrated:** sizing a deployment to a 952 MB host by measurement, choosing a hosted LLM by its failure mode, writing a health check that can actually fail, verifying reboot and failure-mode behaviour, scripting the launch of a second VM and its deployment checks, and reporting what a test did and did not prove.

## Story 1.9 — Regrouping a Codebase Without Changing What It Does

**What was built.** The package had grown to twelve top-level modules and seven subpackages, and
each plugin domain (vector databases, document loaders, chunking, embeddings, LLM providers)
kept its interface and its implementations beside unrelated code. Story 1.9 regrouped them
into one layout: `<domain>/base.py` for the interface and registry, plus one plugin subpackage
(`vector_db/adapters`, `loaders/formats`, `chunking/strategies`, `embeddings/providers`,
`llm/providers`), and moved the retrieval helpers into `retrieval/`. Only moves, renames and
import updates, with no logic edits, so the Makefile, the Docker files and every
`python -m eai.scripts.*` command did not change. One deliberate exception closed the Story: the
prompt builder was merged into `llm/base.py` and the grounded prompt text and the citation format
became configuration (`llm.prompt`), with defaults pinned by tests to the old text byte for byte. A pilot on one domain (about 35 minutes of active work) came before the other four, and
the Story was time-boxed so it could be abandoned if the pilot dragged.

**Results.** The full suite (`make test`: 343 passed, 2 xfailed, 345 collected, about 15.5
minutes) and the evaluation (`make rag-eval`: 7 pass, 0 fail, 2 xfail, hit and recall 1.00, MRR
0.81) came out identical to the baselines recorded before the first move, both in the main repo
and in a clean clone built from the verification branch. The production-data guard still read 98
primary chunks. The fast suite (`make test-fast`, 330 tests) was the gate after every commit.
The closing sub-task added 9 tests (two that pin the prompt, seven for the configurable
prompt); the final figures were 352 passed and 2 xfailed (354 collected), with the evaluation
and the guard unchanged.

**Real findings:**
- **A new note broke a test that exercises the model.** A planning note added to `notes/` was
  indexed as a primary document, was retrieved into the context for one golden question, and
  changed the model's wording enough to fail the keyphrase check (4 of 4 runs). Two plausible
  explanations, a flaky test and stale chunks in a test collection that is never reset (781
  chunks against 735 expected), were tested and ruled out before moving the file out and
  rebuilding the collection isolated the cause. Naming the note `*-overview.md` makes the loader
  tag it as meta, which fixed it.
- **A grep for old names cannot see a half-finished update.** A rewrite rule turned one module
  path into its new form without the package segment, leaving five stale paths in comments and
  notes that no search for the old names matched. The check now also looks for bare
  `src/<package>/` paths and `from eai import <package>` forms.
- **A module alias hid four broken tests.** Tests patched a name through an alias that, after
  the move, pointed at an empty package instead of the module holding the function. The
  dotted-path replacement rules never matched `from eai import embeddings as ...`.
- **A check that printed success without running.** The first notebook import check reported
  success after a syntax error stopped the script, because the success message did not depend on
  the result. The replacement parses imports with `ast` and prints success only if they ran.
- **A cleanup step that left containers running.** Stopping the clean-clone stack without the
  `dbs` profile left its database containers up and blocked network removal; the procedure now
  names the profile.
- **A pin before the refactor.** Before touching the prompt code, two tests were written that fix
  its exact text, whitespace and em dash included, and they passed against the old code first.
  They stayed unchanged through the merge into `llm/base.py` and the move into configuration, so
  every later change was checked against the original text, not against a memory of it.
- **A template that rescans its own output.** The obvious design, two `str.replace` calls, would
  substitute a placeholder that appears inside a retrieved chunk (a note about this very change
  would trigger it). The prompt is rendered in one regex pass over the template instead, with
  tests for chunk text that contains `{question}` and for braces that are not placeholders.
- **A default that must equal the config file.** The prompt exists twice, as a Python default and
  in `config.yml`; a test requires them to be identical, which also catches the encoding of the
  em dash and the trailing newline a YAML block adds.
- **A test seam decided by inspection.** Before choosing between a function and a method for the
  new entry point, the test doubles were inspected: most already subclassed the provider or never
  reached it, so only three in two files needed changing and it became a method on the provider.

**Honest limits.** The tests cover most but not all of the moves: notebook imports are checked
separately and are not part of the suite. History notes that used the old names were reworded
rather than rewritten, so the record stays true. The live golden-set test is still sensitive to
the model's wording, and one Qdrant version warning appeared once right after the container
started and did not recur. Each is recorded in the notes. The prompt is now configuration, but
it is still part of what the evaluation measures, so any edit to it needs a re-run of
`make rag-eval`; the defaults are pinned by tests so that an accidental change cannot pass.

**Skills demonstrated:** planning a refactor as small verifiable steps with recorded baselines,
piloting before committing to the full change, isolating a failure by experiment instead of
accepting the first plausible cause, writing checks that fail loudly, and verifying from a clean
clone.

## Story 2.1 — MCP Fundamentals: Learning a Protocol by Testing It Three Ways

**What was built.** A small hello MCP server (two tools, one resource template) and a client, written against the Python SDK v2 (`mcp` 2.3.0, spec revision 2026-07-28) to learn the protocol before the real server in Story 2.2. The server runs over stdio or Streamable HTTP. The SDK was first tried in a throwaway environment, then pinned in the runtime requirements, then covered by tests over real subprocess transports. The closing review merged the test files: one set of cases now runs against the in-memory, stdio and HTTP clients, and two raw JSON-RPC test files talk to the server with no SDK in between.

**Results.** `make test-fast` ended at 387 passed (388 after 2.1.5, 385 after the review, which removed duplicated cases and added four raw HTTP tests; 2.1.7 added two more); the MCP files hold 24 tests. The retrieval baselines and the corpus count were unchanged by this Story. Single timing runs of `make test-fast` ranged from 142 s to 162 s, and no trend is claimed.

**Real findings:**
- **A test can only be trusted once it has been seen failing.** Five deliberate breaks (a stray `print`, a tool that stops failing, either transport exiting with code 3, a wrong process-scan name) were run against every backend and undone. Each was caught, but not where expected: the SDK stdio client tolerated a stray stdout line, and only the raw stdio test caught it.
- **A check can pass because it checks nothing.** With the process scan broken, the server tests still passed, because their leftover-process checks compared two empty lists. Only the scan's own test showed the scan could find a process.
- **The raw HTTP contract was read, then observed.** The SDK source says a request needs `params._meta` and matching `Mcp-Method` and `Mcp-Name` headers; a probe then showed 200 for correct requests and 400 with -32020 or -32602 for the rest, with no session header.
- **Sharing code is worth it only where payloads are really shared.** The raw stdio and HTTP tests share the request body builder but not the handshake or framing, so they stayed two files.
- **A guard in my own edit scripts hid failures twice.** A guard that matched text already present stopped a script silently while later commands still printed green. Scripts now use `assert` guards that test text only the finished state contains and print a marker line. `set -e` is never put at the top of a pasted block, because the first non-zero exit closed the terminal once.
- **A suspected slow test was a cost elsewhere.** The first test of every run showed about 1.5 s of setup; timing the pieces separately pointed at the production-data guard's one-time `chromadb` import (1.61 s), not at any MCP code.

**Honest limits.** The server's own header rule lives in the installed SDK, so the break check on the HTTP raw tests shows the assertion can fail, not that the rule is enforced. `labs/mcp/mcp_hello_client.py` has no test. Several observations are unexplained and recorded as such in `notes/mcp-overview.md`. 2.1.7 closed the Story: it added the omitted-header case and the client-script test, closed or deferred the open items, and wrote the 2.2 design.

**Skills demonstrated:** protocol study followed by hands-on verification, consolidating tests without losing detection, proving checks fail, and keeping unexplained observations labelled as unexplained.

## Story 2.2 - A First MCP Server on the RAG Index, and a Review That Removed Tests

**What was built.** An MCP server (`python -m eai.mcp.server`) that exposes the existing RAG index to any MCP host: a `search` tool (raw vector order), an `ask` tool (the full pipeline), and eight `eai://` resources for browsing sources and chunks, over stdio and streamable HTTP. It adds a handful of Chroma-side lookups to the vector DB adapter and a `max_results` limit. The design was fixed after a throwaway prototype measured start-up, payload sizes and every error path.

**Results (single runs).** Tests run in memory, over stdio and over HTTP against a fixture collection of its own, so no test reads production data. The local full run was 657 passed, 1 xfailed, 1 xpassed in 36 minutes; CI on the 2.2.5 PR was 653 passed, 5 skipped, 1 xfailed. Review checks: `make test` 641 passed, 1 xfailed, 1 xpassed in 813 s; the evaluation was 7 pass, 0 fail, 2 xfail, MRR 0.81 before and after the index grew from 886 to 1112 chunks (98 primary).

**Real findings:**
- **A prototype changed the design.** It showed a 36 s start-up (so setup is built once), a resource payload of 460 KB, and that unhandled exceptions reach a client only as a generic message (so errors are mapped to readable ones).
- **Reading the spec beat assuming.** The SDK source and a probe showed which request headers and metadata an HTTP request needs; the raw tests then confirmed the same rules on the real server.
- **A review can delete tests.** One live file duplicated a backend of the shared cases and cost about 84 s a run. Its few unique checks moved first, and a deliberate break was shown to fail on all three backends before it went.
- **A failure that was not reproduced stays labelled.** One process-scan test failed once and then passed 11 times; the notes say the cause is unknown.

**The Rest sub-task (2.2.7).** The server was exercised for the first time by a client that is not our own SDK or tests, the MCP Inspector (CLI and web UI, stdio), and the VM items left open from the deployment Story were closed or recorded with a reason. Single runs throughout.
- **A client's default is not a server property.** The Inspector opened with the older handshake, which looked like a server limitation. A capture of what it sent showed that was its own default: asked for the current protocol era, it sent `server/discover` and the same server answered.
- **A client's timeouts decide what works.** The CLI gave up on this server after 15 s until told to wait (set-up took 16 to 43 s in the single runs recorded), and the web UI stops a tool call at 60 s with no setting, so the slow `ask` tool only completed through the CLI (81 s). A third-party comparison suggests another terminal agent allows 10 s to start and 60 s per call; that was not checked against its own documentation.
- **A recovery route before a risky experiment.** Indexing with swap off was tried on a spare VM only after reading its swap and OOM settings and proving the reset command could find the instance. Memory ran out within a minute and the VM stalled for about 17 minutes after a soft reset; the finding, not to repeat it, is recorded.
- **Two checks that would not have caught what they were for.** Two edit scripts stopped silently because a guard matched text that was already present, so guards now test text that only the finished state contains; and a polling loop built on a lookup that only works while an instance is running said nothing about whether the VM had come back.
- **Larger models did not help.** Two bigger Cloudflare models were no better than the 3B default on the golden set, so the default stays.

**Honest limits.** No real MCP host was used, Qdrant and pgvector were not run, HTTP binds localhost inside the container only, and `ask` over a transport is run by hand, not in the suite. Each is tagged in `notes/mcp-overview.md`. The Inspector is a reference client and not a host, it was run over stdio only, and its web UI cannot finish the slow tool. A successful A1.Flex launch was never seen.

**Skills demonstrated:** designing an API surface from measurements, error mapping for a protocol, testing across transports, consolidating tests without losing detection, labelling unexplained results, inspecting a server with a reference client in both protocol eras, and running a risky experiment on a spare machine with the recovery route prepared first.

## Story 2.3 - Using the Pipeline as an MCP Tool, and Tests That Had to Prove They Could Fail

**What was built.** A small client in the repository (`python -m eai.mcp.client`, `make mcp-ask`) that answers a question by calling the MCP server's `ask` tool, optionally with the `search` hits, over stdio (it starts the server) or over streamable HTTP (`--url`), with exit codes for a tool error, an unreachable server and a timeout. The server gained a `--host` argument and the app container publishes one loopback port, so a client on the host can reach it. A stub standing in for the local model made the `ask` success path testable over stdio and over HTTP without Ollama, and a real-model test covers it where Ollama is present. The MCP packages were regrouped as `eai.mcp.server` and `eai.mcp.client`. In 2.3.7 the client's two transports (stdio and streamable HTTP) became plugins, in the same registry style as the pipeline's other plugin domains, with a shared base class that holds the common flow.

**Design from evidence.** In the Lab the local 3B model chose 4 unusable tool calls out of 4 from the server's tool definitions (one model, one setup), so the consumer is a fixed sequence and not a model-driven loop. A stub on the model's address cut the first `ask` from 81.65 s to 9.08 s (two single runs), which made stub-backed tests practical. From the host, a server bound to 127.0.0.1 inside the container got no reply through the published port, while one bound to 0.0.0.0 answered; the published port stays on the host's loopback. For the plugin refactor, a first proposal (`transports`, `ClientTransport` and a `--transport` option) was replaced by simpler names (`connections`, `Connection`) and no new option, because the package is already called `client` and a transport option would need a check that a URL is present.

**Results (single runs).** `make test-fast` went from 616 to 645 passed in 2.3.4 and ended at 661 after the rename and 686 after the plugin refactor; the full suite after the package rename was 742 passed, 1 xfailed, 1 xpassed in 1090.96 s; the golden-set evaluation was unchanged (7 pass, 0 fail, 2 xfail, MRR 0.81); CI at the latest merge (#156) was 763 passed, 6 skipped, 1 xfailed.

**Real findings:**
- **Tests that passed for the wrong reason.** A deliberate break (a wrong tool name in the consumer) failed 16 of 21 consumer tests, and four of the five that passed were wrong passes: they asserted only an exception class, an exit code and a fragment of the message. They now assert the full error text, and the same break fails 20 of 21. Eight breaks were run in all, each undone and checked with a clean status.
- **Estimates are not measurements.** The stdio stub test took 97.08 s against an estimate of 40 to 70 s, the first limit for the real-model test (300 s) was too tight, and the HTTP stub test took 57.76 s against about 100 s; the notes record the wrong predictions next to the figures.
- **A grep that cannot see a form.** The search for the dotted old name missed `from eai import mcp_server` (one test file failed at collection), the same class as a Story 1.9 finding; the rename script now counts every form per file and refuses on a mismatch (32 of 32 counts matched).
- **An error message that said nothing.** A stopped server behind a still-published port produced a traceback ending in a read error; every `httpx2.NetworkError` now maps to an unreachable-server error with exit code 3, and the class name is in the text because the library's own message is empty.
- **A shadowing risk measured, not assumed.** A package named `mcp` next to the SDK package of the same name could hide the SDK. A throwaway tree showed it does only for a script started from inside `src/eai/`, which nothing in the repository does, and a test pins the layout.
- **A guard that counted history.** During the documentation pass an edit script refused to write because its final check counted a sentence that an older section also holds. Nothing was written, and the check was narrowed to the current-state part.
- **Breaks run on the new code, not assumed.** Twelve deliberate breaks of the plugin code (the start limit, failure translation, duplicate and unknown names, the settings, the stderr tail, dead-server detection, the unreachable and timeout messages, and `--url`) were applied one at a time in the repository, each file restored afterwards; all twelve were caught by at least one non-live test (single run; only the first failing test per break is known).
- **A failure seen once and not explained.** One run of the live errors file failed when the server start waited 150 s while name resolution to huggingface.co failed; the next run passed. The cause was reported as a network problem and was not checked. The same file passed in offline mode (233.21 s, single run), and no control run was made.

**Honest limits.** No real MCP host was used (documentation was read in the Lab, none was tried). The server has no authentication, so reaching it from other machines or a VM is a planned follow-up and not built. The real-model test skips without Ollama, the Qdrant and pgvector backends were not run, and several timings are unexplained (a spread of 61 to 233 s for the same command, CI times of 271 to 533 s across pull requests). The empty bind mount in the app container happened a fifth time, cause unknown. Remote access is planned as a story after Story 2.5. Each limit is tagged in `notes/mcp-overview.md`.

**Skills demonstrated:** building a client for a protocol and mapping its failure modes to exit codes, using a stub to make a slow model-dependent path testable in CI, proving tests can fail with deliberate breaks, measuring before assuming (name shadowing, network reachability), keeping predictions, estimates and measurements apart, and moving two transports to a plugin layout with a shared base class and checking it with deliberate breaks.

## Story 2.4 - Trying the MCP Server on Real Hosts, and a Clean Clone That Found What the Checks Missed

**What was built.** Three real hosts were tried by hand against the server (Goose 1.61.1, VS Code 1.148.0 on Windows, LM Studio 1.2.5), the client gained `--list-resources` and `--read-resource` so a clean checkout needs no Node.js, `make mcp-end-to-end` runs the documented commands in order over stdio and over streamable HTTP, and three server changes came out of the host runs: an empty `doc_type` counts as omitted, the server answers `server/discover` before its set-up ends (`--setup-wait`), and `--offline` with `make hf-cache-fill` loads the models only from the cache. One document, `notes/mcp-integration-overview.md`, states what is true now; the dated record stays in `notes/mcp-overview.md`.

**Design from evidence.** Goose over stdio failed to start the server 35.1 to 64.6 s after the start, because the server answered `server/discover` only after its set-up. A spy on the stdio pipe showed the order of events, and the fix was on the server side. In the single run after the change, `server/discover` was answered at 3.24 s while set-up ended at 40.73 s, with no fallback `initialize`. The same host sent an empty string as `doc_type`, which the server had rejected, and about 32 Hugging Face requests per embedder load were seen; with `--offline` the log had 0 such lines and the embedder loaded in 0.25 to 0.31 s against 5.06 to 5.38 s (5 alternating runs per setting).

**Results (single runs).** A clean clone with an empty model cache ran `make up`, `make rag-demo` (1480 chunks), `make hf-cache-fill` and `make mcp-end-to-end` (237 s, all 8 steps passed, no server process left). CI at the last merge (#167) was 874 passed, 6 skipped, 1 xfailed in 397.17 s.

**Real findings:**
- **A check that could not see its own breaks.** Six deliberate breaks were run against the end-to-end checks. Three slipped past part of them: `search` ignoring `doc_type` and the client's catch-all exit code (neither caught end to end, each caught only by unit tests) and `eai://sources` returning an empty list (the script accepted any JSON). The first and the last were fixed with a new end-to-end test and a stricter check and then caught on a rerun; the catch-all stays covered by three unit tests only.
- **The text and the result disagreed in four places.** The README clone command clashes with a working copy of the same folder name, the README said `make up` starts all three databases (it starts two services), the integration document did not name the command that fills the index, and two start-up ranges were given.
- **Two ranges that measured different things.** Recounting showed that one range mixed the time the HTTP port opened with the time set-up ended. The recount gave set-up ending 16 to 43 s after the start in single starts outside the full test run, and the documents now say what each figure measures.
- **Hosts that spoke different protocol revisions.** The Lab showed VS Code and LM Studio using revision 2025-11-25 with a session id while Goose used 2026-07-28, so one server process had to serve both. Two small models in LM Studio made no tool call (cause not isolated), and Goose's model sent odd arguments and gave wrong answers (a model failure, not a server one, per the Lab).

**Honest limits.** Host runs were by hand, not in the suite, and tool calls in VS Code were not tested. The script never checks the answer text of `ask`, so a wrong model answer passes. A failed set-up and `--setup-wait 0` were not run against a real server, and a missing model with `--offline` was not run. Several time spreads (the end-to-end file at 218.58 s against 46 to 53 s with offline mode, `make test` at 2007.98 s locally against 397.17 s in CI) and one unexpected pass of a model-dependent test are unexplained. Remote access and authentication are a later story. Each limit is tagged in the notes.

**Skills demonstrated:** testing against real clients and reading their protocol traffic, turning host failures into small server changes, proving an end-to-end check can fail with deliberate breaks and fixing the gaps it showed, running a clean-clone check of the documented setup, and recounting every figure before it is written and saying what each one measures.

## Story 2.6 - Reaching the MCP Server on a Small VM, Without Opening a Port

**What was built.** The MCP server runs as a compose service on an Always Free VM with 952 MB of RAM, published on the VM's loopback only and reached through an SSH tunnel. It keeps its Host and Origin check on for any bind address, answers one `ask` at a time within a time limit, and bounds the model call with `llm.timeout`.

**Design from evidence.** The Lab showed that binding to 0.0.0.0, needed inside a container, switched the SDK's Host check off; with the server passing its own settings, a foreign Host went from 200 to 421. It also showed that an abandoned `ask` runs on: a disconnect cancelled an async stand-in after 1.00 s but not a worker thread, which ran its full 20 s. So the server answers the client at the limit and refuses a second `ask` until the thread has ended.

**Results (single runs).** Four runs stayed under the 700m limit with no OOM kill (RAM peak 476 to 508 MiB). Correct answers came back through the tunnel from the laptop (33.778 s) and from a second VM (37.14 s). CI at the last build and test merge (#185) was 957 passed, 6 skipped, 1 xfailed.

**Real findings:**
- **Healthy did not mean ready.** The healthcheck passes when the port listens, while set-up can still be running: it took about 70 s in three measured starts.
- **A restart during an `ask` cut the client off**, so the server should not be stopped while one is running.
- **The server fits only with swap.** Up to 425 MiB of its memory was in swap.

**Honest limits.** There is no authentication yet. The OCI security list and VM firewall were not read, `llm.timeout` was not tested against a real stall, and a second client at once was not measured. Each figure and its method is in `notes/remote-access-overview.md`.

**Skills demonstrated:** measuring SDK behaviour before designing around it, deploying a long-running service on a memory-limited host, keeping it private with loopback publishing and SSH tunnelling, and recording what was not tested.

## Story 3.1 - Choosing an Agent Framework and Building a First Agent

**What was built.** A small agent on Microsoft Agent Framework with one search tool over the project's own retrieval, running on a local Ollama model or on Cloudflare Workers AI, with a `make agent-ask` command.

**Design from evidence.** The same flow was built in LangGraph and in Agent Framework before choosing. Agent Framework connected to the MCP server with the pinned SDK, took the Cloudflare workarounds through public hooks and added less memory (21 MiB against 76 MiB).

**Results (single runs).** Locally a repeat question took a median 12.5 s against 6.6 s for the plain RAG query, as the agent calls the model twice. On the small VM the two were close (25.7 s and 24.7 s).

**Real findings:**
- **Failures were silent.** The framework raised for neither a failed tool call nor a reached step limit, so the agent checks both.
- **Tool schemas matter.** Given optional arguments, llama3.2 sent empty strings that the server rejected, then made up answers.
- **Review found a bug.** Braces in the configured source format broke the agent's search but not the plain query.

**Honest limits.** Agent answers are not yet evaluated for correctness, concurrency and checkpoints are not tested, and on the VM both the agent and the plain query swap heavily.

**Skills demonstrated:** comparing frameworks with working prototypes, handling silent failures in an agent loop, testing with a fake model, and measuring on the deployment target.

## Story 3.2 - A Planner, a Retriever and an Executor, Measured Against Simpler Pipelines

**What was built.** A graph on Microsoft Agent Framework: a planner adds search queries to the question, a retriever runs the project's search, and an executor answers from the passages, with a `make multi-agent-ask` command. The same golden set can now run through the plain query, the single agent or the graph.

**Design from evidence.** With 3 planned queries, llama3.2 answered 9 of 18 golden set attempts with the expected phrases. Searching the question first and adding 2 planned queries gave 14 of 18.

**Results (llama3.2, 3 runs, k=5).** Graph: 6 pass, 1 fail, 1 expected failure, 1 unexpected pass, no flaky cases. Single agent: 5 pass, 2 fail, 2 expected failures, 2 flaky cases. On the small VM one question took 168 s with the plain query, 208 s with the agent and 227 s with the graph (single runs).

**Real findings:**
- **A passing run can hold a bad answer.** An answer that was only a file name passed every check, so it is now an error.
- **Cut-off answers looked like success.** Workers AI stopped at 256 tokens with no output limit set.
- **More queries did not mean better answers.** The order of the passages changed what the model used.

**Honest limits.** The golden set is small (9 cases), agent baselines cover one local model, and passages from several queries are not ranked again.

**Skills demonstrated:** designing a multi-agent workflow, testing it with fake and real models, comparing it with simpler pipelines on one golden set, and refactoring with tests kept passing.
