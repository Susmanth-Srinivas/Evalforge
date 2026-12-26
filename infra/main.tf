locals {
  database_url = join("", [
    "postgresql+asyncpg://evalforge:${random_password.postgres.result}",
    "@${azurerm_postgresql_flexible_server.main.fqdn}:5432/evalforge?ssl=require",
  ])

  # Optional settings are left out when their feature is off, because a secret cannot be empty.
  openai_secrets = var.enable_azure_openai ? {
    "azure-api-key" = azurerm_cognitive_account.openai[0].primary_access_key
  } : {}
  langfuse_secrets = var.langfuse_public_key != "" ? {
    "langfuse-secret-key" = var.langfuse_secret_key
  } : {}
  secrets = merge({ "database-url" = local.database_url }, local.openai_secrets, local.langfuse_secrets)

  # Environment variable name => secret name
  secret_env = merge(
    { DATABASE_URL = "database-url" },
    var.enable_azure_openai ? { AZURE_API_KEY = "azure-api-key" } : {},
    var.langfuse_public_key != "" ? { LANGFUSE_SECRET_KEY = "langfuse-secret-key" } : {},
  )

  plain_env = merge(
    var.enable_azure_openai ? {
      AZURE_API_BASE    = azurerm_cognitive_account.openai[0].endpoint
      AZURE_API_VERSION = var.openai_api_version
    } : {},
    var.langfuse_public_key != "" ? {
      LANGFUSE_PUBLIC_KEY = var.langfuse_public_key
      LANGFUSE_BASE_URL   = var.langfuse_base_url
    } : {},
  )
}

resource "azurerm_resource_group" "main" {
  name     = "${var.name}-rg"
  location = var.location
}

# A random suffix, because database and OpenAI names must be unique across all of Azure.
resource "random_string" "suffix" {
  length  = 6
  special = false
  upper   = false
}

# --- Database ---

# No special characters, so the password needs no escaping inside the database URL.
resource "random_password" "postgres" {
  length  = 32
  special = false
}

resource "azurerm_postgresql_flexible_server" "main" {
  name                   = "${var.name}-db-${random_string.suffix.result}"
  resource_group_name    = azurerm_resource_group.main.name
  location               = azurerm_resource_group.main.location
  version                = "17"
  administrator_login    = "evalforge"
  administrator_password = random_password.postgres.result
  sku_name               = "B_Standard_B1ms" # the smallest size
  storage_mb             = 32768

  lifecycle {
    ignore_changes = [zone] # Azure picks a zone, and Terraform should not move the server
  }
}

resource "azurerm_postgresql_flexible_server_database" "main" {
  name      = "evalforge"
  server_id = azurerm_postgresql_flexible_server.main.id
}

# This special 0.0.0.0 rule means "allow connections from inside Azure". It is the simple
# choice for a demo. A private network between the app and the database is the stricter one.
resource "azurerm_postgresql_flexible_server_firewall_rule" "azure_services" {
  name             = "allow-azure-services"
  server_id        = azurerm_postgresql_flexible_server.main.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}

# --- Azure OpenAI (optional) ---

resource "azurerm_cognitive_account" "openai" {
  count                 = var.enable_azure_openai ? 1 : 0
  name                  = "${var.name}-openai-${random_string.suffix.result}"
  resource_group_name   = azurerm_resource_group.main.name
  location              = azurerm_resource_group.main.location
  kind                  = "OpenAI"
  sku_name              = "S0"
  custom_subdomain_name = "${var.name}-openai-${random_string.suffix.result}"
}

resource "azurerm_cognitive_deployment" "chat" {
  count                = var.enable_azure_openai ? 1 : 0
  name                 = var.openai_model # LiteLLM calls the deployment by this name
  cognitive_account_id = azurerm_cognitive_account.openai[0].id

  model {
    format  = "OpenAI"
    name    = var.openai_model
    version = var.openai_model_version
  }

  sku {
    name     = "GlobalStandard"
    capacity = 10 # thousands of tokens per minute
  }
}

# --- The gateway ---

resource "azurerm_log_analytics_workspace" "main" {
  name                = "${var.name}-logs"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = "PerGB2018"
  retention_in_days   = 30
}

resource "azurerm_container_app_environment" "main" {
  name                       = "${var.name}-env"
  resource_group_name        = azurerm_resource_group.main.name
  location                   = azurerm_resource_group.main.location
  logs_destination           = "log-analytics"
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id
}

resource "azurerm_container_app" "gateway" {
  name                         = "${var.name}-gateway"
  resource_group_name          = azurerm_resource_group.main.name
  container_app_environment_id = azurerm_container_app_environment.main.id
  revision_mode                = "Single"

  dynamic "secret" {
    for_each = nonsensitive(keys(local.secrets))
    content {
      name  = secret.value
      value = local.secrets[secret.value]
    }
  }

  template {
    min_replicas = var.min_replicas
    max_replicas = 2

    # Runs the database migrations before the gateway starts.
    init_container {
      name    = "migrate"
      image   = var.container_image
      cpu     = 0.5
      memory  = "1Gi"
      command = ["alembic", "upgrade", "head"]

      env {
        name        = "DATABASE_URL"
        secret_name = "database-url"
      }
    }

    container {
      name   = "gateway"
      image  = var.container_image
      cpu    = 1.0
      memory = "2Gi" # the classifier and spaCy need most of this

      dynamic "env" {
        for_each = local.secret_env
        content {
          name        = env.key
          secret_name = env.value
        }
      }

      dynamic "env" {
        for_each = local.plain_env
        content {
          name  = env.key
          value = env.value
        }
      }

      # Loading the classifier takes a while, so give the app time before the first check.
      startup_probe {
        transport               = "HTTP"
        path                    = "/health"
        port                    = 8000
        interval_seconds        = 5
        failure_count_threshold = 30
      }
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8000

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  depends_on = [
    azurerm_postgresql_flexible_server_database.main,
    azurerm_postgresql_flexible_server_firewall_rule.azure_services,
  ]
}
