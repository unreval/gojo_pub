import { useFocusEffect, useRouter } from 'expo-router';
import React, { useCallback, useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppBackground } from '../components/ui/AppBackground';
import { Avatar } from '../components/ui/Avatar';
import { Button } from '../components/ui/Button';
import { GlassCard } from '../components/ui/GlassCard';
import { activeUserId, SERVER_URL } from '../constants/theme';
import { ListedCharacter, loadCharacterDirectory } from '../services/characterDirectory';
import { pickMain, readMainCharacterId, writeMainCharacterId } from '../services/mainCharacter';
import { useTheme } from '../theme/ThemeProvider';

export default function SwitchMainScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors, fonts } = useTheme();
  const [characters, setCharacters] = useState<ListedCharacter[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const user = activeUserId();
    const [directory, saved] = await Promise.all([
      loadCharacterDirectory(SERVER_URL, user),
      readMainCharacterId(SERVER_URL, user),
    ]);
    setCharacters(directory.characters);
    setError(directory.error);
    setSelected(pickMain(directory.characters, saved)?.id ?? null);
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  const choose = async (id: string) => {
    await writeMainCharacterId(SERVER_URL, activeUserId(), id);
    setSelected(id);
    router.back();
  };

  return (
    <AppBackground>
      <ScrollView
        contentContainerStyle={{
          paddingTop: insets.top + 12,
          paddingHorizontal: 16,
          paddingBottom: insets.bottom + 32,
          gap: 14,
        }}
      >
        <View style={{ flexDirection: 'row', alignItems: 'center', minHeight: 44 }}>
          <Pressable accessibilityRole="button" accessibilityLabel="返回" onPress={() => router.back()} hitSlop={8} style={{ width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }}>
            <Text style={{ color: colors.text, fontSize: 28, lineHeight: 32 }}>‹</Text>
          </Pressable>
          <Text accessibilityRole="header" style={{ flex: 1, textAlign: 'center', fontFamily: fonts.title, fontSize: 20, color: colors.text, marginRight: 44 }}>更换主角色</Text>
        </View>
        <Text style={{ marginHorizontal: 6, fontSize: 12.5, lineHeight: 20, color: colors.sub }}>
          首页和「他的一天」跟着主角色走。和其他角色的聊天不受影响。
        </Text>
        {error ? <Text style={{ marginHorizontal: 6, color: colors.danger, fontSize: 13 }}>{error}</Text> : null}
        {characters.length === 0 ? (
          <GlassCard style={{ borderRadius: 20, padding: 22, gap: 14 }}>
            <Text style={{ color: colors.sub, fontSize: 14 }}>还没有角色</Text>
            <Button label="新建角色" onPress={() => router.push('/character/new')} />
          </GlassCard>
        ) : (
          <GlassCard style={{ borderRadius: 20 }}>
            {characters.map((character, index) => {
              const on = character.id === selected;
              return (
                <Pressable
                  key={character.id}
                  accessibilityRole="button"
                  accessibilityState={{ selected: on }}
                  accessibilityLabel={character.name}
                  onPress={() => { void choose(character.id); }}
                  style={{
                    minHeight: 64,
                    paddingHorizontal: 16,
                    paddingVertical: 12,
                    flexDirection: 'row',
                    alignItems: 'center',
                    gap: 12,
                    borderBottomWidth: index === characters.length - 1 ? 0 : 1,
                    borderBottomColor: colors.divider,
                  }}
                >
                  <Avatar name={character.name} uri={character.avatar_url} size={44} />
                  <Text style={{ flex: 1, fontSize: 16, color: colors.text }}>{character.name}</Text>
                  <View style={{
                    width: 22,
                    height: 22,
                    borderRadius: 11,
                    borderWidth: 1.5,
                    borderColor: on ? colors.accent : colors.sub,
                    backgroundColor: on ? colors.accent : 'transparent',
                  }} />
                </Pressable>
              );
            })}
          </GlassCard>
        )}
      </ScrollView>
    </AppBackground>
  );
}
