# Azure Foundations — Story 0.8

## Summary

Multi-cloud literacy work covering AZ-900 fundamentals and a small,
throwaway Terraform-managed Azure footprint for comparative learning.
The capstone's actual deployment target remains OCI (see
`notes/oci-compute.md`, `notes/oci-networking.md`,
`notes/cloud-foundations-overview.md`). Azure resources built here are
learning artifacts, not part of the production architecture.

## Account Setup

- Azure Free Account created and verified
- Subscription: "Azure subscription 1"
  - Subscription ID: `a3f53e69-47e1-48db-8fda-cd3f740985e8`
  - Tenant ID: `2a6e836c-d27a-46c2-a52f-79574dd5bd83`
  - Tenant domain: `mohammadabuomargmail.onmicrosoft.com`
  - Account: `mohammad.abuomar@gmail.com`
  - State: Enabled
- Verified via Azure Cloud Shell (0.8.1), then local Azure CLI (0.8.2) —
  both confirm the same subscription/tenant

## Concepts (AZ-900, Parts 1–3)

### OCI ↔ Azure Mapping

| Concept | OCI | Azure |
|---|---|---|
| Organizational container | Compartment | Resource Group / Subscription |
| Identity & access | IAM Policies (compartment-scoped) | Entra ID + RBAC role assignments |
| Regions | Regions + Availability Domains (ADs) | Regions + Availability Zones |
| Free tier | Always Free shapes (E2.1.Micro, etc.) | Free tier services (12mo + always-free) + $200/30-day credit |
| CLI | oci-cli | az (Azure CLI) |
| IaC provider | oci Terraform provider | azurerm Terraform provider |

### Cloud Concepts (Part 1)
- Cloud models: public / private / hybrid
- Cost model shift: CapEx → OpEx
- Elasticity, scalability (vertical vs horizontal), fault tolerance, HA
- Shared responsibility model — same underlying concept as OCI's, Azure's
  framing/terminology differs slightly
- Service types: IaaS / PaaS / SaaS — shared responsibility boundary
  shifts across each

### Architecture & Services (Part 2)

**Core components:** Regions, region pairs, sovereign regions,
Availability Zones (physically separate datacenters within a region),
Resource Groups (deploy/manage/delete together), Azure Resource Manager
(ARM — the deployment layer all tools go through; ARM templates = native
IaC format), Subscriptions (billing + access boundary), Management
Groups (organize multiple subscriptions)

**Compute:** VMs, VM Scale Sets, App Service (PaaS web hosting), Azure
Container Instances, AKS, Azure Functions (serverless)

**Azure Functions hosting plans compared** — Consumption (Windows)
chosen for learning/dev work: true pay-as-you-go, own always-free
monthly grant (1M requests + 400,000 GB-s), scales to zero when idle.
Rejected: Flex Consumption (less free-tier-friendly), Functions Premium
(always-on minimum instance burns credit), App Service plan (pay for VM
regardless of use), Container Apps (overkill for a single function)

**Networking:** Virtual Networks (VNets — analog to OCI VCNs from Story
0.6), Load Balancer, VPN Gateway, ExpressRoute, DNS

**Storage:** Blob storage, Disk storage, File storage (SMB), tiers
(Hot/Cool/Archive) — conceptually similar to OCI Object Storage tiers

**Database:** Azure SQL Database, Cosmos DB

### Management & Governance (Part 3)

**Cost management:** Pricing Calculator, TCO Calculator, Cost
Management + Budgets

**Governance:** Azure Policy (resource-compliance-centric, vs OCI IAM's
identity-centric policies), Resource Locks (Delete/ReadOnly), Tags

**Monitoring:** Azure Monitor, Azure Advisor, Service Health

**Identity & access:** Entra ID (formerly Azure AD), RBAC (scoped at
Management Group / Subscription / Resource Group / Resource level —
this hierarchy directly informed the 0.8.2 auth-strategy decision),
Conditional Access, MFA, Security Defaults (baseline security on
new/free tenants — blocks legacy auth flows including device code; hit
directly in 0.8.2, see Gotchas)

### Part 4 — Guided Projects

Microsoft Learn sandboxes are largely discontinued as of late 2025 — ran
exercises against the real Free Account subscription instead, with a
cost-safety checklist:

**Before each exercise:** confirm active subscription is the Free
Account; one-time budget alert set ($5–10 threshold, Cost Management +
Billing → Budgets)

**During:** Free/Basic tier SKUs (B1s VM, Standard_LRS storage, F1 App
Service, Consumption Windows Functions); free-tier-eligible regions only

**After each exercise:** delete the exercise's resource group entirely
(or the individual resource if sharing an existing group); confirm
deletion before moving on

**Weekly:** Cost Management → Cost analysis confirms $0/trivial spend;
check for orphaned resources

