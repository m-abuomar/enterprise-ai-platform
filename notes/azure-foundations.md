# Azure Foundations — Story 0.8

## Scope Note
Azure work in Story 0.8 is for multi-cloud literacy (AZ-900/AI-102 prep)
and comparative learning only. The capstone's actual deployment target
remains OCI (Environment tracker Section B). Azure resources created
here are throwaway/learning artifacts, not part of the production
architecture.

## Account Setup
- Azure Free Account created and verified
- Subscription: "Azure subscription 1"
  - Subscription ID: a3f53e69-47e1-48db-8fda-cd3f740985e8
  - Tenant ID: 2a6e836c-d27a-46c2-a52f-79574dd5bd83
  - Tenant domain: mohammadabuomargmail.onmicrosoft.com
  - Account: mohammad.abuomar@gmail.com
  - State: Enabled
- Verified via Azure Cloud Shell (`az account show`) in 0.8.1, then via
  local Azure CLI (`az login` + `az account show`) in 0.8.2 — both
  confirm the same subscription/tenant

## AZ-900 Concepts — OCI ↔ Azure Mapping

| Concept                  | OCI                          | Azure                              |
|---------------------------|-------------------------------|-------------------------------------|
| Organizational container  | Compartment                   | Resource Group / Subscription       |
| Identity & access         | IAM Policies (compartment-scoped) | Entra ID + RBAC role assignments |
| Regions                   | Regions + Availability Domains (ADs) | Regions + Availability Zones     |
| Free tier                 | Always Free shapes (E2.1.Micro, etc.) | Free tier services (12mo + always-free) + $200/30-day credit |
| CLI                       | oci-cli                       | az (Azure CLI)                      |
| IaC provider               | oci Terraform provider        | azurerm Terraform provider          |

## Cloud Concepts (Part 1)
- Cloud models: public / private / hybrid
- Cost model shift: CapEx → OpEx
- Elasticity, scalability (vertical vs horizontal), fault tolerance, HA
- Shared responsibility model — same underlying concept as OCI's, Azure's
  framing/terminology differs slightly

## Cloud Service Types (Part 1, cont.)
- IaaS / PaaS / SaaS — shared responsibility boundary shifts across each

## Architecture & Services (Part 2)

**Core architectural components**
- Regions, region pairs, sovereign regions
- Availability Zones — physically separate datacenters within a region
- Resource Groups — logical container for resources (deploy/manage/delete together)
- Azure Resource Manager (ARM) — the deployment/management layer all tools
  (Portal, CLI, Terraform) go through; ARM templates = Azure's native IaC format
- Subscriptions — billing + access-management boundary (sits above resource
  groups); Management Groups — for organizing multiple subscriptions

**Compute services**
- VMs, VM Scale Sets, App Service (PaaS web hosting), Azure Container
  Instances, AKS (Kubernetes), Azure Functions (serverless)
- Azure Functions hosting plans compared: Consumption (Windows) chosen for
  learning/dev work — true pay-as-you-go with its own always-free monthly
  grant (1M requests + 400,000 GB-s), scales to zero when idle. Rejected:
  Flex Consumption (newer, less free-tier-friendly), Functions Premium
  (always-on minimum instance — burns credit), App Service plan (pay for
  VM regardless of use), Container Apps (overkill for a single function)

**Networking services**
- Virtual Networks (VNets) — analog to OCI VCNs from Story 0.6
- Load Balancer, VPN Gateway, ExpressRoute (private connectivity), DNS

**Storage services**
- Blob storage (object storage), Disk storage, File storage (SMB shares),
  Storage tiers (Hot/Cool/Archive) — conceptually similar to OCI Object
  Storage tiers

**Database services**
- Azure SQL Database, Cosmos DB (NoSQL, globally distributed)

## Management & Governance (Part 3)

**Cost management**
- Pricing Calculator (estimate before deploying), TCO Calculator
  (compare on-prem vs cloud cost), Azure Cost Management + Budgets
  (the budget alert set up below lives here)

