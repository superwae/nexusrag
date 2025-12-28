// API Service Layer
// To change the API URL, update the API_BASE_URL constant below

import { API_CONFIG } from "@/config/api";
import { trackApiRequest, identifyUser, resetUser } from "@/utils/posthog";
import type {
  AuthUser,
  LoginRequest,
  LoginResponse,
  RegisterRequest,
  RegisterResponse,
  RefreshTokenRequest,
  RefreshTokenResponse,
  ForgotPasswordRequest,
  ForgotPasswordResponse,
  ResetPasswordRequest,
  ResetPasswordResponse,
  ChangePasswordRequest,
  ChangePasswordResponse,
  CreateInvitationResponse,
  InvitationListResponse,
  UserListResponse,
  SystemConfigResponse,
  Conversation,
  Message,
} from "@/types";

// Types matching the Flask API
export interface QueryRequest {
  question: string;
}

export interface QueryResponse {
  question: string;
  answer: string;
  sources: Array<{
    file: string;
    type: string;
    similarity: string;
  }>;
}

// Streaming API Types
export interface StreamingSource {
  file: string;
  similarity: string;
  type: string;
}

export type StreamingEvent =
  | { status: "checking_templates"; message: string }
  | { status: "processing"; message: string }
  | { status: "searching"; message: string }
  | { status: "sources"; sources: StreamingSource[] }
  | { status: "generating"; message: string }
  | { status: "streaming"; chunk: string }
  | { status: "complete"; full_answer: string; isHtml?: boolean; isTemplate?: boolean; templateName?: string }
  | { status: "conversation_created"; conversation_id: string }
  | { status: "conversation_reused"; conversation_id: string }
  | { status: "error"; error: string };

export interface StreamingCallbacks {
  onCheckingTemplates?: (message: string) => void;
  onProcessing?: (message: string) => void;
  onSearching?: (message: string) => void;
  onSources?: (sources: StreamingSource[]) => void;
  onGenerating?: (message: string) => void;
  onChunk?: (chunk: string) => void;
  onComplete?: (fullAnswer: string, isHtml?: boolean, isTemplate?: boolean, templateName?: string) => void;
  onConversationCreated?: (conversationId: string) => void;
  onConversationReused?: (conversationId: string) => void;
  onError?: (error: string) => void;
}

export interface UploadResponse {
  message: string;
  total_files: number;
  total_chunks: number;
  processed_files: Array<{
    name: string;
    chunks: number;
  }>;
}

export interface DatabaseStatus {
  current_database: string;
  index_name: string;
  stats: {
    total_vector_count: number;
    dimension: number;
    index_fullness?: number;
  };
  available_databases: string[];
}

export interface SwitchDatabaseRequest {
  database: "pinecone" | "qdrant" | "azure";
}

export interface SwitchDatabaseResponse {
  message: string;
  previous_database: string;
  current_database: string;
  stats: {
    total_vector_count: number;
    dimension: number;
  };
  note: string;
}

export interface HealthResponse {
  status: string;
}

// Conversation API Types
export interface ConversationsListResponse {
  conversations: Conversation[];
  pagination: {
    page: number;
    per_page: number;
    total: number;
    total_pages: number;
  };
}

export interface CreateConversationRequest {
  title?: string;
}

export interface CreateConversationResponse {
  conversation?: Conversation; // Optional: backend might wrap it or return directly
  message?: string;
  // Backend can also return conversation fields directly
  id?: string;
  title?: string | null;
  created_at?: string;
  updated_at?: string;
  message_count?: number;
  [key: string]: any; // Allow other conversation fields
}

export interface ConversationMessagesResponse {
  messages: Message[];
  conversation: Conversation;
}

class APIService {
  private baseURL: string;
  private accessToken: string | null = null;
  private refreshToken: string | null = null;
  private isRefreshing = false;
  private refreshSubscribers: ((token: string) => void)[] = [];

  constructor() {
    // Easy to change: Update this line to point to your API server
    this.baseURL = API_CONFIG.BASE_URL;

    // Load tokens from localStorage on initialization (client-side only)
    if (typeof window !== "undefined") {
      this.accessToken = localStorage.getItem("access_token");
      this.refreshToken = localStorage.getItem("refresh_token");
    }
  }

