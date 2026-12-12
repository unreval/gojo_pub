import React from 'react';
import { act, fireEvent, render, waitFor } from '@testing-library/react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import axios from 'axios';
import { fetch as expoFetch } from 'expo/fetch';
import ChatRoom from '../app/chat/[id]';
import { adoptUser, SERVER_URL, setServerUrl } from '../constants/theme';
import { messageKey } from '../services/characterStorage';
import { adoptSession } from '../services/session';
import { ThemeProvider } from '../theme';

jest.mock('expo/fetch', () => ({
  fetch: jest.fn(async () => { throw new Error('stream unavailable'); }),
}));

const mockRouter = { replace: jest.fn(), back: jest.fn(), push: jest.fn() };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
  useLocalSearchParams: () => ({ id: 'Gojo' }),
  useFocusEffect: (cb: () => void) => { require('react').useEffect(cb, [cb]); },
}));
jest.mock('react-native-safe-area-context', () => ({ useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }) }));
jest.mock('expo-av', () => ({ Audio: { setAudioModeAsync: jest.fn(async () => {}) } }));
jest.mock('expo-clipboard', () => ({}));
jest.mock('expo-image-picker', () => ({}));
jest.mock('expo-intent-launcher', () => ({}));
jest.mock('expo-video-thumbnails', () => ({}));
jest.mock('../components/PendingTransactionCard', () => () => null);
jest.mock('expo-notifications', () => ({
  setNotificationHandler: jest.fn(),
  requestPermissionsAsync: jest.fn(async () => ({ status: 'granted' })),
  getPermissionsAsync: jest.fn(async () => ({ status: 'granted' })),
  setNotificationChannelAsync: jest.fn(async () => {}),
  AndroidImportance: { HIGH: 4 },
}));

test('switching accounts cancels the stream and does not store the old reply', async () => {
  await AsyncStorage.clear();
  await setServerUrl('https://switch.test');
  await adoptSession({
    token: 'token-a', id: 'user-a', username: 'a', isAdmin: false,
    serverOrigin: 'https://switch.test',
  });
  (axios.get as jest.Mock).mockImplementation((url: string) => Promise.resolve({
    data: url.includes('/characters/') ? { id: 'Gojo', name: '悟' } : { accounts: [], messages: [], vision: true },
  }));
  (axios.post as jest.Mock).mockImplementation(() => {
    throw new Error('text fallback should not run after abort');
  });
  let rejectStream: (error: Error) => void = () => {};
  (expoFetch as jest.Mock).mockImplementation((_url: string, init: { signal?: AbortSignal }) => new Promise((_resolve, reject) => {
    rejectStream = reject;
    init.signal?.addEventListener('abort', () => {
      const error = new Error('aborted');
      error.name = 'AbortError';
      reject(error);
    });
  }));

  const chat = render(<ThemeProvider><ChatRoom /></ThemeProvider>);
  await waitFor(() => expect(chat.getByPlaceholderText('说点什么...')).toBeTruthy(), { timeout: 8000 });
  fireEvent.changeText(chat.getByPlaceholderText('说点什么...'), '换号前的话');
  fireEvent.press(chat.getByText('发送'));
  await waitFor(() => expect(expoFetch).toHaveBeenCalled(), { timeout: 8000 });

  await act(async () => {
    await adoptSession({
      token: 'token-b', id: 'user-b', username: 'b', isAdmin: false,
      serverOrigin: 'https://switch.test',
    });
  });
  await act(async () => {
    rejectStream(new Error('late'));
    await new Promise((resolve) => setImmediate(resolve));
  });

  const other = messageKey({ server: SERVER_URL, user: 'user-b', id: 'Gojo' });
  expect(await AsyncStorage.getItem(other)).toBeNull();
  expect(axios.post).not.toHaveBeenCalled();
  chat.unmount();
  adoptUser('');
});
