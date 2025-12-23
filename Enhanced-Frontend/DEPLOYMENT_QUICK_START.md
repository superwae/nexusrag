# Quick Start - Azure Static Web App Deployment

## ✅ Pipeline Ready!

The pipeline is **configured to deploy to Azure Static Web Apps**.

---

## 🚀 Deploy Now (3 Steps)

### Step 1: Commit Changes
```bash
cd /Users/macbook/Documents/Youmna/Youmna-project-gpt-p1/Enhanced-Frontend

git add .
git commit -m "Deploy streaming UI to Azure Static Web Apps"
git push origin main
```

### Step 2: Monitor Pipeline
**Azure DevOps:**
https://dev.azure.com/[your-org]/[your-project]/_build

**Watch for:**
- ✅ Build Frontend (3-5 min)
- ✅ Deploy Frontend (2-3 min)
- ✅ Integration Tests (1 min)

### Step 3: Test Deployment
**Frontend URL:**
```
https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net
```

**Send test query:**
"How do I book a flight for a client?"

---

## 📋 What Changed

| Before | After |
|--------|-------|
| Azure Storage | **Azure Static Web Apps** |
| Manual blob upload | **Automated SWA deployment** |
| Manual CDN purge | **Automatic invalidation** |

---

## 🔑 Key Info

**Static Web App:**
- Name: `youmnagpt`
- Resource Group: `rag-app-rg`
- Subscription: `99e79509-b688-4a9d-bfd5-0c8d17177f4c`

**Backend API:**
- URL: `https://rag-app.orangefield-7fcf7876.uaenorth.azurecontainerapps.io`

**Build Output:**
- Source: `YoumnaCore/out/` (Next.js static export)
- Backend URL injected: `NEXT_PUBLIC_API_BASE_URL`

---

## ✅ Success Checklist

After pipeline runs:
- [ ] Build stage completes
- [ ] Deploy stage completes
- [ ] Integration tests pass
- [ ] Frontend URL loads
- [ ] Streaming steps work
- [ ] Backend connection works
- [ ] No console errors

---

## 🐛 If Pipeline Fails

### Check 1: Service Connection
**Location:** Azure DevOps → Project Settings → Service connections

**Name must be:** `Azure-Service-Connection`

**Permissions needed:**
- Static Web Apps Contributor
- Reader on resource group

### Check 2: Static Web App Exists
```bash
az staticwebapp show \
  --name youmnagpt \
  --resource-group rag-app-rg
```

### Check 3: Build Output
```bash
cd YoumnaCore
npm run build
ls -la out/
# Should see index.html
```

---

## 📊 Pipeline Stages

```
1. Build Frontend (3-5 min)
   ├─ Install Node.js 20.x
   ├─ Install dependencies
   ├─ Build Next.js
   └─ Publish artifacts

2. Deploy Frontend (2-3 min)
   ├─ Get deployment token
   ├─ Deploy to Static Web Apps
   └─ Health check

3. Integration Tests (1 min)
   ├─ Test frontend
   ├─ Test backend
   └─ Show summary

Total: ~6-9 minutes
```

---

## 🎯 Expected Result

**After successful deployment:**

✅ **Frontend deployed:**
```
https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net
```

✅ **Features working:**
- Streaming steps UI
- ChatGPT-like interface
- Source transparency
- Real-time streaming
- Dark mode
- Mobile responsive

✅ **Connected to backend:**
```
https://rag-app.orangefield-7fcf7876.uaenorth.azurecontainerapps.io
```

---

## 📖 Documentation

| File | Purpose |
|------|---------|
| `DEPLOYMENT_QUICK_START.md` | This file - Quick reference |
| `AZURE_STATIC_WEB_APP_DEPLOYMENT.md` | Complete deployment guide |
| `azure-pipelines.yml` | Pipeline configuration |

---

## 🚀 Ready to Deploy?

```bash
# 1. Commit and push
git add .
git commit -m "Deploy to Azure Static Web Apps"
git push origin main

# 2. Monitor in Azure DevOps
# 3. Test at https://youmnagpt-dufbaghdfng4g8au.z01.azurefd.net
```

**Everything is configured!** Just push to deploy! 🎉
