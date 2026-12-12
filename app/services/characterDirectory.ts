import AsyncStorage from '@react-native-async-storage/async-storage';
import { api } from './api';
import { normalizeServer } from './characterStorage';
import { describeRequestFailure } from './requestFailure';

export type ListedCharacter = {
  id: string;
  name: string;
  name_en?: string;
  avatar_url?: string;
  voice_id?: string;
  greeting?: string;
};

const cacheKey = (server: string, user: string) => `characters_v1:${normalizeServer(server)}:${user}`;

/** 成功就记下这份列表。失败时把上次的列表交回去，并说明是网络还是服务器状态码。 */
export async function loadCharacterDirectory(
  server: string,
  user: string,
): Promise<{ characters: ListedCharacter[]; error: string }> {
  try {
    const res = await api.get(`${server}/characters`, { timeout: 10000 });
    const characters = (res.data?.characters || []) as ListedCharacter[];
    await AsyncStorage.setItem(cacheKey(server, user), JSON.stringify(characters));
    return { characters, error: '' };
  } catch (error) {
    let characters: ListedCharacter[] = [];
    try {
      const raw = await AsyncStorage.getItem(cacheKey(server, user));
      if (raw) characters = JSON.parse(raw) as ListedCharacter[];
    } catch {
      characters = [];
    }
    return { characters, error: describeRequestFailure(error, server) };
  }
}
