variable "resource_group_name" {
  description = "Name of the Azure Resource Group for the capstone project"
  type        = string
  default     = "capstone-ai-platform-rg"
}

variable "location" {
  description = "Azure region for resources"
  type        = string
  default     = "australiasoutheast"
}