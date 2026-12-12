import * as Notifications from 'expo-notifications';
import * as SecureStore from 'expo-secure-store';
import { adoptUser, SERVER_URL } from '../constants/theme';

const LOGOUT_TIMEOUT_MS = 5000;

const STORE_KEY = 'gojo_session';

export type SessionUser = {
  token: string;
  id: string;
  username: string;
  isAdmin: boolean;
  serverOrigin: string;
};

let current: SessionUser | null = null;
let devicePushToken = '';
/** 正在退出的那一轮 epoch。换了账号就可以再退出一次。 */
let loggingOutEpoch: number | null = null;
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

export function currentServerOrigin(): string {
  return current?.serverOrigin || '';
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
export function onUnauthorized(sentToken: string | null, url: string): Promise<{ serverRevoked: boolean }> | void {
  if (isAuthForm(url)) return;
  if (!sentToken || sentToken !== currentToken()) return;
  return logout();
}

/** 退出和推送注册都用这份请求：令牌在调用时写死，不再读全局拦截器。 */
async function postSigned(origin: string, path: string, token: string, body: unknown) {
  const url = `${origin.replace(/\/+$/, '')}${path}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), LOGOUT_TIMEOUT_MS);
  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(body),
      signal: controller.signal,
      redirect: 'manual',
    });
    if (response.status < 200 || response.status >= 300) {
      throw new Error(String(response.status));
    }
  } finally {
    clearTimeout(timer);
  }
}

export async function syncDevicePush() {
  const sessionToken = current?.token || '';
  const startedEpoch = epoch;
  const origin = currentServerOrigin();
  if (!sessionToken || !origin) return;
  try {
    const device = await Notifications.getExpoPushTokenAsync();
    const pushToken = device?.data || '';
    if (!pushToken || current?.token !== sessionToken || epoch !== startedEpoch) return;
    await postSigned(origin, '/push/register', sessionToken, { token: pushToken });
    if (current?.token !== sessionToken || epoch !== startedEpoch) {
      await postSigned(origin, '/push/unregister', sessionToken, { token: pushToken }).catch(() => {});
      return;
    }
    devicePushToken = pushToken;
  } catch {
    // 没有推送项目时跳过，退出登录也不会误删别人的设备。
  }
}

export async function adoptSession(user: SessionUser) {
  // 换号和退出一样，先停掉上一轮的请求和页面上还在播的声音。
  abortInflight();
  endListeners.forEach((fn) => {
    try { fn(); } catch { /* 页面已经卸掉 */ }
  });
  current = user;
  adoptUser(user.id);
  epoch += 1;
  await SecureStore.setItemAsync(STORE_KEY, JSON.stringify(user));
  emit();
}

function configuredOrigin(): string {
  try { return new URL(SERVER_URL).origin; } catch { return ''; }
}

export async function restoreSession(): Promise<SessionUser | null> {
  try {
    const raw = await SecureStore.getItemAsync(STORE_KEY);
    if (!raw) return null;
    const user = JSON.parse(raw) as SessionUser;
    const origin = configuredOrigin();
    if (!user?.token || !user.id || !user.serverOrigin || user.serverOrigin !== origin) {
      await SecureStore.deleteItemAsync(STORE_KEY);
      return null;
    }
    current = user;
    adoptUser(user.id);
    emit();
    return user;
  } catch {
    return null;
  }
}

async function forgetStoredSession(startedEpoch: number, token: string) {
  const mine = startedEpoch + 1;
  if (epoch !== mine) return;
  try {
    const raw = await SecureStore.getItemAsync(STORE_KEY);
    let storedToken = '';
    try { storedToken = raw ? (JSON.parse(raw) as SessionUser).token : ''; } catch { storedToken = ''; }
    if (epoch !== mine) return;
    if (storedToken && storedToken !== token) return;
    await SecureStore.deleteItemAsync(STORE_KEY);
  } catch { /* 已经空了 */ }
  if (epoch !== mine && current) {
    try { await SecureStore.setItemAsync(STORE_KEY, JSON.stringify(current)); } catch { /* 下次启动再恢复 */ }
  }
}

/**
 * 先用退出开始时的令牌吊销服务器会话并解绑推送，再清本地。
 * 网络失败也清本地，但不表示服务器上已经退出。
 * 同一轮 epoch 里重复点退出只跑一次。换了账号就可以再退出。
 * 途中如果换了新账号（epoch 变了），不能清掉新会话。
 */
export async function logout(): Promise<{ serverRevoked: boolean }> {
  if (loggingOutEpoch === epoch) return { serverRevoked: false };
  const startedEpoch = epoch;
  loggingOutEpoch = startedEpoch;
  const token = current?.token || '';
  const serverOrigin = currentServerOrigin();
  const pushToken = devicePushToken;
  abortInflight();
  endListeners.forEach((fn) => {
    try { fn(); } catch { /* 页面已经卸掉 */ }
  });
  let serverRevoked = false;
  try {
    if (token && serverOrigin) {
      if (pushToken) {
        try {
          await postSigned(serverOrigin, '/push/unregister', token, { token: pushToken });
        } catch { /* 解绑失败也要继续吊销令牌 */ }
      }
      try {
        await postSigned(serverOrigin, '/auth/logout', token, {});
        serverRevoked = true;
      } catch { /* 网络失败时服务器上的令牌还在 */ }
    }
  } finally {
    try {
      if (epoch === startedEpoch) {
        current = null;
        devicePushToken = '';
        adoptUser('');
        epoch += 1;
        emit();
        await forgetStoredSession(startedEpoch, token);
      }
    } finally {
      if (loggingOutEpoch === startedEpoch) loggingOutEpoch = null;
    }
  }
  return { serverRevoked };
}
