# OCI Networking — Study Notes (Story 0.6)

## Core components

- **VCN (Virtual Cloud Network)**: software-defined network scoped to a single
  region, can span multiple Availability Domains. Supports CIDR blocks from
  /16 to /30, up to 5 CIDR blocks per VCN. Every VCN auto-creates a default
  route table, default security list, and default DHCP options — these can't
  be deleted, only edited.

- **Subnet**: subdivision of a VCN. Configuration unit = route table +
  security list(s) + DHCP options. If not explicitly set, a subnet falls back
  to the VCN's defaults. Public vs private is chosen at creation and can't be
  changed later. OCI subnets are regional by default (span all ADs in the
  region) — unlike AWS, where subnets are AZ-specific.

- **Route table**: maps traffic (by destination CIDR) to a target/gateway —
  the "next hop" out of the subnet.

- **Security List**: subnet-level virtual firewall (stateful/stateless
  ingress + egress rules). Applies to all VNICs in the subnet. Default
  security list only allows SSH (port 22) inbound — HTTP/HTTPS must be added
  explicitly.

- **NSG (Network Security Group)**: VNIC-level firewall, more granular than
  security lists. Both can apply simultaneously — traffic must be permitted
  by both if both are used. Not in scope for 0.6, but noted for later.

## Gateways — comparison

| Gateway | Direction | Purpose |
|---|---|---|
| Internet Gateway (IGW) | Bidirectional | Public subnet <-> public internet |
| NAT Gateway | Outbound only | Private subnet -> internet (no inbound) |
| Service Gateway | Private | Access to OCI services (Object Storage etc.) without public internet |
| DRG (Dynamic Routing Gateway) | Bidirectional, private only | Hub for VCN peering, VPN, FastConnect — never talks to public internet directly |

## Planned CIDR scheme (capstone-ai-platform)

- VCN: 10.0.0.0/16
- Public subnet: 10.0.1.0/24
- (Private subnet + NAT Gateway: deferred — single-instance setup for now,
  revisit if compute needs a private tier)

## Public vs private subnet decision

Given the reduced Always Free shape (2 OCPU/12GB, single modest instance),
starting with a single public subnet only. No NAT Gateway needed yet.
Re-confirmed in 0.6.4 — no change, still deferred until compute needs a
private tier.

## Terraform resource types (oracle/oci provider)

- `oci_core_vcn`
- `oci_core_subnet`
- `oci_core_internet_gateway`
- `oci_core_route_table`
- `oci_core_security_list`

## References

- OCI Networking Overview: docs.oracle.com/en-us/iaas/Content/Network/Concepts/overview.htm
- Overview of VCNs and Subnets: docs.oracle.com/en-us/iaas/Content/Network/Tasks/Overview_of_VCNs_and_Subnets.htm
- Terraform oracle/oci provider docs: registry.terraform.io/providers/oracle/oci/latest/docs

---

## Lab Runbook (0.6.2)

Manual CLI walkthrough to validate resource relationships before writing
Terraform. All resources created as throwaways and torn down after.

### Setup

```bash
oci iam compartment list --profile capstone
cd infra/oci && terraform output compartment_id
export COMPARTMENT_ID=<compartment ocid>
```

### 1. Create VCN

```bash
oci network vcn create \
  --compartment-id $COMPARTMENT_ID \
  --cidr-blocks '["10.0.0.0/16"]' \
  --display-name "lab-test-vcn" \
  --dns-label "labtestvcn" \
  --profile capstone
export VCN_ID=<vcn ocid>
```

### 2. Create public subnet

```bash
oci network subnet create \
  --compartment-id $COMPARTMENT_ID \
  --vcn-id $VCN_ID \
  --cidr-block "10.0.1.0/24" \
  --display-name "lab-public-subnet" \
  --dns-label "labpublic" \
  --profile capstone
export SUBNET_ID=<subnet ocid>
```

### 3. Create Internet Gateway

```bash
oci network internet-gateway create \
  --compartment-id $COMPARTMENT_ID \
  --vcn-id $VCN_ID \
  --display-name "lab-igw" \
  --is-enabled true \
  --profile capstone
export IGW_ID=<igw ocid>
```

### 4. Wire route table to IGW

```bash
oci network route-table list \
  --compartment-id $COMPARTMENT_ID --vcn-id $VCN_ID --profile capstone
export RT_ID=<default route table ocid>

oci network route-table update \
  --rt-id $RT_ID \
  --route-rules '[{"destination":"0.0.0.0/0","destinationType":"CIDR_BLOCK","networkEntityId":"'$IGW_ID'"}]' \
  --profile capstone --force
```

### 5. Inspect default security list

