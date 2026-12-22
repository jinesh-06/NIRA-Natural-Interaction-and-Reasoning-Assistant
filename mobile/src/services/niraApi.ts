import {
  DEFAULT_REQUEST_TIMEOUT_MS,
  getApiPrefix,
  getDefaultApiBaseUrl,
  normalizeApiPrefix,
  normalizeBaseUrl,
} from '../config/api';
import {
  ApiErrorEnvelope,
  AssistantStatusResponse,
  HealthResponse,
  NiraApiError,
} from '../types/api';

export interface ApiClientOptions {
  baseUrl?: string;
  apiPrefix?: string;
  timeoutMs?: number;
  signal?: AbortSignal;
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
  method: 'GET' | 'POST',
  options: ApiClientOptions = {}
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

  const url = `${baseUrl}${path}`;

  try {
    const response = await fetch(url, {
      method,
      headers: {
        Accept: 'application/json',
      },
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

function buildAssistantPath(
  endpoint: 'status' | 'activate' | 'deactivate',
  apiPrefix?: string
): string {
  const prefix =
    apiPrefix !== undefined ? normalizeApiPrefix(apiPrefix) : getApiPrefix();
  return `${prefix}/assistant/${endpoint}`;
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
