import AsyncStorage from '@react-native-async-storage/async-storage';
import { ACCENT_IDS, AccentId, FONT_SCALES, FontScale, MODES, ThemeMode } from './tokens';

/**
 * 外观是整台设备共用的，不按服务器、不按用户隔离。
 * 不要按用户或服务器分成不同的键。
 */
export const THEME_STORAGE_KEY = 'dreamlight.appearance';

export type AppearancePrefs = {
  mode: ThemeMode;
  accent: AccentId;
  fontScale: FontScale;
  reduceTransparency: boolean;
};

export const DEFAULT_PREFS: AppearancePrefs = {
  mode: 'light',
  accent: 'blue',
  fontScale: 'medium',
  reduceTransparency: false,
};

function oneOf<T extends string>(value: unknown, allowed: readonly T[], fallback: T): T {
  return typeof value === 'string' && (allowed as readonly string[]).includes(value) ? (value as T) : fallback;
}

/** 坏数据退回默认，不抛错。 */
export function parsePrefs(raw: string | null): AppearancePrefs {
  if (!raw) return { ...DEFAULT_PREFS };
  try {
    const data = JSON.parse(raw) as Partial<AppearancePrefs>;
    if (!data || typeof data !== 'object') return { ...DEFAULT_PREFS };
    return {
      mode: oneOf(data.mode, MODES, DEFAULT_PREFS.mode),
      accent: oneOf(data.accent, ACCENT_IDS, DEFAULT_PREFS.accent),
      fontScale: oneOf(data.fontScale, FONT_SCALES, DEFAULT_PREFS.fontScale),
      reduceTransparency: data.reduceTransparency === true,
    };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

export async function loadPrefs(): Promise<AppearancePrefs> {
  try {
    return parsePrefs(await AsyncStorage.getItem(THEME_STORAGE_KEY));
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

export async function savePrefs(prefs: AppearancePrefs): Promise<void> {
  await AsyncStorage.setItem(THEME_STORAGE_KEY, JSON.stringify(prefs));
}
