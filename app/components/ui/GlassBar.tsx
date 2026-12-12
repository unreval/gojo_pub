import { BlurView } from 'expo-blur';
import React from 'react';
import { Platform, StyleSheet, View, ViewProps } from 'react-native';
import { useTheme } from '../../theme/ThemeProvider';

type Props = ViewProps & {
  /** 顶栏、底栏、弹层、加号面板才用。强度对应设计稿大约 22–24px 的模糊。 */
  intensity?: number;
};

/**
 * 顶栏、底栏、弹层。安卓用 dimezisBlurView。
 * 「减少透明效果」打开后换成不透明底色。
 */
export function GlassBar({ intensity = 48, style, children, testID, ...rest }: Props) {
  const { colors, reduceTransparency, resolvedMode } = useTheme();
  if (reduceTransparency) {
    return (
      <View
        {...rest}
        testID={testID}
        style={[styles.bar, { backgroundColor: colors.opaque, borderColor: colors.divider }, style]}
      >
        {children}
      </View>
    );
  }
  const androidBlur =
    Platform.OS === 'android'
      ? { experimentalBlurMethod: 'dimezisBlurView' as const, blurReductionFactor: 2 }
      : {};
  return (
    <BlurView
      intensity={intensity}
      tint={resolvedMode === 'dark' ? 'dark' : 'light'}
      {...androidBlur}
      {...rest}
      testID={testID ?? 'blur-surface'}
      style={[styles.bar, { backgroundColor: colors.glass, borderColor: colors.line }, style]}
    >
      {children}
    </BlurView>
  );
}

const styles = StyleSheet.create({
  bar: {
    overflow: 'hidden',
    borderWidth: 1,
  },
});
