import { useRouter } from 'expo-router';
import React, { useState } from 'react';
import {
  KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, View,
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

export default function RegisterScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors, fonts, type, reduceTransparency } = useTheme();
  const [server, setServer] = useState(SERVER_URL);
  const [invite, setInvite] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const mismatch = confirm.length > 0 && confirm !== password;

  const submit = async () => {
    let url = '';
    try {
      url = checkServerUrl(server.trim() || DEFAULT_SERVER_URL);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : '地址不正确');
      return;
    }
    const name = username.trim().toLowerCase();
    if (!invite.trim()) { setError('邀请码无效或已用完'); return; }
    if (!/^[a-z0-9_]{3,32}$/.test(name)) { setError('用户名要 3 到 32 位小写字母、数字或下划线'); return; }
    if (password.length < 8 || password.length > 256) { setError('密码要 8 到 256 位'); return; }
    if (password !== confirm) { setError('两次密码不一致'); return; }
    if (!agreed) { setError('请先同意用户协议和隐私政策'); return; }
    setBusy(true);
    setError('');
    try {
      await setServerUrl(url);
      const res = await api.post(`${url}/auth/register`, {
        invite_code: invite.trim(),
        username: name,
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
          contentContainerStyle={{ paddingTop: insets.top + 8, paddingHorizontal: 24, paddingBottom: insets.bottom + 32, gap: 22 }}
        >
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="返回登录"
            onPress={() => router.replace('/login')}
            style={{ width: 44, height: 44, alignItems: 'center', justifyContent: 'center', marginLeft: -8 }}
          >
            <Text style={{ color: colors.text, fontSize: 28, lineHeight: 32 }}>‹</Text>
          </Pressable>

          <View style={{ gap: 6, paddingHorizontal: 4 }}>
            <Text accessibilityRole="header" style={{ fontFamily: fonts.title, fontSize: 26, color: colors.text }}>注册</Text>
            <Text style={{ color: colors.sub, fontSize: 13.5, lineHeight: 22 }}>现在是内测，需要邀请码才能注册。</Text>
          </View>

          <GlassCard style={{ padding: 22, gap: 14, borderRadius: 24, backgroundColor: reduceTransparency ? colors.opaque : colors.glass }}>
            <TextField
              label="邀请码"
              value={invite}
              onChangeText={setInvite}
              placeholder="向朋友或管理员要一个"
              autoCapitalize="none"
              autoCorrect={false}
            />
            <TextField
              label="用户名"
              value={username}
              onChangeText={setUsername}
              placeholder="3~32 位"
              hint="只能用小写字母、数字和下划线，注册后不能改"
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
              autoComplete="new-password"
              textContentType="password"
            />
            <TextField
              label="再输一次密码"
              value={confirm}
              onChangeText={setConfirm}
              placeholder="再输一次"
              secureTextEntry
              autoCapitalize="none"
              autoCorrect={false}
              autoComplete="new-password"
              textContentType="password"
              error={mismatch ? '两次密码不一致' : undefined}
            />
            <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 10 }}>
              <Pressable
                accessibilityRole="checkbox"
                accessibilityState={{ checked: agreed }}
                onPress={() => setAgreed((value) => !value)}
                hitSlop={8}
                style={{
                  width: 16, height: 16, marginTop: 3, borderRadius: 4, borderWidth: 1,
                  borderColor: colors.accent, backgroundColor: agreed ? colors.accent : 'transparent',
                }}
              />
              <Text style={{ flex: 1, color: colors.sub, fontSize: 12.5, lineHeight: 20 }}>
                我已阅读并同意
                <Text style={{ color: colors.accent }} onPress={() => router.push('/terms')}>用户协议</Text>
                和
                <Text style={{ color: colors.accent }} onPress={() => router.push('/privacy')}>隐私政策</Text>
              </Text>
            </View>
            <Button label={busy ? '注册中…' : '注册并登录'} variant="ink" onPress={submit} disabled={busy} />
          </GlassCard>

          {error ? <Text testID="auth-error" style={{ color: colors.danger, fontSize: type.caption, lineHeight: 18 }}>{error}</Text> : null}
          <ServerAddress value={server} onChangeText={setServer} />
        </ScrollView>
      </KeyboardAvoidingView>
    </AppBackground>
  );
}