```bash
oci network security-list list \
  --compartment-id $COMPARTMENT_ID --vcn-id $VCN_ID --profile capstone
export SL_ID=<default security list ocid>

oci network security-list get \
  --security-list-id $SL_ID --profile capstone
```

Confirmed: default egress = all-protocol/0.0.0.0/0; default ingress = SSH
(port 22) only from 0.0.0.0/0.

### 6. Verify

```bash
oci network vcn list --compartment-id $COMPARTMENT_ID --profile capstone
oci network subnet list --compartment-id $COMPARTMENT_ID --vcn-id $VCN_ID --profile capstone
```

### 7. Teardown (reverse dependency order)

```bash
# Delete subnet first
oci network subnet delete --subnet-id $SUBNET_ID --profile capstone --force

# Clear route table rules BEFORE deleting the IGW — OCI blocks IGW deletion
# while a route rule still references it (Conflict/409 error otherwise)
oci network route-table update \
  --rt-id $RT_ID \
  --route-rules '[]' \
  --profile capstone --force

# Now safe to delete the IGW
oci network internet-gateway delete --ig-id $IGW_ID --profile capstone --force

# Finally the VCN
oci network vcn delete --vcn-id $VCN_ID --profile capstone --force
```

Route table and security list are auto-managed defaults — deleted
automatically with the VCN, no separate delete needed. The security list
itself needed no cleanup step (untouched from its default state in this
lab), but its OCID was captured in step 5 for reference.

### Key takeaways for Terraform (0.6.3/0.6.4)

- Dependency chain: VCN → subnet + IGW (parallel) → route table rule
  (depends on IGW existing) → security list rules
- **Gotcha confirmed hands-on:** the IGW can't be deleted while the route
  table still has a rule referencing it (`409 Conflict`) — the route rule
  must be cleared (or updated to point elsewhere) first. Terraform's
  dependency graph should handle this automatically on `destroy`, but worth
  confirming in `terraform plan`/`destroy` output that the route table
  update happens before the IGW deletion, not after
- Default route table / security list IDs come back in the VCN create
  response — useful for referencing without a separate data lookup if not
  creating custom ones

---

## Implementation (0.6.3 / 0.6.4)

Resources added to `infra/oci/main.tf`:
- `oci_core_vcn.capstone_vcn` (10.0.0.0/16)
- `oci_core_internet_gateway.capstone_igw`
- `oci_core_route_table.capstone_public_rt` (0.0.0.0/0 -> IGW)
- `oci_core_security_list.capstone_public_sl` (SSH ingress only, all egress)
- `oci_core_subnet.capstone_public_subnet` (10.0.1.0/24, public)

Outputs added (`outputs.tf`): `vcn_id`, `public_subnet_id`,
`internet_gateway_id`, `public_route_table_id`, `public_security_list_id`.

### Route table vs security list — inbound/outbound clarification

Route table rules govern outbound routing decisions only (where traffic
leaving the subnet goes). The `0.0.0.0/0 -> IGW` rule enables outbound
internet routing; inbound reachability comes from the public IP + IGW
attachment, not a separate "inbound route." Actual inbound/outbound
traffic control is enforced by the security list:
- `ingress_security_rules` -> inbound (SSH/22 only, currently)
- `egress_security_rules` -> outbound (all protocols, currently)

### Hardening decision (0.6.4)

Security list SSH ingress left at 0.0.0.0/0 for now. No compute instance
is provisioned yet, so there's no real access pattern to scope to.
To be revisited once an instance exists and actual SSH access needs
(fixed IP, VPN, bastion) are known.

Idempotency confirmed: `terraform plan` shows 0 changes after apply.

---

## Verification (0.6.5)

`scripts/verify-oci-infra.sh` extended (sections 4-8) to check VCN,
subnet, IGW, route table, and security list state, sourcing resource
IDs from Terraform outputs.

Drift detection tested: manually modified the security list via OCI
CLI, confirmed `terraform plan` detected the drift and `terraform apply`
reverted it cleanly.

Fail-fast behavior confirmed: missing `~/.oci/config` produces a clear
error rather than a silent hang.

### Connectivity testing (0.6.5) — deferred

Live connectivity (SSH inbound, outbound internet access) was not tested
in this sub-task, as no compute instance has been provisioned yet
(compute provisioning is out of scope for Story 0.6). Verification here
covered configuration correctness only: resource states (AVAILABLE),
route table rules, and security list ingress/egress rules — confirmed via
scripts/verify-oci-infra.sh and drift-detection testing.

Live connectivity testing to be performed once a compute instance is
provisioned in a later Story, confirming:
- SSH reachability on port 22 via the public IP
- Outbound internet access from the instance (e.g. package installs)
- No unexpected ports reachable (only 22 open per current security list)