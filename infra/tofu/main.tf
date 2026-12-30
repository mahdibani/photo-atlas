data "azurerm_client_config" "current" {}

locals {
  name = "photo-atlas"

  # The public name must be unique in the region, and must not change.
  dns_label = "${local.name}-${substr(sha256(data.azurerm_client_config.current.subscription_id), 0, 6)}"
}

# Everything is in this group: deleting it deletes everything.
resource "azurerm_resource_group" "main" {
  name     = local.name
  location = var.location
}

# ---------- Network ----------

resource "azurerm_virtual_network" "main" {
  name                = local.name
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  address_space       = ["10.10.0.0/16"]
}

resource "azurerm_subnet" "main" {
  name                 = "server"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = ["10.10.1.0/24"]
}

# Firewall: what is not allowed here is refused.
# The Kubernetes API (port 6443) stays closed: use it through SSH.
resource "azurerm_network_security_group" "main" {
  name                = local.name
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  security_rule {
    name                       = "web"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_address_prefix      = "Internet"
    source_port_range          = "*"
    destination_address_prefix = "*"
    destination_port_ranges    = ["80", "443"]
  }

  security_rule {
    name                       = "ssh"
    priority                   = 110
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_address_prefix      = var.ssh_allowed_cidr
    source_port_range          = "*"
    destination_address_prefix = "*"
    destination_port_range     = "22"
  }
}

resource "azurerm_subnet_network_security_group_association" "main" {
  subnet_id                 = azurerm_subnet.main.id
  network_security_group_id = azurerm_network_security_group.main.id
}

resource "azurerm_public_ip" "main" {
  name                = local.name
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = "Standard"
  allocation_method   = "Static"
  domain_name_label   = local.dns_label
}

resource "azurerm_network_interface" "main" {
  name                = local.name
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  ip_configuration {
    name                          = "main"
    subnet_id                     = azurerm_subnet.main.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.main.id
  }
}

# ---------- Server ----------

resource "azurerm_linux_virtual_machine" "main" {
  name                  = local.name
  resource_group_name   = azurerm_resource_group.main.name
  location              = azurerm_resource_group.main.location
  size                  = var.vm_size
  network_interface_ids = [azurerm_network_interface.main.id]

  # Only the SSH key: no password.
  admin_username                  = "atlas"
  disable_password_authentication = true
  admin_ssh_key {
    username   = "atlas"
    public_key = file(pathexpand(var.ssh_public_key_file))
  }

  # Refuse a modified boot system.
  secure_boot_enabled = true
  vtpm_enabled        = true

  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server"
    version   = "latest"
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "StandardSSD_LRS"
    disk_size_gb         = 32
  }
}

resource "azurerm_dev_test_global_vm_shutdown_schedule" "main" {
  count = var.stop_at == null ? 0 : 1

  virtual_machine_id    = azurerm_linux_virtual_machine.main.id
  location              = azurerm_resource_group.main.location
  daily_recurrence_time = var.stop_at
  timezone              = "Romance Standard Time" # Paris

  notification_settings {
    enabled = false
  }
}
