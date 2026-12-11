import React from 'react';
import { fireEvent, render } from '@testing-library/react-native';
import LoginScreen from '../app/login';
import { DEFAULT_SERVER_URL } from '../constants/theme';

jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn() }),
}));

test('server address stays folded under advanced', () => {
  expect(DEFAULT_SERVER_URL).toBe(
    process.env.EXPO_PUBLIC_API_URL || 'https://core.dreamlightgj.com',
  );
  const ui = render(<LoginScreen />);
  expect(ui.queryByPlaceholderText('后端地址 https://...')).toBeNull();
  fireEvent.press(ui.getByText('高级'));
  expect(ui.getByPlaceholderText('后端地址 https://...')).toBeTruthy();
});
