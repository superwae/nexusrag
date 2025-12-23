# Azure Static Web App Deployment Guide

## ✅ Pipeline Updated

The Azure DevOps pipeline has been **updated to deploy to Azure Static Web Apps** instead of Azure Storage.

---

## 🔄 What Changed

### Before (Azure Storage)
```yaml
- Deploy to Azure Storage Static Website ($web container)
- Upload files with az storage blob upload-batch
- Purge CDN cache manually
```

### After (Azure Static Web Apps)
```yaml
- Deploy to Azure Static Web Apps
- Use AzureStaticWebApp@0 task
- Automatic CDN invalidation
- Better integration and performance
```

---

## 📋 Azure Static Web App Details

| Property | Value |
|----------|-------|
| **Name** | `youmnagpt` |
| **Resource Group** | `rag-app-rg` |
| **Subscription ID** | `99e79509-b688-4a9d-bfd5-0c8d17177f4c` |
| **URL** | https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net |
| **Portal Link** | [View in Azure Portal](https://portal.azure.com/#@Newsoft477.onmicrosoft.com/resource/subscriptions/99e79509-b688-4a9d-bfd5-0c8d17177f4c/resourcegroups/rag-app-rg/providers/Microsoft.Web/staticSites/youmnagpt/staticsite) |

---

## 🚀 Deployment Flow

### Stage 1: Build Frontend
```
1. Checkout code
2. Install Node.js 20.x
3. Cache node_modules
4. Install dependencies (npm ci)
5. Build Next.js (npm run build)
   - Sets NEXT_PUBLIC_API_BASE_URL
   - Creates static export in 'out' folder
6. Publish artifacts
```

### Stage 2: Deploy to Static Web Apps
```
1. Download build artifacts
2. Get deployment token from Azure
   - Uses: az staticwebapp secrets list
   - Retrieves API key
3. Deploy using AzureStaticWebApp@0 task
   - Uploads 'out' folder contents
   - Automatically invalidates CDN
4. Verify deployment
5. Health check (30s wait + curl test)
```

### Stage 3: Integration Tests
```
1. Test frontend availability (curl)
2. Test backend connectivity
3. Display deployment summary
```

---

## 🔑 Key Pipeline Variables

```yaml
variables:
  # Service Connection (must be configured in Azure DevOps)
  azureSubscription: "Azure-Service-Connection"

  # Subscription
  azureSubscriptionId: "99e79509-b688-4a9d-bfd5-0c8d17177f4c"

  # Backend
  backendUrl: "https://rag-app.orangefield-7fcf7876.uaenorth.azurecontainerapps.io"

  # Static Web App
  staticWebAppName: "youmnagpt"
  staticWebAppResourceGroup: "rag-app-rg"
  staticWebAppUrl: "https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net"

  # Build
  frontendPath: "$(Build.SourcesDirectory)/YoumnaCore"
```

---

## 📦 Pipeline Tasks

### 1. AzureCLI@2 - Get Deployment Token
```yaml
- task: AzureCLI@2
  displayName: "Get Static Web App Deployment Token"
  inputs:
    azureSubscription: $(azureSubscription)
    scriptType: "bash"
    scriptLocation: "inlineScript"
    addSpnToEnvironment: true
    inlineScript: |
      # Get deployment token
      DEPLOYMENT_TOKEN=$(az staticwebapp secrets list \
        --name $(staticWebAppName) \
        --resource-group $(staticWebAppResourceGroup) \
        --query "properties.apiKey" -o tsv)

      # Set as secret variable
      echo "##vso[task.setvariable variable=DEPLOYMENT_TOKEN;issecret=true]$DEPLOYMENT_TOKEN"
```

### 2. AzureStaticWebApp@0 - Deploy
```yaml
- task: AzureStaticWebApp@0
  displayName: "Deploy to Azure Static Web Apps"
  inputs:
    azure_static_web_apps_api_token: $(DEPLOYMENT_TOKEN)
    app_location: "$(Pipeline.Workspace)/frontend-build"
    skip_app_build: true  # Already built in previous stage
    output_location: ""   # Root of app_location
```

---

## ⚙️ Prerequisites

### 1. Azure Service Connection
You need an **Azure Service Connection** in Azure DevOps:

**Name:** `Azure-Service-Connection`

**To create:**
1. Go to Azure DevOps → Project Settings → Service connections
2. Click "New service connection"
3. Select "Azure Resource Manager"
4. Authentication method: "Service principal (automatic)"
5. Scope: Subscription
6. Subscription: `99e79509-b688-4a9d-bfd5-0c8d17177f4c`
7. Resource group: `rag-app-rg`
8. Service connection name: `Azure-Service-Connection`
9. Grant access permission to all pipelines: ✅

### 2. Azure Static Web App
Already exists:
- Name: `youmnagpt`
- Resource Group: `rag-app-rg`
- SKU: Free or Standard

### 3. Pipeline Permissions
The service principal needs these permissions:
- **Static Web Apps Contributor** role on the Static Web App resource
- **Reader** role on the resource group

---

## 🧪 Testing the Pipeline

### Method 1: Push to Main Branch
```bash
git add .
git commit -m "Update streaming UI"
git push origin main
```

**Result:** Pipeline triggers automatically

### Method 2: Manual Trigger
1. Go to Azure DevOps
2. Navigate to Pipelines
3. Select your pipeline
4. Click "Run pipeline"
5. Select branch: `main`
6. Click "Run"

### Method 3: Pull Request
```bash
git checkout -b feature/my-feature
git add .
git commit -m "Add new feature"
git push origin feature/my-feature
```

**Result:** PR validation pipeline runs (but doesn't deploy)

---

## 📊 Pipeline Stages

```
┌─────────────────────────┐
│   Build Frontend        │
│   ├─ Checkout code      │
│   ├─ Install Node.js    │
│   ├─ Cache dependencies │
│   ├─ npm ci             │
│   ├─ npm run build      │
│   └─ Publish artifacts  │
└─────────────────────────┘
            ↓
┌─────────────────────────┐
│   Deploy Frontend       │
│   ├─ Download artifacts │
│   ├─ Get deploy token   │
│   ├─ Deploy to SWA      │
│   ├─ Verify deployment  │
│   └─ Health check       │
└─────────────────────────┘
            ↓
┌─────────────────────────┐
│   Integration Tests     │
│   ├─ Test frontend      │
│   ├─ Test backend       │
│   └─ Show summary       │
└─────────────────────────┘
```

**Total time:** ~5-10 minutes

---

## 🔍 Monitoring Deployment

### View Pipeline Run
```
https://dev.azure.com/[organization]/[project]/_build
```

### Check Logs
1. Click on pipeline run
2. Click on each stage
3. Click on each task
4. View detailed logs

### Common Log Messages

**Success:**
```
✅ Deployment token retrieved successfully
✅ Frontend Deployment Complete!
✅ Frontend is accessible (HTTP 200)
```

**Warnings (Normal):**
```
⚠️ Frontend returned HTTP 404
   This might be normal if deployment is still propagating
```

---

## 🐛 Troubleshooting

### Issue 1: "Failed to retrieve deployment token"
**Solution:**
1. Check service connection has correct permissions
2. Verify Static Web App exists
3. Check resource group name is correct

**Fix:**
```bash
# Grant permissions manually
az role assignment create \
  --assignee [service-principal-id] \
  --role "Static Web Apps Contributor" \
  --scope "/subscriptions/99e79509-b688-4a9d-bfd5-0c8d17177f4c/resourceGroups/rag-app-rg/providers/Microsoft.Web/staticSites/youmnagpt"
```

### Issue 2: "AzureStaticWebApp@0 task not found"
**Solution:**
Install the Azure Static Web Apps extension in Azure DevOps

**Steps:**
1. Go to Organization Settings
2. Click "Extensions"
3. Search for "Azure Static Web Apps"
4. Install

### Issue 3: "Frontend returned HTTP 404"
**Possible causes:**
- Deployment still propagating (wait 1-2 minutes)
- Build output incorrect
- App location wrong

**Check:**
```bash
# Verify build output
cd YoumnaCore
npm run build
ls -la out/

# Should see index.html and _next folder
```

### Issue 4: "Backend health check failed"
**Solution:**
This is a warning, not an error. Backend is deployed separately.

---

## 🎯 Expected Results

### After Successful Deployment:

**Frontend URL:**
```
https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net
```

**Features:**
- ✅ Next.js static site
- ✅ Streaming steps UI
- ✅ ChatGPT-like interface
- ✅ Connected to backend API
- ✅ Dark mode support
- ✅ Mobile responsive

**Performance:**
- ⚡ Fast CDN delivery
- ⚡ Automatic HTTPS
- ⚡ Global distribution
- ⚡ Cache optimization

---

## 📝 Commit and Push

To trigger the pipeline:

```bash
# Navigate to project
cd /Users/macbook/Documents/Youmna/Youmna-project-gpt-p1/Enhanced-Frontend

# Check status
git status

# Add changes
git add azure-pipelines.yml
git add YoumnaCore/

# Commit
git commit -m "Update pipeline to deploy to Azure Static Web Apps

- Changed from Azure Storage to Static Web Apps
- Added AzureStaticWebApp@0 task
- Updated deployment flow
- Added automatic token retrieval
- Improved health checks"

# Push to trigger pipeline
git push origin main
```

---

## 🔄 Deployment Verification

### 1. Check Pipeline Status
```
Azure DevOps → Pipelines → [Your Pipeline] → Latest Run
```

### 2. Wait for Completion
```
Build Frontend      → 3-5 minutes
Deploy Frontend     → 2-3 minutes
Integration Tests   → 1 minute

Total: ~6-9 minutes
```

### 3. Test Frontend
```bash
# Test URL
curl -I https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net

# Expected: HTTP 200
```

### 4. Test in Browser
```
https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net
```

**Verify:**
- ✅ Page loads
- ✅ UI displays correctly
- ✅ Streaming steps work
- ✅ Backend connection works
- ✅ No console errors

---

## 📊 Pipeline vs Manual Deployment

| Method | Time | Automated | Repeatable | Rollback |
|--------|------|-----------|------------|----------|
| **Pipeline** | 6-9 min | ✅ Yes | ✅ Yes | ✅ Yes |
| **Manual** | 15-30 min | ❌ No | ⚠️ Partial | ❌ No |

**Recommendation:** Always use the pipeline!

---

## 🎓 Summary

### What Was Done:
1. ✅ Updated `azure-pipelines.yml`
2. ✅ Changed from Azure Storage to Static Web Apps
3. ✅ Added automatic token retrieval
4. ✅ Configured proper deployment flow
5. ✅ Added health checks and verification

### What You Need to Do:
1. Ensure **Azure Service Connection** exists
2. Verify **permissions** are correct
3. **Commit and push** changes
4. **Monitor** pipeline run
5. **Test** deployed frontend

### Expected Result:
```
✅ Build succeeds
✅ Deployment succeeds
✅ Health checks pass
✅ Frontend accessible at:
   https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net
```

**The pipeline is ready to use!** 🚀

---

## 📞 Next Steps

1. **Commit changes:**
   ```bash
   git add azure-pipelines.yml
   git commit -m "Deploy to Azure Static Web Apps"
   git push origin main
   ```

2. **Monitor deployment:**
   - Watch Azure DevOps pipeline
   - Check each stage completes
   - Verify final URL works

3. **Test thoroughly:**
   - Send test queries
   - Verify streaming works
   - Check all features

**Everything is configured and ready to deploy!** 🎉
