import React from 'react';
import { act, fireEvent, render, waitFor } from '@testing-library/react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import LoginScreen from '../app/login';
import RegisterScreen from '../app/register';
import { DEFAULT_SERVER_URL, SERVER_URL, setServerUrl } from '../constants/theme';
import { api } from '../services/api';
import { ThemeProvider } from '../theme';

jest.mock('expo-font', () => ({
  useFonts: () => [true, null],
}));

const mockRouter = { push: jest.fn(), replace: jest.fn(), back: jest.fn(), canGoBack: () => false };
jest.mock('expo-router', () => ({
  useRouter: () => mockRouter,
}));

const metrics = {
  insets: { top: 0, bottom: 12, left: 0, right: 0 },
  frame: { x: 0, y: 0, width: 390, height: 844 },
};

async function renderReady(children: React.ReactElement) {
  const ui = render(
    <SafeAreaProvider initialMetrics={metrics}>
      <ThemeProvider>{children}</ThemeProvider>
    </SafeAreaProvider>,
  );
  await act(async () => { await Promise.resolve(); });
  return ui;
}

beforeEach(async () => {
  await AsyncStorage.clear();
  await setServerUrl(DEFAULT_SERVER_URL);
  mockRouter.push.mockClear();
  (api.post as jest.Mock).mockReset();
});

test('the server address stays visible and advanced edits use the same check', async () => {
  const ui = await renderReady(<LoginScreen />);
  expect(ui.getByText('Dreamlight')).toBeTruthy();
  expect(ui.getByLabelText('Dreamlight')).toBeTruthy();
  const username = ui.getByPlaceholderText('你的用户名');
  expect(username.props.autoCapitalize).toBe('none');
  expect(username.props.autoCorrect).toBe(false);
  expect(username.props.autoComplete).toBe('username');
  expect(username.props.textContentType).toBe('username');
  const password = ui.getByPlaceholderText('至少 8 位');
  expect(password.props.autoComplete).toBe('password');
  expect(password.props.textContentType).toBe('password');
  expect(password.props.secureTextEntry).toBe(true);
  expect(ui.getByText('欢迎回来，他在等你')).toBeTruthy();
  expect(ui.getByText(SERVER_URL)).toBeTruthy();
  expect(ui.queryByPlaceholderText('后端地址 https://...')).toBeNull();
  expect(ui.queryByText('恢复默认')).toBeNull();

  fireEvent.press(ui.getByText('高级'));
  fireEvent.changeText(ui.getByPlaceholderText('后端地址 https://...'), 'not a url');
  fireEvent.changeText(ui.getByPlaceholderText('你的用户名'), 'ada');
  fireEvent.changeText(ui.getByPlaceholderText('至少 8 位'), '12345678');
  fireEvent.press(ui.getByText('登录'));
  expect(ui.getByTestId('auth-error').props.children).toMatch(/https?:\/\//);
  expect(api.post).not.toHaveBeenCalled();
});

test('a saved non-default server can be restored', async () => {
  await setServerUrl('https://old.example');
  const ui = await renderReady(<LoginScreen />);
  expect(ui.getByText('https://old.example')).toBeTruthy();
  expect(ui.getByText('当前不是默认服务器。如果登录失败，先恢复默认再试。')).toBeTruthy();
  fireEvent.press(ui.getByText('恢复默认'));
  await waitFor(() => expect(ui.getByText(DEFAULT_SERVER_URL)).toBeTruthy());
  expect(await AsyncStorage.getItem('server_url')).toBe(DEFAULT_SERVER_URL);
});

test('a wrong password says so, and a dead server names the address', async () => {
  const ui = await renderReady(<LoginScreen />);
  fireEvent.changeText(ui.getByPlaceholderText('你的用户名'), 'ada');
  fireEvent.changeText(ui.getByPlaceholderText('至少 8 位'), '12345678');
  (api.post as jest.Mock).mockRejectedValueOnce({ response: { status: 401, data: { error: 'nope' } } });
  fireEvent.press(ui.getByText('登录'));
  await waitFor(() => expect(ui.getByText('用户名或密码错误')).toBeTruthy());

  (api.post as jest.Mock).mockRejectedValueOnce(new Error('Network Error'));
  fireEvent.press(ui.getByText('登录'));
  await waitFor(() => expect(ui.getByText(/连不上服务器/)).toBeTruthy());
  const message = ui.getByTestId('auth-error').props.children;
  expect(String(message)).toContain('连不上服务器');
  expect(String(message)).toContain(DEFAULT_SERVER_URL);
});

test('register blocks a mismatched password and links the agreements', async () => {
  const ui = await renderReady(<RegisterScreen />);
  fireEvent.changeText(ui.getByPlaceholderText('向朋友或管理员要一个'), 'invite');
  fireEvent.changeText(ui.getByPlaceholderText('3~32 位'), 'ada');
  fireEvent.changeText(ui.getByPlaceholderText('至少 8 位'), '12345678');
  fireEvent.changeText(ui.getByPlaceholderText('再输一次'), '12345679');
  expect(ui.getByText('两次密码不一致')).toBeTruthy();
  fireEvent.press(ui.getByText('注册并登录'));
  expect(api.post).not.toHaveBeenCalled();

  fireEvent.press(ui.getByText('用户协议'));
  fireEvent.press(ui.getByText('隐私政策'));
  expect(mockRouter.push).toHaveBeenCalledWith('/terms');
  expect(mockRouter.push).toHaveBeenCalledWith('/privacy');
});
