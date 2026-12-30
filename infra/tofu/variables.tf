variable "location" {
  description = "Azure region. A student account can only use a few of them."
  type        = string
  default     = "austriaeast"
}

variable "vm_size" {
  description = "Size of the server. Standard_B2als_v2: 2 vCPU, 4 GB. Standard_B2as_v2: 8 GB, twice the price."
  type        = string
  default     = "Standard_B2als_v2"
}

variable "ssh_allowed_cidr" {
  description = "Only this address can connect with SSH, for example 203.0.113.7/32."
  type        = string

  validation {
    condition     = can(cidrhost(var.ssh_allowed_cidr, 0)) && !endswith(var.ssh_allowed_cidr, "/0")
    error_message = "Write one address followed by /32. The whole Internet (/0) is refused."
  }
}

variable "ssh_public_key_file" {
  description = "Public half of the SSH key of the server."
  type        = string
  default     = "~/.ssh/photo-atlas.pub"
}

variable "stop_at" {
  description = "Stop the server every day at this time (HHMM, Paris) to save credit. null: never stop."
  type        = string
  default     = "2300"

  validation {
    condition     = var.stop_at == null || can(regex("^([01][0-9]|2[0-3])[0-5][0-9]$", var.stop_at))
    error_message = "Write the time with four digits, for example 2300."
  }
}
