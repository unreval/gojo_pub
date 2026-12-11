import * as SecureStore from 'expo-secure-store';
import { setServerUrl } from '../constants/theme';
import { isBackendUrl } from '../services/api';
import { adoptSession, currentToken, onUnauthorized } from '../services/session';

const user = { token: 'new-token', id: 'u_b', username: 'b', isAdmin: false };

beforeEach(async () => {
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

test('authorization is only attached to the configured backend', async () => {
  await setServerUrl('https://dreamlightgj.com');
  expect(isBackendUrl('https://dreamlightgj.com/chat/text')).toBe(true);
  expect(isBackendUrl('https://cdn.example/avatar.png')).toBe(false);
  expect(isBackendUrl('file:///documents/a.mp3')).toBe(false);
});
