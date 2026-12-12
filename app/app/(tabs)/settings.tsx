import { useFocusEffect, useRouter } from 'expo-router';
import React, { useCallback, useState } from 'react';
import { Alert, Pressable, ScrollView, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AppBackground } from '../../components/ui/AppBackground';
import { Avatar } from '../../components/ui/Avatar';
import { Button } from '../../components/ui/Button';
import { GlassCard } from '../../components/ui/GlassCard';
import { TextField } from '../../components/ui/TextField';
import {
  DEFAULT_SERVER_URL, SERVER_URL, activeUserId, checkServerUrl, serverOriginOf, setServerUrl,
} from '../../constants/theme';
import { api } from '../../services/api';
import { ListedCharacter, loadCharacterDirectory } from '../../services/characterDirectory';
import { pickMain, readMainCharacterId } from '../../services/mainCharacter';
import { currentIsAdmin, currentServerOrigin, currentToken, currentUsername, logout } from '../../services/session';
import { useTheme } from '../../theme/ThemeProvider';

const TOOLS = [
  { title: '记忆', href: '/memory' },
  { title: '便利贴', href: '/sticky', note: '即将上线' },
  { title: '记账', href: '/accounting' },
  { title: '日记', href: '/diary' },
  { title: '日程', href: '/calendar' },
] as const;

