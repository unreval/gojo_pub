import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { space } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';
import { AppBackground } from './AppBackground';

type Props = {
  title: string;
};

/** 第一期占位页：设计稿标题 + 「即将上线」。 */
export function Placeholder({ title }: Props) {
  const { colors, fonts, type } = useTheme();
  return (
    <AppBackground>
      <View style={styles.center}>
        <Text accessibilityRole="header" style={{ fontFamily: fonts.title, fontSize: type.title, color: colors.text }}>
          {title}
        </Text>
        <Text style={{ marginTop: space.sm, fontSize: type.body, color: colors.sub }}>即将上线</Text>
      </View>
    </AppBackground>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: space.xl },
});
