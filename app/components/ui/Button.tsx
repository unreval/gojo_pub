import React from 'react';
import { Pressable, PressableProps, StyleSheet, Text } from 'react-native';
import { radius, space } from '../../theme';
import { useTheme } from '../../theme/ThemeProvider';

type Variant = 'primary' | 'ink' | 'secondary' | 'ghost';

type Props = Omit<PressableProps, 'children' | 'style'> & {
  label: string;
  variant?: Variant;
};

export function Button({ label, variant = 'primary', disabled, ...rest }: Props) {
  const { colors, type } = useTheme();
  const fill =
    variant === 'primary' ? colors.accent :
    variant === 'ink' ? colors.ink :
    variant === 'secondary' ? colors.bubble :
    'transparent';
  const text =
    variant === 'primary' ? colors.onAccent :
    variant === 'ink' ? colors.onInk :
    colors.text;
  return (
    <Pressable
      accessibilityRole="button"
      disabled={disabled}
      {...rest}
      style={({ pressed }) => [
        styles.button,
        {
          backgroundColor: fill,
          borderColor: variant === 'ghost' || variant === 'secondary' ? colors.line : 'transparent',
          opacity: disabled ? 0.4 : pressed ? 0.85 : 1,
        },
      ]}
    >
      <Text style={{ color: text, fontSize: type.body, fontWeight: '500' }}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    height: 52,
    borderRadius: radius.pill,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: space.lg,
  },
});
