import React from 'react';
import { Pressable, Text, TextInput, View } from 'react-native';
import { GlassBar } from '../ui/GlassBar';
import { useTheme } from '../../theme/ThemeProvider';

type Props = {
  value: string;
  placeholder: string;
  sending: boolean;
  onChange: (value: string) => void;
  onSend: () => void;
  onPlus: () => void;
};

export function Composer({ value, placeholder, sending, onChange, onSend, onPlus }: Props) {
  const { colors, fonts, type } = useTheme();
  const canSend = !sending && value.trim().length > 0;
  return (
    <GlassBar style={{ flexDirection: 'row', alignItems: 'center', marginHorizontal: 12, marginBottom: 8, borderRadius: 28, paddingLeft: 4, paddingRight: 4 }}>
      <Pressable onPress={onPlus} accessibilityLabel="更多" style={{ width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }}>
        <Text style={{ color: colors.sub, fontSize: 22 }}>+</Text>
      </Pressable>
      <TextInput
        value={value}
        onChangeText={onChange}
        placeholder={placeholder}
        placeholderTextColor={colors.placeholder}
        style={{ flex: 1, height: 44, color: colors.text, fontFamily: fonts.japanese, fontSize: type.body, paddingHorizontal: 4 }}
      />
      <Pressable
        onPress={onSend}
        disabled={!canSend}
        accessibilityRole="button"
        style={{ width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center', backgroundColor: canSend ? colors.accent : colors.soft }}
      >
        <Text style={{ color: canSend ? colors.onAccent : colors.sub, fontSize: 14 }}>发送</Text>
      </Pressable>
    </GlassBar>
  );
}
