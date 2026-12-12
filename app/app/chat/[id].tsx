import { useLocalSearchParams, useRouter } from 'expo-router';
import React from 'react';
import { ActivityIndicator, Pressable, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import * as Notifications from 'expo-notifications';
import DeleteCharacterModal from '../../components/DeleteCharacterModal';
import { Composer } from '../../components/chat/Composer';
import { MessageList } from '../../components/chat/MessageList';
import { PlusPanel } from '../../components/chat/PlusPanel';
import { useChatStream } from '../../components/chat/useChatStream';
import { AppBackground } from '../../components/ui/AppBackground';
import { GlassBar } from '../../components/ui/GlassBar';
import { Sheet } from '../../components/ui/Sheet';
import { Toggle } from '../../components/ui/Toggle';
import { useTheme } from '../../theme/ThemeProvider';

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
  }),
});

const TEXT_PATH = '/chat/text';

export default function ChatRoom() {
  const { id: rawId } = useLocalSearchParams<{ id: string }>();
  const chatId = (rawId || '') as string;
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors, fonts, type } = useTheme();
  const listRef = React.useRef(null);
  const chat = useChatStream(chatId, TEXT_PATH);
  const name = chat.character?.name || chatId;

  if (!chat.ready) {
    return (
      <AppBackground style={{ alignItems: 'center', justifyContent: 'center' }}>
        <ActivityIndicator color={colors.accent} />
      </AppBackground>
    );
  }

  return (
    <AppBackground style={{ paddingTop: insets.top }}>
      <GlassBar style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 8, paddingVertical: 8 }}>
        <Pressable onPress={() => router.back()} accessibilityLabel="返回" style={{ width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ color: colors.text, fontSize: 22 }}>‹</Text>
        </Pressable>
        <View style={{ width: 40, height: 40, borderRadius: 20, backgroundColor: colors.soft, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ color: colors.sub }}>{name.slice(0, 1) || '?'}</Text>
        </View>
        <Text style={{ flex: 1, marginLeft: 10, color: colors.text, fontFamily: fonts.title, fontSize: type.title }} numberOfLines={1}>{name}</Text>
        <Pressable onPress={() => chat.setSettingsOpen(true)} accessibilityLabel="聊天设置" style={{ width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ color: colors.text, fontSize: 18 }}>···</Text>
        </Pressable>
      </GlassBar>

      <MessageList
        messages={chat.messages}
        accounts={chat.accounts}
        userId={chat.scope.user}
        onRetry={chat.retry}
        onReplay={(message) => { void chat.replay(message); }}
        resynthingId={chat.resynthingId}
        onLongPress={chat.onLongPress}
        onStatus={chat.setMessageStatus}
        onSaved={chat.refreshAccounts}
        listRef={listRef}
      />

      <Composer
        value={chat.input}
        placeholder="说点什么..."
        sending={chat.sending}
        onChange={chat.setInput}
        onSend={() => chat.sendText()}
        onPlus={() => chat.setPlusOpen((open) => !open)}
      />
      {chat.plusOpen ? (
        <PlusPanel
          vision={chat.vision}
          onPhoto={() => { void chat.choosePhoto(false); }}
          onCamera={() => { void chat.choosePhoto(true); }}
          onDay={() => router.push(`/diary/${chatId}` as never)}
          onMemory={() => router.push('/memory' as never)}
        />
      ) : null}
      <View style={{ height: insets.bottom }} />

      <Sheet visible={chat.settingsOpen} onClose={() => chat.setSettingsOpen(false)} title="聊天设置">
        <Pressable onPress={() => { chat.setSettingsOpen(false); router.push(`/character/${chatId}` as never); }} style={{ minHeight: 44, justifyContent: 'center' }}>
          <Text style={{ color: colors.text, fontSize: type.body }}>编辑角色</Text>
        </Pressable>
        <Toggle label="自动播放语音" value={chat.autoplay} onValueChange={chat.setAutoplay} />
        <Pressable onPress={() => { chat.setSettingsOpen(false); chat.clearHistory(); }} style={{ minHeight: 44, justifyContent: 'center' }}>
          <Text style={{ color: colors.text, fontSize: type.body }}>清空记录</Text>
        </Pressable>
        <Pressable onPress={() => { chat.setSettingsOpen(false); chat.setDeleting(true); }} style={{ minHeight: 44, justifyContent: 'center' }}>
          <Text style={{ color: colors.danger, fontSize: type.body }}>删除角色</Text>
        </Pressable>
      </Sheet>
      {chat.deleting ? (
        <DeleteCharacterModal
          target={{ ...chat.scope, name }}
          onClose={() => chat.setDeleting(false)}
          onComplete={() => { chat.setDeleting(false); router.replace('/(tabs)/chat' as never); }}
        />
      ) : null}
    </AppBackground>
  );
}
