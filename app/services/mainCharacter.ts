import AsyncStorage from '@react-native-async-storage/async-storage';
import { normalizeServer } from './characterStorage';

const key = (server: string, user: string) => `main_character:${normalizeServer(server)}:${user}`;

export async function readMainCharacterId(server: string, user: string): Promise<string | null> {
  return AsyncStorage.getItem(key(server, user));
}

export async function writeMainCharacterId(server: string, user: string, id: string): Promise<void> {
  await AsyncStorage.setItem(key(server, user), id);
}

export function pickMain<T extends { id: string }>(characters: T[], saved: string | null): T | null {
  if (!characters.length) return null;
  return characters.find((item) => item.id === saved) || characters[0];
}
