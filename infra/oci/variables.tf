variable "tenancy_ocid" {
  description = "OCID of the tenancy (root compartment)"
  type        = string
}

variable "compartment_name" {
  description = "Name for the dedicated capstone compartment"
  type        = string
  default     = "capstone-ai-platform"
}

variable "compartment_description" {
  description = "Description for the capstone compartment"
  type        = string
  default     = "Dedicated compartment for the Enterprise AI Platform capstone project"
}

variable "region" {
  description = "OCI region"
  type        = string
  default     = "ap-sydney-1"
}

# ---------------------------------------------------------------------------
# Story 0.6 — OCI Networking
# ---------------------------------------------------------------------------

variable "vcn_cidr" {
  description = "CIDR block for the capstone VCN"
  type        = string
  default     = "10.0.0.0/16"
}

variable "public_subnet_cidr" {
  description = "CIDR block for the public subnet"
  type        = string
  default     = "10.0.1.0/24"
}