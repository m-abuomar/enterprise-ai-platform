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