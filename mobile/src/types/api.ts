/**
 * Backend API contracts matching the FastAPI response and error schemas.
 */

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  environment: string;
}

export type BackendAssistantStatus = 'active' | 'inactive';

export interface AssistantStatusResponse {
  is_active: boolean;
  status: BackendAssistantStatus;
  message: string;
  updated_at: string;
}

export type ChatMessageRole = 'system' | 'user' | 'assistant';

export interface ChatSessionCreateRequest {
  title?: string | null;
}

export interface ChatSessionResponse {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessageCreateRequest {
  content: string;
  model?: string | null;
}

export interface ChatMessageResponse {
  id: string;
  session_id: string;
  role: ChatMessageRole;
  content: string;
  created_at: string;
}

export interface ChatTurnResponse {
  session: ChatSessionResponse;
  user_message: ChatMessageResponse;
  assistant_message: ChatMessageResponse;
  provider: string;
  model: string;
  latency_ms: number | null;
}

export type MemoryCategory =
  | 'personal'
  | 'preference'
  | 'work'
  | 'location'
  | 'other';

export interface UserMemoryUpsertRequest {
  memory_key: string;
  memory_value: string;
  category?: MemoryCategory;
  source_session_id?: string | null;
}

export interface UserMemoryResponse {
  id: string;
  user_id: string;
  memory_key: string;
  memory_value: string;
  category: MemoryCategory;
  source_session_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApiErrorDetail {
  code: string;
  message: string;
  details?: unknown;
}

export interface ApiErrorEnvelope {
  error: ApiErrorDetail;
}

export class NiraApiError extends Error {
  readonly statusCode: number | null;
  readonly code: string;
  readonly details?: unknown;

  constructor(
    message: string,
    options?: {
      statusCode?: number | null;
      code?: string;
      details?: unknown;
    }
  ) {
    super(message);
    this.name = 'NiraApiError';
    this.statusCode = options?.statusCode ?? null;
    this.code = options?.code ?? 'NETWORK_ERROR';
    this.details = options?.details;
  }
}
