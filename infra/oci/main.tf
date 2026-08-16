resource "oci_identity_compartment" "capstone" {
  compartment_id = var.tenancy_ocid
  name           = var.compartment_name
  description    = var.compartment_description
  enable_delete  = true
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
    "Allow group ${oci_identity_group.capstone_admins.name} to manage instance-family in compartment ${oci_identity_compartment.capstone.name}",
    "Allow group ${oci_identity_group.capstone_admins.name} to manage virtual-network-family in compartment ${oci_identity_compartment.capstone.name}",
    "Allow group ${oci_identity_group.capstone_admins.name} to manage object-family in compartment ${oci_identity_compartment.capstone.name}",
    "Allow group ${oci_identity_group.capstone_admins.name} to manage volume-family in compartment ${oci_identity_compartment.capstone.name}",
    "Allow group ${oci_identity_group.capstone_admins.name} to read all-resources in compartment ${oci_identity_compartment.capstone.name}"
  ]
}

# ---------------------------------------------------------------------------
# Story 0.6 — OCI Networking: VCN, public subnet, IGW, route table, security list
# ---------------------------------------------------------------------------

resource "oci_core_vcn" "capstone_vcn" {
  compartment_id = oci_identity_compartment.capstone.id
  cidr_blocks    = [var.vcn_cidr]
  display_name   = "capstone-vcn"
  dns_label      = "capstonevcn"
}

resource "oci_core_internet_gateway" "capstone_igw" {
  compartment_id = oci_identity_compartment.capstone.id
  vcn_id         = oci_core_vcn.capstone_vcn.id
  display_name   = "capstone-igw"
  enabled        = true
}

resource "oci_core_route_table" "capstone_public_rt" {
  compartment_id = oci_identity_compartment.capstone.id
  vcn_id         = oci_core_vcn.capstone_vcn.id
  display_name   = "capstone-public-rt"

  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.capstone_igw.id
  }
}

resource "oci_core_security_list" "capstone_public_sl" {
  compartment_id = oci_identity_compartment.capstone.id
  vcn_id         = oci_core_vcn.capstone_vcn.id
  display_name   = "capstone-public-sl"

  egress_security_rules {
    protocol    = "all"
    destination = "0.0.0.0/0"
  }

  ingress_security_rules {
    protocol = "6" # TCP
    source   = "0.0.0.0/0"

    tcp_options {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_subnet" "capstone_public_subnet" {
  compartment_id             = oci_identity_compartment.capstone.id
  vcn_id                     = oci_core_vcn.capstone_vcn.id
  cidr_block                 = var.public_subnet_cidr
  display_name               = "capstone-public-subnet"
  dns_label                  = "public"
  route_table_id             = oci_core_route_table.capstone_public_rt.id
  security_list_ids          = [oci_core_security_list.capstone_public_sl.id]
  prohibit_public_ip_on_vnic = false
}