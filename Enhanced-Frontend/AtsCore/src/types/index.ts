// Core Types for LYNXAI AI Dashboard

// API Status Types
export type ApiStatus = "connecting" | "online" | "offline";

// Authentication Types
export interface AuthUser {
  id: number;
  username: string;
  email: string;
  role: "admin" | "user";
  is_active: boolean;
  created_at?: string;
  last_login?: string;
}

export interface LoginRequest {
  username: string; // Can be username or email
  password: string;
}

export interface LoginResponse {
  message: string;
  user: AuthUser;
  access_token: string;
  refresh_token: string;
}

export interface RegisterRequest {
  invitation_token: string;
  username: string;
  password: string;
}

export interface RegisterResponse {
  message: string;
  user: AuthUser;
  access_token: string;
  refresh_token: string;
}

// Invitation Types
export interface Invitation {
  id: number;
  email: string;
  token: string;
  status: "pending" | "accepted" | "expired" | "cancelled";
  created_at: string;
  expires_at: string;
  accepted_at?: string;
  created_by?: number;
}

export interface VerifyInvitationRequest {
  invitation_token: string;
}

export interface VerifyInvitationResponse {
  valid: boolean;
  email: string;
  expires_at: string;
  error?: string;
}

export interface CreateInvitationRequest {
  email: string;
  expiry_days?: number;
}

export interface CreateInvitationResponse {
  message: string;
  invitation_id: number;
  invitation_token: string;
  invitation_url: string;
  expires_at: string;
}

export interface InvitationListResponse {
  invitations: Invitation[];
  pagination: {
    page: number;
    per_page: number;
    total: number;
    total_pages: number;
  };
}

export interface UserListResponse {
  users: AuthUser[];
  pagination: {
    page: number;
    per_page: number;
    total: number;
    total_pages: number;
  };
}

export interface RefreshTokenRequest {
  refresh_token: string;
}

