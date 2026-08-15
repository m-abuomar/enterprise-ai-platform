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
Decision to be re-confirmed in 0.6.4.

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