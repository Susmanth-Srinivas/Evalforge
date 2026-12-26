output "gateway_url" {
  value = "https://${azurerm_container_app.gateway.ingress[0].fqdn}"
}

output "resource_group" {
  value = azurerm_resource_group.main.name
}

output "create_api_key_command" {
  description = "Run this to get an API key for the deployed gateway."
  value = join(" ", [
    "az containerapp exec --name ${azurerm_container_app.gateway.name}",
    "--resource-group ${azurerm_resource_group.main.name}",
    "--command 'python -m scripts.create_api_key demo'",
  ])
}
