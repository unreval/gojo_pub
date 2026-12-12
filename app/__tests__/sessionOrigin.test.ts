import AsyncStorage from '@react-native-async-storage/async-storage';
import * as SecureStore from 'expo-secure-store';
import eas from '../eas.json';
import {
  DEFAULT_SERVER_URL, adoptUser, checkServerUrl, readScoped, setServerUrl, writeScoped,
} from '../constants/theme';
import { apiFetch, isBackendUrl } from '../services/api';
import { adoptSession, currentToken, logout, restoreSession } from '../services/session';

const handlers = () => (
  globalThis as { __axiosHandlers?: { request?: Array<(config: { url?: string; headers?: object }) => { url?: string; headers?: { Authorization?: string }; maxRedirects?: number }> } }
).__axiosHandlers?.request || [];

beforeEach(async () => {
  globalThis.fetch = jest.fn(async () => ({ status: 200 })) as unknown as typeof fetch;
  await logout();
  await SecureStore.deleteItemAsync('gojo_session');
  await AsyncStorage.clear();
  adoptUser('');
  await setServerUrl(DEFAULT_SERVER_URL);
});

test('old token is not sent after the server address changes', async () => {
  await adoptSession({
    token: 'old-token', id: 'u1', username: 'a', isAdmin: false,
    serverOrigin: 'https://a.example',
  });
  await setServerUrl('https://b.example');
  const other = await handlers()[0]({ url: 'https://b.example/chat/text', headers: {} });
  const home = await handlers()[0]({ url: 'https://a.example/me', headers: {} });
  expect(other.headers?.Authorization).toBeUndefined();
  expect(other.maxRedirects).toBe(0);
  expect(home.headers?.Authorization).toBe('Bearer old-token');
});

test('production builds reject http and userinfo', () => {
  const prevDev = (globalThis as { __DEV__?: boolean }).__DEV__;
  const prevHttp = process.env.EXPO_PUBLIC_ALLOW_HTTP;
  try {
    (globalThis as { __DEV__?: boolean }).__DEV__ = false;
    delete process.env.EXPO_PUBLIC_ALLOW_HTTP;
    expect(() => checkServerUrl('http://127.0.0.1:8080')).toThrow('https://');
    expect(() => checkServerUrl('https://user:secret@core.dreamlightgj.com')).toThrow('用户名');
    (globalThis as { __DEV__?: boolean }).__DEV__ = true;
    expect(checkServerUrl('http://127.0.0.1:8080')).toBe('http://127.0.0.1:8080');
    (globalThis as { __DEV__?: boolean }).__DEV__ = false;
    process.env.EXPO_PUBLIC_ALLOW_HTTP = '1';
    expect(checkServerUrl('http://10.0.0.2:8080')).toBe('http://10.0.0.2:8080');
    const production = eas.build.production as { env?: { EXPO_PUBLIC_ALLOW_HTTP?: string } };
    expect(production.env?.EXPO_PUBLIC_ALLOW_HTTP).toBeUndefined();
  } finally {
    (globalThis as { __DEV__?: boolean }).__DEV__ = prevDev;
    if (prevHttp === undefined) delete process.env.EXPO_PUBLIC_ALLOW_HTTP;
    else process.env.EXPO_PUBLIC_ALLOW_HTTP = prevHttp;
  }
});

test('default server address can be used to log in', async () => {
  const url = await setServerUrl(DEFAULT_SERVER_URL);
  expect(url.startsWith('https://')).toBe(true);
  await adoptSession({
    token: 'fresh', id: 'u1', username: 'a', isAdmin: false,
    serverOrigin: new URL(url).origin,
  });
  expect(isBackendUrl(`${url}/auth/login`)).toBe(true);
  expect(currentToken()).toBe('fresh');
});

test('a stored session without serverOrigin must log in again', async () => {
  await SecureStore.setItemAsync('gojo_session', JSON.stringify({
    token: 'legacy', id: 'u1', username: 'a', isAdmin: false,
  }));
  expect(await restoreSession()).toBeNull();
  expect(currentToken()).toBeNull();
  expect(await SecureStore.getItemAsync('gojo_session')).toBeNull();
});

test('same user id on two servers does not share cache', async () => {
  adoptUser('u1');
  await setServerUrl('https://a.example');
  await AsyncStorage.setItem('u:u1:gojo_chat_days', 'from-old');
  expect(await readScoped('gojo_chat_days')).toBe('from-old');
  expect(await AsyncStorage.getItem('u:u1:gojo_chat_days')).toBeNull();
  await setServerUrl('https://b.example');
  expect(await readScoped('gojo_chat_days')).toBeNull();
  await writeScoped('gojo_chat_days', 'from-b');
  await setServerUrl('https://a.example');
  expect(await readScoped('gojo_chat_days')).toBe('from-old');
  await setServerUrl('https://b.example');
  expect(await readScoped('gojo_chat_days')).toBe('from-b');
});

test('logout does not delete chat cache', async () => {
  adoptUser('u1');
  await setServerUrl('https://a.example');
  await writeScoped('gojo_chat_days', 'keep');
  await adoptSession({
    token: 'token-a', id: 'u1', username: 'a', isAdmin: false,
    serverOrigin: 'https://a.example',
  });
  globalThis.fetch = jest.fn(async () => ({ status: 200 })) as unknown as typeof fetch;
  await logout();
  adoptUser('u1');
  expect(await readScoped('gojo_chat_days')).toBe('keep');
});

test('apiFetch does not send the token to another origin or follow redirects', async () => {
  await adoptSession({
    token: 'old-token', id: 'u1', username: 'a', isAdmin: false,
    serverOrigin: 'https://a.example',
  });
  const calls: RequestInit[] = [];
  globalThis.fetch = jest.fn(async (_url: RequestInfo | URL, init?: RequestInit) => {
    calls.push(init || {});
    return { status: 200 } as Response;
  }) as unknown as typeof fetch;
  await apiFetch('https://b.example/file');
  await apiFetch('https://a.example/me');
  expect(calls[0].redirect).toBe('manual');
  expect(calls[1].redirect).toBe('manual');
  expect(new Headers(calls[0].headers).get('authorization')).toBeNull();
  expect(new Headers(calls[1].headers).get('authorization')).toBe('Bearer old-token');
});
