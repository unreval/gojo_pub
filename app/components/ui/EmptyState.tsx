import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { space } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';

type Props = {
  title: string;
  message?: string;
};

export function EmptyState({ title, message }: Props) {
  const { colors, fonts, type } = useTheme();
  return (
    <View style={styles.wrap}>
      <Text style={{ fontFamily: fonts.title, fontSize: type.title, color: colors.text, textAlign: 'center' }}>{title}</Text>
      {message ? (
        <Text style={{ marginTop: space.sm, fontSize: type.body, lineHeight: type.line, color: colors.sub, textAlign: 'center' }}>
          {message}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', justifyContent: 'center', paddingHorizontal: space.xl, paddingVertical: space.xxl },
});
