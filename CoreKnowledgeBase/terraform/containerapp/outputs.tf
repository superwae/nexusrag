output "container_app_name" {
  description = "Name of the Container App"
  value       = azurerm_container_app.main.name
}

output "container_app_fqdn" {
  description = "Fully qualified domain name of the Container App"
  value       = azurerm_container_app.main.ingress[0].fqdn
}

output "container_app_url" {
  description = "Full URL of the Container App"
  value       = "https://${azurerm_container_app.main.ingress[0].fqdn}"
}

output "latest_revision_name" {
  description = "Latest revision name"
  value       = azurerm_container_app.main.latest_revision_name
}

output "container_app_id" {
  description = "Resource ID of the Container App"
  value       = azurerm_container_app.main.id
}
