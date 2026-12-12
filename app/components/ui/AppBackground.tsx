import React from 'react';
import { Image, StyleSheet, View, ViewProps } from 'react-native';
import { useTheme } from '../../theme/ThemeProvider';
import type { AccentId } from '../../theme/tokens';

const MIST: Record<'light' | 'dark', Record<AccentId, number>> = {
  light: {
    blue: require('../../assets/images/mist/light-blue.png'),
    purple: require('../../assets/images/mist/light-purple.png'),
    red: require('../../assets/images/mist/light-red.png'),
    green: require('../../assets/images/mist/light-green.png'),
    amber: require('../../assets/images/mist/light-amber.png'),
  },
  dark: {
    blue: require('../../assets/images/mist/dark-blue.png'),
    purple: require('../../assets/images/mist/dark-purple.png'),
    red: require('../../assets/images/mist/dark-red.png'),
    green: require('../../assets/images/mist/dark-green.png'),
    amber: require('../../assets/images/mist/dark-amber.png'),
  },
};

/** 浅灰底加预先画好的雾块。不用实时模糊。 */
export function AppBackground({ style, children, ...rest }: ViewProps) {
  const { colors, resolvedMode, accent } = useTheme();
  return (
    <View {...rest} style={[{ flex: 1, backgroundColor: colors.bg }, style]}>
      <View pointerEvents="none" style={StyleSheet.absoluteFill}>
        <Image source={MIST[resolvedMode][accent]} resizeMode="cover" style={StyleSheet.absoluteFill} />
      </View>
      {children}
    </View>
  );
}
