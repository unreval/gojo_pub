import fs from 'fs';
import path from 'path';
import React from 'react';
import { Appearance, Pressable, Text, View } from 'react-native';
import { fireEvent, render, waitFor } from '@testing-library/react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';

import { ThemeProvider, useTheme, palette, ACCENTS, THEME_STORAGE_KEY, parsePrefs } from '../theme';

jest.mock('expo-font', () => ({
  useFonts: () => [true, null],
}));

function Probe() {
  const theme = useTheme();
  return (
    <View>
      <Text testID="bg">{theme.colors.bg}</Text>
      <Text testID="accent">{theme.colors.accent}</Text>
      <Text testID="mode">{theme.resolvedMode}</Text>
      <Text testID="scale">{String(theme.type.title)}</Text>
      <Text testID="hydrated">{theme.hydrated ? 'yes' : 'no'}</Text>
      <Text testID="titleFont">{theme.fonts.title}</Text>
      <Text testID="ja">{theme.fonts.japanese ?? 'system'}</Text>
      <Pressable testID="system" onPress={() => theme.setMode('system')} />
      <Pressable testID="green" onPress={() => theme.setAccent('green')} />
      <Pressable testID="large" onPress={() => theme.setFontScale('large')} />
      <Pressable testID="dim" onPress={() => theme.setReduceTransparency(true)} />
    </View>
  );
}

beforeEach(async () => {
  await AsyncStorage.clear();
  jest.spyOn(Appearance, 'getColorScheme').mockReturnValue('dark');
  jest.spyOn(Appearance, 'addChangeListener').mockReturnValue({ remove: jest.fn() });
});

afterEach(() => {
  jest.restoreAllMocks();
});

function hexes(value: unknown, found: string[] = []): string[] {
  if (typeof value === 'string') {
    const matches = value.match(/#[0-9a-fA-F]{3,8}/g) || [];
    for (const hex of matches) {
      const body = hex.slice(1).toLowerCase();
      if (body === 'fff' || body === 'ffffff' || body === '000' || body === '000000') found.push(hex);
    }
    return found;
  }
  if (value && typeof value === 'object') {
    for (const item of Object.values(value as Record<string, unknown>)) hexes(item, found);
  }
  return found;
}

test('theme colors match the design and avoid pure black and white', () => {
  expect(ACCENTS.blue).toMatchObject({ name: '雾蓝', light: '#3E6E9C', dark: '#8DB0D3', tintLight: '#C6D6E4', tintDark: '#2A4058' });
  expect(ACCENTS.purple).toMatchObject({ name: '藤紫', light: '#6B5B95', dark: '#AD9FD3', tintLight: '#D5CFE2', tintDark: '#3A3352' });
  expect(ACCENTS.red).toMatchObject({ name: '豆沙红', light: '#A65D5D', dark: '#D49595', tintLight: '#E6D2CF', tintDark: '#4A2E30' });
  expect(ACCENTS.green).toMatchObject({ name: '松绿', light: '#3F7A64', dark: '#86BBA4', tintLight: '#CDDCD3', tintDark: '#2A4339' });
  expect(ACCENTS.amber).toMatchObject({ name: '琥珀', light: '#946425', dark: '#D6AB72', tintLight: '#EBDDC4', tintDark: '#4A3A24' });

  const light = palette('light', 'blue');
  expect(light.bg).toBe('#EEF0F2');
  expect(light.text).toBe('#24303D');
  expect(light.sub).toBe('#4A5868');
  expect(light.glass).toBe('rgba(255,255,255,0.50)');
  expect(light.bubbleUser).toBe('rgba(62,110,156,0.82)');
  expect(light.mist2).toBe('#E6DAD3');
  expect(light.mist3).toBe('#EFE9DA');

  const dark = palette('dark', 'purple');
  expect(dark.bg).toBe('#15181D');
  expect(dark.text).toBe('#E4E6EA');
  expect(dark.sub).toBe('#9AA3AE');
  expect(dark.accent).toBe('#AD9FD3');
  expect(dark.onAccent).toBe('#15181D');
  expect(dark.bubble).toBe('rgba(255,255,255,0.08)');

  const bad: string[] = [];
  for (const accent of Object.keys(ACCENTS) as (keyof typeof ACCENTS)[]) {
    hexes(palette('light', accent), bad);
    hexes(palette('dark', accent), bad);
  }
  expect(bad).toEqual([]);
});

test('appearance is stored globally and survives a remount', async () => {
  const first = render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  );
  await waitFor(() => expect(first.getByTestId('hydrated').props.children).toBe('yes'));
  expect(first.getByTestId('bg').props.children).toBe('#EEF0F2');
  expect(first.getByTestId('titleFont').props.children).toBe('Georgia');
  expect(first.getByTestId('ja').props.children).toBe('KleeOne_400Regular');

  fireEvent.press(first.getByTestId('system'));
  fireEvent.press(first.getByTestId('green'));
  fireEvent.press(first.getByTestId('large'));
  fireEvent.press(first.getByTestId('dim'));
  expect(first.getByTestId('bg').props.children).toBe('#15181D');
  expect(first.getByTestId('accent').props.children).toBe('#86BBA4');
  expect(first.getByTestId('scale').props.children).toBe('26');

  const saved = await AsyncStorage.getItem(THEME_STORAGE_KEY);
  expect(THEME_STORAGE_KEY).toBe('dreamlight.appearance');
  expect(saved).toContain('"mode":"system"');
  expect(saved).toContain('"accent":"green"');
  expect(saved).toContain('"fontScale":"large"');
  expect(saved).toContain('"reduceTransparency":true');
  const keys = (AsyncStorage.setItem as jest.Mock).mock.calls.map((call) => call[0]);
  expect(keys.every((key) => key === THEME_STORAGE_KEY)).toBe(true);

  first.unmount();
  const second = render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  );
  await waitFor(() => expect(second.getByTestId('accent').props.children).toBe('#86BBA4'));
  expect(second.getByTestId('mode').props.children).toBe('dark');
  expect(second.getByTestId('scale').props.children).toBe('26');
});

test('broken appearance json falls back to mist blue and light mode', async () => {
  await AsyncStorage.setItem(THEME_STORAGE_KEY, '{');
  expect(parsePrefs('{')).toMatchObject({ mode: 'light', accent: 'blue', fontScale: 'medium', reduceTransparency: false });
  const ui = render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  );
  await waitFor(() => expect(ui.getByTestId('hydrated').props.children).toBe('yes'));
  expect(ui.getByTestId('bg').props.children).toBe('#EEF0F2');
  expect(ui.getByTestId('accent').props.children).toBe('#3E6E9C');
});

test('useTheme outside the provider throws', () => {
  function Bare() {
    useTheme();
    return null;
  }
  expect(() => render(<Bare />)).toThrow(/ThemeProvider/);
});

test('fonts stay on the 400 weight and titles use a system serif', () => {
  const fonts = fs.readFileSync(path.join(__dirname, '../theme/fonts.ts'), 'utf8');
  const storage = fs.readFileSync(path.join(__dirname, '../theme/storage.ts'), 'utf8');
  expect(fonts).toContain('@expo-google-fonts/klee-one/400Regular');
  expect(fonts).not.toMatch(/klee-one['"]/);
  expect(fonts).not.toContain('600SemiBold');
  expect(fonts).not.toContain('noto-serif');
  expect(fonts).toContain('Georgia');
  expect(fonts).toContain('serif');
  expect(storage).not.toContain('scopedKey');
});
