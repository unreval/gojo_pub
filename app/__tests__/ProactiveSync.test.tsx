import React from 'react';
import { act, fireEvent, render, waitFor } from '@testing-library/react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import axios from 'axios';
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

function dueTask() {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, '0');
  return {
    id: 7,
    title: '喝水',
    due_time: `${pad(now.getHours())}:${pad(now.getMinutes())}`,
    due_date: `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`,
    repeat_type: 'none',
    completed: false,
  };
}

test('a due task is requested, then the reply arrives through history sync', async () => {
  await AsyncStorage.clear();
  await setServerUrl('https://proactive.test');
  let posted = false;
  (axios.get as jest.Mock).mockImplementation((url: string, config?: { params?: { after_id?: number } }) => {
    if (url.includes('/tasks')) return Promise.resolve({ data: { tasks: [dueTask()] } });
    if (url.includes('/chat/messages')) {
      const after = config?.params?.after_id || 0;
      const messages = posted && after < 9 ? [{ id: 9, role: 'assistant', jp: '同步来的提醒', zh: '喝水吧' }] : [];
      return Promise.resolve({ data: { messages } });
    }
    if (url.includes('/characters/')) return Promise.resolve({ data: { id: 'Gojo', name: '悟' } });
    return Promise.resolve({ data: { accounts: [], messages: [], vision: true } });
  });
  (axios.post as jest.Mock).mockImplementation((url: string) => {
    if (url.includes('/chat/proactive')) {
      posted = true;
      return Promise.resolve({ data: { emotion: '平静', messages: [{ jp: '不要直接插入', zh: '本地不要出现' }] } });
    }
    if (url.includes('/tts/resynth')) return Promise.resolve({ data: { audio_b64: 'a'.repeat(120) } });
    return Promise.resolve({ data: {} });
  });

  const chat = render(<ThemeProvider><ChatRoom /></ThemeProvider>);
  await waitFor(() => expect(chat.getByText('同步来的提醒')).toBeTruthy(), { timeout: 8000 });
  expect(chat.queryByText('不要直接插入')).toBeNull();
  expect(axios.post).toHaveBeenCalledWith('https://proactive.test/chat/proactive', expect.objectContaining({
    task_title: '喝水', mode: 'remind', character_id: 'Gojo',
  }));
  fireEvent.press(chat.getByLabelText('重播'));
  await waitFor(() => expect(axios.post).toHaveBeenCalledWith(
    'https://proactive.test/tts/resynth',
    expect.objectContaining({ text: '同步来的提醒', character_id: 'Gojo' }),
  ));
  chat.unmount();
});

test('switching accounts stops the task check before the reply is stored', async () => {
  await AsyncStorage.clear();
  await setServerUrl('https://proactive-switch.test');
  await adoptSession({
    token: 'token-a', id: 'user-a', username: 'a', isAdmin: false,
    serverOrigin: 'https://proactive-switch.test',
  });
  let posted = false;
  let release: (value: unknown) => void = () => {};
  (axios.get as jest.Mock).mockImplementation((url: string, config?: { params?: { after_id?: number } }) => {
    if (url.includes('/tasks')) return Promise.resolve({ data: { tasks: [dueTask()] } });
    if (url.includes('/chat/messages')) {
      const after = config?.params?.after_id || 0;
      const messages = posted && after < 9 ? [{ id: 9, role: 'assistant', jp: '同步来的提醒', zh: '喝水吧' }] : [];
      return Promise.resolve({ data: { messages } });
    }
    if (url.includes('/characters/')) return Promise.resolve({ data: { id: 'Gojo', name: '悟' } });
    return Promise.resolve({ data: { accounts: [], messages: [], vision: true } });
  });
  (axios.post as jest.Mock).mockImplementation((url: string) => {
    if (!url.includes('/chat/proactive')) return Promise.resolve({ data: {} });
    posted = true;
    return new Promise((resolve) => { release = resolve; });
  });

  const chat = render(<ThemeProvider><ChatRoom /></ThemeProvider>);
  await waitFor(() => expect(axios.post).toHaveBeenCalled(), { timeout: 8000 });
  await act(async () => {
    await adoptSession({
      token: 'token-b', id: 'user-b', username: 'b', isAdmin: false,
      serverOrigin: 'https://proactive-switch.test',
    });
  });
  await act(async () => {
    release({ data: { messages: [{ jp: '不要直接插入', zh: '本地不要出现' }] } });
    await new Promise((resolve) => setImmediate(resolve));
  });

  const mine = messageKey({ server: SERVER_URL, user: 'user-a', id: 'Gojo' });
  const other = messageKey({ server: SERVER_URL, user: 'user-b', id: 'Gojo' });
  expect(await AsyncStorage.getItem(other)).toBeNull();
  expect((await AsyncStorage.getItem(mine)) || '').not.toContain('同步来的提醒');
  chat.unmount();
  adoptUser('');
});
