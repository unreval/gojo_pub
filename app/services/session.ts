import * as SecureStore from 'expo-secure-store';
import { adoptUser, SERVER_URL } from '../constants/theme';

const STORE_KEY = 'gojo_session';

export type SessionUser = {
  token: string;
  id: string;
  username: string;
  isAdmin: boolean;
};

let current: SessionUser | null = null;
let devicePushToken = '';
let loggingOut = false;
let epoch = 0;
let generation = new AbortController();
const listeners = new Set<() => void>();
const endListeners = new Set<() => void>();

function emit() {
  listeners.forEach((fn) => fn());
}

export function currentToken(): string | null {
  return current?.token ?? null;
}

export function currentUserId(): string {
  return current?.id ?? '';
}

export function currentUsername(): string {
  return current?.username ?? '';
}

export function currentIsAdmin(): boolean {
  return !!current?.isAdmin;
}

export function sessionEpoch(): number {
  return epoch;
}

export function subscribeSession(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function subscribeSessionEnd(fn: () => void): () => void {
  endListeners.add(fn);
  return () => endListeners.delete(fn);
}

export function setDevicePushToken(token: string) {
  devicePushToken = token || '';
}

export function linkSignal(existing?: AbortSignal | null): AbortSignal {
  const child = new AbortController();
  const stop = () => child.abort();
  if (generation.signal.aborted) stop();
  else generation.signal.addEventListener('abort', stop, { once: true });
  if (existing) {
    if (existing.aborted) stop();
    else existing.addEventListener('abort', stop, { once: true });
  }
  return child.signal;
}

export function abortInflight() {
  generation.abort();
  generation = new AbortController();
}

function pathOf(url: string): string {
  try {
    return new URL(url).pathname;
  } catch {
    return url.split('?')[0];
  }
}

export function isAuthForm(url: string): boolean {
  const path = pathOf(url);
  return path.endsWith('/auth/login') || path.endsWith('/auth/register');
}

/** 401 只在「发出时的令牌仍是当前令牌」时退出。登录和注册的 401/409 不算。 */
export function onUnauthorized(sentToken: string | null, url: string): Promise<void> | void {
  if (isAuthForm(url)) return;
  if (!sentToken || sentToken !== currentToken()) return;
  return logout();
}

export async function syncDevicePush() {
  if (!current?.token) return;
  try {
    const Notifications = await import('expo-notifications');
    const device = await Notifications.getExpoPushTokenAsync();
    const token = device?.data || '';
    if (!token || !current?.token) return;
    devicePushToken = token;
    const { api } = await import('./api');
    const base = (SERVER_URL || '').replace(/\/+$/, '');
    if (!base) return;
    await api.post(`${base}/push/register`, { token });
  } catch {
    // 没有推送项目时跳过，退出登录也不会误删别人的设备。
  }
}

export async function adoptSession(user: SessionUser) {
  current = user;
  adoptUser(user.id);
  epoch += 1;
  await SecureStore.setItemAsync(STORE_KEY, JSON.stringify(user));
  emit();
}

export async function restoreSession(): Promise<SessionUser | null> {
  try {
    const raw = await SecureStore.getItemAsync(STORE_KEY);
    if (!raw) return null;
    const user = JSON.parse(raw) as SessionUser;
    if (!user?.token || !user.id) return null;
    current = user;
    adoptUser(user.id);
    emit();
    return user;
  } catch {
    return null;
  }
}

export async function logout() {
  if (loggingOut) return;
  loggingOut = true;
  const pushToken = devicePushToken;
  abortInflight();
  endListeners.forEach((fn) => {
    try { fn(); } catch { /* 页面已经卸掉 */ }
  });
  try {
    if (current?.token && pushToken) {
      const { api } = await import('./api');
      await api.post('/push/unregister', { token: pushToken }).catch(() => {});
    }
  } finally {
    current = null;
    devicePushToken = '';
    adoptUser('');
    epoch += 1;
    try { await SecureStore.deleteItemAsync(STORE_KEY); } catch { /* 已经空了 */ }
    loggingOut = false;
    emit();
  }
}
