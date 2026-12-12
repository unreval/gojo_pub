import { useRouter } from 'expo-router';
import React, { useState } from 'react';
import {
  KeyboardAvoidingView, Platform, ScrollView, Text, View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { ServerAddress } from '../components/auth/ServerAddress';
import { AppBackground } from '../components/ui/AppBackground';
import { Button } from '../components/ui/Button';
import { GlassCard } from '../components/ui/GlassCard';
import { TextField } from '../components/ui/TextField';
import { DEFAULT_SERVER_URL, SERVER_URL, checkServerUrl, setServerUrl } from '../constants/theme';
import { api } from '../services/api';
import { authErrorMessage } from '../services/authError';
import { signInWithAuthResponse } from '../services/signIn';
import { space } from '../theme';
import { useTheme } from '../theme/ThemeProvider';

export default function LoginScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors, fonts, type, reduceTransparency } = useTheme();
  const [server, setServer] = useState(SERVER_URL);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    let url = '';
    try {
      url = checkServerUrl(server.trim() || DEFAULT_SERVER_URL);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '地址不正确');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await setServerUrl(url);
      const res = await api.post(`${url}/auth/login`, {
        username: username.trim().toLowerCase(),
        password,
      });
      await signInWithAuthResponse(url, res.data);
      router.replace('/(tabs)');
    } catch (e: unknown) {
      setError(authErrorMessage(e, url));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AppBackground>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ paddingTop: insets.top + 42, paddingHorizontal: 24, paddingBottom: insets.bottom + 32, gap: 26 }}
        >
          <View style={{ alignItems: 'center', gap: 12 }}>
            <Text
              accessibilityRole="image"
              accessibilityLabel="Dreamlight"
              style={{ fontFamily: fonts.title, fontSize: 40, lineHeight: 48, color: colors.ink }}
            >D</Text>
            <Text accessibilityRole="header" style={{ fontFamily: fonts.title, fontSize: 26, color: colors.text }}>Dreamlight</Text>
            <Text style={{ fontFamily: fonts.japanese, fontSize: 14, color: colors.sub }}>欢迎回来，他在等你</Text>
          </View>

          <GlassCard style={{ padding: 22, gap: space.lg, borderRadius: 24, backgroundColor: reduceTransparency ? colors.opaque : colors.glass }}>
            <TextField
              label="用户名"
              value={username}
              onChangeText={setUsername}
              placeholder="你的用户名"
              autoCapitalize="none"
              autoCorrect={false}
              autoComplete="username"
              textContentType="username"
            />
            <TextField
              label="密码"
              value={password}
              onChangeText={setPassword}
              placeholder="至少 8 位"
              secureTextEntry
              autoCapitalize="none"
              autoCorrect={false}
              autoComplete="password"
              textContentType="password"
            />
            <Button label={busy ? '登录中…' : '登录'} variant="ink" onPress={submit} disabled={busy} />
            <Text style={{ alignSelf: 'center', color: colors.sub, fontSize: 12.5 }}>忘记密码？请联系管理员重置</Text>
          </GlassCard>

          {error ? <Text testID="auth-error" style={{ color: colors.danger, fontSize: type.caption, lineHeight: 18 }}>{error}</Text> : null}
          <ServerAddress value={server} onChangeText={setServer} />

          <Text style={{ textAlign: 'center', color: colors.sub, fontSize: 14 }}>
            还没有账号？
            <Text style={{ color: colors.accent, fontWeight: '500' }} onPress={() => router.push('/register')}>用邀请码注册</Text>
          </Text>
        </ScrollView>
      </KeyboardAvoidingView>
    </AppBackground>
  );
}
