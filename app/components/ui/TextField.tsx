import { Ionicons } from '@expo/vector-icons';
import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, TextInputProps, View } from 'react-native';
import { radius, space } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';

type Props = TextInputProps & {
  label?: string;
  hint?: string;
  error?: string;
};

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
          style={[styles.input, { color: colors.text, fontSize: type.body, paddingRight: secureTextEntry ? 52 : space.md }]}
        />
        {secureTextEntry ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={conceal ? '显示密码' : '隐藏密码'}
            onPress={() => setVisible((v) => !v)}
            hitSlop={4}
            style={styles.toggle}
          >
            <Ionicons
              name={conceal ? 'eye-outline' : 'eye-off-outline'}
              size={22}
              color={colors.sub}
            />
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
    right: 3,
    top: 3,
    width: 44,
    height: 44,
    alignItems: 'center',
    justifyContent: 'center',
  },
  hint: { marginTop: 6, fontSize: 12, lineHeight: 18 },
  error: { marginTop: 6, fontSize: 12 },
});
