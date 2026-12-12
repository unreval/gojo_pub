import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { space } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';

type Props = {
  value: boolean;
  onValueChange: (next: boolean) => void;
  label?: string;
  caption?: string;
  testID?: string;
};

export function Toggle({ value, onValueChange, label, caption, testID }: Props) {
  const { colors, type } = useTheme();
  return (
    <Pressable
      testID={testID}
      accessibilityRole="switch"
      accessibilityState={{ checked: value }}
      onPress={() => onValueChange(!value)}
      style={styles.row}
    >
      {label || caption ? (
        <View style={styles.copy}>
          {label ? <Text style={{ color: colors.text, fontSize: type.body }}>{label}</Text> : null}
          {caption ? <Text style={{ color: colors.sub, fontSize: type.caption, marginTop: 2 }}>{caption}</Text> : null}
        </View>
      ) : null}
      <View style={[styles.track, { backgroundColor: value ? colors.accent : colors.trackOff }]}>
        <View style={[styles.knob, value ? styles.knobOn : styles.knobOff]} />
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: space.md, minHeight: 44 },
  copy: { flex: 1 },
  track: { width: 46, height: 28, borderRadius: 14, justifyContent: 'center' },
  knob: { width: 22, height: 22, borderRadius: 11, backgroundColor: '#F4F6F8' },
  knobOff: { marginLeft: 3 },
  knobOn: { marginLeft: 21 },
});
