terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.0"
    }
  }
}

provider "azurerm" {
  features {}
}

# Data source for existing resource group
data "azurerm_resource_group" "main" {
  name = var.resource_group_name
}

# Data source for existing Container App Environment
data "azurerm_container_app_environment" "main" {
  name                = var.container_app_environment_name
  resource_group_name = data.azurerm_resource_group.main.name
}

# Data source for existing Container Registry
data "azurerm_container_registry" "main" {
  name                = var.container_registry_name
  resource_group_name = var.container_registry_rg
}

# Azure Container App
resource "azurerm_container_app" "main" {
  name                         = var.container_app_name
  resource_group_name          = data.azurerm_resource_group.main.name
  container_app_environment_id = data.azurerm_container_app_environment.main.id
  revision_mode                = "Single"

  # Registry configuration
  registry {
    server               = data.azurerm_container_registry.main.login_server
    username             = data.azurerm_container_registry.main.admin_username
    password_secret_name = "acr-password"
  }

  # Secrets
  secret {
    name  = "acr-password"
    value = data.azurerm_container_registry.main.admin_password
  }

  secret {
    name  = "openai-api-key"
    value = var.openai_api_key
  }

  secret {
    name  = "notion-api-key"
    value = var.notion_api_key
  }

  secret {
    name  = "qdrant-url"
    value = var.qdrant_url
  }

  secret {
    name  = "postgres-connection-string"
    value = var.postgres_connection_string
  }

  secret {
    name  = "jwt-secret-key"
    value = var.jwt_secret_key
  }

  secret {
    name  = "sendgrid-api-key"
    value = var.sendgrid_api_key
  }

  # Template configuration
  template {
    container {
      name   = var.container_app_name
      image  = "${data.azurerm_container_registry.main.login_server}/${var.image_name}:${var.image_tag}"
      cpu    = var.container_cpu
      memory = var.container_memory

      # Environment variables
      env {
        name  = "CURRENT_DATABASE"
        value = var.current_database
      }

      env {
        name  = "INDEX_NAME"
        value = var.index_name
      }

      env {
        name  = "EMBEDDING_MODEL"
        value = var.embedding_model
      }

      env {
        name  = "EMBEDDING_DIMENSION"
        value = var.embedding_dimension
      }

      env {
        name  = "DEFAULT_LLM_PROVIDER"
        value = var.default_llm_provider
      }

      env {
        name  = "CHUNK_SIZE"
        value = var.chunk_size
      }

      env {
        name  = "CHUNK_OVERLAP"
        value = var.chunk_overlap
      }

      env {
        name  = "DEFAULT_TOP_K"
        value = var.default_top_k
      }

      env {
        name  = "SKIP_STARTUP_INGESTION"
        value = var.skip_startup_ingestion
      }

      # Secret references
      env {
        name        = "OPENAI_API_KEY"
        secret_name = "openai-api-key"
      }

      env {
        name        = "NOTION_API_KEY"
        secret_name = "notion-api-key"
      }

      env {
        name        = "QDRANT_URL"
        secret_name = "qdrant-url"
      }

      env {
        name        = "POSTGRES_CONNECTION_STRING"
        secret_name = "postgres-connection-string"
      }

      # JWT Configuration
      env {
        name        = "JWT_SECRET_KEY"
        secret_name = "jwt-secret-key"
      }

      env {
        name  = "JWT_ACCESS_TOKEN_EXPIRES_MINUTES"
        value = var.jwt_access_token_expires_minutes
      }

      env {
        name  = "JWT_REFRESH_TOKEN_EXPIRES_DAYS"
        value = var.jwt_refresh_token_expires_days
      }

      env {
        name  = "BCRYPT_LOG_ROUNDS"
        value = var.bcrypt_log_rounds
      }

      env {
        name  = "PASSWORD_MIN_LENGTH"
        value = var.password_min_length
      }

      env {
        name  = "MAX_REFRESH_TOKENS_PER_USER"
        value = var.max_refresh_tokens_per_user
      }

      # SendGrid/Email Configuration
      env {
        name        = "SENDGRID_API_KEY"
        secret_name = "sendgrid-api-key"
      }

      env {
        name  = "EMAIL_FROM_ADDRESS"
        value = var.email_from_address
      }

      env {
        name  = "EMAIL_FROM_NAME"
        value = var.email_from_name
      }

      env {
        name  = "FRONTEND_URL"
        value = var.frontend_url
      }

      # Rate Limiting Configuration
      env {
        name  = "RATE_LIMIT_ENABLED"
        value = var.rate_limit_enabled
      }

      env {
        name  = "RATE_LIMIT_PER_MINUTE"
        value = var.rate_limit_per_minute
      }

      env {
        name  = "RATE_LIMIT_PER_HOUR"
        value = var.rate_limit_per_hour
      }

      env {
        name  = "RATE_LIMIT_PER_DAY"
        value = var.rate_limit_per_day
      }

      # Admin Config Encryption
      env {
        name  = "ADMIN_CONFIG_SECRET"
        value = var.admin_config_secret
      }

      # Health probes
      liveness_probe {
        transport = "HTTP"
        port      = 5000
        path      = "/health"
        initial_delay = 10
        interval_seconds = 30
        timeout = 5
        failure_count_threshold = 3
      }

      readiness_probe {
        transport = "HTTP"
        port      = 5000
        path      = "/health"
        interval_seconds = 10
        timeout = 5
        failure_count_threshold = 3
      }

      startup_probe {
        transport = "HTTP"
        port      = 5000
        path      = "/health"
        interval_seconds = 10
        timeout = 5
        failure_count_threshold = 30
      }
    }

    min_replicas = var.min_replicas
    max_replicas = var.max_replicas
  }

  # Ingress configuration
  ingress {
    external_enabled = true
    target_port      = 5000
    transport        = "auto"

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  tags = {
    Environment = var.environment
    Project     = "RAG-Knowledge-Base"
    ManagedBy   = "Terraform"
  }
}
