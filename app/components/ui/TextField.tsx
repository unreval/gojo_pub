import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, TextInputProps, View } from 'react-native';
import { radius, space } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';

type Props = TextInputProps & {
  label?: string;
  hint?: string;
  error?: string;
};

function EyeIcon({ slashed, color }: { slashed: boolean; color: string }) {
  return (
    <View
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={styles.eye}
    >
      <View style={[styles.eyeOutline, { borderColor: color }]} />
      <View style={[styles.eyePupil, { backgroundColor: color }]} />
      {slashed ? <View style={[styles.eyeSlash, { backgroundColor: color }]} /> : null}
    </View>
  );
}

/** secureTextEntry 为真时，右侧可以切换显示 / 隐藏。 */
export function TextField({ label, hint, error, secureTextEntry = false, style, testID, ...inputProps }: Props) {
  const { colors, type, reduceTransparency } = useTheme();
  const [visible, setVisible] = useState(false);
  const conceal = secureTextEntry && !visible;
  return (
    <View style={style}>
      {label ? <Text style={[styles.label, { color: colors.sub, fontSize: type.caption }]}>{label}</Text> : null}
      <View
        style={[
          styles.field,
          {
            backgroundColor: reduceTransparency ? colors.fieldOpaque : colors.field,
            borderColor: error ? colors.danger : colors.fieldLine,
          },
        ]}
      >
        <TextInput
          {...inputProps}
          testID={testID}
          placeholderTextColor={colors.placeholder}
          secureTextEntry={conceal}
          style={[styles.input, { color: colors.text, fontSize: type.body, paddingRight: secureTextEntry ? 64 : space.md }]}
        />
        {secureTextEntry ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={conceal ? '显示密码' : '隐藏密码'}
            onPress={() => setVisible((v) => !v)}
            hitSlop={8}
            style={styles.toggle}
          >
            <EyeIcon slashed={!conceal} color={colors.sub} />
          </Pressable>
        ) : null}
      </View>
      {hint ? <Text style={[styles.hint, { color: colors.sub }]}>{hint}</Text> : null}
      {error ? <Text style={[styles.error, { color: colors.danger }]}>{error}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  label: { marginBottom: 6 },
  field: {
    minHeight: 50,
    borderWidth: 1,
    borderRadius: radius.md,
    justifyContent: 'center',
  },
  input: {
    height: 50,
    paddingLeft: space.md,
    paddingVertical: 0,
  },
  toggle: {
    position: 'absolute',
    right: 6,
    height: 40,
    paddingHorizontal: 8,
    justifyContent: 'center',
  },
  hint: { marginTop: 6, fontSize: 12, lineHeight: 18 },
  error: { marginTop: 6, fontSize: 12 },
  eye: { width: 22, height: 16, alignItems: 'center', justifyContent: 'center' },
  eyeOutline: { width: 20, height: 12, borderRadius: 8, borderWidth: 1.6 },
  eyePupil: { position: 'absolute', width: 6, height: 6, borderRadius: 3 },
  eyeSlash: { position: 'absolute', width: 22, height: 1.6, transform: [{ rotate: '-28deg' }] },
});
