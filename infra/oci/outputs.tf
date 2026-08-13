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