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