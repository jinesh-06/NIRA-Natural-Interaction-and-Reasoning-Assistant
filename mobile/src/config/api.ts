import { Platform } from 'react-native';

const DEFAULT_ANDROID_EMULATOR_URL = 'http://10.0.2.2:8000';
const DEFAULT_LOCALHOST_URL = 'http://127.0.0.1:8000';
const DEFAULT_API_PREFIX = '/api/v1';

export const DEFAULT_REQUEST_TIMEOUT_MS = 6000;
export const CHAT_REQUEST_TIMEOUT_MS = 60000;

export function normalizeBaseUrl(rawUrl: string): string {
  return rawUrl.trim().replace(/\/+$/, '');
}

export function normalizeApiPrefix(rawPrefix: string): string {
  const stripped = rawPrefix.trim().replace(/^\/+|\/+$/g, '');
  return stripped ? `/${stripped}` : '';
}

export function getDefaultApiBaseUrl(): string {
  const envUrl = process.env.EXPO_PUBLIC_API_BASE_URL;
  if (envUrl && envUrl.trim().length > 0) {
    return normalizeBaseUrl(envUrl);
  }
  return Platform.OS === 'android'
    ? DEFAULT_ANDROID_EMULATOR_URL
    : DEFAULT_LOCALHOST_URL;
}

export function getApiPrefix(): string {
  const envPrefix = process.env.EXPO_PUBLIC_API_PREFIX;
  if (envPrefix !== undefined) {
    return normalizeApiPrefix(envPrefix);
  }
  return DEFAULT_API_PREFIX;
}
