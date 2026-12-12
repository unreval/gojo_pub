import * as SecureStore from 'expo-secure-store';
import { setServerUrl } from '../constants/theme';
import { isBackendUrl } from '../services/api';
import { adoptSession, currentToken, onUnauthorized } from '../services/session';

const user = {
  token: 'new-token', id: 'u_b', username: 'b', isAdmin: false,
  serverOrigin: 'https://core.dreamlightgj.com',
};

beforeEach(async () => {
  globalThis.fetch = jest.fn(async () => ({ status: 200 })) as unknown as typeof fetch;
  await SecureStore.deleteItemAsync('gojo_session');
  await adoptSession(user);
});

test('old token 401 does not clear the new token', async () => {
  await onUnauthorized('old-token', 'https://api.example/chat/text');
  expect(currentToken()).toBe('new-token');

  await onUnauthorized('new-token', 'https://api.example/auth/login');
  expect(currentToken()).toBe('new-token');
  await onUnauthorized('new-token', 'https://api.example/auth/register');
  expect(currentToken()).toBe('new-token');

  const deletesBefore = (SecureStore.deleteItemAsync as jest.Mock).mock.calls.length;
  await Promise.all([
    onUnauthorized('new-token', 'https://api.example/chat/text'),
    onUnauthorized('new-token', 'https://api.example/chat/text'),
  ]);
  expect(currentToken()).toBeNull();
  const deletes = (SecureStore.deleteItemAsync as jest.Mock).mock.calls.length - deletesBefore;
  expect(deletes).toBe(1);
});

test('relative api urls are rewritten to the configured origin', async () => {
  await setServerUrl('https://core.dreamlightgj.com');
  const handlers = (globalThis as { __axiosHandlers?: { request?: Array<(config: { url?: string; headers?: object }) => Promise<{ url: string }>> } }).__axiosHandlers?.request;
  expect(handlers?.length).toBeGreaterThan(0);
  const config = await handlers![0]({ url: '/push/unregister', headers: {} }) as { url: string; maxRedirects?: number };
  expect(config.url).toBe('https://core.dreamlightgj.com/push/unregister');
  expect(config.maxRedirects).toBe(0);
});

test('authorization is only attached to the configured backend', async () => {
  await setServerUrl('https://dreamlightgj.com');
  await adoptSession({ ...user, serverOrigin: 'https://dreamlightgj.com' });
  expect(isBackendUrl('https://dreamlightgj.com/chat/text')).toBe(true);
  expect(isBackendUrl('https://cdn.example/avatar.png')).toBe(false);
  expect(isBackendUrl('file:///documents/a.mp3')).toBe(false);
});
