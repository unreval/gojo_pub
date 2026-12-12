import React, { useState } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';
import { useTheme } from '../../theme/ThemeProvider';

type Props = {
  name?: string;
  uri?: string | null;
  size?: number;
};

export function Avatar({ name, uri, size = 40 }: Props) {
  const { colors, fonts } = useTheme();
  const [failed, setFailed] = useState(false);
  const initial = (name || '').trim().slice(0, 1) || '·';
  const showImage = !!uri && !failed;
  return (
    <View
      style={[
        styles.ring,
        {
          width: size,
          height: size,
          borderRadius: size / 2,
          backgroundColor: colors.soft,
          borderColor: colors.line,
        },
      ]}
    >
      {showImage ? (
        <Image
          source={{ uri }}
          onError={() => setFailed(true)}
          style={{ width: size - 4, height: size - 4, borderRadius: (size - 4) / 2 }}
        />
      ) : (
        <Text style={{ color: colors.text, fontFamily: fonts.title, fontSize: Math.round(size * 0.4) }}>{initial}</Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  ring: { alignItems: 'center', justifyContent: 'center', borderWidth: 2, overflow: 'hidden' },
});
