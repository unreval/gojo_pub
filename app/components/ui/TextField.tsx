import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, TextInputProps, View } from 'react-native';
import { radius, space } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';

type Props = TextInputProps & {
  label?: string;
  error?: string;
};

/** secureTextEntry 为真时，右侧可以切换显示 / 隐藏。 */
export function TextField({ label, error, secureTextEntry = false, style, testID, ...inputProps }: Props) {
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
            <Text style={{ color: colors.sub, fontSize: type.caption }}>{conceal ? '显示' : '隐藏'}</Text>
          </Pressable>
        ) : null}
      </View>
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
  error: { marginTop: 6, fontSize: 12 },
});
