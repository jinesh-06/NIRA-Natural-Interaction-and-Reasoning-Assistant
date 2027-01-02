import {
  CHAT_REQUEST_TIMEOUT_MS,
  DEFAULT_REQUEST_TIMEOUT_MS,
  getApiPrefix,
  getDefaultApiBaseUrl,
  normalizeApiPrefix,
  normalizeBaseUrl,
} from '../config/api';
import {
  ApiErrorEnvelope,
  AssistantStatusResponse,
  ChatMessageCreateRequest,
  ChatMessageResponse,
  ChatSessionCreateRequest,
  ChatSessionResponse,
  ChatTurnResponse,
  HealthResponse,
  MemoryCategory,
  NiraApiError,
  UserMemoryResponse,
  UserMemoryUpsertRequest,
} from '../types/api';

export interface ApiClientOptions {
  baseUrl?: string;
  apiPrefix?: string;
  timeoutMs?: number;
  signal?: AbortSignal;
  userId?: string;
}

export interface ListMemoriesParams {
  category?: MemoryCategory;
  limit?: number;
}

interface RequestOptions extends ApiClientOptions {
  body?: unknown;
}

export interface ListChatSessionsParams {
  limit?: number;
  offset?: number;
}

export interface GetChatMessagesParams {
  limit?: number;
}

function isErrorEnvelope(payload: unknown): payload is ApiErrorEnvelope {
  if (typeof payload !== 'object' || payload === null || !('error' in payload)) {
    return false;
  }
  const err = (payload as { error: unknown }).error;
  return (
    typeof err === 'object' &&
    err !== null &&
    'code' in err &&
    'message' in err
  );
}

async function requestJson<T>(
  path: string,
  method: 'GET' | 'POST' | 'DELETE',
  options: RequestOptions = {}
): Promise<T> {
  const baseUrl = normalizeBaseUrl(options.baseUrl ?? getDefaultApiBaseUrl());
  if (!baseUrl) {
    throw new NiraApiError('Backend URL cannot be empty.', {
      code: 'INVALID_URL',
    });
  }

  const timeoutMs = options.timeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS;
  const controller = new AbortController();
  let timedOut = false;

  const onExternalAbort = () => controller.abort();
  if (options.signal) {
    if (options.signal.aborted) {
      controller.abort();
    } else {
      options.signal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const hasBody = options.body !== undefined;
  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  if (hasBody) {
    headers['Content-Type'] = 'application/json';
  }
  if (options.userId && options.userId.trim().length > 0) {
    headers['X-NIRA-User-ID'] = options.userId.trim();
  }

  const url = `${baseUrl}${path}`;

  try {
    const response = await fetch(url, {
      method,
      headers,
      body: hasBody ? JSON.stringify(options.body) : undefined,
      signal: controller.signal,
    });

    const rawBody = await response.text();
    let parsedBody: unknown = null;
    if (rawBody.length > 0) {
      try {
        parsedBody = JSON.parse(rawBody);
      } catch {
        parsedBody = null;
      }
    }

    if (!response.ok) {
      if (isErrorEnvelope(parsedBody)) {
        throw new NiraApiError(parsedBody.error.message, {
          statusCode: response.status,
          code: parsedBody.error.code,
          details: parsedBody.error.details,
        });
      }
      throw new NiraApiError(
        `Request failed with status ${response.status}.`,
        {
          statusCode: response.status,
          code: 'HTTP_ERROR',
        }
      );
    }

    if (response.status === 204) {
      return undefined as T;
    }

    if (parsedBody === null) {
      throw new NiraApiError('Received an empty or invalid JSON response.', {
        statusCode: response.status,
        code: 'INVALID_RESPONSE',
      });
    }

    return parsedBody as T;
  } catch (error) {
    if (error instanceof NiraApiError) {
      throw error;
    }
    if (timedOut) {
      throw new NiraApiError(
        `Request to ${baseUrl} timed out after ${timeoutMs}ms.`,
        { code: 'TIMEOUT' }
      );
    }
    if (error instanceof Error && error.name === 'AbortError') {
      throw new NiraApiError('Request was cancelled.', { code: 'ABORTED' });
    }
    throw new NiraApiError(
      `Unable to reach NIRA backend at ${baseUrl}. Ensure Uvicorn is running and reachable.`,
      { code: 'NETWORK_ERROR' }
    );
  } finally {
    clearTimeout(timeoutId);
    if (options.signal) {
      options.signal.removeEventListener('abort', onExternalAbort);
    }
  }
}

function resolvePrefix(apiPrefix?: string): string {
  return apiPrefix !== undefined ? normalizeApiPrefix(apiPrefix) : getApiPrefix();
}

function buildAssistantPath(
  endpoint: 'status' | 'activate' | 'deactivate',
  apiPrefix?: string
): string {
  return `${resolvePrefix(apiPrefix)}/assistant/${endpoint}`;
}

function encodeSessionId(sessionId: string): string {
  const trimmed = sessionId.trim();
  if (!trimmed) {
    throw new NiraApiError('Chat session ID cannot be empty.', {
      code: 'INVALID_SESSION_ID',
    });
  }
  return encodeURIComponent(trimmed);
}

function buildChatSessionsPath(
  apiPrefix?: string,
  suffix = '',
  queryParams?: Record<string, number | undefined>
): string {
  const basePath = `${resolvePrefix(apiPrefix)}/chat/sessions${suffix}`;
  if (!queryParams) {
    return basePath;
  }
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(queryParams)) {
    if (value !== undefined) {
      search.append(key, String(value));
    }
  }
  const queryString = search.toString();
  return queryString ? `${basePath}?${queryString}` : basePath;
}

function withChatTimeout(options?: ApiClientOptions): ApiClientOptions {
  return {
    ...options,
    timeoutMs: options?.timeoutMs ?? CHAT_REQUEST_TIMEOUT_MS,
  };
}

export function checkHealth(
  options?: ApiClientOptions
): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/health', 'GET', options);
}

