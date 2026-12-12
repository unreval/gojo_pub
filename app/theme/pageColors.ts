import { useMemo } from 'react';
import { useTheme } from './ThemeProvider';

/** 旧页面还在用 C.bg / C.card 这一套字段，这里按当前主题填上，避免浅色页配深色底。 */
export type PageColors = {
  bg: string;
  card: string;
  card2: string;
  border: string;
  accent: string;
  accent2: string;
  accentDim: string;
  text: string;
  textDim: string;
  textMute: string;
  userBubble: string;
  expense: string;
  income: string;
  status: 'light-content' | 'dark-content';
};

export function usePageColors(): PageColors {
  const { colors, resolvedMode } = useTheme();
  return useMemo(
    () => ({
      bg: colors.bg,
      card: colors.opaque,
      card2: colors.fieldOpaque,
      border: colors.divider,
      accent: colors.accent,
      accent2: colors.accent,
      accentDim: colors.accent,
      text: colors.text,
      textDim: colors.sub,
      textMute: colors.placeholder,
      userBubble: colors.bubbleUser,
      expense: colors.danger,
      income: colors.free,
      status: resolvedMode === 'dark' ? 'light-content' : 'dark-content',
    }),
    [colors, resolvedMode],
  );
}
