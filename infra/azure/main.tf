resource "azurerm_resource_group" "capstone" {
  name     = var.resource_group_name
  location = var.location
}