export default function SettingsScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors, fonts } = useTheme();
  const [admin, setAdmin] = useState(currentIsAdmin());
  const [main, setMain] = useState<ListedCharacter | null>(null);
  const [urlInput, setUrlInput] = useState(SERVER_URL);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState('');
  const [name, setName] = useState(currentUsername());

  const reload = useCallback(async () => {
    setAdmin(currentIsAdmin());
    setName(currentUsername());
    setUrlInput(SERVER_URL);
    const user = activeUserId();
    const [directory, saved] = await Promise.all([
      loadCharacterDirectory(SERVER_URL, user),
      readMainCharacterId(SERVER_URL, user),
    ]);
    setMain(pickMain(directory.characters, saved));
  }, []);

  useFocusEffect(useCallback(() => { void reload(); }, [reload]));

  const commitUrl = async (next: string) => {
    const loggedIn = !!currentToken();
    if (loggedIn) await logout();
    await setServerUrl(next);
    setUrlInput(next);
    if (loggedIn) router.replace('/login');
  };

  const saveUrl = () => {
    let next = '';
    try { next = checkServerUrl(urlInput); }
    catch (e: unknown) {
      Alert.alert('提示', e instanceof Error ? e.message : '地址不正确');
      return;
    }
    const loggedIn = !!currentToken();
    const changed = next !== SERVER_URL || (loggedIn && serverOriginOf(next) !== currentServerOrigin());
    if (!changed) {
      setUrlInput(next);
      Alert.alert('已保存', '后端地址已更新');
      return;
    }
    if (loggedIn) {
      Alert.alert('更换服务器会退出登录', '确定后会先退出当前账号，再保存新地址。', [
        { text: '取消', style: 'cancel' },
        { text: '确定', onPress: () => { void commitUrl(next); } },
      ]);
      return;
    }
    void commitUrl(next);
  };

  const testConnection = async () => {
    setTesting(true);
    setTestResult('');
    const url = urlInput.trim().replace(/\/+$/, '');
    if (!url) {
      setTestResult('请先填写后端地址');
      setTesting(false);
      return;
    }
    try {
      const res = await api.get(`${url}/health`, { timeout: 8000 });
      setTestResult(res.data?.ok ? '连接正常' : '已连上');
    } catch (e: unknown) {
      setTestResult(e instanceof Error ? e.message : '连接失败');
    } finally {
      setTesting(false);
    }
  };

  return (
    <AppBackground>
      <ScrollView
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{
          paddingTop: insets.top + 26,
          paddingHorizontal: 16,
          paddingBottom: insets.bottom + 108,
          gap: 14,
        }}
      >
        <Text accessibilityRole="header" style={{ marginHorizontal: 6, fontFamily: fonts.title, fontSize: 26, color: colors.text }}>设置</Text>

        <GlassCard style={{ borderRadius: 20, paddingHorizontal: 16, paddingVertical: 14, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
          <Avatar name={main?.name || '主角色'} uri={main?.avatar_url} size={48} />
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={{ fontSize: 11.5, color: colors.sub }}>主角色</Text>
            <Text style={{ fontFamily: fonts.title, fontSize: 18, color: colors.text }}>{main?.name || '还没有角色'}</Text>
          </View>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="更换主角色"
            onPress={() => router.push('/switch-main')}
            style={{ minHeight: 44, paddingHorizontal: 14, borderRadius: 17, backgroundColor: colors.soft, alignItems: 'center', justifyContent: 'center' }}
          >
            <Text style={{ fontSize: 13, color: colors.text }}>更换</Text>
          </Pressable>
        </GlassCard>

        <Pressable accessibilityRole="button" accessibilityLabel="会员与余额" onPress={() => router.push('/membership')}>
          <GlassCard style={{ borderRadius: 20, padding: 16, gap: 4 }}>
            <Text style={{ fontSize: 15, color: colors.text }}>会员与余额</Text>
            <Text style={{ fontSize: 12, color: colors.sub }}>即将上线</Text>
          </GlassCard>
        </Pressable>

        <Section title="连接">
          <Row title="模型来源" subtitle="即将上线" onPress={() => router.push('/model-source')} />
          <Row title="语音" subtitle="Fish Audio · 声音在每个角色里设置" last />
        </Section>

        <Section title="角色与外观">
          <Row title="管理角色" subtitle="在消息列表里添加，或长按编辑" onPress={() => router.push('/(tabs)/chat')} />
          <Row title="主题" subtitle="浅色 / 深夜、主题色、字号" onPress={() => router.push('/appearance')} />
          <Row title="聊天背景" subtitle="即将上线" onPress={() => router.push('/chat-background')} last />
        </Section>

        <Section title="小工具">
          {TOOLS.map((tool, index) => (
            <Row
              key={tool.href}
              title={tool.title}
              subtitle={'note' in tool ? tool.note : undefined}
              onPress={() => router.push(tool.href)}
              last={index === TOOLS.length - 1 && !admin}
            />
          ))}
          {admin ? <Row title="后台设置" subtitle="模型、语音和向量检索" onPress={() => router.push('/admin-settings')} last /> : null}
        </Section>

        <Section title="服务器">
          <View style={{ padding: 16, gap: 12 }}>
            <TextField
              label="后端地址"
              value={urlInput}
              onChangeText={setUrlInput}
              placeholder="https://your-app.example"
              autoCapitalize="none"
              autoCorrect={false}
              autoComplete="url"
              textContentType="URL"
            />
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <View style={{ flex: 1 }}>
                <Button label={testing ? '测试中…' : '测试连接'} variant="secondary" onPress={() => { void testConnection(); }} disabled={testing} />
              </View>
              <View style={{ flex: 1 }}>
                <Button label="保存地址" variant="ink" onPress={saveUrl} />
              </View>
            </View>
            {testResult ? <Text style={{ color: colors.sub, fontSize: 12 }}>{testResult}</Text> : null}
            <Text style={{ color: colors.sub, fontSize: 12, lineHeight: 18 }}>
              换一台服务器会先退出当前账号。当前账号：{name || '未登录'}
            </Text>
          </View>
        </Section>

        <Button
          label="退出登录"
          variant="ghost"
          onPress={() => {
            Alert.alert('退出登录', '确定退出当前账号？', [
              { text: '取消', style: 'cancel' },
              { text: '退出', style: 'destructive', onPress: () => { void logout().then(() => router.replace('/login')); } },
            ]);
          }}
        />
      </ScrollView>
    </AppBackground>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  const { colors, fonts } = useTheme();
  return (
    <View style={{ gap: 6 }}>
      <Text style={{ marginHorizontal: 6, fontFamily: fonts.japanese, fontSize: 13, color: colors.sub }}>{title}</Text>
      <GlassCard style={{ borderRadius: 20 }}>{children}</GlassCard>
    </View>
  );
}

function Row({
  title, subtitle, onPress, last,
}: {
  title: string;
  subtitle?: string;
  onPress?: () => void;
  last?: boolean;
}) {
  const { colors } = useTheme();
  const body = (
    <View style={{
      minHeight: 52,
      paddingHorizontal: 16,
      paddingVertical: 13,
      flexDirection: 'row',
      alignItems: 'center',
      gap: 12,
      borderBottomWidth: last ? 0 : 1,
      borderBottomColor: colors.divider,
    }}>
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={{ fontSize: 15, color: colors.text }}>{title}</Text>
        {subtitle ? <Text style={{ fontSize: 12, color: colors.sub }}>{subtitle}</Text> : null}
      </View>
      {onPress ? <Text style={{ color: colors.sub, fontSize: 18 }}>›</Text> : null}
    </View>
  );
  if (!onPress) return body;
  return (
    <Pressable accessibilityRole="button" onPress={onPress}>
      {body}
    </Pressable>
  );
}
