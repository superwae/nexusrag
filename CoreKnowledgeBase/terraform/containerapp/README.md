# Azure Container App Terraform Configuration

This Terraform configuration manages the RAG application deployment to Azure Container Apps with all required environment variables and secrets.

## Configuration

The Container App is configured with:

- **Container Registry**: Azure Container Registry (ACR)
- **Image**: `rag-app:latest`
- **Resources**: 1 CPU, 2Gi Memory
- **Scaling**: 1-5 replicas
- **Health Checks**: Liveness, Readiness, and Startup probes
- **Ingress**: External HTTPS on port 5000

## Environment Variables

### Application Settings
- `CURRENT_DATABASE`: qdrant
- `INDEX_NAME`: test-ingestion
- `EMBEDDING_MODEL`: text-embedding-3-large
- `EMBEDDING_DIMENSION`: 3072
- `DEFAULT_LLM_PROVIDER`: openai
- `CHUNK_SIZE`: 500
- `CHUNK_OVERLAP`: 200
- `DEFAULT_TOP_K`: 10
- `SKIP_STARTUP_INGESTION`: true

### Secrets (Stored as Container App Secrets)
- `OPENAI_API_KEY`: OpenAI API key
- `NOTION_API_KEY`: Notion API key
- `QDRANT_URL`: Qdrant database URL
- `POSTGRES_CONNECTION_STRING`: PostgreSQL connection string

## Prerequisites

1. Azure CLI installed and authenticated
2. Terraform installed
3. Existing Azure resources:
   - Resource Group: `rag-app-rg`
   - Container App Environment: `rag-app-env`
   - Container Registry: `youmnaragacr`

## Usage

### 1. Create terraform.tfvars

Copy the example file and fill in your values:

```bash
cp terraform.tfvars.example terraform.tfvars
```

Edit `terraform.tfvars` with your actual secrets:

```hcl
openai_api_key              = "sk-proj-..."
notion_api_key              = "ntn_..."
qdrant_url                  = "http://youmna-qdrant.uaenorth.azurecontainer.io:6333"
postgres_connection_string  = "postgresql://ragadmin:password@host:5432/rag_auth_db?sslmode=require"
```

### 2. Initialize Terraform

```bash
cd terraform/containerapp
terraform init
```

### 3. Plan the Deployment

```bash
terraform plan
```

### 4. Apply the Configuration

```bash
terraform apply
```

### 5. Get the Container App URL

```bash
terraform output container_app_url
```

## Using with Azure Pipelines

The secrets can also be loaded from Azure Pipeline variables:

```bash
terraform apply \
  -var="openai_api_key=$(OPENAI_API_KEY)" \
  -var="notion_api_key=$(NOTION_API_KEY)" \
  -var="qdrant_url=$(QDRANT_URL)" \
  -var="postgres_connection_string=$(POSTGRES_CONNECTION_STRING)"
```

## Importing Existing Container App

If you have an existing Container App and want to manage it with Terraform:

```bash
terraform import azurerm_container_app.main \
  /subscriptions/YOUR_SUBSCRIPTION_ID/resourceGroups/rag-app-rg/providers/Microsoft.App/containerapps/rag-app
```

## Updating the Container App

To update the image tag or environment variables:

1. Edit `terraform.tfvars` or `variables.tf`
2. Run `terraform plan` to see changes
3. Run `terraform apply` to apply changes

## Health Checks

The Container App has three types of health probes:

- **Liveness Probe**: Checks if container is alive (30s interval)
- **Readiness Probe**: Checks if container is ready to receive traffic (10s interval)
- **Startup Probe**: Initial health check on startup (10s interval, 30 retries)

All probes hit the `/health` endpoint on port 5000.

## Scaling

The Container App scales automatically between 1-5 replicas based on load. You can adjust this by modifying:

```hcl
min_replicas = 1
max_replicas = 5
```

## Security Best Practices

1. **Never commit terraform.tfvars** - It's already in .gitignore
2. **Use Azure Key Vault** - For production, consider storing secrets in Key Vault
3. **Enable Managed Identity** - For accessing Azure resources without credentials
4. **Review firewall rules** - Ensure only necessary traffic is allowed

## Outputs

After applying, Terraform provides:

- `container_app_name`: Name of the Container App
- `container_app_fqdn`: FQDN of the app
- `container_app_url`: Full HTTPS URL
- `latest_revision_name`: Current revision
- `container_app_id`: Azure Resource ID

## Troubleshooting

### View Container App logs

```bash
az containerapp logs show \
  --name rag-app \
  --resource-group rag-app-rg \
  --follow
```

### Check Container App status

```bash
az containerapp show \
  --name rag-app \
  --resource-group rag-app-rg
```

### List revisions

```bash
az containerapp revision list \
  --name rag-app \
  --resource-group rag-app-rg \
  --output table
```

## Cleanup

To destroy all resources managed by Terraform:

```bash
terraform destroy
```

**Note**: This will delete the Container App but not the Container App Environment or other infrastructure.
