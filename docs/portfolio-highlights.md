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

## Story 1.1 — Vector Database Comparison (Chroma, Qdrant, pgvector)

Ran Chroma, Qdrant, and pgvector side by side on the same document set
and query set, using a shared adapter interface so the three genuinely
different architectures — embedded/library-style, dedicated
server-based, and Postgres-extension-based — could be compared fairly
rather than anecdotally.

**What was built:**
- Connect/upsert/query implementations for all three DBs sharing a
  consistent interface and the same deterministic chunk-ID scheme, so
  indexing and querying logic stayed comparable across backends
  (`src/vector_store.py`, `src/vector_store_qdrant.py`,
  `src/vector_store_pgvector.py`)
- A shared `VectorDBAdapter` abstraction
  (`src/vector_db_adapters.py`) wrapping all three behind a common
  connect/reset/upsert/query shape — adding a fourth vector DB later
  is a new adapter class, not a rewrite of the comparison logic
- A comparison runner producing structured, reusable output (timing +
  top-k results as JSON) rather than one-off console prints
- 28 mocked unit tests plus live known-answer retrieval tests validating
  actual query correctness against real running services, not just
  mocked logic

**Two real findings, investigated and documented rather than
hand-waved:**
- A genuine data-integrity bug: chunk IDs derived from global list
  position combined with persistent Qdrant/pgvector storage meant
  editing the source documents left stale duplicate entries in query
  results after reindexing. Root-caused and fixed with a clean
  reset-before-index step — and explicitly scoped that fix to the
  comparison tooling only, since the production RAG pipeline's
  incremental-upsert behavior is intentional and correct as-is.
- A cross-DB behavioral difference: Chroma's default distance metric
  (L2) ranked one borderline query differently than Qdrant/pgvector's
  cosine metric. Rather than tuning the test until it passed, the
  finding was verified as a genuine metric-driven difference (not a
  bug), documented with root cause, and marked as an explicit expected
  failure in the test suite — visible in every CI run, not silently
  hidden.

**Skills demonstrated:** comparative technical evaluation
methodology, adapter/interface design for pluggable backends, root-cause
debugging of data-integrity issues, test design that surfaces known
limitations rather than concealing them, technical documentation.