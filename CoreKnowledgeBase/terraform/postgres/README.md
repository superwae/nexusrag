# Azure PostgreSQL Flexible Server - Cheapest Option

This Terraform configuration deploys an Azure Database for PostgreSQL Flexible Server with the most cost-effective configuration.

## Cost Breakdown

- **SKU**: Burstable B1ms (1 vCore, 2GB RAM)
- **Storage**: 32GB (minimum)
- **Estimated Cost**: ~$12-15/month
- **Backup**: 7 days retention (included)
- **High Availability**: Disabled (to reduce cost)

## Prerequisites

1. Azure CLI installed and authenticated
2. Terraform installed
3. Existing Azure resource group

## Deployment Steps

### 1. Initialize Terraform

```bash
cd terraform/postgres
terraform init
```

### 2. Review the Plan

```bash
terraform plan
```

### 3. Apply the Configuration

```bash
terraform apply
```

### 4. Get Connection String

After deployment, retrieve the connection string:

```bash
terraform output -raw connection_string
```

Or get the password separately:

```bash
terraform output -raw admin_password
```

## Configuration Variables

You can customize the deployment by creating a `terraform.tfvars` file:

```hcl
resource_group_name    = "general_rg"
environment            = "dev"
postgres_server_name   = "rag-postgres-server"
postgres_admin_username = "ragadmin"
database_name          = "rag_auth_db"
```

## Security Notes

- The firewall is currently configured to allow all IPs for development
- For production, restrict firewall rules to specific IPs or Azure services only
- Store the password securely (Azure Key Vault recommended for production)

## Connecting to the Database

Use the connection string in your application:

```bash
postgresql://ragadmin:<password>@<server-fqdn>:5432/rag_auth_db?sslmode=require
```

Update your `.env` file:

```bash
POSTGRES_CONNECTION_STRING="postgresql://ragadmin:<password>@<server-fqdn>:5432/rag_auth_db?sslmode=require"
```

## Cost Optimization Tips

1. **Auto-pause** (if supported): Configure auto-pause during idle periods
2. **Reserved Capacity**: Save up to 60% with 1-3 year commitment
3. **Development Tier**: Consider stopping the server when not in use

## Cleanup

To destroy all resources:

```bash
terraform destroy
```
