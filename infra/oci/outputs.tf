output "compartment_id" {
  description = "OCID of the capstone compartment"
  value       = oci_identity_compartment.capstone.id
}

output "group_id" {
  description = "OCID of the capstone-admins group"
  value       = oci_identity_group.capstone_admins.id
}

output "policy_id" {
  description = "OCID of the capstone-admins policy"
  value       = oci_identity_policy.capstone_policy.id
}

output "vcn_id" {
  description = "OCID of the capstone VCN"
  value       = oci_core_vcn.capstone_vcn.id
}

output "public_subnet_id" {
  description = "OCID of the public subnet"
  value       = oci_core_subnet.capstone_public_subnet.id
}

output "internet_gateway_id" {
  description = "OCID of the Internet Gateway"
  value       = oci_core_internet_gateway.capstone_igw.id
}

output "public_route_table_id" {
  description = "OCID of the public route table"
  value       = oci_core_route_table.capstone_public_rt.id
}

output "public_security_list_id" {
  description = "OCID of the public security list"
  value       = oci_core_security_list.capstone_public_sl.id
}

# ---------------------------------------------------------------------------
# Story 0.7 — OCI Compute
# ---------------------------------------------------------------------------

output "instance_id" {
  description = "OCID of the capstone compute instance"
  value       = oci_core_instance.capstone_compute.id
}

output "instance_display_name" {
  description = "Display name of the capstone compute instance"
  value       = oci_core_instance.capstone_compute.display_name
}

output "instance_public_ip" {
  description = "Public IP address of the capstone compute instance"
  value       = oci_core_instance.capstone_compute.public_ip
}

output "instance_shape" {
  description = "Shape of the capstone compute instance (E2.1.Micro by default; A1.Flex once capacity allows)"
  value       = oci_core_instance.capstone_compute.shape
}
