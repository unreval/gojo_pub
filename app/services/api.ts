import axios from 'axios';
import { SERVER_URL } from '../constants/theme';
import { currentToken, linkSignal, onUnauthorized } from './session';

/** 只有配置好的后端地址才带 Authorization。图片、音频等第三方地址不加。 */
export function isBackendUrl(url: string): boolean {
  if (!url || url.startsWith('data:') || url.startsWith('file:') || url.startsWith('blob:')) return false;
  const base = (SERVER_URL || '').trim().replace(/\/+$/, '');
  if (!base) return url.startsWith('/');
  try {
    return new URL(url, base).origin === new URL(base).origin;
  } catch {
    return false;
  }
}

export const api = axios.create();

api.interceptors.request.use((config) => {
  const token = currentToken();
  (config as { sentToken?: string | null }).sentToken = token;
  const raw = config.url || '';
  const base = (config.baseURL || SERVER_URL || '').replace(/\/+$/, '');
  const full = /^https?:\/\//i.test(raw) ? raw : `${base}${raw.startsWith('/') ? '' : '/'}${raw}`;
  // 写回完整地址，相对路径才会真正打到配置的后端。
  config.url = full;
  if (token && isBackendUrl(full)) {
    config.headers = config.headers || {};
    (config.headers as { Authorization?: string }).Authorization = `Bearer ${token}`;
  }
  config.signal = linkSignal(config.signal as AbortSignal | null | undefined);
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status;
    if (status === 401) {
      const sent = (error?.config as { sentToken?: string | null } | undefined)?.sentToken ?? null;
      void onUnauthorized(sent, String(error?.config?.url || ''));
    }
    return Promise.reject(error);
  },
);

export async function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
  const token = currentToken();
  const headers = new Headers(init.headers || undefined);
  if (token && isBackendUrl(url)) headers.set('Authorization', `Bearer ${token}`);
  const signal = linkSignal(init.signal);
  const response = await fetch(url, { ...init, headers, signal });
  if (response.status === 401) void onUnauthorized(token, url);
  return response;
}
