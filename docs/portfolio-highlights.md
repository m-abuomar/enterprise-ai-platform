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