export interface RefreshTokenResponse {
  access_token: string;
  message: string;
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface ForgotPasswordResponse {
  message: string;
}

export interface ResetPasswordRequest {
  token: string;
  new_password: string;
}

export interface ResetPasswordResponse {
  message: string;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface ChangePasswordResponse {
  message: string;
}

export interface AuthContextType {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (
    username: string,
    password: string
  ) => Promise<{ success: boolean; error?: string }>;
  register: (
    invitationToken: string,
    username: string,
    password: string
  ) => Promise<{ success: boolean; error?: string }>;
  logout: () => void;
  refreshAccessToken: () => Promise<boolean>;
}

export interface User {
  id: string;
  name: string;
  email: string;
  avatar?: string;
  role: "admin" | "user" | "viewer";
  createdAt: string;
  lastActive: string;
}

export interface Conversation {
  id: string; // Backend uses 'id' not 'conversation_id'
  conversation_id?: string; // Keep for backward compatibility
  title: string | null;
  created_at: string;
  updated_at: string; // Backend uses 'updated_at' not 'last_updated'
  last_updated?: string; // Keep for backward compatibility
  message_count: number;
  metadata?: Record<string, any>;
  summary?: string;
  user_id?: number;
  is_active?: boolean;
  archived_at?: string | null;
  last_message_at?: string | null;
}

export interface Message {
  message_id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  created_at?: string; // Backend uses this field for message creation time
  is_html?: boolean; // Flag to indicate if content is HTML (snake_case from backend)
  isHtml?: boolean; // Flag to indicate if content is HTML (camelCase from backend)
  metadata?: {
    sources?: number;
    confidence?: number;
    processing_time?: number;
    [key: string]: any;
  };
}

export interface Document {
  doc_id: string;
  doc_uid: string;
  source: string;
  chunk_count: number;
  version?: string;
  indexed_at?: string;
  metadata?: Record<string, any>;
}

export interface QueryResult {
  answer: string;
  sources: Array<{
    source: string;
    content_preview?: string;
    score?: number;
  }>;
  query_type: string;
  confidence: number;
  processing_time: number;
  total_chunks_retrieved: number;
  relevant_chunks_used: number;
  conversation_id?: string;
  metadata?: Record<string, any>;
}

export interface SystemStats {
  indexing_stats: {
    vector_count: number;
    index_dimension: number;
    total_documents: number;
    last_indexed: string;
  };
  query_stats: {
    total_vectors: number;
    queries_today: number;
    avg_response_time: number;
    success_rate: number;
  };
  system_health: {
    api_status: "healthy" | "degraded" | "error";
    database_status: "connected" | "disconnected" | "error";
    memory_usage: string;
    uptime: string;
  };
}

export interface ChatState {
  messages: Message[];
  isLoading: boolean;
  currentConversationId: string | null;
  isConnected: boolean;
  error: string | null;
}

export interface DashboardState {
  stats: SystemStats | null;
  documents: Document[];
  conversations: Conversation[];
  isLoading: boolean;
  error: string | null;
}

export interface NotificationState {
  notifications: Notification[];
}

export interface Notification {
  id: string;
  type: "success" | "error" | "warning" | "info";
  title: string;
  message: string;
  timestamp: string;
  read: boolean;
  duration?: number;
}

export interface WebSocketMessage {
  type: string;
  data: any;
  timestamp: string;
}

export interface FileUpload {
  file: File;
  progress: number;
  status: "pending" | "uploading" | "completed" | "error";
  error?: string;
  result?: any;
}

export interface ConversationSummary {
  conversation_id: string;
  summary_text: string;
  message_count: number;
  created_at: string;
  last_updated: string;
  original_token_count?: number;
  summary_token_count?: number;
  token_reduction_percentage?: number;
}

export interface SearchFilters {
  query: string;
  dateRange?: {
    start: Date;
    end: Date;
  };
  documentTypes?: string[];
  conversationTypes?: string[];
  sortBy: "date" | "relevance" | "title";
  sortOrder: "asc" | "desc";
}

export interface APIResponse<T = any> {
  success: boolean;
  data?: T;
  error?: string;
  message?: string;
}

export interface PaginatedResponse<T = any> {
  data: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export interface ChartData {
  labels: string[];
  datasets: Array<{
    label: string;
    data: number[];
    backgroundColor?: string | string[];
    borderColor?: string | string[];
    borderWidth?: number;
  }>;
}

export interface AnalyticsData {
  queriesPerDay: ChartData;
  responseTimeTrend: ChartData;
  documentUsage: ChartData;
  conversationActivity: ChartData;
  systemPerformance: {
    cpu: number;
    memory: number;
    disk: number;
    network: number;
  };
}

export interface Settings {
  theme: "light" | "dark" | "system";
  language: string;
  notifications: {
    enabled: boolean;
    sound: boolean;
    desktop: boolean;
    email: boolean;
  };
  chat: {
    autoSave: boolean;
    showTimestamps: boolean;
    showSources: boolean;
    maxHistory: number;
  };
  dashboard: {
    refreshInterval: number;
    showAdvancedMetrics: boolean;
    compactMode: boolean;
  };
}

export interface Integration {
  id: string;
  name: string;
  type: "slack" | "notion" | "google" | "microsoft" | "custom";
  status: "connected" | "disconnected" | "error";
  config: Record<string, any>;
  lastSync: string;
  syncStatus: "success" | "error" | "pending";
}

export interface Workflow {
  id: string;
  name: string;
  description: string;
  status: "active" | "inactive" | "error";
  triggers: string[];
  steps: WorkflowStep[];
  createdAt: string;
  updatedAt: string;
  lastRun?: string;
  runCount: number;
}

export interface WorkflowStep {
  id: string;
  type: string;
  name: string;
  config: Record<string, any>;
  status: "pending" | "running" | "completed" | "error";
  result?: any;
  error?: string;
  duration?: number;
}

export interface Agent {
  id: string;
  name: string;
  description: string;
  type: "general" | "specialized" | "custom";
  capabilities: string[];
  status: "active" | "inactive" | "training";
  model: string;
  parameters: Record<string, any>;
  performance: {
    accuracy: number;
    responseTime: number;
    userSatisfaction: number;
  };
  createdAt: string;
  updatedAt: string;
}

// Form Types
export interface LoginForm {
  email: string;
  password: string;
  remember: boolean;
}

export interface RegisterForm {
  name: string;
  email: string;
  password: string;
  confirmPassword: string;
  agreeToTerms: boolean;
}

export interface QueryForm {
  question: string;
  useAdvancedFeatures: boolean;
  includeSources: boolean;
  conversationId?: string;
}

export interface DocumentForm {
  title: string;
  content: string;
  source: string;
  tags: string[];
  metadata: Record<string, any>;
}

export interface ConversationForm {
  title: string;
  metadata: Record<string, any>;
}

// Component Props Types
export interface BaseComponentProps {
  className?: string;
  children?: React.ReactNode;
}

export interface ButtonProps extends BaseComponentProps {
  variant?:
    | "default"
    | "destructive"
    | "outline"
    | "secondary"
    | "ghost"
    | "link";
  size?: "default" | "sm" | "lg" | "icon";
  disabled?: boolean;
  loading?: boolean;
  onClick?: () => void;
}

export interface InputProps extends BaseComponentProps {
  type?: string;
  placeholder?: string;
  value?: string;
  onChange?: (value: string) => void;
  disabled?: boolean;
  error?: string;
  label?: string;
  required?: boolean;
}

export interface ModalProps extends BaseComponentProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
  description?: string;
}

export interface CardProps extends BaseComponentProps {
  title?: string;
  description?: string;
  actions?: React.ReactNode;
}

// Hook Types
export interface UseWebSocketOptions {
  url: string;
  reconnect?: boolean;
  reconnectInterval?: number;
  onMessage?: (message: WebSocketMessage) => void;
  onConnect?: () => void;
  onDisconnect?: () => void;
  onError?: (error: Event) => void;
}

export interface UseApiOptions {
  baseUrl?: string;
  timeout?: number;
  retries?: number;
  onError?: (error: Error) => void;
}

export interface UsePaginationOptions {
  pageSize?: number;
  initialPage?: number;
}

export interface UseSearchOptions {
  debounceMs?: number;
  minLength?: number;
  onSearch?: (query: string) => void;
}

// Event Types
export interface ChatEvent {
  type: "message" | "typing" | "stop_typing" | "user_join" | "user_leave";
  data: any;
  timestamp: string;
}

export interface DocumentEvent {
  type: "upload" | "process" | "index" | "delete" | "error";
  document: Document;
  timestamp: string;
}

export interface SystemEvent {
  type: "stats_update" | "health_check" | "error" | "maintenance";
  data: any;
  timestamp: string;
}

// Query Logs Types
export interface QueryLogChunk {
  text: string;
  source: string;
  score: number;
}

export interface QueryLogSource {
  file: string;
  similarity: string;
  type: string;
}

export interface QueryLogTiming {
  classification_ms: number;
  retrieval_ms: number;
  llm_response_ms: number;
  total_ms: number;
}

export interface QueryLog {
  id: number;
  user_id: number;
  user: {
    id: number;
    username: string;
    email: string;
  };
  question: string;
  answer: string;
  question_type:
    | "template"
    | "rag_question"
    | "reasoning_agent"
    | "specific"
    | "general"; // specific/general are legacy types
  is_template_response: boolean;
  template_name: string | null;
  chunks_used: QueryLogChunk[] | null;
  sources: QueryLogSource[] | null;
  top_k: number;
  timing: QueryLogTiming;
  llm_provider: string;
  model_used: string;
  classification_llm_provider?: string; // NEW: Classification LLM provider
  classification_llm_model?: string; // NEW: Classification LLM model
  vector_db_used: string;
  error_message: string | null;
  ip_address: string;
  user_agent: string;
  created_at: string;
}

export interface QueryLogFilters {
  user_id: number | null;
  question_type: string;
  search: string;
  start_date: string | null;
  end_date: string | null;
}

export interface QueryLogSorting {
  sort_by: string;
  sort_order: "asc" | "desc";
}

export interface QueryLogPagination {
  page: number;
  per_page: number;
  total_count: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface QueryLogsResponse {
  logs: QueryLog[];
  pagination: QueryLogPagination;
  filters: QueryLogFilters;
  sorting: QueryLogSorting;
}

export interface QueryLogsStats {
  total_queries: number;
  response_types: {
    template: number;
    rag: number;
    reasoning: number;
  };
  question_types: {
    specific: number;
    general: number;
    template: number;
    reasoning_agent: number;
  };
  average_timings: {
    classification_ms: number;
    retrieval_ms: number;
    llm_response_ms: number;
    total_ms: number;
  };
}

// System Configuration Types
export interface SystemEnvironment {
  python_version: string;
  flask_debug: boolean;
  current_working_directory: string;
  environment_variables_count: number;
}

export interface DatabaseConfig {
  current_database: string;
  database_configs: {
    pinecone?: {
      api_key: string;
      index_name: string;
      environment: string;
    };
    qdrant?: {
      url: string;
      api_key: string;
      collection_name: string;
    };
    azure?: {
      endpoint: string;
      api_key: string;
      index_name: string;
    };
  };
}

export interface LLMProviderConfig {
  openai?: {
    api_key: string;
    model: string;
    temperature: number;
    max_tokens: number;
  };
  gemini?: {
    api_key: string;
    model: string;
    default_provider: boolean;
  };
}

export interface EmailServiceConfig {
  is_configured: boolean;
  from_email: string;
  from_name: string;
  frontend_url: string;
  api_key: string;
}

export interface AzureStorageConfig {
  storage_account: string;
  connection_string: string;
  container_name: string;
}

export interface ApplicationSettings {
  flask_host: string;
  flask_port: number;
  cors_origins: string[];
  debug_mode: boolean;
}

export interface RAGSettings {
  embedding_model: string;
  chunk_size: number;
  chunk_overlap: number;
  top_k: number;
  index_name: string;
}

export interface SecurityConfig {
  encryption_note?: string;
  admin_secret_configured?: boolean;
}

export interface SystemConfiguration {
  timestamp: number;
  environment?: SystemEnvironment;
  database?: DatabaseConfig;
  llm_providers?: LLMProviderConfig;
  email_service?: EmailServiceConfig;
  azure_storage?: AzureStorageConfig;
  application_settings?: ApplicationSettings;
  rag_settings?: RAGSettings;
  security?: SecurityConfig;
  environment_variables?: Record<string, string>;
}

export interface SystemConfigResponse {
  status: string;
  message: string;
  config: SystemConfiguration;
  note: string;
}

// Template Types
export interface Template {
  id: number;
  template_name: string;
  file_name: string;
  blob_url: string;
  description: string | null;
  version: string;
  file_size: number;
  content_type: string;
  created_at: string;
  updated_at: string;
  created_by: number;
}

export interface CreateTemplateRequest {
  template_name: string;
  file: File;
  description?: string;
  version?: string;
}

export interface UpdateTemplateRequest {
  template_name?: string;
  file?: File;
  description?: string;
  version?: string;
}

export interface TemplateListResponse {
  templates: Template[];
  total: number;
  skip: number;
  limit: number;
}

export interface TemplateResponse {
  template: Template;
  message?: string;
}
