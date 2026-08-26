# Azure Foundations — Story 0.8

## Account Setup
- Azure Free Account created and verified
- Subscription: "Azure subscription 1"
  - Subscription ID: a3f53e69-47e1-48db-8fda-cd3f740985e8
  - Tenant ID: 2a6e836c-d27a-46c2-a52f-79574dd5bd83
  - Account: mohammad.abuomar@gmail.com
  - State: Enabled
- Verified via Azure Cloud Shell (`az account show`) — confirms account/
  subscription is live. Cloud Shell is ephemeral and pre-authenticated;
  local CLI install + `az login` still needed in 0.8.2 (out of scope here).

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
  (the budget alert set up above lives here)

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
      Standard_LRS storage, F1 App Service plan)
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

## Open Questions for 0.8.2
- Auth strategy decision: Azure CLI auth vs Service Principal (TBD)