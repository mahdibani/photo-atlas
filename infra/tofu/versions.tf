terraform {
  required_version = ">= 1.10"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
  }
}

# The account comes from "az login" and the variable ARM_SUBSCRIPTION_ID.
provider "azurerm" {
  features {}

  # Turn on only the Azure services used here.
  resource_provider_registrations = "none"
  resource_providers_to_register = [
    "Microsoft.Compute",
    "Microsoft.ManagedIdentity",
    "Microsoft.Network",
  ]
}
