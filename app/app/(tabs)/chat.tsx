import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import React, { useCallback, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, ScrollView, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import DeleteCharacterModal, { DeleteTarget } from '../../components/DeleteCharacterModal';
import { PullDrawer, PullHint } from '../../components/nav/PullDrawer';
import { AppBackground } from '../../components/ui/AppBackground';
import { Avatar } from '../../components/ui/Avatar';
import { GlassCard } from '../../components/ui/GlassCard';
import { activeUserId, SERVER_URL } from '../../constants/theme';
import { ListedCharacter, loadCharacterDirectory } from '../../services/characterDirectory';
import { DeleteState, pendingDeletions } from '../../services/characterStorage';
import { ChatSummary, loadChatSummary } from '../../services/chatSummary';
import { pickMain, readMainCharacterId } from '../../services/mainCharacter';
import { useTheme } from '../../theme/ThemeProvider';

function visibleLine(character: ListedCharacter, preview: string): string {
  const text = preview.trim();
  if (text && text !== character.id && text !== `@${character.id}`) return text;
  const greeting = (character.greeting || '').trim();
  if (greeting && greeting !== character.id && greeting !== `@${character.id}`) return greeting;
  return '还没有消息';
}

export default function ChatListScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors, fonts } = useTheme();
  const [chars, setChars] = useState<ListedCharacter[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');
  const [target, setTarget] = useState<DeleteTarget | null>(null);
  const [pending, setPending] = useState<DeleteState[]>([]);
  const [previews, setPreviews] = useState<Record<string, ChatSummary>>({});
  const [mainId, setMainId] = useState<string | null>(null);
  const [drawer, setDrawer] = useState(false);

  const load = useCallback(async () => {
    const user = activeUserId();
    setPending(await pendingDeletions(SERVER_URL, user));
    const saved = await readMainCharacterId(SERVER_URL, user);
    const result = await loadCharacterDirectory(SERVER_URL, user);
    setErr(result.error);
    let shown = result.characters;
    setChars((prev) => {
      shown = result.error && prev.length ? prev : result.characters;
      return shown;
    });
    setMainId(pickMain(shown, saved)?.id || null);
    const list = shown;
    const next: Record<string, ChatSummary> = {};
    for (const character of list) {
      next[character.id] = await loadChatSummary({ server: SERVER_URL, user, id: character.id });
    }
    setPreviews(next);
  }, []);

  useFocusEffect(useCallback(() => {
    let alive = true;
    (async () => {
      setLoading(true);
      await load();
      if (alive) setLoading(false);
    })();
    return () => { alive = false; };
  }, [load]));

  const longPress = (character: ListedCharacter) => {
    Alert.alert(character.name, undefined, [
      { text: '编辑角色', onPress: () => router.push(`/character/${character.id}` as never) },
      { text: '彻底删除', style: 'destructive', onPress: () => setTarget({ ...character, server: SERVER_URL, user: activeUserId() }) },
      { text: '取消', style: 'cancel' },
    ]);
  };

  return (
    <AppBackground>
      {target ? <DeleteCharacterModal target={target} onClose={() => { setTarget(null); load(); }} onComplete={() => { setTarget(null); load(); }} /> : null}
      <PullDrawer visible={drawer} onClose={() => setDrawer(false)} />
      <ScrollView
        onScroll={(event) => { if (event.nativeEvent.contentOffset.y < -48) setDrawer(true); }}
        scrollEventThrottle={16}
        contentContainerStyle={{ paddingTop: insets.top + 10, paddingHorizontal: 16, paddingBottom: insets.bottom + 120, gap: 14 }}
      >
        <PullHint onOpen={() => setDrawer(true)} />
        <Text accessibilityRole="header" style={{ marginHorizontal: 6, fontFamily: fonts.title, fontSize: 26, color: colors.text }}>消息</Text>
        {err ? (
          <Text style={{ color: colors.danger, fontSize: 13, lineHeight: 18 }}>{err}</Text>
        ) : null}
        {loading && chars.length === 0 ? <ActivityIndicator color={colors.accent} /> : null}
        {pending.map((item) => {
          const name = chars.find((character) => character.id === item.id)?.name || '这个角色';
          return (
            <Pressable key={item.id} onPress={() => setTarget(item)} style={{ padding: 12, borderRadius: 14, backgroundColor: colors.soft }}>
              <Text style={{ color: colors.danger, fontSize: 13 }}>
                {name}：{item.phase === 'failed' ? '删除未执行或已回滚 · 点击取消／重试' : '删除操作待完成 · 点击查询／重试'}
              </Text>
            </Pressable>
          );
        })}
        {!loading && chars.length === 0 && !err ? (
          <Text style={{ textAlign: 'center', color: colors.sub, fontSize: 14, marginTop: 24 }}>还没有角色</Text>
        ) : null}
        {chars.length > 0 ? (
          <GlassCard style={{ borderRadius: 22, padding: 0, backgroundColor: colors.glass }}>
            {chars.map((character, index) => {
              const preview = previews[character.id];
              const unread = preview?.unread || 0;
              return (
                <Pressable
                  key={character.id}
                  accessibilityRole="button"
                  accessibilityLabel={character.name}
                  onPress={() => router.push(`/chat/${encodeURIComponent(character.id)}` as never)}
                  onLongPress={() => longPress(character)}
                  delayLongPress={400}
                  style={{
                    flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14,
                    borderBottomWidth: index === chars.length - 1 ? 0 : 1, borderBottomColor: colors.divider,
                  }}
                >
                  <Avatar name={character.name} uri={character.avatar_url} size={50} />
                  <View style={{ flex: 1, gap: 4 }}>
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                      <Text numberOfLines={1} style={{ flexShrink: 1, fontSize: 16, fontWeight: '500', color: colors.text }}>{character.name}</Text>
                      {character.id === mainId ? (
                        <Text style={{ fontSize: 10.5, color: colors.accent, backgroundColor: colors.soft, paddingHorizontal: 6, borderRadius: 6 }}>主角色</Text>
                      ) : null}
                      <Text style={{ marginLeft: 'auto', fontSize: 11.5, color: colors.sub }}>{preview?.timeLabel || ''}</Text>
                    </View>
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                      <Text numberOfLines={1} style={{ flex: 1, fontFamily: fonts.japanese, fontSize: 13.5, color: colors.sub }}>
                        {visibleLine(character, preview?.text || '')}
                      </Text>
                      {unread > 0 ? (
                        <View style={{ minWidth: 18, height: 18, paddingHorizontal: 5, borderRadius: 9, backgroundColor: colors.badge, alignItems: 'center', justifyContent: 'center' }}>
                          <Text style={{ color: colors.onBadge, fontSize: 11 }}>{unread > 99 ? '99+' : String(unread)}</Text>
                        </View>
                      ) : null}
                    </View>
                  </View>
                </Pressable>
              );
            })}
          </GlassCard>
        ) : null}
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="添加角色"
          onPress={() => router.push('/character/new' as never)}
          style={{
            alignSelf: 'center', flexDirection: 'row', alignItems: 'center', gap: 6,
            paddingHorizontal: 16, paddingVertical: 10, minHeight: 44, borderRadius: 20,
            backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.line,
          }}
        >
          <Ionicons name="add" size={16} color={colors.sub} />
          <Text style={{ fontSize: 13, color: colors.sub }}>添加角色</Text>
        </Pressable>
      </ScrollView>
    </AppBackground>
  );
}
