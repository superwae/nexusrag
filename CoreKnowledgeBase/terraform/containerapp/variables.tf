variable "resource_group_name" {
  description = "Name of the Azure Resource Group"
  type        = string
  default     = "rag-app-rg"
}

variable "environment" {
  description = "Environment name"
  type        = string
  default     = "production"
}

variable "container_app_environment_name" {
  description = "Name of the Container App Environment"
  type        = string
  default     = "rag-app-env"
}

variable "container_app_name" {
  description = "Name of the Container App"
  type        = string
  default     = "rag-app"
}

variable "container_registry_name" {
  description = "Name of the Azure Container Registry"
  type        = string
  default     = "youmnaragacr"
}

variable "container_registry_rg" {
  description = "Resource group of the Azure Container Registry"
  type        = string
  default     = "rag-app-rg"
}

variable "image_name" {
  description = "Docker image name"
  type        = string
  default     = "rag-app"
}

variable "image_tag" {
  description = "Docker image tag"
  type        = string
  default     = "latest"
}

variable "container_cpu" {
  description = "CPU allocation for container"
  type        = number
  default     = 1.0
}

variable "container_memory" {
  description = "Memory allocation for container"
  type        = string
  default     = "2Gi"
}

variable "min_replicas" {
  description = "Minimum number of replicas"
  type        = number
  default     = 1
}

variable "max_replicas" {
  description = "Maximum number of replicas"
  type        = number
  default     = 5
}

# Application Configuration Variables
variable "current_database" {
  description = "Current database type (qdrant, pinecone, azure)"
  type        = string
  default     = "qdrant"
}

variable "index_name" {
  description = "Index name for vector database"
  type        = string
  default     = "test-ingestion"
}

variable "embedding_model" {
  description = "Embedding model to use"
  type        = string
  default     = "text-embedding-3-large"
}

variable "embedding_dimension" {
  description = "Embedding dimension"
  type        = string
  default     = "3072"
}

variable "default_llm_provider" {
  description = "Default LLM provider"
  type        = string
  default     = "openai"
}

variable "chunk_size" {
  description = "Chunk size for document processing"
  type        = string
  default     = "500"
}

variable "chunk_overlap" {
  description = "Chunk overlap for document processing"
  type        = string
  default     = "200"
}

variable "default_top_k" {
  description = "Default top K for retrieval"
  type        = string
  default     = "10"
}

variable "skip_startup_ingestion" {
  description = "Skip startup ingestion"
  type        = string
  default     = "true"
}

# Sensitive Variables (should be provided via tfvars or environment variables)
variable "openai_api_key" {
  description = "OpenAI API Key"
  type        = string
  sensitive   = true
}

variable "notion_api_key" {
  description = "Notion API Key"
  type        = string
  sensitive   = true
}

variable "qdrant_url" {
  description = "Qdrant URL"
  type        = string
  sensitive   = true
}

variable "postgres_connection_string" {
  description = "PostgreSQL connection string"
  type        = string
  sensitive   = true
}

# ==================== JWT Configuration ====================
variable "jwt_secret_key" {
  description = "JWT secret key for token signing"
  type        = string
  sensitive   = true
}

variable "jwt_access_token_expires_minutes" {
  description = "JWT access token expiration in minutes"
  type        = string
  default     = "30"
}

variable "jwt_refresh_token_expires_days" {
  description = "JWT refresh token expiration in days"
  type        = string
  default     = "10"
}

variable "bcrypt_log_rounds" {
  description = "Bcrypt hashing rounds for password security"
  type        = string
  default     = "12"
}

variable "password_min_length" {
  description = "Minimum password length"
  type        = string
  default     = "8"
}

variable "max_refresh_tokens_per_user" {
  description = "Maximum number of active refresh tokens per user"
  type        = string
  default     = "5"
}

# ==================== SendGrid/Email Configuration ====================
variable "sendgrid_api_key" {
  description = "SendGrid API key for sending emails"
  type        = string
  sensitive   = true
}

variable "email_from_address" {
  description = "From email address for system emails"
  type        = string
  default     = "waelsalameh255@gmail.com"
}

variable "email_from_name" {
  description = "From name for system emails"
  type        = string
  default     = "CoreKnowledgeBase"
}

variable "frontend_url" {
  description = "Frontend URL for email links"
  type        = string
  default     = "https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net"
}

# ==================== Rate Limiting Configuration ====================
variable "rate_limit_enabled" {
  description = "Enable or disable rate limiting"
  type        = string
  default     = "true"
}

variable "rate_limit_per_minute" {
  description = "Rate limit requests per minute"
  type        = string
  default     = "100"
}

variable "rate_limit_per_hour" {
  description = "Rate limit requests per hour"
  type        = string
  default     = "1000"
}

variable "rate_limit_per_day" {
  description = "Rate limit requests per day"
  type        = string
  default     = "10000"
}

# ==================== Admin Config Encryption ====================
variable "admin_config_secret" {
  description = "Secret key for encrypting/decrypting admin config values"
  type        = string
  sensitive   = true
  default     = "admin-config-secret-key-2024"
}