variable "resource_group_name" {
  description = "Name of the Azure Resource Group"
  type        = string
  default     = "general_rg"
}

variable "environment" {
  description = "Environment name"
  type        = string
  default     = "dev"
}

variable "postgres_server_name" {
  description = "Name of the PostgreSQL server (must be globally unique)"
  type        = string
  default     = "rag-postgres-server-3698"
}

variable "postgres_admin_username" {
  description = "PostgreSQL admin username"
  type        = string
  default     = "ragadmin"
}

variable "database_name" {
  description = "Name of the database"
  type        = string
  default     = "rag_auth_db"
}
