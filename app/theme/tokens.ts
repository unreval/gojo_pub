/** 颜色以 docs/design/ThemeSettings.dc.html 为准，雾状底对照 GlassHome / DarkHome。 */

export const ACCENT_IDS = ['blue', 'purple', 'red', 'green', 'amber'] as const;
export type AccentId = (typeof ACCENT_IDS)[number];

export const MODES = ['light', 'dark', 'system'] as const;
export type ThemeMode = (typeof MODES)[number];

export const FONT_SCALES = ['small', 'medium', 'large'] as const;
export type FontScale = (typeof FONT_SCALES)[number];

export type Accent = {
  id: AccentId;
  name: string;
  light: string;
  dark: string;
  tintLight: string;
  tintDark: string;
  /** DarkHome 第二、第三块雾的颜色。浅色两块是各主题共用的。 */
  mistDark2: string;
  mistDark3: string;
};

export const ACCENTS: Record<AccentId, Accent> = {
  blue: { id: 'blue', name: '雾蓝', light: '#3E6E9C', dark: '#8DB0D3', tintLight: '#C6D6E4', tintDark: '#2A4058', mistDark2: '#3A3352', mistDark3: '#2E3A44' },
  purple: { id: 'purple', name: '藤紫', light: '#6B5B95', dark: '#AD9FD3', tintLight: '#D5CFE2', tintDark: '#3A3352', mistDark2: '#4A2E3E', mistDark3: '#2E3044' },
  red: { id: 'red', name: '豆沙红', light: '#A65D5D', dark: '#D49595', tintLight: '#E6D2CF', tintDark: '#4A2E30', mistDark2: '#3E2E3A', mistDark3: '#44362E' },
  green: { id: 'green', name: '松绿', light: '#3F7A64', dark: '#86BBA4', tintLight: '#CDDCD3', tintDark: '#2A4339', mistDark2: '#2A3A44', mistDark3: '#3A402C' },
  amber: { id: 'amber', name: '琥珀', light: '#946425', dark: '#D6AB72', tintLight: '#EBDDC4', tintDark: '#4A3A24', mistDark2: '#45302A', mistDark3: '#2E3A3A' },
};

export const MODE_LABEL: Record<ThemeMode, string> = {
  light: '浅色',
  dark: '深夜',
  system: '跟随系统',
};

export const FONT_SCALE_LABEL: Record<FontScale, string> = {
  small: '小',
  medium: '中',
  large: '大',
};

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 22, xxl: 28 } as const;

export const radius = { sm: 12, md: 14, lg: 20, xl: 24, pill: 26, bar: 28 } as const;

export const TYPE: Record<FontScale, { body: number; title: number; caption: number; ja: number; line: number }> = {
  small: { body: 14, title: 20, caption: 12, ja: 15, line: 22 },
  medium: { body: 16, title: 22, caption: 13, ja: 16, line: 26 },
  large: { body: 18, title: 26, caption: 15, ja: 18, line: 30 },
};

export type ThemeColors = {
  bg: string;
  text: string;
  sub: string;
  accent: string;
  onAccent: string;
  ink: string;
  onInk: string;
  glass: string;
  line: string;
  divider: string;
  bubble: string;
  bubbleUser: string;
  soft: string;
  field: string;
  fieldLine: string;
  placeholder: string;
  opaque: string;
  fieldOpaque: string;
  trackOff: string;
  shadowColor: string;
  shadowOpacity: number;
  segmentOn: string;
  busy: string;
  free: string;
  badge: string;
  onBadge: string;
  danger: string;
  scrim: string;
  mist1: string;
  mist2: string;
  mist3: string;
};

function rgba(hex: string, alpha: number): string {
  const n = hex.slice(1);
  const r = parseInt(n.slice(0, 2), 16);
  const g = parseInt(n.slice(2, 4), 16);
  const b = parseInt(n.slice(4, 6), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

/** 浅色 / 深夜各一套。实色避开纯白和纯黑。 */
export function palette(mode: 'light' | 'dark', accentId: AccentId): ThemeColors {
  const accent = ACCENTS[accentId];
  const tone = mode === 'dark' ? accent.dark : accent.light;
  if (mode === 'dark') {
    return {
      bg: '#15181D',
      text: '#E4E6EA',
      sub: '#9AA3AE',
      accent: tone,
      onAccent: '#15181D',
      ink: '#E4E6EA',
      onInk: '#15181D',
      glass: 'rgba(255,255,255,0.06)',
      line: 'rgba(255,255,255,0.10)',
      divider: 'rgba(255,255,255,0.07)',
      bubble: 'rgba(255,255,255,0.08)',
      bubbleUser: tone,
      soft: 'rgba(255,255,255,0.12)',
      field: 'rgba(255,255,255,0.08)',
      fieldLine: 'rgba(255,255,255,0.10)',
      placeholder: '#8B949F',
      opaque: '#282A2F',
      fieldOpaque: '#2C3036',
      trackOff: 'rgba(255,255,255,0.16)',
      shadowColor: '#15181D',
      shadowOpacity: 0.45,
      segmentOn: 'rgba(255,255,255,0.14)',
      busy: '#D9483B',
      free: '#3FA36B',
      badge: '#D9483B',
      onBadge: '#F4F6F8',
      danger: '#D9483B',
      scrim: 'rgba(21,24,29,0.55)',
      mist1: accent.tintDark,
      mist2: accent.mistDark2,
      mist3: accent.mistDark3,
    };
  }
  return {
    bg: '#EEF0F2',
    text: '#24303D',
    sub: '#4A5868',
    accent: tone,
    onAccent: '#F4F6F8',
    ink: '#24303D',
    onInk: '#F4F6F8',
    glass: 'rgba(255,255,255,0.50)',
    line: 'rgba(255,255,255,0.90)',
    divider: 'rgba(36,48,61,0.07)',
    bubble: 'rgba(255,255,255,0.80)',
    bubbleUser: rgba(tone, 0.82),
    soft: accent.tintLight,
    field: 'rgba(255,255,255,0.75)',
    fieldLine: 'rgba(255,255,255,0.95)',
    placeholder: '#6A7684',
    opaque: '#F7F8F9',
    fieldOpaque: '#F7F8F9',
      trackOff: 'rgba(36,48,61,0.16)',
      shadowColor: '#283C5A',
      shadowOpacity: 0.1,
    segmentOn: 'rgba(255,255,255,0.95)',
    busy: '#D9483B',
    free: '#3FA36B',
    badge: '#D9483B',
    onBadge: '#F4F6F8',
    danger: '#D9483B',
    scrim: 'rgba(21,24,29,0.28)',
    mist1: accent.tintLight,
    mist2: '#E6DAD3',
    mist3: '#EFE9DA',
  };
}
