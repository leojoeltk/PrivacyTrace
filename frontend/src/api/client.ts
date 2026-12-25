import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';
import type { TokenPairResponse } from '../types/api';

const REFRESH_STORAGE_KEY = 'pt_refresh_token';
const baseURL = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '';

let inMemoryAccessToken: string | null = null;
let refreshPromise: Promise<string | null> | null = null;
let onUnauthorizedCallback: (() => void) | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setStoredRefreshToken(token: string | null): void {
  if (token) {
    sessionStorage.setItem(REFRESH_STORAGE_KEY, token);
  } else {
    sessionStorage.removeItem(REFRESH_STORAGE_KEY);
  }
}

export function getStoredRefreshToken(): string | null {
  return sessionStorage.getItem(REFRESH_STORAGE_KEY);
}

export function clearTokens(): void {
  inMemoryAccessToken = null;
  sessionStorage.removeItem(REFRESH_STORAGE_KEY);
}

export function registerUnauthorizedHandler(cb: () => void): void {
  onUnauthorizedCallback = cb;
}

export const apiClient = axios.create({
  baseURL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 15_000,
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (inMemoryAccessToken && config.headers) {
    config.headers.Authorization = `Bearer ${inMemoryAccessToken}`;
  }
  return config;
});

async function refreshAccessToken(): Promise<string | null> {
  const refresh = getStoredRefreshToken();
  if (!refresh) return null;

  try {
    const res = await axios.post<TokenPairResponse>(
      `${baseURL}/api/v1/auth/refresh`,
      { refresh_token: refresh },
      { headers: { 'Content-Type': 'application/json' }, timeout: 10_000 }
    );
    setAccessToken(res.data.access_token);
    setStoredRefreshToken(res.data.refresh_token);
    return res.data.access_token;
  } catch {
    clearTokens();
    return null;
  }
}

export async function ensureFreshAccessToken(): Promise<string | null> {
  if (inMemoryAccessToken) return inMemoryAccessToken;
  if (!refreshPromise) {
    refreshPromise = refreshAccessToken().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;
    const url = original?.url ?? '';
    const isAuthEndpoint =
      url.includes('/auth/login') || url.includes('/auth/register') || url.includes('/auth/refresh');

    if (error.response?.status === 401 && original && !original._retry && !isAuthEndpoint) {
      original._retry = true;
      if (!refreshPromise) {
        refreshPromise = refreshAccessToken().finally(() => {
          refreshPromise = null;
        });
      }
      const nextToken = await refreshPromise;
      if (nextToken && original.headers) {
        original.headers.Authorization = `Bearer ${nextToken}`;
        return apiClient(original);
      }
      onUnauthorizedCallback?.();
    }

    return Promise.reject(error);
  }
);

export function extractApiError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as { detail?: string | Array<{ msg?: string }> } | undefined;
    if (typeof data?.detail === 'string') return data.detail;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return data.detail[0].msg;
    if (err.message) return err.message;
  }
  if (err instanceof Error) return err.message;
  return 'Unexpected network error.';
}
