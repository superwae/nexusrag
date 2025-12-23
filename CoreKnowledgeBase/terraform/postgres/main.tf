terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }
}

provider "azurerm" {
  features {}
}

# Generate random password for PostgreSQL
resource "random_password" "postgres_admin_password" {
  length  = 16
  special = true
}

# Resource Group (reusing existing one)
data "azurerm_resource_group" "main" {
  name = var.resource_group_name
}

# Azure Database for PostgreSQL Flexible Server (Cheapest Option)
resource "azurerm_postgresql_flexible_server" "main" {
  name                   = var.postgres_server_name
  resource_group_name    = data.azurerm_resource_group.main.name
  location               = data.azurerm_resource_group.main.location
  version                = "15"

  # Cheapest SKU: Burstable B1ms (1 vCore, 2GB RAM)
  sku_name               = "B_Standard_B1ms"

  # Storage configuration (minimum 32GB)
  storage_mb             = 32768

  # Admin credentials
  administrator_login    = var.postgres_admin_username
  administrator_password = random_password.postgres_admin_password.result

  # Backup configuration (7 days minimum for free tier)
  backup_retention_days  = 7
  geo_redundant_backup_enabled = false

  # High availability disabled for cost savings (don't include the block)
  # To enable: uncomment and set mode to "ZoneRedundant" or "SameZone"

  # Don't specify zone to let Azure choose automatically

  tags = {
    Environment = var.environment
    Project     = "RAG-Knowledge-Base"
    ManagedBy   = "Terraform"
  }
}

# Database
resource "azurerm_postgresql_flexible_server_database" "main" {
  name      = var.database_name
  server_id = azurerm_postgresql_flexible_server.main.id
  charset   = "UTF8"
  collation = "en_US.utf8"
}

# Firewall rule to allow Azure services
resource "azurerm_postgresql_flexible_server_firewall_rule" "allow_azure_services" {
  name             = "AllowAzureServices"
  server_id        = azurerm_postgresql_flexible_server.main.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}

# Firewall rule to allow all IPs (for development - adjust for production)
resource "azurerm_postgresql_flexible_server_firewall_rule" "allow_all" {
  name             = "AllowAll"
  server_id        = azurerm_postgresql_flexible_server.main.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "255.255.255.255"
}

# Optional: Configuration for connection pooling
resource "azurerm_postgresql_flexible_server_configuration" "max_connections" {
  name      = "max_connections"
  server_id = azurerm_postgresql_flexible_server.main.id
  value     = "100"
}
