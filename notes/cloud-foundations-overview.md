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

## Gotchas / Open Questions
- Compartment deletion in OCI is eventually consistent, not immediate —
  worth remembering before assuming a `terraform destroy` cleaned up
  instantly during testing later in this Story.