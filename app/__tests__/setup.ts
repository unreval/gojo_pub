jest.mock('@react-native-async-storage/async-storage', () => require('@react-native-async-storage/async-storage/jest/async-storage-mock'));
jest.mock('expo-file-system/legacy', () => ({
  documentDirectory: 'file:///documents/', EncodingType: { Base64: 'base64' },
  getInfoAsync: jest.fn(async () => ({ exists: false })),
  makeDirectoryAsync: jest.fn(async () => {}),
  readDirectoryAsync: jest.fn(async () => []),
  deleteAsync: jest.fn(async () => {}), copyAsync: jest.fn(async () => {}),
  writeAsStringAsync: jest.fn(async () => {}),
}));
jest.mock('expo-notifications', () => ({
  getAllScheduledNotificationsAsync: jest.fn(async () => []),
  getPresentedNotificationsAsync: jest.fn(async () => []),
  cancelScheduledNotificationAsync: jest.fn(async () => {}),
  dismissNotificationAsync: jest.fn(async () => {}),
  getExpoPushTokenAsync: jest.fn(async () => ({ data: 'ExponentPushToken[device]' })),
}));
jest.mock('axios', () => {
  const remember = (kind: string) => (...fns: unknown[]) => {
    const bag = ((globalThis as { __axiosHandlers?: Record<string, unknown[]> }).__axiosHandlers ||= {});
    const list = (bag[kind] ||= []);
    fns.forEach((fn) => { if (typeof fn === 'function') list.push(fn); });
    return 0;
  };
  const api = {
    get: jest.fn(),
    post: jest.fn(),
    put: jest.fn(),
    delete: jest.fn(),
    interceptors: {
      request: { use: jest.fn(remember('request')) },
      response: { use: jest.fn(remember('response')) },
    },
  };
  return { ...api, create: () => api };
});
jest.mock('expo-secure-store', () => {
  const mem = new Map<string, string>();
  return {
    getItemAsync: jest.fn(async (key: string) => mem.get(key) ?? null),
    setItemAsync: jest.fn(async (key: string, value: string) => { mem.set(key, value); }),
    deleteItemAsync: jest.fn(async (key: string) => { mem.delete(key); }),
  };
}, { virtual: true });
jest.mock('expo-crypto', () => ({ randomUUID: () => 'b2e34ba6-0919-44a1-8bc0-c3b8e5e843ce' }));
jest.mock('expo-font', () => ({ useFonts: () => [true, null] }));
jest.mock('@expo/vector-icons', () => {
  const React = require('react');
  const { Text } = require('react-native');
  const Icon = ({ name, ...props }: { name?: string }) => React.createElement(Text, props, name || '');
  return { Ionicons: Icon };
});
jest.mock('expo-blur', () => {
  const React = require('react');
  const { View } = require('react-native');
  return { BlurView: ({ children, ...props }: { children?: React.ReactNode }) => React.createElement(View, props, children) };
});
jest.mock('expo/fetch', () => ({
  fetch: jest.fn(async () => { throw new Error('stream unavailable'); }),
}));

beforeEach(() => {
  const streaming = require('expo/fetch') as { fetch: jest.Mock };
  streaming.fetch.mockReset();
  streaming.fetch.mockRejectedValue(new Error('stream unavailable'));
});
