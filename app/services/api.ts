import axios from 'axios';
import { SERVER_URL } from '../constants/theme';
import { currentServerOrigin, currentToken, linkSignal, onUnauthorized } from './session';

/** 只有和会话令牌同一台服务器才带 Authorization。图片、音频等第三方地址不加。 */
export function isBackendUrl(url: string): boolean {
  if (!url || url.startsWith('data:') || url.startsWith('file:') || url.startsWith('blob:')) return false;
  const origin = currentServerOrigin();
  if (!origin) return false;
  try {
    return new URL(url, origin).origin === origin;
  } catch {
    return false;
  }
}

export const api = axios.create({ maxRedirects: 0 });

api.interceptors.request.use((config) => {
  const token = currentToken();
  const raw = config.url || '';
  const base = (config.baseURL || SERVER_URL || '').replace(/\/+$/, '');
  const full = /^https?:\/\//i.test(raw) ? raw : `${base}${raw.startsWith('/') ? '' : '/'}${raw}`;
  // 写回完整地址，相对路径才会真正打到配置的后端。
  config.url = full;
  config.maxRedirects = 0;
  const sendAuth = !!token && isBackendUrl(full);
  (config as { sentToken?: string | null }).sentToken = sendAuth ? token : null;
  if (sendAuth) {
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

function prepareFetch(input: RequestInfo | URL, init: RequestInit) {
  const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
  const token = currentToken();
  const headers = new Headers(init.headers || undefined);
  const sendAuth = !!token && isBackendUrl(url);
  if (sendAuth) headers.set('Authorization', `Bearer ${token}`);
  const signal = linkSignal(init.signal);
  return { url, token, headers, signal, sendAuth };
}

export async function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const { url, token, headers, signal, sendAuth } = prepareFetch(input, init);
  const response = await fetch(url, { ...init, headers, signal, redirect: 'manual' });
  if (response.status === 401) void onUnauthorized(sendAuth ? token : null, url);
  return response;
}

/** 流式响应用 expo/fetch。令牌、401、换号取消和 apiFetch 同一套。 */
export async function apiFetchStream(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  // require 而不是动态 import：Jest 不支持后者，单测里换不掉实现。
  const { fetch: expoFetch } = require('expo/fetch') as { fetch: typeof fetch };
  const { url, token, headers, signal, sendAuth } = prepareFetch(input, init);
  const { body, ...rest } = init;
  const response = await expoFetch(url, {
    ...rest,
    headers,
    signal,
    redirect: 'manual',
    ...(body != null ? { body } : {}),
  });
  if (response.status === 401) void onUnauthorized(sendAuth ? token : null, url);
  return response;
}
