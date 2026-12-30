output "domain" {
  description = "Public name of the server."
  value       = azurerm_public_ip.main.fqdn
}

output "ssh" {
  description = "Command to connect to the server."
  value       = "ssh -i ~/.ssh/photo-atlas atlas@${azurerm_public_ip.main.fqdn}"
}
