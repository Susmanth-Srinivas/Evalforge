variable "subscription_id" {
  description = "The Azure subscription to deploy into. Find it with: az account show --query id"
  type        = string
}

variable "location" {
  description = "Azure region. Free and student subscriptions only allow a few. See infra/README.md."
  type        = string
  default     = "eastus"
}

variable "name" {
  description = "Prefix for every resource name."
  type        = string
  default     = "evalforge"
}

variable "container_image" {
  description = "The gateway image, such as ghcr.io/your-user/evalforge:latest. It must be public."
  type        = string
}

variable "min_replicas" {
  description = "0 lets the app scale to zero when idle, which is cheapest but makes the first request slow."
  type        = number
  default     = 0
}

variable "enable_azure_openai" {
  description = "Create an Azure OpenAI model. Turn off if your subscription has no quota for it."
  type        = bool
  default     = true
}

variable "openai_model" {
  description = "Model to deploy. It must match the azure-chat route in config/models.yaml."
  type        = string
  default     = "gpt-4.1-mini"
}

variable "openai_model_version" {
  type    = string
  default = "2025-04-14"
}

variable "openai_api_version" {
  description = "API version that LiteLLM uses to call Azure OpenAI."
  type        = string
  default     = "2024-10-21"
}

variable "langfuse_public_key" {
  description = "Leave empty to deploy without tracing."
  type        = string
  default     = ""
}

variable "langfuse_secret_key" {
  type      = string
  default   = ""
  sensitive = true
}

variable "langfuse_base_url" {
  type    = string
  default = "https://cloud.langfuse.com"
}
