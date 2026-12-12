import React from 'react';
import { Pressable, Text } from 'react-native';
import { act, fireEvent, render } from '@testing-library/react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { ThemeProvider, useTheme } from '../theme';
import { GlassBar } from '../components/ui/GlassBar';
import { GlassCard } from '../components/ui/GlassCard';
import { Button } from '../components/ui/Button';
import { TextField } from '../components/ui/TextField';
import { Toggle } from '../components/ui/Toggle';
import { Avatar } from '../components/ui/Avatar';
import { StatusDot } from '../components/ui/StatusDot';
import { EmptyState } from '../components/ui/EmptyState';
import { Placeholder } from '../components/ui/Placeholder';
import { Sheet } from '../components/ui/Sheet';

jest.mock('expo-font', () => ({
  useFonts: () => [true, null],
}));

jest.mock('expo-blur', () => {
  const React = require('react');
  const { View } = require('react-native');
  return {
    BlurView: ({ children, ...props }: { children?: React.ReactNode }) => React.createElement(View, props, children),
  };
});

const metrics = {
  insets: { top: 0, bottom: 12, left: 0, right: 0 },
  frame: { x: 0, y: 0, width: 390, height: 844 },
};

beforeEach(async () => {
  await AsyncStorage.clear();
});

function wrap(children: React.ReactElement) {
  return (
    <SafeAreaProvider initialMetrics={metrics}>
      <ThemeProvider>{children}</ThemeProvider>
    </SafeAreaProvider>
  );
}

async function renderReady(children: React.ReactElement) {
  const ui = render(wrap(children));
  await act(async () => {
    await Promise.resolve();
  });
  return ui;
}

function Surfaces() {
  const theme = useTheme();
  return (
    <>
      <GlassCard testID="card"><Text>卡片</Text></GlassCard>
      <GlassBar><Text>栏</Text></GlassBar>
      <Pressable testID="dim" onPress={() => theme.setReduceTransparency(true)} />
    </>
  );
}

test('cards stay flat and bars use blur until transparency is reduced', async () => {
  const ui = await renderReady(<Surfaces />);
  expect(ui.getByTestId('card')).toBeTruthy();
  expect(ui.getAllByTestId('blur-surface')).toHaveLength(1);
  fireEvent.press(ui.getByTestId('dim'));
  expect(ui.queryByTestId('blur-surface')).toBeNull();
});

test('password field toggles visibility', async () => {
  const ui = await renderReady(
    <TextField label="密码" value="secret" onChangeText={() => {}} secureTextEntry testID="pw" />,
  );
  expect(ui.getByTestId('pw').props.secureTextEntry).toBe(true);
  fireEvent.press(ui.getByLabelText('显示密码'));
  expect(ui.getByTestId('pw').props.secureTextEntry).toBe(false);
  fireEvent.press(ui.getByLabelText('隐藏密码'));
  expect(ui.getByTestId('pw').props.secureTextEntry).toBe(true);
});

test('button, toggle, avatar, status and empty state', async () => {
  const onPress = jest.fn();
  const onToggle = jest.fn();
  const ui = await renderReady(
    <>
      <Button label="登录" onPress={onPress} />
      <Toggle label="减少透明效果" value={false} onValueChange={onToggle} />
      <Avatar name="悟" />
      <StatusDot status="busy" />
      <EmptyState title="今天还没有日程" message="空的" />
    </>,
  );
  fireEvent.press(ui.getByText('登录'));
  expect(onPress).toHaveBeenCalledTimes(1);
  fireEvent.press(ui.getByRole('switch'));
  expect(onToggle).toHaveBeenCalledWith(true);
  expect(ui.getByText('悟')).toBeTruthy();
  expect(ui.getByLabelText('忙')).toBeTruthy();
  expect(ui.getByText('今天还没有日程')).toBeTruthy();
});

test('placeholder page shows the design title and a coming soon line', async () => {
  const ui = await renderReady(<Placeholder title="朋友圈" />);
  expect(ui.getByText('朋友圈')).toBeTruthy();
  expect(ui.getByText('即将上线')).toBeTruthy();
});

test('sheet is a blurred bottom layer', async () => {
  const ui = await renderReady(
    <Sheet visible onClose={() => {}} title="小工具">
      <Text>记忆</Text>
    </Sheet>,
  );
  expect(ui.getByText('小工具')).toBeTruthy();
  expect(ui.getByText('记忆')).toBeTruthy();
  expect(ui.getByTestId('blur-surface')).toBeTruthy();
});