**Governance tools**
- Azure Policy — enforce rules/compliance across resources (e.g. "only
  allow these VM SKUs") — conceptually parallel to OCI's policy-based
  governance, though OCI's IAM policies are more identity-centric while
  Azure Policy is more resource-compliance-centric
- Resource Locks — prevent accidental delete/modify (Delete lock vs
  ReadOnly lock)
- Tags — key/value metadata for organizing/cost-tracking resources

**Monitoring**
- Azure Monitor, Azure Advisor (recommendations), Service Health
  (outage/incident status)

**Identity & access (ties to IAM mapping table above)**
- Entra ID (formerly Azure AD) — identity provider
- RBAC — role assignments scoped at Management Group / Subscription /
  Resource Group / Resource level (this scoping hierarchy is the concept
  that directly feeds the 0.8.2 auth-strategy decision and 0.8.3/0.8.4's
  RBAC scoping work)
- Conditional Access, MFA — security policy layer on top of identity
- Security Defaults — baseline security feature enabled by default on
  new/free tenants; blocks legacy auth protocols including device code
  flow (hit this directly in 0.8.2 — see Gotchas below)

## Part 4 — Guided Projects

Note: Microsoft Learn sandboxes are largely discontinued as of late 2025 —
running exercises against my own Azure Free Account subscription
(verified active above: "Azure subscription 1", Enabled) instead.

### Cost Safety Checklist

**Before starting any exercise**
- [ ] Confirm active subscription is "Azure subscription 1" (Free Account) —
      Portal → top-right → Subscriptions
- [ ] Set a budget alert once (one-time, not per-exercise):
      Cost Management + Billing → Budgets → Add → set $5-10 threshold,
      email alert at 80%/100%

**During the exercise**
- [ ] Choose Free/Basic tier SKUs wherever offered (e.g. B1s VM,
      Standard_LRS storage, F1 App Service plan, Consumption (Windows)
      for Functions)
- [ ] Avoid regions outside the free-tier-eligible list if prompted

**Immediately after finishing each exercise**
- [ ] Delete the exercise's resource group entirely (Portal → Resource
      groups → select → Delete resource group)
- [ ] If created in an existing/shared resource group, delete the
      individual resource instead
- [ ] Confirm deletion completed before moving to the next exercise

**Weekly sanity check (while working through Part 4)**
- [ ] Cost Management → Cost analysis → confirm spend is $0/trivial
- [ ] All resources → confirm no orphaned resources remain

### Functions Sample Project — Notes
- Azure Functions require a linked Storage Account for the
  `AzureWebJobsStorage` app setting — this isn't auto-created in every
  deployment path (hit this directly: `func azure functionapp publish`
  failed with "missing host storage configuration" until a Storage
  Account was created and wired in manually via
  `az functionapp config appsettings set`)
- HTTP trigger `authLevel` matters for security: `anonymous` (no key
  needed — fine for local testing only) vs `function` (per-function key
  required) vs `admin` (master key, full app access). Tightened
  `GetStatus` function from `anonymous` → `function` before redeploying;
  function key retrievable via `az functionapp function keys list`

## Auth Strategy Decision (0.8.2)

**Decision: Azure CLI auth** for infra/azure/ Terraform module (0.8.3+)

Rationale:
- Solo, local development — no CI/CD yet in this phase
- Simplest option: Terraform's azurerm provider automatically uses the
  existing `az login` session, no extra credentials to create/manage
- Verified working: `terraform apply` against a scratch config using
  `data "azurerm_client_config"` returned correct subscription/tenant IDs

Deferred hardening: Service Principal auth — revisit if/when CI/CD or
automation is introduced (a pipeline can't interactively `az login` as
a personal user). Mirrors the "start functional, harden later" pattern
already used for OCI's IAM policy (broad → scoped in 0.5.3 → 0.5.4).

## Environment Tracker Update (0.8.2)

Added to Section A (Local Environment), as a local tool — not a new
Section C, since Azure is not the capstone's deployment target (OCI
remains Section B):

| Step | Task | Tool / Command | Status | Notes |
|---|---|---|---|---|
| 13 | Install Azure CLI (learning/comparative use only, not deployment target) | `curl -sL https://aka.ms/InstallAzureCLIDeb \| sudo bash`; `az login` | Done | Verified via `az account show`/`group list`/`list-locations` (0.8.2). WSL's `gio` can't auto-open browser — paste `az login` URL manually. Terraform `azurerm` provider auth confirmed via CLI auth (SP deferred until CI/CD needed). |

