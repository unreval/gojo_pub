import React from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import { useTheme } from '../../theme/ThemeProvider';
import type { Message } from '../../types/message';

type Props = {
  message: Message;
  replaying?: boolean;
  onRetry: (message: Message) => void;
  onReplay: (message: Message) => void;
  onLongPress: (message: Message) => void;
};

export function Bubble({ message, replaying, onRetry, onReplay, onLongPress }: Props) {
  const { colors, fonts, type } = useTheme();
  const mine = message.role === 'user';
  return (
    <View style={{ alignSelf: mine ? 'flex-end' : 'flex-start', maxWidth: '80%', marginBottom: 14 }}>
      <Pressable
        onLongPress={() => onLongPress(message)}
        style={{
          borderRadius: 20,
          borderBottomRightRadius: mine ? 6 : 20,
          borderBottomLeftRadius: mine ? 20 : 6,
          paddingHorizontal: 15,
          paddingVertical: 12,
          backgroundColor: mine ? colors.bubbleUser : colors.bubble,
          borderWidth: 1,
          borderColor: colors.line,
        }}
      >
        {message.imageUri ? (
          <Image source={{ uri: message.imageUri }} style={{ width: 160, height: 160, borderRadius: 12, marginBottom: message.text ? 8 : 0 }} />
        ) : null}
        {message.text ? (
          <Text
            style={{
              color: mine ? colors.onAccent : colors.text,
              fontFamily: mine ? undefined : fonts.japanese,
              fontSize: mine ? type.body : type.ja,
              lineHeight: type.line,
            }}
          >
            {message.text}
          </Text>
        ) : null}
        {!mine && message.subtitle ? (
          <Text style={{ color: colors.sub, fontSize: type.caption, marginTop: 6, lineHeight: 20 }}>{message.subtitle}</Text>
        ) : null}
      </Pressable>
      {!mine && message.text ? (
        <Pressable onPress={() => onReplay(message)} disabled={replaying} accessibilityRole="button" accessibilityLabel="重播">
          <Text style={{ color: colors.sub, fontSize: type.caption, marginTop: 4 }}>{replaying ? '合成中' : '重播'}</Text>
        </Pressable>
      ) : null}
      {message.failed ? (
        <Pressable onPress={() => onRetry(message)} accessibilityRole="button">
          <Text style={{ color: colors.danger, fontSize: type.caption, marginTop: 4 }}>发送失败</Text>
        </Pressable>
      ) : null}
    </View>
  );
}
