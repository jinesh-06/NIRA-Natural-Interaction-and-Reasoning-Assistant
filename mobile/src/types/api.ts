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