  // Token management
  setTokens(accessToken: string, refreshToken?: string): void {
    this.accessToken = accessToken;
    if (refreshToken) {
      this.refreshToken = refreshToken;
    }

    if (typeof window !== "undefined") {
      localStorage.setItem("access_token", accessToken);
      if (refreshToken) {
        localStorage.setItem("refresh_token", refreshToken);
      }
    }
  }

  clearTokens(): void {
    this.accessToken = null;
    this.refreshToken = null;

    if (typeof window !== "undefined") {
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      localStorage.removeItem("user");
    }
  }

  getAccessToken(): string | null {
    return this.accessToken;
  }

  // Subscribe to token refresh
  private onAccessTokenRefreshed(token: string): void {
    this.refreshSubscribers.forEach((callback) => callback(token));
    this.refreshSubscribers = [];
  }

  private addRefreshSubscriber(callback: (token: string) => void): void {
    this.refreshSubscribers.push(callback);
  }

  // Refresh access token
  async refreshAccessToken(): Promise<boolean> {
    if (!this.refreshToken) {
      return false;
    }

    if (this.isRefreshing) {
      // Wait for the ongoing refresh to complete
      return new Promise((resolve) => {
        this.addRefreshSubscriber((token: string) => {
          resolve(!!token);
        });
      });
    }

    this.isRefreshing = true;

    try {
      const response = await fetch(
        `${this.baseURL}${API_CONFIG.ENDPOINTS.AUTH_REFRESH}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: this.refreshToken }),
        }
      );

      if (response.ok) {
        const data: RefreshTokenResponse = await response.json();
        this.setTokens(data.access_token);
        this.onAccessTokenRefreshed(data.access_token);
        this.isRefreshing = false;
        return true;
      }

      this.isRefreshing = false;
      this.clearTokens();
      return false;
    } catch (error) {
      console.error("Token refresh failed:", error);
      this.isRefreshing = false;
      this.clearTokens();
      return false;
    }
  }

  // Interceptor: Handle 401 errors and token refresh
  private async handleUnauthorizedAndRetry(
    url: string,
    options: RequestInit,
    isAuthEndpoint: boolean = false
  ): Promise<Response> {
    let response = await fetch(url, options);

    // If we get 401 and it's not an auth endpoint, try to refresh
    if (response.status === 401 && this.refreshToken && !isAuthEndpoint) {
      const refreshed = await this.refreshAccessToken();

      if (refreshed) {
        // Update the Authorization header with new token
        const headers = new Headers(options.headers);
        headers.set("Authorization", `Bearer ${this.accessToken}`);

        // Retry the original request
        response = await fetch(url, {
          ...options,
          headers,
        });
      } else {
        // Refresh failed, clear tokens and redirect to login
        this.clearTokens();
        if (typeof window !== "undefined") {
          window.location.href = "/auth/login";
        }
        throw new Error("Session expired. Please login again.");
      }
    }

    return response;
  }

  // Generic fetch wrapper with error handling and auth
  private async fetch<T>(endpoint: string, options?: RequestInit): Promise<T> {
    const url = `${this.baseURL}${endpoint}`;
    const method = options?.method || "GET";
    const startTime = Date.now();

    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(options?.headers as Record<string, string>),
    };

    // Add Authorization header if token exists
    if (this.accessToken) {
      headers["Authorization"] = `Bearer ${this.accessToken}`;
    }

    try {
      // Only skip token refresh for auth endpoints that don't require authentication
      const noRefreshEndpoints = [
        "/auth/login",
        "/auth/register",
        "/auth/refresh",
        "/auth/forgot-password",
        "/auth/reset-password",
        "/auth/verify-invitation",
      ];
      const isAuthEndpoint = noRefreshEndpoints.some((path) =>
        endpoint.includes(path)
      );

      // Use interceptor to handle 401 and token refresh
      const response = await this.handleUnauthorizedAndRetry(
        url,
        { ...options, headers },
        isAuthEndpoint
      );

      const duration = Date.now() - startTime;

      if (!response.ok) {
        const error = await response.json().catch(() => ({
          error: `HTTP ${response.status}: ${response.statusText}`,
        }));
        const errorMessage = error.error || error.message || "Request failed";
        
        // Track API error
        trackApiRequest(endpoint, method, "error", duration, errorMessage);
        
        throw new Error(errorMessage);
      }

      // Track successful API request
      trackApiRequest(endpoint, method, "success", duration);

      return await response.json();
    } catch (error) {
      const duration = Date.now() - startTime;
      
      if (error instanceof Error) {
        // Track API error if not already tracked
        if (!error.message.includes("Request failed")) {
          trackApiRequest(endpoint, method, "error", duration, error.message);
        }
        throw error;
      }
      trackApiRequest(endpoint, method, "error", duration, "An unexpected error occurred");
      throw new Error("An unexpected error occurred");
    }
  }

  // Generic helpers for arbitrary endpoints (admin tools, etc.)
  async get<T>(endpoint: string): Promise<T> {
    return this.fetch<T>(endpoint, { method: "GET" });
  }

  async post<T>(endpoint: string, data?: any): Promise<T> {
    return this.fetch<T>(endpoint, {
      method: "POST",
      body: data !== undefined ? JSON.stringify(data) : undefined,
    });
  }

  async put<T>(endpoint: string, data?: any): Promise<T> {
    return this.fetch<T>(endpoint, {
      method: "PUT",
      body: data !== undefined ? JSON.stringify(data) : undefined,
    });
  }

  async patch<T>(endpoint: string, data?: any): Promise<T> {
    return this.fetch<T>(endpoint, {
      method: "PATCH",
      body: data !== undefined ? JSON.stringify(data) : undefined,
    });
  }

  async delete<T>(endpoint: string, data?: any): Promise<T> {
    return this.fetch<T>(endpoint, {
      method: "DELETE",
      body: data !== undefined ? JSON.stringify(data) : undefined,
    });
  }

  // Query documents with RAG
  async query(question: string, conversationId?: string): Promise<QueryResponse> {
    return this.fetch<QueryResponse>(API_CONFIG.ENDPOINTS.QUERY, {
      method: "POST",
      body: JSON.stringify({
        question,
        conversation_id: conversationId
      }),
    });
  }

  // Query documents with streaming response (SSE)
  async queryStream(
    question: string,
    callbacks: StreamingCallbacks,
    conversationId?: string
  ): Promise<void> {
    const url = `${this.baseURL}${API_CONFIG.ENDPOINTS.QUERY_STREAM}`;

    const headers: HeadersInit = {
      "Content-Type": "application/json",
    };

    // Add Authorization header if token exists
    if (this.accessToken) {
      headers["Authorization"] = `Bearer ${this.accessToken}`;
    }

    try {
      // Use interceptor to handle 401 and token refresh
      const response = await this.handleUnauthorizedAndRetry(
        url,
        {
          method: "POST",
          headers,
          body: JSON.stringify({
            question,
            conversation_id: conversationId
          }),
        },
        false // Not an auth endpoint
      );

      if (!response.ok) {
        const error = await response.json().catch(() => ({
          error: `HTTP ${response.status}: ${response.statusText}`,
        }));
        throw new Error(error.error || error.message || "Request failed");
      }

      // Check if response is SSE
      const contentType = response.headers.get("content-type");
      if (!contentType?.includes("text/event-stream")) {
        throw new Error("Expected SSE stream but got: " + contentType);
      }

      const reader = response.body?.getReader();
      const decoder = new TextDecoder();

      if (!reader) {
        throw new Error("Failed to get response reader");
      }

      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();

        if (done) {
          break;
        }

        // Decode the chunk and add to buffer
        buffer += decoder.decode(value, { stream: true });

        // Process complete messages in the buffer
        const lines = buffer.split("\n");
        buffer = lines.pop() || ""; // Keep incomplete line in buffer

        for (const line of lines) {
          if (line.trim() === "" || line.startsWith(":")) {
            // Skip empty lines and comments
            continue;
          }

          if (line.startsWith("data: ")) {
            const data = line.slice(6); // Remove "data: " prefix

            try {
              const event: StreamingEvent = JSON.parse(data);

              // Handle different event types
              switch (event.status) {
                case "checking_templates":
                  callbacks.onCheckingTemplates?.(event.message);
                  break;
                case "processing":
                  callbacks.onProcessing?.(event.message);
                  break;
                case "searching":
                  callbacks.onSearching?.(event.message);
                  break;
                case "sources":
                  callbacks.onSources?.(event.sources);
                  break;
                case "generating":
                  callbacks.onGenerating?.(event.message);
                  break;
                case "streaming":
                  callbacks.onChunk?.(event.chunk);
                  break;
                case "complete":
                  callbacks.onComplete?.(event.full_answer, event.isHtml, event.isTemplate, event.templateName);
                  break;
                case "conversation_created":
                  callbacks.onConversationCreated?.(event.conversation_id);
                  break;
                case "conversation_reused":
                  callbacks.onConversationReused?.(event.conversation_id);
                  break;
                case "error":
                  callbacks.onError?.(event.error);
                  break;
              }
            } catch (parseError) {
              console.error("Failed to parse SSE data:", data, parseError);
            }
          }
        }
      }
    } catch (error) {
      if (error instanceof Error) {
        callbacks.onError?.(error.message);
        throw error;
      }
      const errorMessage = "An unexpected error occurred";
      callbacks.onError?.(errorMessage);
      throw new Error(errorMessage);
    }
  }

  // Upload files
  async uploadFiles(files: File[]): Promise<UploadResponse> {
    const formData = new FormData();
    files.forEach((file) => {
      formData.append("files", file);
    });

    const url = `${this.baseURL}${API_CONFIG.ENDPOINTS.UPLOAD}`;

    const headers: HeadersInit = {};

    // Add Authorization header if token exists
    if (this.accessToken) {
      headers["Authorization"] = `Bearer ${this.accessToken}`;
    }

    try {
      // Use interceptor to handle 401 and token refresh
      const response = await this.handleUnauthorizedAndRetry(
        url,
        {
          method: "POST",
          headers,
          body: formData,
          // Don't set Content-Type header - browser will set it with boundary
        },
        false // Not an auth endpoint
      );

      if (!response.ok) {
        const error = await response.json().catch(() => ({
          error: `HTTP ${response.status}: ${response.statusText}`,
        }));
        throw new Error(error.error || "Upload failed");
      }

      return await response.json();
    } catch (error) {
      if (error instanceof Error) {
        throw error;
      }
      throw new Error("Upload failed");
    }
  }

  // Get database status
  async getDatabaseStatus(): Promise<DatabaseStatus> {
    return this.fetch<DatabaseStatus>(API_CONFIG.ENDPOINTS.DATABASE_STATUS, {
      method: "GET",
    });
  }

  // Switch database
  async switchDatabase(
    database: SwitchDatabaseRequest["database"]
  ): Promise<SwitchDatabaseResponse> {
    return this.fetch<SwitchDatabaseResponse>(
      API_CONFIG.ENDPOINTS.SWITCH_DATABASE,
      {
        method: "POST",
        body: JSON.stringify({ database }),
      }
    );
  }

  // Clear index (delete chunks) for a database/index
  async clearIndex(
    database: string,
    confirmation_text: string
  ): Promise<{ deleted: number; message?: string }> {
    return this.fetch<{ deleted: number; message?: string }>(
      API_CONFIG.ENDPOINTS.CLEAR_INDEX,
      {
        method: "POST",
        body: JSON.stringify({ database, confirmation_text }),
      }
    );
  }

  // Reingest Notion content (trigger backend to clear/reingest Notion data)
  async reingestNotion(): Promise<{
    success: boolean;
    deleted: number;
    reingested: number;
    message?: string;
  }> {
    return this.fetch<{
      success: boolean;
      deleted: number;
      reingested: number;
      message?: string;
    }>(API_CONFIG.ENDPOINTS.NOTION_REINGEST, {
      method: "POST",
    });
  }

  // Health check
  async healthCheck(): Promise<HealthResponse> {
    return this.fetch<HealthResponse>(API_CONFIG.ENDPOINTS.HEALTH, {
      method: "GET",
    });
  }

  // Convert HTML to PDF
  async convertToPdf(htmlContent: string, templateName: string): Promise<Blob> {
    const url = `${this.baseURL}/convert-to-pdf`;

    const headers: HeadersInit = {
      "Content-Type": "application/json",
    };

    // Add Authorization header if token exists
    if (this.accessToken) {
      headers["Authorization"] = `Bearer ${this.accessToken}`;
    }

    try {
      const response = await this.handleUnauthorizedAndRetry(
        url,
        {
          method: "POST",
          headers,
          body: JSON.stringify({
            html_content: htmlContent,
            template_name: templateName
          }),
        },
        false
      );

      if (!response.ok) {
        const error = await response.json().catch(() => ({
          error: `HTTP ${response.status}: ${response.statusText}`,
        }));
        throw new Error(error.error || "PDF conversion failed");
      }

      // Return blob for download
      return await response.blob();
    } catch (error) {
      if (error instanceof Error) {
        throw error;
      }
      throw new Error("PDF conversion failed");
    }
  }

  // ==================== Authentication Methods ====================

  // Register a new user with invitation token
  async register(
    invitationToken: string,
    username: string,
    password: string
  ): Promise<{ success: boolean; user?: AuthUser; error?: string }> {
    try {
      const response = await fetch(
        `${this.baseURL}${API_CONFIG.ENDPOINTS.AUTH_REGISTER}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            invitation_token: invitationToken,
            username,
            password,
          }),
        }
      );

      const data = await response.json();

      if (response.ok) {
        const result = data as RegisterResponse;
        this.setTokens(result.access_token, result.refresh_token);

        // Store user info
        if (typeof window !== "undefined") {
          localStorage.setItem("user", JSON.stringify(result.user));
        }

        // Identify user in PostHog
        if (result.user) {
          identifyUser(result.user.username, {
            email: result.user.email,
            role: result.user.role,
            user_id: result.user.id,
          });
        }

        return { success: true, user: result.user };
      } else {
        return { success: false, error: data.error || "Registration failed" };
      }
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : "Registration failed",
      };
    }
  }

  // Login user
  async login(
    username: string,
    password: string
  ): Promise<{ success: boolean; user?: AuthUser; error?: string }> {
    try {
      const response = await fetch(
        `${this.baseURL}${API_CONFIG.ENDPOINTS.AUTH_LOGIN}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username, password }),
        }
      );

      const data = await response.json();

      if (response.ok) {
        const result = data as LoginResponse;
        this.setTokens(result.access_token, result.refresh_token);

        // Store user info
        if (typeof window !== "undefined") {
          localStorage.setItem("user", JSON.stringify(result.user));
        }

        // Identify user in PostHog
        if (result.user) {
          identifyUser(result.user.username, {
            email: result.user.email,
            role: result.user.role,
            user_id: result.user.id,
          });
        }

        return { success: true, user: result.user };
      } else {
        return { success: false, error: data.error || "Login failed" };
      }
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : "Login failed",
      };
    }
  }

  // Get current user info
  async getCurrentUser(): Promise<AuthUser | null> {
    try {
      const data = await this.fetch<{ user: AuthUser }>(
        API_CONFIG.ENDPOINTS.AUTH_ME,
        {
          method: "GET",
        }
      );
      return data.user;
    } catch (error) {
      console.error("Failed to get current user:", error);
      return null;
    }
  }

  // Logout user
  logout(): void {
    // Reset user in PostHog
    resetUser();
    this.clearTokens();
  }

  // Forgot password
  async forgotPassword(
    email: string
  ): Promise<{ success: boolean; message?: string; error?: string }> {
    try {
      const response = await fetch(
        `${this.baseURL}${API_CONFIG.ENDPOINTS.AUTH_FORGOT_PASSWORD}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email }),
        }
      );

      const data = await response.json();

      if (response.ok) {
        return { success: true, message: data.message };
      } else {
        return { success: false, error: data.error || "Request failed" };
      }
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : "Request failed",
      };
    }
  }

  // Reset password with token
  async resetPassword(
    token: string,
    newPassword: string
  ): Promise<{ success: boolean; message?: string; error?: string }> {
    try {
      const response = await fetch(
        `${this.baseURL}${API_CONFIG.ENDPOINTS.AUTH_RESET_PASSWORD}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token, new_password: newPassword }),
        }
      );

      const data = await response.json();

      if (response.ok) {
        return { success: true, message: data.message };
      } else {
        return { success: false, error: data.error || "Reset failed" };
      }
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : "Reset failed",
      };
    }
  }

  // Change password (requires authentication)
  async changePassword(
    currentPassword: string,
    newPassword: string
  ): Promise<{ success: boolean; message?: string; error?: string }> {
    try {
      const data = await this.fetch<ChangePasswordResponse>(
        API_CONFIG.ENDPOINTS.AUTH_CHANGE_PASSWORD,
        {
          method: "POST",
          body: JSON.stringify({
            current_password: currentPassword,
            new_password: newPassword,
          }),
        }
      );
      return { success: true, message: data.message };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error ? error.message : "Password change failed",
      };
    }
  }

  // ==================== Invitation Methods ====================

  // Verify invitation token
  async verifyInvitation(invitationToken: string): Promise<{
    success: boolean;
    email?: string;
    expiresAt?: string;
    error?: string;
  }> {
    try {
      const response = await fetch(`${this.baseURL}/auth/verify-invitation`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ invitation_token: invitationToken }),
      });

      const data = await response.json();

      if (response.ok && data.valid) {
        return {
          success: true,
          email: data.email,
          expiresAt: data.expires_at,
        };
      } else {
        return {
          success: false,
          error: data.error || "Invalid or expired invitation",
        };
      }
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : "Verification failed",
      };
    }
  }

  // Create invitation (admin only)
  async createInvitation(
    email: string,
    expiryDays?: number
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const response = await this.fetch<CreateInvitationResponse>(
        "/auth/admin/invite",
        {
          method: "POST",
          body: JSON.stringify({
            email,
            expiry_days: expiryDays,
          }),
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to create invitation",
      };
    }
  }

  // List invitations (admin only)
  async listInvitations(
    page: number = 1,
    perPage: number = 20,
    status?: string
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const params = new URLSearchParams({
        page: page.toString(),
        per_page: perPage.toString(),
      });
      if (status) params.append("status", status);

      const response = await this.fetch<InvitationListResponse>(
        `/auth/admin/invitations?${params}`,
        {
          method: "GET",
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error ? error.message : "Failed to list invitations",
      };
    }
  }

  // Cancel invitation (admin only)
  async cancelInvitation(
    invitationId: number
  ): Promise<{ success: boolean; message?: string; error?: string }> {
    try {
      const response = await this.fetch<{ message: string }>(
        `/auth/admin/invitations/${invitationId}/cancel`,
        {
          method: "POST",
        }
      );
      return { success: true, message: response.message };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to cancel invitation",
      };
    }
  }

  // Cleanup expired invitations (admin only)
  async cleanupInvitations(): Promise<{
    success: boolean;
    message?: string;
    error?: string;
  }> {
    try {
      const response = await this.fetch<{ message: string; deleted: number }>(
        "/auth/admin/invitations/cleanup",
        {
          method: "POST",
        }
      );
      return { success: true, message: response.message };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to cleanup invitations",
      };
    }
  }

  // ==================== User Management Methods ====================

  // List users (admin only)
  async listUsers(
    page: number = 1,
    perPage: number = 20,
    search?: string,
    role?: string,
    isActive?: boolean
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const params = new URLSearchParams({
        page: page.toString(),
        per_page: perPage.toString(),
      });
      if (search) params.append("search", search);
      if (role) params.append("role", role);
      if (isActive !== undefined)
        params.append("is_active", isActive.toString());

      const response = await this.fetch<UserListResponse>(
        `/auth/users?${params}`,
        {
          method: "GET",
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : "Failed to list users",
      };
    }
  }

  // Update user status (admin only)
  async updateUserStatus(
    userId: number,
    isActive: boolean
  ): Promise<{ success: boolean; user?: AuthUser; error?: string }> {
    try {
      const response = await this.fetch<{ message: string; user: AuthUser }>(
        `/auth/admin/users/${userId}/status`,
        {
          method: "PUT",
          body: JSON.stringify({ is_active: isActive }),
        }
      );
      return { success: true, user: response.user };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to update user status",
      };
    }
  }

  // Delete user (admin only)
  async deleteUser(
    userId: number
  ): Promise<{ success: boolean; message?: string; error?: string }> {
    try {
      const response = await this.fetch<{ message: string }>(
        `/auth/admin/users/${userId}`,
        {
          method: "DELETE",
        }
      );
      return { success: true, message: response.message };
    } catch (error) {
      return {
        success: false,
        error: error instanceof Error ? error.message : "Failed to delete user",
      };
    }
  }

  // ==================== Query Logs Methods ====================

  // Get query logs with filters and pagination (admin only)
  async getQueryLogs(params: {
    page?: number;
    per_page?: number;
    user_id?: number;
    question_type?: string;
    search?: string;
    sort_by?: string;
    sort_order?: "asc" | "desc";
    start_date?: string;
    end_date?: string;
  }): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const queryParams = new URLSearchParams();

      if (params.page) queryParams.append("page", params.page.toString());
      if (params.per_page)
        queryParams.append("per_page", params.per_page.toString());
      if (params.user_id)
        queryParams.append("user_id", params.user_id.toString());
      if (params.question_type)
        queryParams.append("question_type", params.question_type);
      if (params.search) queryParams.append("search", params.search);
      if (params.sort_by) queryParams.append("sort_by", params.sort_by);
      if (params.sort_order)
        queryParams.append("sort_order", params.sort_order);
      if (params.start_date)
        queryParams.append("start_date", params.start_date);
      if (params.end_date) queryParams.append("end_date", params.end_date);

      const response = await this.fetch(
        `${API_CONFIG.ENDPOINTS.LOGS_QUERIES}?${queryParams}`,
        {
          method: "GET",
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error ? error.message : "Failed to fetch query logs",
      };
    }
  }

  // Get single query log detail (admin only)
  async getQueryLogDetail(
    logId: number
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const response = await this.fetch(
        `${API_CONFIG.ENDPOINTS.LOGS_QUERY_DETAIL}/${logId}`,
        {
          method: "GET",
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to fetch query log detail",
      };
    }
  }

  // Get query logs statistics (admin only)
  async getQueryLogsStats(): Promise<{
    success: boolean;
    data?: any;
    error?: string;
  }> {
    try {
      const response = await this.fetch(API_CONFIG.ENDPOINTS.LOGS_STATS, {
        method: "GET",
      });
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to fetch query logs stats",
      };
    }
  }

  // ==================== Admin Configuration Methods ====================

  // Get system configuration (admin only)
  async getSystemConfiguration(): Promise<{
    success: boolean;
    data?: SystemConfigResponse;
    error?: string;
  }> {
    try {
      const response = await this.fetch<SystemConfigResponse>(
        API_CONFIG.ENDPOINTS.ADMIN_CONFIG,
        {
          method: "GET",
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to fetch system configuration",
      };
    }
  }

  // ==================== Template Management Methods ====================

  // Create a new template
  async createTemplate(
    templateName: string,
    file: File,
    description?: string,
    version?: string
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const formData = new FormData();
      formData.append("template_name", templateName);
      formData.append("file", file);
      if (description) formData.append("description", description);
      if (version) formData.append("version", version);

      const url = `${this.baseURL}/api/templates`;
      const headers: HeadersInit = {};

      if (this.accessToken) {
        headers["Authorization"] = `Bearer ${this.accessToken}`;
      }

      const response = await this.handleUnauthorizedAndRetry(
        url,
        {
          method: "POST",
          headers,
          body: formData,
        },
        false
      );

      if (!response.ok) {
        const error = await response.json().catch(() => ({
          error: `HTTP ${response.status}: ${response.statusText}`,
        }));
        throw new Error(error.error || "Template creation failed");
      }

      return { success: true, data: await response.json() };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to create template",
      };
    }
  }

  // List all templates with pagination
  async listTemplates(
    skip: number = 0,
    limit: number = 100
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const params = new URLSearchParams({
        skip: skip.toString(),
        limit: limit.toString(),
      });

      const response = await this.fetch(
        `/api/templates?${params}`,
        {
          method: "GET",
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error ? error.message : "Failed to list templates",
      };
    }
  }

  // Get template by ID
  async getTemplateById(
    templateId: number
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const response = await this.fetch(
        `/api/templates/${templateId}`,
        {
          method: "GET",
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error ? error.message : "Failed to get template",
      };
    }
  }

  // Get template by name
  async getTemplateByName(
    templateName: string
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const encodedName = encodeURIComponent(templateName);
      const response = await this.fetch(
        `/api/templates/by-name/${encodedName}`,
        {
          method: "GET",
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error ? error.message : "Failed to get template",
      };
    }
  }

  // Update template metadata (without file)
  async updateTemplateMetadata(
    templateId: number,
    updates: {
      template_name?: string;
      description?: string;
      version?: string;
    }
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const response = await this.fetch(
        `/api/templates/${templateId}`,
        {
          method: "PUT",
          body: JSON.stringify(updates),
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to update template",
      };
    }
  }

  // Update template with file
  async updateTemplateWithFile(
    templateId: number,
    templateName?: string,
    file?: File,
    description?: string,
    version?: string
  ): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const formData = new FormData();
      if (templateName) formData.append("template_name", templateName);
      if (file) formData.append("file", file);
      if (description) formData.append("description", description);
      if (version) formData.append("version", version);

      const url = `${this.baseURL}/api/templates/${templateId}`;
      const headers: HeadersInit = {};

      if (this.accessToken) {
        headers["Authorization"] = `Bearer ${this.accessToken}`;
      }

      const response = await this.handleUnauthorizedAndRetry(
        url,
        {
          method: "PUT",
          headers,
          body: formData,
        },
        false
      );

      if (!response.ok) {
        const error = await response.json().catch(() => ({
          error: `HTTP ${response.status}: ${response.statusText}`,
        }));
        throw new Error(error.error || "Template update failed");
      }

      return { success: true, data: await response.json() };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to update template",
      };
    }
  }

  // Delete template
  async deleteTemplate(
    templateId: number
  ): Promise<{ success: boolean; message?: string; error?: string }> {
    try {
      const response = await this.fetch<{ message: string }>(
        `/api/templates/${templateId}`,
        {
          method: "DELETE",
        }
      );
      return { success: true, message: response.message };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to delete template",
      };
    }
  }

  // Get template content
  async getTemplateContent(
    templateId: number
  ): Promise<{ success: boolean; data?: string; error?: string }> {
    try {
      const url = `${this.baseURL}/api/templates/${templateId}/content`;
      const headers: HeadersInit = {};

      if (this.accessToken) {
        headers["Authorization"] = `Bearer ${this.accessToken}`;
      }

      const response = await this.handleUnauthorizedAndRetry(
        url,
        {
          method: "GET",
          headers,
        },
        false
      );

      if (!response.ok) {
        const error = await response.json().catch(() => ({
          error: `HTTP ${response.status}: ${response.statusText}`,
        }));
        throw new Error(error.error || "Failed to get template content");
      }

      const jsonData = await response.json();
      // Extract the content field from the JSON response
      const content = jsonData.content || "";
      return { success: true, data: content };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to get template content",
      };
    }
  }

  // Import templates from Notion
  async importFromNotion(): Promise<{ success: boolean; data?: any; error?: string }> {
    try {
      const response = await this.fetch(
        `/api/templates/import-from-notion`,
        {
          method: "POST",
        }
      );
      return { success: true, data: response };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to import templates from Notion",
      };
    }
  }

  // ==================== CONVERSATION MANAGEMENT ====================

  // Get user's conversations with pagination
  async getConversations(
    page: number = 1,
    perPage: number = 20
  ): Promise<ConversationsListResponse> {
    return this.fetch<ConversationsListResponse>(
      `${API_CONFIG.ENDPOINTS.CONVERSATIONS}?page=${page}&per_page=${perPage}`
    );
  }

  // Create a new conversation
  async createConversation(
    title?: string
  ): Promise<CreateConversationResponse> {
    return this.fetch<CreateConversationResponse>(
      API_CONFIG.ENDPOINTS.CONVERSATIONS,
      {
        method: "POST",
        body: JSON.stringify({ title }),
      }
    );
  }

  // Get messages in a specific conversation
  async getConversationMessages(
    conversationId: string
  ): Promise<ConversationMessagesResponse> {
    const endpoint = API_CONFIG.ENDPOINTS.CONVERSATION_MESSAGES.replace(
      ":id",
      conversationId
    );
    return this.fetch<ConversationMessagesResponse>(endpoint);
  }

  // Delete a conversation
  async deleteConversation(
    conversationId: string
  ): Promise<{ success: boolean; message?: string; error?: string }> {
    try {
      const endpoint = API_CONFIG.ENDPOINTS.CONVERSATION_DELETE.replace(
        ":id",
        conversationId
      );
      const response = await this.fetch<{ message: string }>(endpoint, {
        method: "DELETE",
      });
      return { success: true, message: response.message };
    } catch (error) {
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to delete conversation",
      };
    }
  }

  // Update conversation title
  async updateConversation(
    conversationId: string,
    title: string
  ): Promise<{ success: boolean; conversation?: Conversation; error?: string }> {
    try {
      const endpoint = API_CONFIG.ENDPOINTS.CONVERSATION_UPDATE.replace(
        ":id",
        conversationId
      );
      console.log(`🔄 Updating conversation at endpoint: ${endpoint}`);

      const response = await this.fetch<{ conversation: Conversation }>(
        endpoint,
        {
          method: "PUT",
          body: JSON.stringify({ title }),
        }
      );

      console.log("✅ Update response:", response);

      // Handle both wrapped and direct response formats
      const conversation = response.conversation || response;

      return { success: true, conversation: conversation as Conversation };
    } catch (error) {
      console.error("❌ Update conversation error:", error);
      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : "Failed to update conversation",
      };
    }
  }
}

// Export singleton instance
export const apiService = new APIService();

// Export for testing/mocking
export default APIService;
