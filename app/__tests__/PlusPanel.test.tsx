import fs from 'fs';
import path from 'path';
import React from 'react';
import { Alert } from 'react-native';
import { fireEvent, render } from '@testing-library/react-native';
import { PlusPanel } from '../components/chat/PlusPanel';
import { ThemeProvider } from '../theme';

test('vision off grays photo actions and does not open the picker', () => {
  const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => {});
  const onPhoto = jest.fn();
  const onCamera = jest.fn();
  const panel = render(
    <ThemeProvider>
      <PlusPanel vision={false} onPhoto={onPhoto} onCamera={onCamera} onDay={jest.fn()} onMemory={jest.fn()} />
    </ThemeProvider>,
  );
  fireEvent.press(panel.getByText('照片'));
  fireEvent.press(panel.getByText('拍摄'));
  expect(onPhoto).not.toHaveBeenCalled();
  expect(onCamera).not.toHaveBeenCalled();
  expect(alert).toHaveBeenCalledWith('当前模型不支持看图');
  panel.unmount();
});

test('library picker copies into the app directory and does not ask for full gallery access', () => {
  const src = fs.readFileSync(path.join(__dirname, '../services/chatImages.ts'), 'utf8');
  expect(src).not.toContain('requestMediaLibraryPermissionsAsync');
  expect(src).toContain('launchImageLibraryAsync');
  expect(src).toContain('copyAsync');
});
