# Azure DevOps Pipeline Environment Variables Setup

## Overview
This document explains where environment variables are configured in the Azure DevOps pipeline and which ones need to be set as secrets.

## How Pipeline Variables Work

### 1. **Direct Variables in Pipeline YAML** (Non-Secret)
These are defined directly in `azure-pipelines.yml` under the `variables:` section (lines 23-42).

**Example:**
```yaml
variables:
  backendUrl: "https://api.youmnagpt.com"  # ✅ Public URL, safe to have in code
```

### 2. **Pipeline Variables in Azure DevOps** (Set in UI)
These are referenced in the pipeline YAML using `$(VARIABLE_NAME)` syntax but must be set in Azure DevOps UI.

**Location:** Azure DevOps → Pipelines → Library → Variable Groups (or Pipeline → Edit → Variables)

**Two Types:**
- **Regular Variables**: Non-sensitive values (can be visible in logs)
- **Secret Variables**: Sensitive values (masked in logs, marked with lock icon 🔒)

---

## Required Pipeline Variables

### 🔒 SECRET Variables (Must be marked as "Secret" in Azure DevOps)

These should be set in **Azure DevOps → Pipelines → Variables** (or Variable Groups) and marked as **"Keep this value secret"**:

#### 1. `NEXT_PUBLIC_POSTHOG_API_KEY`
- **Type:** Secret 🔒
- **Purpose:** PostHog analytics API key
- **Where to set:** Azure DevOps Pipeline Variables → Add → Check "Keep this value secret"
- **Value:** Your PostHog API key (starts with `phc_...`)
- **Used in:** `azure-pipelines.yml` line 119

#### 2. `NEXT_PUBLIC_ADMIN_CONFIG_SECRET`
- **Type:** Secret 🔒
- **Purpose:** Encryption key for admin config decryption (must match backend)
- **Where to set:** Azure DevOps Pipeline Variables → Add → Check "Keep this value secret"
- **Value:** `admin-config-secret-key-2025`
- **Used in:** `azure-pipelines.yml` line 124
- **⚠️ Important:** Must match backend `ADMIN_CONFIG_SECRET` environment variable

---

### ✅ Non-Secret Variables (Can be regular variables or in YAML)

These can be set as regular Pipeline Variables (not marked as secret) or added directly to the pipeline YAML:

#### 1. `NEXT_PUBLIC_POSTHOG_HOST`
- **Type:** Regular Variable
- **Purpose:** PostHog host URL
- **Default:** `https://app.posthog.com`
- **Where to set:** Azure DevOps Pipeline Variables (non-secret) OR in `azure-pipelines.yml`
- **Used in:** `azure-pipelines.yml` line 120

#### 2. `NEXT_PUBLIC_POSTHOG_APP_NAME`
- **Type:** Regular Variable
- **Purpose:** PostHog app name for tracking
- **Default:** `youmna-ai-frontend`
- **Where to set:** Azure DevOps Pipeline Variables (non-secret) OR in `azure-pipelines.yml`
- **Used in:** `azure-pipelines.yml` line 121

---

## How to Set Variables in Azure DevOps

### Option 1: Pipeline-Level Variables (Recommended for this project)
1. Go to **Azure DevOps** → Your Project
2. Navigate to **Pipelines** → **Pipelines**
3. Click on your pipeline (e.g., "frontend-*")
4. Click **Edit** (top right)
5. Click **Variables** (top menu)
6. Click **+ New variable**
7. Enter variable name and value
8. **For secrets:** Check ✅ **"Keep this value secret"**
9. Click **OK** and **Save**

### Option 2: Variable Groups (For multiple pipelines)
1. Go to **Pipelines** → **Library**
2. Click **+ Variable group**
3. Add variables and mark secrets appropriately
4. Reference the group in `azure-pipelines.yml`:
   ```yaml
   variables:
     - group: 'frontend-variables'
   ```

---

## Current Values Needed

### Backend Environment Variable:
```
ADMIN_CONFIG_SECRET=admin-config-secret-key-2025
```

### Frontend Pipeline Variables to Set:

#### 🔒 Secrets (Mark as "Keep this value secret"):
1. **`NEXT_PUBLIC_POSTHOG_API_KEY`**
   - Value: `[Your PostHog API Key]`
   - Example: `phc_4JYcH4MjGkswAUXbMbmqRYy5hZm0IqrteRt71g8U0JY` (replace with actual key)

2. **`NEXT_PUBLIC_ADMIN_CONFIG_SECRET`**
   - Value: `admin-config-secret-key-2025`
   - ⚠️ Must match backend `ADMIN_CONFIG_SECRET`

#### ✅ Regular Variables (Optional - have defaults):
3. **`NEXT_PUBLIC_POSTHOG_HOST`** (optional)
   - Value: `https://app.posthog.com`
   - Default is used if not set

4. **`NEXT_PUBLIC_POSTHOG_APP_NAME`** (optional)
   - Value: `youmna-ai-frontend`
   - Default is used if not set

---

## Summary for Team Lead

**Action Required:**
1. Set **2 SECRET variables** in Azure DevOps Pipeline Variables:
   - `NEXT_PUBLIC_POSTHOG_API_KEY` (PostHog API key)
   - `NEXT_PUBLIC_ADMIN_CONFIG_SECRET` = `admin-config-secret-key-2025`

**Optional:**
- `NEXT_PUBLIC_POSTHOG_HOST` and `NEXT_PUBLIC_POSTHOG_APP_NAME` have defaults and don't need to be set unless you want to override them.

**Important Notes:**
- The `NEXT_PUBLIC_ADMIN_CONFIG_SECRET` must match the backend `ADMIN_CONFIG_SECRET` environment variable
- All `NEXT_PUBLIC_*` variables are baked into the static build at build time (they become part of the JavaScript bundle)
- Secret variables are masked in pipeline logs (shown as `***`)

---

## Verification

After setting variables, the pipeline build step (lines 113-127 in `azure-pipelines.yml`) will:
1. Export the variables as environment variables
2. Use them during `npm run build`
3. Bake them into the Next.js static export

You can verify by checking the build logs - secret values will be masked, but you should see the variable names being used.

