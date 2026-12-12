import { Ionicons } from '@expo/vector-icons';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { Modal, Pressable, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { activeUserId, SERVER_URL } from '../../constants/theme';
import { normalizeServer } from '../../services/characterStorage';
import { useTheme } from '../../theme/ThemeProvider';
import { AppBackground } from '../ui/AppBackground';

const TOOLS = [
  { key: 'memory', label: '记忆', route: '/memory', icon: 'heart-outline' as const },
  { key: 'sticky', label: '便利贴', route: '/sticky', icon: 'document-text-outline' as const },
  { key: 'accounting', label: '记账', route: '/accounting', icon: 'card-outline' as const },
  { key: 'diary', label: '日记', route: '/diary', icon: 'book-outline' as const },
  { key: 'calendar', label: '日程', route: '/calendar', icon: 'calendar-outline' as const },
];

const recentKey = () => `tools_recent:${normalizeServer(SERVER_URL)}:${activeUserId()}`;

export function PullHint({ onOpen }: { onOpen: () => void }) {
  const { colors } = useTheme();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="下拉打开小工具"
      onPress={onOpen}
      style={{ alignItems: 'center', gap: 4, paddingVertical: 4 }}
    >
      <View style={{ width: 36, height: 4, borderRadius: 2, backgroundColor: colors.trackOff }} />
      <Text style={{ fontSize: 11, color: colors.sub }}>下拉打开小工具</Text>
    </Pressable>
  );
}

export function PullDrawer({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors, fonts } = useTheme();
  const [recent, setRecent] = useState<string[]>([]);

  useEffect(() => {
    if (!visible) return;
    AsyncStorage.getItem(recentKey()).then((raw) => {
      setRecent(raw ? JSON.parse(raw) as string[] : []);
    }).catch(() => setRecent([]));
  }, [visible]);

  const open = (key: string, route: string) => {
    const next = [key, ...recent.filter((item) => item !== key)].slice(0, 4);
    AsyncStorage.setItem(recentKey(), JSON.stringify(next)).catch(() => {});
    onClose();
    router.push(route as never);
  };

  const shown = (recent.length ? recent : TOOLS.map((tool) => tool.key))
    .map((key) => TOOLS.find((tool) => tool.key === key))
    .filter((tool): tool is (typeof TOOLS)[number] => !!tool);

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      <AppBackground>
        <View style={{ flex: 1, paddingTop: insets.top + 16, paddingHorizontal: 22, gap: 22 }}>
          <Text accessibilityRole="header" style={{ fontFamily: fonts.title, fontSize: 22, color: colors.text }}>小工具</Text>
          <Text style={{ fontFamily: fonts.japanese, fontSize: 13, color: colors.sub }}>
            {recent.length ? '最近使用' : '全部'}
          </Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
            {(recent.length ? shown : TOOLS).map((tool) => (
              <Pressable
                key={tool.key}
                accessibilityRole="button"
                accessibilityLabel={tool.label}
                onPress={() => open(tool.key, tool.route)}
                style={{ width: '25%', alignItems: 'center', gap: 7, marginBottom: 16, minHeight: 44 }}
              >
                <View style={{
                  width: 58, height: 58, borderRadius: 18, alignItems: 'center', justifyContent: 'center',
                  backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.line,
                }}>
                  <Ionicons name={tool.icon} size={24} color={colors.accent} />
                </View>
                <Text style={{ fontSize: 12, color: colors.text }}>{tool.label}</Text>
              </Pressable>
            ))}
          </View>
          {recent.length ? (
            <>
              <Text style={{ fontFamily: fonts.japanese, fontSize: 13, color: colors.sub }}>全部</Text>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
                {TOOLS.map((tool) => (
                  <Pressable
                    key={`all-${tool.key}`}
                    accessibilityRole="button"
                    accessibilityLabel={tool.label}
                    onPress={() => open(tool.key, tool.route)}
                    style={{ width: '25%', alignItems: 'center', gap: 7, marginBottom: 16, minHeight: 44 }}
                  >
                    <View style={{
                      width: 58, height: 58, borderRadius: 18, alignItems: 'center', justifyContent: 'center',
                      backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.line,
                    }}>
                      <Ionicons name={tool.icon} size={24} color={colors.accent} />
                    </View>
                    <Text style={{ fontSize: 12, color: colors.text }}>{tool.label}</Text>
                  </Pressable>
                ))}
              </View>
            </>
          ) : null}
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="上滑回到首页"
            onPress={onClose}
            style={{ marginTop: 'auto', marginBottom: insets.bottom + 16, alignItems: 'center', gap: 8, minHeight: 44 }}
          >
            <View style={{ width: 36, height: 4, borderRadius: 2, backgroundColor: colors.trackOff }} />
            <Text style={{ fontSize: 11, color: colors.sub }}>上滑回到首页</Text>
          </Pressable>
        </View>
      </AppBackground>
    </Modal>
  );
}
