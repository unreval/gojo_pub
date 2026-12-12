import { Platform } from 'react-native';
import { KleeOne_400Regular } from '@expo-google-fonts/klee-one/400Regular';

/**
 * 只打包 Klee One 400（日文正文，约 7.56 MB）。
 * 不要从 `@expo-google-fonts/klee-one` 根入口导入，那个文件会把 600 也 require 进来。
 *
 * Noto Serif SC 600 单文件约 14.12 MB。和 Klee One 加在一起超过 15 MB，
 * 所以标题不用它，改用系统衬线。
 */
export const kleeOneRegular = KleeOne_400Regular;

export const FONT_JAPANESE = 'KleeOne_400Regular';

export const FONT_TITLE = Platform.OS === 'ios' ? 'Georgia' : 'serif';

export const fontMap = {
  [FONT_JAPANESE]: kleeOneRegular,
};
