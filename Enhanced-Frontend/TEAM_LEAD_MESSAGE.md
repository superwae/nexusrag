# Message for Team Lead - Pipeline Variables Setup

---

**Subject:** Azure DevOps Pipeline - Environment Variables Setup Required

Hi [Team Lead Name],

We need to set up 2 secret environment variables in the Azure DevOps pipeline for the frontend deployment.

## Required Actions:

### 1. Set Secret Variables in Azure DevOps

Go to: **Azure DevOps → Pipelines → [Your Pipeline] → Edit → Variables**

Add these **2 SECRET variables** (check ✅ "Keep this value secret"):

#### 🔒 `NEXT_PUBLIC_POSTHOG_API_KEY`
- **Type:** Secret
- **Value:** `[PostHog API Key]` (starts with `phc_...`)
- **Purpose:** PostHog analytics tracking

#### 🔒 `NEXT_PUBLIC_ADMIN_CONFIG_SECRET`
- **Type:** Secret  
- **Value:** `admin-config-secret-key-2025`
- **Purpose:** Admin config decryption key (must match backend)
- **⚠️ Important:** This must match the backend `ADMIN_CONFIG_SECRET` environment variable

---

## How Variables Work:

- **Direct in Pipeline YAML:** Non-secret values like `backendUrl` are already in the code (line 31)
- **Pipeline Variables (Secrets):** Sensitive values like API keys must be set in Azure DevOps UI and marked as "Keep this value secret"
- **Pipeline Variables (Regular):** Optional non-sensitive values can also be set in UI if you want to override defaults

---

## Quick Reference:

**Backend:** `ADMIN_CONFIG_SECRET=admin-config-secret-key-2025` (already set in backend env)

**Frontend Pipeline Variables to Add:**
1. `NEXT_PUBLIC_POSTHOG_API_KEY` = `[Your PostHog Key]` (SECRET)
2. `NEXT_PUBLIC_ADMIN_CONFIG_SECRET` = `admin-config-secret-key-2025` (SECRET)

---

**Note:** The other PostHog variables (`NEXT_PUBLIC_POSTHOG_HOST` and `NEXT_PUBLIC_POSTHOG_APP_NAME`) have defaults and don't need to be set unless you want to override them.

Let me know if you need any clarification!

---

*For detailed documentation, see `PIPELINE_ENV_VARIABLES_SETUP.md`*

