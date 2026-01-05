// API Configuration
// You can change the API_BASE_URL in .env.local file

export const API_CONFIG = {
  BASE_URL: process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:5000",
  ENDPOINTS: {
    // Auth endpoints
    AUTH_REGISTER: "/auth/register",
    AUTH_LOGIN: "/auth/login",
    AUTH_REFRESH: "/auth/refresh",
    AUTH_ME: "/auth/me",
    AUTH_FORGOT_PASSWORD: "/auth/forgot-password",
    AUTH_RESET_PASSWORD: "/auth/reset-password",
    AUTH_CHANGE_PASSWORD: "/auth/change-password",

    // Existing endpoints
    QUERY: "/query",
    QUERY_STREAM: "/query-stream",
    UPLOAD: "/upload",
    HEALTH: "/health",
    DATABASE_STATUS: "/database/status",
    SWITCH_DATABASE: "/switch-database",
    CLEAR_INDEX: "/database/clear-index",
    NOTION_REINGEST: "/notion-reingest",

    // Query Logs endpoints
    LOGS_QUERIES: "/logs/queries",
    LOGS_QUERY_DETAIL: "/logs/queries",
    LOGS_STATS: "/logs/stats",

    // Admin endpoints
    ADMIN_CONFIG: "/admin/config",

    // Conversation endpoints
    CONVERSATIONS: "/conversations",
    CONVERSATION_MESSAGES: "/conversations/:id/messages",
    CONVERSATION_DELETE: "/conversations/:id",
    CONVERSATION_UPDATE: "/conversations/:id", // PUT endpoint for updating conversation

    // WhatsApp config endpoint
    WHATSAPP_CONFIG: "/api/whatsapp/config",
  },
  TIMEOUT: 60000, // 60 seconds
};

export const SUPPORTED_DATABASES = ["pinecone", "qdrant", "azure"] as const;
export type DatabaseType = (typeof SUPPORTED_DATABASES)[number];

export const SUPPORTED_FILE_TYPES = [
  ".pdf",
  ".docx",
  ".doc",
  ".txt",
  ".json",
  ".csv",
  ".sql",
] as const;

export const FILE_TYPE_LABELS: Record<string, string> = {
  ".pdf": "PDF Documents",
  ".docx": "Word Documents",
  ".doc": "Word Documents",
  ".txt": "Text Files",
  ".json": "JSON Files",
  ".csv": "CSV Files",
  ".sql": "SQL Scripts",
};
