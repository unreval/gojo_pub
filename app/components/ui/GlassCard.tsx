import React from 'react';
import { StyleSheet, View, ViewProps } from 'react-native';
import { radius } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';

/** 列表卡片和气泡。半透明纯色加细边框，不用实时模糊。 */
export function GlassCard({ style, children, ...rest }: ViewProps) {
  const { colors, reduceTransparency } = useTheme();
  return (
    <View
      {...rest}
      style={[
        styles.card,
        {
          backgroundColor: reduceTransparency ? colors.opaque : colors.bubble,
          borderColor: reduceTransparency ? colors.divider : colors.line,
          shadowColor: colors.shadowColor,
          shadowOpacity: colors.shadowOpacity,
        },
        style,
      ]}
    >
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    borderWidth: 1,
    borderRadius: radius.lg,
    shadowOffset: { width: 0, height: 8 },
    shadowRadius: 18,
    elevation: 2,
  },
});
