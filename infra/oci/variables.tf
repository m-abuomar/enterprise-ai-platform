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

# ---------------------------------------------------------------------------
# Story 0.7 — OCI Compute
# ---------------------------------------------------------------------------

variable "instance_shape" {
  description = "Compute shape for the capstone instance. E2.1.Micro is reliably available under Always Free; A1.Flex (Ampere) is capacity-constrained in ap-sydney-1 as of Story 0.7 — see notes/oci-compute.md. Default kept on E2.1.Micro until A1 capacity is confirmed available."
  type        = string
  default     = "VM.Standard.E2.1.Micro"
}

variable "instance_shape_config" {
  description = "OCPU/memory config — only applies when instance_shape is a flexible shape (e.g. VM.Standard.A1.Flex). Ignored for fixed shapes like E2.1.Micro. Defaults set for a future A1.Flex switch (2 OCPU / 12 GB, the current Always Free A1 allocation)."
  type = object({
    ocpus         = number
    memory_in_gbs = number
  })
  default = {
    ocpus         = 2
    memory_in_gbs = 12
  }
}

variable "instance_image_id" {
  description = "Boot image OCID for the compute instance. Must match instance_shape's architecture (x86_64 for E2.1.Micro, aarch64 for A1.Flex) — these are different image families even for the same OS/version. No default; set explicitly in terraform.tfvars."
  type        = string
}

variable "ssh_public_key_path" {
  description = "Path to the SSH public key injected at instance launch (metadata.ssh_authorized_keys). Separate from the IAM API signing key used for OCI CLI/Terraform auth."
  type        = string
  default     = "~/.ssh/oci_capstone_compute.pub"
}

variable "instance_display_name" {
  description = "Display name for the capstone compute instance."
  type        = string
  default     = "capstone-compute-01"
}