**Functions sample project findings:**
- Azure Functions require a linked Storage Account for the
  `AzureWebJobsStorage` app setting — not auto-created in every
  deployment path (see Gotchas)
- HTTP trigger `authLevel`: `anonymous` (no key, testing only) vs
  `function` (per-function key) vs `admin` (master key, full app
  access) — tightened `GetStatus` from `anonymous` → `function` before
  redeploy; key retrievable via `az functionapp function keys list`

## Implementation (`infra/azure/`, 0.8.3–0.8.4)

**Module:** `provider.tf`, `variables.tf`, `main.tf`, `outputs.tf` in
`infra/azure/`, `.gitignore` covering `.terraform/`, `terraform.tfstate`,
`*.tfvars`

**Resource provisioned:** `azurerm_resource_group.capstone` —
`capstone-ai-platform-rg`, `australiasoutheast`, tagged
(`project=capstone-ai-platform`, `story=0.8`) — direct analog to OCI's
`capstone-ai-platform` compartment

**Outputs:** `resource_group_id`, `resource_group_name`,
`resource_group_location`

**Makefile targets:** `azure-plan`, `azure-apply`, `azure-output` —
mirrors `oci-plan`/`oci-apply`/`oci-output`, fail-fast via
`az account show`

**Verified via:** `terraform apply`/`output` plus independent
`az group show` confirmation each time

## Decisions

**Auth strategy (0.8.2): Azure CLI auth**, not Service Principal.
Rationale: solo/local development, no CI/CD yet — provider auto-uses
the `az login` session, nothing extra to manage. Verified via a scratch
config with `data "azurerm_client_config"`. Service Principal deferred
as a hardening step for if/when automation is introduced (mirrors OCI's
policy broad→scoped pattern from 0.5.3→0.5.4, just applied to the
auth-method choice instead).

**RBAC / access scaffolding (0.8.3): none created.** Personal CLI
identity (subscription-level Owner) used throughout — no Service
Principal or secondary identity has a use case in this learning-only
scope. Differs from OCI's Story 0.5 (dedicated `capstone-admins` group
+ scoped policy) because OCI is the actual production path and benefits
from that separation.

**Environment tracker placement:** Azure CLI added to **Section A**
(Local Environment, row 13) rather than a new "Section C" — Azure isn't
the capstone's deployment target, so it doesn't warrant peer status with
Section B (OCI, the real infra).

## Test Results (0.8.5)

**`scripts/verify-azure-infra.sh`** — 4 checks, all passing: CLI auth,
resource group provisioning state, location, tags.

**Idempotency:** confirmed clean (`make azure-plan` → no changes).

**Drift detection:** Azure resource group `name` is immutable (can't be
renamed without creating a new RG), so a `tags` block was added to
`main.tf` to give Terraform a genuinely mutable property to test
against. Manual Portal tag edit → `make azure-plan` detected the
mismatch → `make azure-apply` reverted it.

**Fail-fast auth test:** `az logout` → `make azure-plan` → clean error
("not logged in to Azure CLI. Run 'az login' first."), no raw provider
stack trace, correct non-zero exit.

**RBAC scope verification:** N/A — no scaffolding exists to test,
consistent with the 0.8.3 decision.

## Known Limitations

- RBAC scoping was never exercised in practice (no secondary identity
  created) — if Service Principal auth is adopted later, this should be
  revisited with a genuine scoped-role test, similar to the OCI gap
  noted in `notes/oci-compute.md`/Story 0.5 testing (policy tested as
  tenancy admin, not as a restricted identity)
- Drift testing only covers `tags`, the one mutable property on this
  resource — `name` and `location` are immutable, so drift-on-rename
  scenarios aren't representative for resource groups specifically

## Gotchas Reference

- **WSL browser auth:** `az login`'s `gio` browser auto-open fails in
  WSL ("Operation not supported"). Copy the printed URL manually into a
  Windows browser — WSL2's shared localhost networking lets the loopback
  OAuth redirect (`http://localhost:<port>`) reach the CLI's waiting
  local server regardless.
- **Device code flow blocked:** `az login --use-device-code` failed with
  `AADSTS530035` — Microsoft Entra Security Defaults (on by default for
  new/free tenants) blocks legacy auth flows including device code.
  Resolved via regular browser-based login instead of disabling tenant
  security defaults.
- **Function App storage requirement:** `func azure functionapp publish`
  fails with "missing host storage configuration" unless a Storage
  Account is created and wired in via `AzureWebJobsStorage`
  (`az functionapp config appsettings set`) — not automatic in every
  deployment path.
- **Resource groups can't be renamed:** `name` is immutable; the only
  way to "rename" is creating a new RG and moving resources — relevant
  if ever tempted to use a rename for a drift test (use tags instead).

## Status

Story 0.8 build arc (0.8.1–0.8.6) — in progress, 0.8.6 (this
consolidation) in progress. 0.8.7 is buffer/rest, no fixed deliverable.