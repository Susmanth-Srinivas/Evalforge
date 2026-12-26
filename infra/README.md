# Deploy to Azure Container Apps

This folder creates everything the demo needs in one Azure resource group:

- the gateway on Azure Container Apps, with the database migrations run before it starts
- a PostgreSQL flexible server
- an Azure OpenAI model (optional)
- a Log Analytics workspace for the container logs

This has been applied to a free Azure subscription in `centralus`, with Azure OpenAI turned
on, and the `azure-chat` route answered with `gpt-4.1-mini`.

## Before you start

1. **The image.** Push this repo to GitHub. The `Image` workflow builds the gateway and pushes it
   to `ghcr.io/YOUR_USER/evalforge:latest` (the name in lower case). Then make that package public: on GitHub, open your
   profile, Packages, `evalforge`, Package settings, Change visibility.
2. **Tools.** On a Mac:

   ```bash
   brew install azure-cli hashicorp/tap/terraform
   az login
   ```

3. **Resource providers.** A new subscription has to turn these on once:

   ```bash
   for name in Microsoft.App Microsoft.OperationalInsights Microsoft.DBforPostgreSQL Microsoft.CognitiveServices; do
     az provider register --namespace $name
   done
   ```

## Deploy

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars   # then fill in your values
terraform init
terraform plan
terraform apply
```

`az account show --query id` prints your subscription id. If Azure OpenAI fails with a quota or
region error, set `enable_azure_openai = false`. The gateway then still answers with the
`mock-chat` model, which is enough to show the guardrails.

### Check your Azure OpenAI quota before turning it on

A subscription has a quota per model and region, and on a free account many models have none.
This lists the chat models you can deploy in a region, with the quota in thousands of tokens
per minute:

```bash
az cognitiveservices usage list --location centralus --query "[].[name.value, limit]" -o tsv \
  | awk -F'\t' '$2 > 0 && $1 ~ /^OpenAI\.GlobalStandard\.gpt/ {print $1, $2}'
```

The default model is `gpt-4.1-mini`, because my free account had quota for it in `centralus`
and none for `gpt-5.4-mini`. To use another model, set `openai_model` and
`openai_model_version` in `terraform.tfvars` and change the `azure-chat` route in
`config/models.yaml` to match.

### If the database fails with "The value of the 'Version' should be in: []"

Your subscription is not allowed to create a database in that region. Free and student
subscriptions are blocked from several of the busy ones. This prints, for each region, how many
times PostgreSQL 17 shows up in what Azure offers you. Pick a region with a number above 0, set
it as `location` in `terraform.tfvars`, and run `terraform apply` again.

```bash
for r in eastus eastus2 centralus northcentralus southcentralus westus2 westus3 canadacentral; do
  n=$(az postgres flexible-server list-skus --location $r -o json 2>/dev/null | grep -c '"17"')
  echo "$r: $n"
done
```

When it finishes, Terraform prints the gateway URL and a command that creates an API key:

```bash
terraform output create_api_key_command   # run the command it prints
curl "$(terraform output -raw gateway_url)/v1/chat/completions" \
  -H "Authorization: Bearer YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "mock-chat", "messages": [{"role": "user", "content": "Say hello"}]}'
```

Use `"model": "azure-chat"` for the Azure OpenAI model.

## Stop paying for it

The database costs money for as long as it exists, even when nobody uses the demo.

```bash
terraform destroy
```

## Design choices

| Choice | Why |
|---|---|
| Container Apps, not a VM or Kubernetes | It runs a container with HTTPS and scaling without a cluster to manage. |
| Scale to zero by default | An idle demo costs nothing for compute. The price is a slow first request while a replica starts. Set `min_replicas = 1` for a live demo. |
| Migrations in an init container | The schema is always up to date before the gateway takes traffic, with no separate deploy step. |
| The classifier is inside the image | A new replica starts without a 740 MB download, and does not depend on Hugging Face being up. |
| Secrets are Container Apps secrets | The database URL and API keys are not readable as plain settings. |
| Generated database password | Nobody has to invent or store one. It lives in the Terraform state, which is why the state file is in `.gitignore`. |
| Database open to Azure services only | Simple for a demo. A private network between the app and the database is the stricter choice. |
| Local Terraform state | Fine for one person. A team would keep the state in an Azure storage account. |
