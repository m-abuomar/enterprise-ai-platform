resource "oci_identity_compartment" "capstone" {
  compartment_id = var.tenancy_ocid
  name            = var.compartment_name
  description     = var.compartment_description
  enable_delete   = true
}

resource "oci_identity_group" "capstone_admins" {
  compartment_id = var.tenancy_ocid
  name           = "capstone-admins"
  description    = "Group for managing the Enterprise AI Platform capstone resources"
}

resource "oci_identity_policy" "capstone_policy" {
  compartment_id = var.tenancy_ocid
  name           = "capstone-admins-policy"
  description    = "Grants capstone-admins group manage access within the capstone compartment"

  statements = [
    "Allow group ${oci_identity_group.capstone_admins.name} to manage all-resources in compartment ${oci_identity_compartment.capstone.name}"
  ]
}