# Cloud Foundations (OCI) — Overview

## Account Setup
Home region: ap-sydney-1. Chosen because it's the lower-latency of the two
Australian regions (Sydney vs Melbourne), and Ampere A1 Always Free capacity
has generally been reported as available there. Home region is a one-time
choice — Always Free resources can't be moved to a different region later
without creating a new account.

Tenancy OCID and tenancy name are visible in the OCI Console under the
Profile menu (top right) → Tenancy. Not recorded in this file since they're
account identifiers, not something that needs to live in git.

Always Free Ampere A1 compute limits as of August 2026: 2 OCPUs and 12 GB
memory. This is a reduction from the previous 4 OCPUs / 24 GB — relevant
later in this Story when compute is actually provisioned; plan for a single
modest instance rather than a multi-VM split.

## IAM Mental Model
OCI IAM is built around four core objects: Users, Groups, Dynamic Groups,
and Policies. A User is an individual identity. A Group is a collection of
Users. A Dynamic Group is a collection of OCI resources (e.g. compute
instances) matched by rule, used when a resource itself — not a person —
needs permissions. A Policy is a set of statements granting a Group
(or Dynamic Group) permissions over resources in a specific compartment.

Policy syntax is plain-English, not JSON: statements read like
"Allow group <GroupName> to manage instance-family in compartment
<CompartmentName>." This is a different mental model from AWS IAM's JSON
policy documents and Azure's RBAC role assignments — OCI policies are
human-readable sentences rather than structured documents.

Policies can be written at the root (tenancy) level or scoped to a specific
compartment. A root-level policy applies tenancy-wide; a compartment-scoped
policy applies only within that compartment and its children. Best practice
is to scope policies as narrowly as possible rather than granting broad
root-level access.

Identity Domains are OCI's newer identity management layer (federation,
SSO, MFA configuration). Not configured yet — noted here only so the term
is recognized when it comes up later.

## Compartments
A compartment is a logical container for organizing and isolating cloud
resources — separate from regions and availability domains. Compartments
can be nested under the root compartment, forming a hierarchy.

Compartments matter for three reasons: cost tracking (spend can be filtered
by compartment), access control (policies can be scoped per compartment),
and organization (keeps unrelated resources from different projects
separate).

Decision: a dedicated compartment will be created for this capstone
project rather than deploying resources into the root compartment. This
gets implemented in Sub-task 0.5.3.

## CLI / Environment Setup (0.5.2)
API signing key pair generated locally (private key never uploaded):
`~/.oci/oci_api_key.pem` (private, chmod 600) and
`~/.oci/oci_api_key_public.pem` (public, uploaded via Console → Profile →
User Settings → API Keys).

Config file: `~/.oci/config`, chmod 600. Contains a DEFAULT profile
plus a second profile named `capstone`, used for this project so CLI
commands are explicit about which identity/config they're running
against. Profile is selected per-command with `--profile capstone`.

OCI CLI installed via the official installer script. Verified with:

```
oci iam region list --profile capstone
```

which returns the full list of OCI regions, confirming key + config +
network are all correctly wired up.

Compartment access verified with:

```
oci iam compartment list --compartment-id <tenancy-ocid> --profile capstone
```

Returns an empty result (`{}`, no `data` key) since no compartments have
been created yet — that happens in Sub-task 0.5.3. Confirmed via `--debug`
that the request actually succeeds (HTTP 200), the empty body is just the
expected shape for zero results.

Terraform CLI installed via HashiCorp's official apt repository (GPG key
+ repo added, then `apt install terraform`) rather than a manual binary
download, for clean future upgrades via `apt`. Verified with
`terraform -version` → v1.15.8.

Terraform is not OCI-specific — it's a cloud-agnostic infrastructure-as-code
tool that works through provider plugins (OCI, AWS, Azure, GCP, etc.). The
core workflow (`init`, `plan`, `apply`, `destroy`) is the same regardless of
provider; only the provider block and resource types change. Relevant given
this Story also covers Azure — the same Terraform skills carry over.

## Terraform Module (0.5.3)
Module created under `infra/oci/`: `provider.tf` (OCI provider, using the
`capstone` CLI profile), `variables.tf` (tenancy_ocid, compartment_name,
compartment_description, region — tenancy_ocid has no default, supplied
via `terraform.tfvars`, gitignored), `main.tf` (three resources).

Resources created:
- `oci_identity_compartment.capstone` — compartment "capstone-ai-platform",
  `enable_delete = true` (required to allow future `terraform destroy`;
  OCI compartments aren't deletable via API by default)
- `oci_identity_group.capstone_admins` — group "capstone-admins"
- `oci_identity_policy.capstone_policy` — policy "capstone-admins-policy",
  currently grants broad `manage all-resources` scoped to the
  capstone-ai-platform compartment. Intentionally broad for now —
  narrowed to least-privilege in Sub-task 0.5.4 once actual resource
  types in use are known.

Applied via `terraform plan -out=tfplan` then `terraform apply "tfplan"`
(plan saved to a file first so apply executes exactly what was reviewed).
Verified post-apply via `oci iam compartment list` and `oci iam group list`
— both show the new resources.

## Outputs, Bootstrap Tooling, and Policy Hardening (0.5.4)
Added `outputs.tf` exposing `compartment_id`, `group_id`, `policy_id` from
the resources created in 0.5.3 — no new infrastructure, just surfacing
existing state for later Stories/scripts to reference without manual
OCID copy-pasting.

Added Makefile targets `oci-plan`, `oci-apply`, `oci-output` (wrapping
`terraform -chdir=infra/oci`-equivalent commands), each checking for
`~/.oci/config` first and failing fast with a clear message if it's
missing, rather than surfacing a raw Terraform provider auth error.
Also added a `help` target listing all Makefile targets, set as
`.DEFAULT_GOAL` so bare `make` is self-documenting.

IAM policy narrowed from broad `manage all-resources` (set intentionally
broad in 0.5.3) to scoped statements: `manage` on instance-family,
virtual-network-family, object-family, and volume-family, plus a
`read all-resources` fallback for visibility — covers the resource types
expected in upcoming Stories (compute, networking, object storage, block
volumes) without granting unscoped access. Verified idempotent — a
repeat `terraform plan` after apply shows zero changes.

State ownership: Terraform state (`terraform.tfstate`) is currently local
only, on this machine (gitignored, not in version control). If ever
working from a second machine, state must be pulled/shared explicitly
(or migrated to a remote backend) before running `apply` there — applying
from two machines with separate local state pointed at the same real
OCI compartment would cause drift or duplicate-resource errors, similar
in spirit to the chunk-ID duplication bug found in 0.4.4.

## Gotchas / Open Questions
- Compartment deletion in OCI is eventually consistent, not immediate —
  worth remembering before assuming a `terraform destroy` cleaned up
  instantly during testing later in this Story.
- The OCI CLI prints a recurring warning about appending an `OCI_API_KEY`
  label line to the API key file for extra security tracking. It's
  informational, not an error — safe to ignore, or suppress with the
  `SUPPRESS_LABEL_WARNING=True` environment variable if it gets noisy.
- An empty OCI CLI list response (e.g. `oci iam compartment list` before
  any compartments exist) prints nothing visible in normal output — don't
  mistake this for a failed command; check the exit code (`echo $?`) or
  rerun with `--debug` to confirm it actually succeeded (HTTP 200, empty
  body).