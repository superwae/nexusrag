# Azure DevOps CI/CD Pipeline Setup Guide

This guide explains how to set up automatic deployment when you push changes to the `master` or `main` branch.

## 📋 Prerequisites

- Azure DevOps account with access to your project
- Azure subscription (already set up: Microsoft Azure Sponsorship)
- Repository connected to Azure DevOps

## 🚀 Setup Steps

### 1. Create Azure DevOps Project

1. Go to https://dev.azure.com
2. Create a new project or use existing one
3. Navigate to **Repos** → Connect your Git repository

### 2. Create Service Connections

Navigate to **Project Settings** → **Service Connections**

#### A. Azure Service Connection
1. Click **New service connection**
2. Select **Azure Resource Manager**
3. Choose **Service principal (automatic)**
4. Select your subscription: **Microsoft Azure Sponsorship**
5. Name it: `Azure-Service-Connection`
6. Grant access to all pipelines

#### B. Azure Container Registry Connection
1. Click **New service connection**
2. Select **Docker Registry**
3. Choose **Azure Container Registry**
4. Select your registry: `youmnaragacr`
5. Name it: `youmna-acr-connection`
6. Grant access to all pipelines

### 3. Create Variable Groups

Navigate to **Pipelines** → **Library** → **+ Variable group**

#### Create: `rag-app-secrets`
Add the following variables (mark as secret 🔒):

| Variable Name | Value | Secret |
|---------------|-------|--------|
| `OPENAI_API_KEY` | Your OpenAI API key | ✅ |
| `NOTION_API_KEY` | Your Notion API key | ✅ |
| `QDRANT_URL` | http://youmna-qdrant.uaenorth.azurecontainer.io:6333 | ❌ |
| `RESOURCE_GROUP_NAME` | rag-app-rg | ❌ |
| `AKS_CLUSTER_NAME` | youmna-rag-aks | ❌ |
| `KEY_VAULT_NAME` | youmna-rag-kv | ❌ |
| `TF_STATE_RG` | tfstate-rg | ❌ |
| `TF_STATE_SA` | tfstateyoumna | ❌ |
| `TF_STATE_CONTAINER` | tfstate | ❌ |

**Note**: Terraform state storage is optional. If not using remote state, the pipeline will use local state.

### 4. Create Pipeline

1. Go to **Pipelines** → **New pipeline**
2. Select your repository source
3. Choose **Existing Azure Pipelines YAML file**
4. Select the file: `/deployment/ci/azure-pipelines.yml`
5. Click **Run**

### 5. Configure Pipeline Permissions

1. When the pipeline first runs, it may ask for permissions to access:
   - Service connections
   - Variable groups
   - Azure resources
2. Approve all permissions

## 🔄 How Automatic Deployment Works

Once set up, the pipeline will automatically trigger when you:

```bash
# Make changes
git add .
git commit -m "Your commit message"
git push origin master  # or main
```

### Pipeline Stages

The pipeline runs 4 stages automatically:

1. **Build** (5-10 min)
   - Builds Docker image for AMD64
   - Pushes to Azure Container Registry
   - Tags with build ID and `latest`

2. **Deploy_Infrastructure** (2-5 min, only on master/main)
   - Runs Terraform to provision/update Azure resources
   - Creates or updates: AKS, ACR, Key Vault, Storage

3. **Deploy_Application** (3-5 min)
   - Gets AKS credentials
   - Creates/updates Kubernetes secrets from Key Vault
   - Deploys application using Helm
   - Applies rolling update to pods

4. **Smoke_Test** (30 sec)
   - Tests `/health` endpoint
   - Verifies deployment is successful

**Total Time**: ~10-20 minutes per deployment

## 🎯 Branch Strategy

### Automatic Deployment:
- `master` → Full deployment (Infrastructure + Application)
- `main` → Full deployment (Infrastructure + Application)
- `develop` → Application deployment only (no infrastructure changes)

### No Deployment:
- Other branches (create PR to merge)

## 🔍 Monitoring Deployments

### View Pipeline Runs
1. Go to **Pipelines** → Select your pipeline
2. See all runs with status
3. Click on a run to see detailed logs

### Check Deployment Status
```bash
# Current deployment
kubectl get pods -n rag-app

# Service external IP
kubectl get svc -n rag-app

# Recent deployments
kubectl rollout history deployment/rag-app -n rag-app

# Application logs
kubectl logs -n rag-app -l app.kubernetes.io/name=rag-app --tail=100
```

## 🛡️ Security Best Practices

1. **Never commit secrets** to git
   - All secrets are in Azure Key Vault
   - Pipeline variables are encrypted

2. **Use separate environments**
   - Production: `rag-app` namespace
   - Development: Create separate namespace

3. **Review PRs** before merging to master/main
   - PRs don't trigger deployment
   - Only merged commits deploy

## 🐛 Troubleshooting

### Pipeline Fails at Build Stage
- Check Docker build logs
- Verify Dockerfile syntax
- Ensure requirements.txt is valid

### Pipeline Fails at Infrastructure Stage
- Check Azure permissions
- Verify service connection is valid
- Check Terraform state access

### Pipeline Fails at Deployment Stage
- Check AKS cluster is running
- Verify secrets are in Key Vault
- Check Helm chart syntax

### Deployment Succeeds but Pods Crash
- Check pod logs: `kubectl logs -n rag-app <pod-name>`
- Verify secrets are correct in Key Vault
- Check resource limits are sufficient

## 📞 Support

If you need help:
1. Check pipeline logs in Azure DevOps
2. Check pod logs: `kubectl logs -n rag-app -l app.kubernetes.io/name=rag-app`
3. Check deployment events: `kubectl describe deployment rag-app -n rag-app`

## 🔗 Useful Links

- **Application**: http://40.120.125.248
- **Health Check**: http://40.120.125.248/health
- **Azure Portal**: https://portal.azure.com
- **Azure DevOps**: https://dev.azure.com
- **AKS Dashboard**: `az aks browse --resource-group rag-app-rg --name youmna-rag-aks`

## ✅ Quick Test

After setup, test the pipeline:

```bash
# Make a small change
echo "# Test deployment" >> README.md

# Commit and push
git add README.md
git commit -m "Test: trigger CI/CD pipeline"
git push origin master

# Watch the pipeline in Azure DevOps
# Should complete in ~10-20 minutes
# Check deployment: kubectl get pods -n rag-app
```

---

**Next Steps**: Push your code changes and watch the magic happen! 🎉
