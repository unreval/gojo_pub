import { useFonts } from 'expo-font';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { Appearance, ColorSchemeName } from 'react-native';
import { fontMap, FONT_JAPANESE, FONT_TITLE } from './fonts';
import { AppearancePrefs, DEFAULT_PREFS, loadPrefs, savePrefs } from './storage';
import { AccentId, FontScale, palette, ThemeColors, ThemeMode, TYPE } from './tokens';

export type Theme = {
  /** 用户选的模式。跟随系统时看 resolvedMode。 */
  mode: ThemeMode;
  resolvedMode: 'light' | 'dark';
  accent: AccentId;
  fontScale: FontScale;
  reduceTransparency: boolean;
  colors: ThemeColors;
  type: (typeof TYPE)['medium'];
  /** 标题：系统衬线。日文：Klee One 载入后才有，否则用系统字体。中文正文不指定字体。 */
  fonts: { title: string; japanese?: string };
  hydrated: boolean;
  setMode: (mode: ThemeMode) => void;
  setAccent: (accent: AccentId) => void;
  setFontScale: (fontScale: FontScale) => void;
  setReduceTransparency: (reduceTransparency: boolean) => void;
};

const ThemeContext = createContext<Theme | null>(null);

function resolveMode(mode: ThemeMode, scheme: ColorSchemeName): 'light' | 'dark' {
  if (mode === 'system') return scheme === 'dark' ? 'dark' : 'light';
  return mode;
}

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [prefs, setPrefs] = useState<AppearancePrefs>(DEFAULT_PREFS);
  const [hydrated, setHydrated] = useState(false);
  const [scheme, setScheme] = useState<ColorSchemeName>(Appearance.getColorScheme());
  const [fontsLoaded, fontError] = useFonts(fontMap);

  useEffect(() => {
    let alive = true;
    loadPrefs().then((next) => {
      if (!alive) return;
      setPrefs(next);
      setHydrated(true);
    });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    const sub = Appearance.addChangeListener(({ colorScheme }) => setScheme(colorScheme));
    return () => sub.remove();
  }, []);

  const update = useCallback((patch: Partial<AppearancePrefs>) => {
    setPrefs((prev) => {
      const next = { ...prev, ...patch };
      savePrefs(next).catch(() => {});
      return next;
    });
  }, []);

  const setMode = useCallback((mode: ThemeMode) => update({ mode }), [update]);
  const setAccent = useCallback((accent: AccentId) => update({ accent }), [update]);
  const setFontScale = useCallback((fontScale: FontScale) => update({ fontScale }), [update]);
  const setReduceTransparency = useCallback((reduceTransparency: boolean) => update({ reduceTransparency }), [update]);

  const resolvedMode = resolveMode(prefs.mode, scheme);
  const colors = useMemo(() => palette(resolvedMode, prefs.accent), [resolvedMode, prefs.accent]);
  const type = TYPE[prefs.fontScale];
  const fonts = useMemo(
    () => ({
      title: FONT_TITLE,
      japanese: fontsLoaded && !fontError ? FONT_JAPANESE : undefined,
    }),
    [fontsLoaded, fontError],
  );

  const value = useMemo<Theme>(
    () => ({
      mode: prefs.mode,
      resolvedMode,
      accent: prefs.accent,
      fontScale: prefs.fontScale,
      reduceTransparency: prefs.reduceTransparency,
      colors,
      type,
      fonts,
      hydrated,
      setMode,
      setAccent,
      setFontScale,
      setReduceTransparency,
    }),
    [prefs, resolvedMode, colors, type, fonts, hydrated, setMode, setAccent, setFontScale, setReduceTransparency],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): Theme {
  const value = useContext(ThemeContext);
  if (!value) throw new Error('useTheme 必须用在 ThemeProvider 里');
  return value;
}
