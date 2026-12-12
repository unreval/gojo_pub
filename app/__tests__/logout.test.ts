import * as SecureStore from 'expo-secure-store';
import { setServerUrl } from '../constants/theme';
import {
  adoptSession, currentToken, logout, setDevicePushToken, syncDevicePush,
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

beforeEach(async () => {
  await setServerUrl('https://core.dreamlightgj.com');
  await SecureStore.deleteItemAsync('gojo_session');
  await adoptSession(userA);
  setDevicePushToken('ExponentPushToken[aaa]');
});

test('logout calls unregister and auth logout with the old token', async () => {
  const calls: { url: string; auth: string; body: { token?: string } }[] = [];
  globalThis.fetch = jest.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    calls.push({
      url: String(url),
      auth: authOf(init),
      body: JSON.parse(String(init?.body || '{}')),
    });
    return { status: 200 } as Response;
  }) as typeof fetch;

  const result = await logout();

  expect(result.serverRevoked).toBe(true);
  expect(calls.map((call) => call.url)).toEqual([
    'https://core.dreamlightgj.com/push/unregister',
    'https://core.dreamlightgj.com/auth/logout',
  ]);
  expect(calls[0].auth).toBe('Bearer token-a');
  expect(calls[0].body.token).toBe('ExponentPushToken[aaa]');
  expect(calls[1].auth).toBe('Bearer token-a');
  expect(currentToken()).toBeNull();
  expect(await SecureStore.getItemAsync('gojo_session')).toBeNull();
});

test('logout still clears local state when the network fails', async () => {
  globalThis.fetch = jest.fn(async () => {
    throw new Error('offline');
  }) as typeof fetch;

  const result = await logout();

  expect(result.serverRevoked).toBe(false);
  expect(currentToken()).toBeNull();
  expect(await SecureStore.getItemAsync('gojo_session')).toBeNull();
});

test('unregister failure still revokes the old token', async () => {
  const urls: string[] = [];
  globalThis.fetch = jest.fn(async (url: RequestInfo | URL) => {
    urls.push(String(url));
    if (String(url).endsWith('/push/unregister')) throw new Error('down');
    return { status: 200 } as Response;
  }) as typeof fetch;

  const result = await logout();

  expect(urls).toEqual([
    'https://core.dreamlightgj.com/push/unregister',
    'https://core.dreamlightgj.com/auth/logout',
  ]);
  expect(result.serverRevoked).toBe(true);
  expect(currentToken()).toBeNull();
});

test('A logging out does not revoke or erase B', async () => {
  const calls: { url: string; auth: string }[] = [];
  globalThis.fetch = jest.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: String(url), auth: authOf(init) });
    if (String(url).endsWith('/push/unregister')) {
      await adoptSession(userB);
      setDevicePushToken('ExponentPushToken[bbb]');
    }
    return { status: 200 } as Response;
  }) as typeof fetch;

  const result = await logout();

  expect(result.serverRevoked).toBe(true);
  expect(calls).toEqual([
    { url: 'https://core.dreamlightgj.com/push/unregister', auth: 'Bearer token-a' },
    { url: 'https://core.dreamlightgj.com/auth/logout', auth: 'Bearer token-a' },
  ]);
  expect(currentToken()).toBe('token-b');
  expect(JSON.parse((await SecureStore.getItemAsync('gojo_session')) || '{}').token).toBe('token-b');

  globalThis.fetch = jest.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: String(url), auth: authOf(init) });
    return { status: 200 } as Response;
  }) as typeof fetch;
  await logout();
  expect(calls).toHaveLength(4);
  expect(calls[2]).toEqual({
    url: 'https://core.dreamlightgj.com/push/unregister',
    auth: 'Bearer token-b',
  });
  const secondBody = JSON.parse(String(
    ((globalThis.fetch as jest.Mock).mock.calls[0][1] as RequestInit).body,
  ));
  expect(secondBody.token).toBe('ExponentPushToken[bbb]');
});

test('push register that finishes after a new login unregisters the old token', async () => {
  let release: (response: { status: number }) => void = () => {};
  const calls: { url: string; auth: string }[] = [];
  globalThis.fetch = jest.fn((url: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: String(url), auth: authOf(init) });
    if (String(url).endsWith('/push/register')) {
      return new Promise<{ status: number }>((resolve) => { release = resolve; });
    }
    return Promise.resolve({ status: 200 });
  }) as unknown as typeof fetch;

  const pending = syncDevicePush();
  for (let i = 0; i < 20 && calls.length === 0; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
  expect(calls[0]).toEqual({
    url: 'https://core.dreamlightgj.com/push/register',
    auth: 'Bearer token-a',
  });
  await adoptSession(userB);
  release({ status: 200 });
  await pending;

  expect(calls[1]).toEqual({
    url: 'https://core.dreamlightgj.com/push/unregister',
    auth: 'Bearer token-a',
  });
  expect(currentToken()).toBe('token-b');
  expect(JSON.parse((await SecureStore.getItemAsync('gojo_session')) || '{}').token).toBe('token-b');
});
