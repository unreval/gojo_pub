import React from 'react';
import { act, render, waitFor } from '@testing-library/react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import ChatListScreen from '../app/(tabs)/chat';
import { adoptUser } from '../constants/theme';
import { api } from '../services/api';
import { ThemeProvider } from '../theme';

jest.mock('expo-font', () => ({ useFonts: () => [true, null] }));
jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn() }),
  useFocusEffect: (effect: () => void | (() => void)) => {
    const ReactLib = require('react');
    ReactLib.useEffect(effect, []);
  },
}));

const metrics = {
  insets: { top: 0, bottom: 12, left: 0, right: 0 },
  frame: { x: 0, y: 0, width: 390, height: 844 },
};

beforeEach(async () => {
  await AsyncStorage.clear();
  adoptUser('user-a');
  (api.get as jest.Mock).mockReset();
});

afterAll(() => adoptUser(''));

test('the message list shows the name and last line, never the character id', async () => {
  (api.get as jest.Mock).mockImplementation((url: string) => {
    if (String(url).endsWith('/characters')) {
      return Promise.resolve({
        data: { characters: [{ id: 'c_secretid12', name: '五条悟', greeting: '@c_secretid12' }] },
      });
    }
    return Promise.resolve({ data: { messages: [] } });
  });
  const ui = render(
    <SafeAreaProvider initialMetrics={metrics}>
      <ThemeProvider><ChatListScreen /></ThemeProvider>
    </SafeAreaProvider>,
  );
  await act(async () => { await Promise.resolve(); });
  await waitFor(() => expect(ui.getByText('五条悟')).toBeTruthy());
  expect(ui.queryByText('c_secretid12')).toBeNull();
  expect(ui.queryByText('@c_secretid12')).toBeNull();
  expect(ui.getByText('还没有消息')).toBeTruthy();
});

test('a server status is not described as a dead connection', async () => {
  (api.get as jest.Mock).mockRejectedValue({ response: { status: 500 } });
  const ui = render(
    <SafeAreaProvider initialMetrics={metrics}>
      <ThemeProvider><ChatListScreen /></ThemeProvider>
    </SafeAreaProvider>,
  );
  await act(async () => { await Promise.resolve(); });
  await waitFor(() => expect(ui.getByText('服务器返回错误（500）')).toBeTruthy());
  expect(ui.queryByText(/连不上/)).toBeNull();
});
