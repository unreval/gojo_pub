import React from 'react';
import { StyleSheet, View } from 'react-native';
import { useTheme } from '../../theme/ThemeProvider';

type Props = {
  status: 'busy' | 'free';
  size?: number;
};

/** 红 = 忙，绿 = 有空。这一期页面可以先不挂数据。 */
export function StatusDot({ status, size = 14 }: Props) {
  const { colors } = useTheme();
  const tone = status === 'busy' ? colors.busy : colors.free;
  return (
    <View
      accessibilityLabel={status === 'busy' ? '忙' : '有空'}
      style={[
        styles.dot,
        {
          width: size,
          height: size,
          borderRadius: size / 2,
          backgroundColor: tone,
          borderColor: colors.bg,
        },
      ]}
    />
  );
}

const styles = StyleSheet.create({
  dot: { borderWidth: 2 },
});
