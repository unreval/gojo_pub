import AsyncStorage from '@react-native-async-storage/async-storage';
import * as SecureStore from 'expo-secure-store';
import { adoptUser, readScoped, setServerUrl } from '../constants/theme';
import { apiFetch } from '../services/api';
import {
  adoptSession, currentToken, logout, setDevicePushToken,
} from '../services/session';

const userA = {
  token: 'token-a', id: 'u_a', username: 'a', isAdmin: false,
  serverOrigin: 'https://core.dreamlightgj.com',
};
const userB = {
  token: 'token-b', id: 'u_b', username: 'b', isAdmin: false,
  serverOrigin: 'https://core.dreamlightgj.com',
};

function authOf(init: RequestInit | undefined): string {
  const headers = (init?.headers || {}) as Record<string, string>;
  return headers.Authorization || headers.authorization || '';
}

function requestHandlers() {
  return (globalThis as {
    __axiosHandlers?: { request?: Array<(config: { url?: string; headers?: object }) => Promise<{ url?: string; headers?: { Authorization?: string }; sentToken?: string | null }>> };
  }).__axiosHandlers?.request || [];
}

function responseHandlers() {
  return (globalThis as {
    __axiosHandlers?: { response?: Array<(error: { response?: { status?: number }; config?: { url?: string; sentToken?: string | null } }) => Promise<unknown>> };
  }).__axiosHandlers?.response || [];
}

beforeEach(async () => {
  globalThis.fetch = jest.fn(async () => ({ status: 200 })) as unknown as typeof fetch;
  await setServerUrl('https://a.example');
  await SecureStore.deleteItemAsync('gojo_session');
  await AsyncStorage.clear();
  setDevicePushToken('');
  adoptUser('');
});

test('a 401 from another origin does not log out', async () => {
  await adoptSession({
    token: 'tok', id: 'u1', username: 'a', isAdmin: false,
    serverOrigin: 'https://a.example',
  });
  const fetchMock = jest.fn(async () => ({ status: 401 } as Response));
  globalThis.fetch = fetchMock as unknown as typeof fetch;

  const config = await requestHandlers()[0]({ url: 'https://cdn.example/pic', headers: {} });
  expect(config.headers?.Authorization).toBeUndefined();
  expect(config.sentToken ?? null).toBeNull();
  await expect(responseHandlers()[1]({
    response: { status: 401 },
    config,
  })).rejects.toBeTruthy();
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(currentToken()).toBe('tok');
  expect(fetchMock).not.toHaveBeenCalled();

  await apiFetch('https://cdn.example/pic');
  expect(currentToken()).toBe('tok');

  const home = await requestHandlers()[0]({ url: 'https://a.example/me', headers: {} });
  expect(home.sentToken).toBe('tok');
  expect(home.headers?.Authorization).toBe('Bearer tok');
  globalThis.fetch = jest.fn(async () => ({ status: 200 })) as unknown as typeof fetch;
  await expect(responseHandlers()[1]({ response: { status: 401 }, config: home })).rejects.toBeTruthy();
  for (let i = 0; i < 10 && currentToken(); i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
  expect(currentToken()).toBeNull();
});

test('B can log out while A is still logging out', async () => {
  await setServerUrl('https://core.dreamlightgj.com');
  await adoptSession(userA);
  setDevicePushToken('ExponentPushToken[aaa]');
  let release: (response: { status: number }) => void = () => {};
  const calls: { url: string; auth: string }[] = [];
  globalThis.fetch = jest.fn((url: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: String(url), auth: authOf(init) });
    if (calls.length === 1) {
      return new Promise<{ status: number }>((resolve) => { release = resolve; });
    }
    return Promise.resolve({ status: 200 });
  }) as unknown as typeof fetch;

  const pendingA = logout();
  for (let i = 0; i < 20 && calls.length === 0; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
  expect(calls[0].auth).toBe('Bearer token-a');

  await adoptSession(userB);
  setDevicePushToken('ExponentPushToken[bbb]');
  const resultB = await logout();

  expect(resultB.serverRevoked).toBe(true);
  expect(currentToken()).toBeNull();
  expect(calls.filter((call) => call.auth === 'Bearer token-b').map((call) => call.url)).toEqual([
    'https://core.dreamlightgj.com/push/unregister',
    'https://core.dreamlightgj.com/auth/logout',
  ]);

  release({ status: 200 });
  const resultA = await pendingA;
  expect(resultA.serverRevoked).toBe(true);
  expect(currentToken()).toBeNull();
  expect(await SecureStore.getItemAsync('gojo_session')).toBeNull();
});

test('a legacy cache key is deleted and not claimed by the current server', async () => {
  adoptUser('new-user');
  await setServerUrl('https://a.example');
  await AsyncStorage.setItem('u:new-user:gojo_chat_days', 'stale');
  expect(await readScoped('gojo_chat_days')).toBeNull();
  expect(await AsyncStorage.getItem('u:new-user:gojo_chat_days')).toBeNull();
  const scoped = `u:${encodeURIComponent('https://a.example')}:new-user:gojo_chat_days`;
  expect(await AsyncStorage.getItem(scoped)).toBeNull();
});