export function getAssistantStatus(
  options?: ApiClientOptions
): Promise<AssistantStatusResponse> {
  return requestJson<AssistantStatusResponse>(
    buildAssistantPath('status', options?.apiPrefix),
    'GET',
    options
  );
}

export function activateAssistant(
  options?: ApiClientOptions
): Promise<AssistantStatusResponse> {
  return requestJson<AssistantStatusResponse>(
    buildAssistantPath('activate', options?.apiPrefix),
    'POST',
    options
  );
}

export function deactivateAssistant(
  options?: ApiClientOptions
): Promise<AssistantStatusResponse> {
  return requestJson<AssistantStatusResponse>(
    buildAssistantPath('deactivate', options?.apiPrefix),
    'POST',
    options
  );
}

export interface BackendSyncResult {
  health: HealthResponse;
  assistant: AssistantStatusResponse;
}

export async function syncBackendState(
  options?: ApiClientOptions
): Promise<BackendSyncResult> {
  const [health, assistant] = await Promise.all([
    checkHealth(options),
    getAssistantStatus(options),
  ]);
  return { health, assistant };
}

export function createChatSession(
  request?: ChatSessionCreateRequest,
  options?: ApiClientOptions
): Promise<ChatSessionResponse> {
  return requestJson<ChatSessionResponse>(
    buildChatSessionsPath(options?.apiPrefix),
    'POST',
    {
      ...withChatTimeout(options),
      ...(request !== undefined ? { body: request } : {}),
    }
  );
}

export function listChatSessions(
  params?: ListChatSessionsParams,
  options?: ApiClientOptions
): Promise<ChatSessionResponse[]> {
  return requestJson<ChatSessionResponse[]>(
    buildChatSessionsPath(options?.apiPrefix, '', {
      limit: params?.limit,
      offset: params?.offset,
    }),
    'GET',
    withChatTimeout(options)
  );
}

export function getChatSession(
  sessionId: string,
  options?: ApiClientOptions
): Promise<ChatSessionResponse> {
  const encodedId = encodeSessionId(sessionId);
  return requestJson<ChatSessionResponse>(
    buildChatSessionsPath(options?.apiPrefix, `/${encodedId}`),
    'GET',
    withChatTimeout(options)
  );
}

export function getChatMessages(
  sessionId: string,
  params?: GetChatMessagesParams,
  options?: ApiClientOptions
): Promise<ChatMessageResponse[]> {
  const encodedId = encodeSessionId(sessionId);
  return requestJson<ChatMessageResponse[]>(
    buildChatSessionsPath(options?.apiPrefix, `/${encodedId}/messages`, {
      limit: params?.limit,
    }),
    'GET',
    withChatTimeout(options)
  );
}

export function sendChatMessage(
  sessionId: string,
  request: ChatMessageCreateRequest,
  options?: ApiClientOptions
): Promise<ChatTurnResponse> {
  const encodedId = encodeSessionId(sessionId);
  return requestJson<ChatTurnResponse>(
    buildChatSessionsPath(options?.apiPrefix, `/${encodedId}/messages`),
    'POST',
    {
      ...withChatTimeout(options),
      body: request,
    }
  );
}

function buildMemoriesPath(
  apiPrefix?: string,
  suffix = '',
  queryParams?: Record<string, string | number | undefined>
): string {
  const basePath = `${resolvePrefix(apiPrefix)}/memories${suffix}`;
  if (!queryParams) {
    return basePath;
  }
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(queryParams)) {
    if (value !== undefined) {
      search.append(key, String(value));
    }
  }
  const queryString = search.toString();
  return queryString ? `${basePath}?${queryString}` : basePath;
}

export function listMemories(
  params?: ListMemoriesParams,
  options?: ApiClientOptions
): Promise<UserMemoryResponse[]> {
  return requestJson<UserMemoryResponse[]>(
    buildMemoriesPath(options?.apiPrefix, '', {
      category: params?.category,
      limit: params?.limit,
    }),
    'GET',
    options
  );
}

export function upsertMemory(
  request: UserMemoryUpsertRequest,
  options?: ApiClientOptions
): Promise<UserMemoryResponse> {
  return requestJson<UserMemoryResponse>(
    buildMemoriesPath(options?.apiPrefix),
    'POST',
    {
      ...options,
      body: request,
    }
  );
}

export function deleteMemory(
  memoryId: string,
  options?: ApiClientOptions
): Promise<void> {
  const trimmed = memoryId.trim();
  if (!trimmed) {
    throw new NiraApiError('Memory ID cannot be empty.', {
      code: 'INVALID_MEMORY_ID',
    });
  }
  return requestJson<void>(
    buildMemoriesPath(options?.apiPrefix, `/${encodeURIComponent(trimmed)}`),
    'DELETE',
    options
  );
}