## infra/azure/ Module (0.8.3)

First real Terraform-managed Azure resource — mirrors OCI's 0.5.3
compartment pattern.

**Files:** `provider.tf`, `variables.tf`, `main.tf` in `infra/azure/`

**Resource provisioned:**
- `azurerm_resource_group.capstone` — name `capstone-ai-platform-rg`,
  location `australiasoutheast`
- Direct analog to OCI's `capstone-ai-platform` compartment

**Verified via:**
- `terraform apply` — clean, 1 added / 0 changed / 0 destroyed
- `az group show --name capstone-ai-platform-rg` — confirmed
  independently outside Terraform state

## RBAC / Access Scaffolding (0.8.3)

Decision: No additional RBAC scaffolding created. Personal Azure CLI
identity (Owner role, subscription-level) is used throughout — no
Service Principal or secondary identity has a use case in this scope
(Azure work is comparative/learning only, not the capstone's deployment
target, and there's no plan to introduce a non-personal identity here).
Differs from OCI's Story 0.5 approach (dedicated capstone-admins group
+ scoped policy) because OCI is the actual production path and benefits
from that separation; Azure doesn't have an equivalent need.

## Outputs & Makefile (0.8.4)

**outputs.tf added:** resource_group_id, resource_group_name,
resource_group_location — verified via `terraform apply` (0 added/
changed/destroyed, outputs populated) and `terraform output`

**Makefile targets added** (mirroring oci-plan/oci-apply/oci-output):
- `azure-plan` / `azure-apply` — fail-fast if `az account show` fails
  (not logged in)
- `azure-output` — show current outputs

**Idempotency confirmed:** `make azure-plan` → "No changes. Your
infrastructure matches the configuration."

**RBAC narrowing:** N/A — no RBAC scaffolding was created in 0.8.3
(personal CLI auth/Owner role used throughout), so nothing to narrow.

**Env vars:** none introduced — still CLI auth, no .env/.tfvars needed.

## Testing (0.8.5)

**Verify script:** `scripts/verify-azure-infra.sh` — 4 checks: CLI auth,
resource group provisioning state, location, tags. All passing.

**Idempotency:** confirmed clean before drift test (`make azure-plan`
→ no changes).

**Drift detection:** added a `tags` block to main.tf (project, story)
to give Terraform something mutable to test against, since resource
group `name` is immutable in Azure (can't be renamed — would require
creating a new RG and moving resources, out of scope for a drift test).
Manually changed the `story` tag value in the Portal → `make azure-plan`
correctly detected the mismatch → `make azure-apply` reverted it.

**Fail-fast auth test:** `az logout` → `make azure-plan` → clean error
("not logged in to Azure CLI. Run 'az login' first."), no raw Terraform
stack trace, non-zero exit code. Re-authenticated successfully afterward.

**RBAC scope verification:** N/A — no RBAC scaffolding exists to test
(0.8.3 decision: personal CLI auth/Owner role only, no Service Principal
or secondary identity). Documented as intentional, consistent with the
same decision carried through 0.8.3/0.8.4.

## Gotchas / Debugging Log

- **WSL browser auth:** `az login`'s attempt to auto-open a browser via
  `gio` fails in WSL ("Operation not supported"). Workaround: copy the
  printed URL manually into a Windows browser — WSL2's shared localhost
  networking lets the loopback OAuth redirect (`http://localhost:<port>`)
  reach back to the CLI's waiting local server regardless.
- **Device code flow blocked:** `az login --use-device-code` failed with
  `AADSTS530035: Access has been blocked by security defaults`. Microsoft
  Entra Security Defaults (on by default for new/free tenants) blocks
  legacy auth flows including device code. Resolved by using regular
  browser-based `az login` instead (manual URL paste) rather than
  disabling Security Defaults.
- **Function App storage requirement:** see Functions Sample Project
  notes above.

## Open Questions for 0.8.6
- None outstanding — testing complete, ready for review/consolidation pass