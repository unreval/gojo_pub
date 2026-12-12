import fs from 'fs';
import path from 'path';
import * as SecureStore from 'expo-secure-store';
import { setServerUrl } from '../constants/theme';
import { authRedirect } from '../services/routeGuard';
import { adoptSession, logout, sessionEpoch } from '../services/session';

const PRIVATE = [
  '/',
  '/chat',
  '/chat/gojo',
  '/moments',
  '/settings',
  '/calendar',
  '/accounting',
  '/memory',
  '/diary',
  '/diary/gojo',
  '/character',
  '/sticky',
  '/membership',
  '/model-source',
  '/sticker',
  '/chat-background',
  '/chat-search',
  '/voice-call',
  '/video-call',
];

beforeEach(async () => {
  globalThis.fetch = jest.fn(async () => ({ status: 200 })) as unknown as typeof fetch;
  await setServerUrl('https://core.dreamlightgj.com');
  await SecureStore.deleteItemAsync('gojo_session');
});

test('logged out visitors cannot open any private page', () => {
  for (const route of PRIVATE) {
    expect(authRedirect(false, route)).toBe('/login');
  }
  expect(authRedirect(false, '/login')).toBeNull();
  expect(authRedirect(false, '/register')).toBeNull();
  expect(authRedirect(false, '/login/')).toBeNull();
  expect(authRedirect(false, '/terms')).toBeNull();
  expect(authRedirect(false, '/privacy')).toBeNull();
});

test('a logged in visitor is sent home from the auth screens', () => {
  expect(authRedirect(true, '/login')).toBe('/(tabs)');
  expect(authRedirect(true, '/register')).toBe('/(tabs)');
  expect(authRedirect(true, '/terms')).toBeNull();
  expect(authRedirect(true, '/privacy')).toBeNull();
  for (const route of PRIVATE) {
    expect(authRedirect(true, route)).toBeNull();
  }
});

test('logout and account switch advance the epoch that remounts the navigator', async () => {
  const start = sessionEpoch();
  await adoptSession({
    token: 'token-a', id: 'u_a', username: 'a', isAdmin: false,
    serverOrigin: 'https://core.dreamlightgj.com',
  });
  const afterA = sessionEpoch();
  expect(afterA).toBe(start + 1);
  await adoptSession({
    token: 'token-b', id: 'u_b', username: 'b', isAdmin: false,
    serverOrigin: 'https://core.dreamlightgj.com',
  });
  expect(sessionEpoch()).toBe(afterA + 1);
  await logout();
  expect(sessionEpoch()).toBe(afterA + 2);

  const layout = fs.readFileSync(path.join(__dirname, '../app/_layout.tsx'), 'utf8');
  expect(layout).toContain('key={String(epoch)}');
  expect(layout).toContain('authRedirect(authed, pathname)');
});

test('private chat does not call group endpoints', () => {
  const src = fs.readFileSync(path.join(__dirname, '../app/chat/[id].tsx'), 'utf8');
  expect(src).not.toContain('/group/');
  expect(src).toContain('/chat/text');
  expect(src).toContain('说点什么...');
});
