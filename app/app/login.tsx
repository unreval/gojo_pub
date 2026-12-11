import { useRouter } from 'expo-router';
import React, { useState } from 'react';
import {
  ActivityIndicator, KeyboardAvoidingView, Platform, StyleSheet,
  Text, TextInput, TouchableOpacity, View,
} from 'react-native';
import { C, DEFAULT_SERVER_URL, SERVER_URL, checkServerUrl, serverOriginOf, setServerUrl } from '../constants/theme';
import { api } from '../services/api';
import { purgeUnscopedPrivateCache } from '../services/legacyCache';
import { adoptSession, syncDevicePush } from '../services/session';

export default function LoginScreen() {
  const router = useRouter();
  const [server, setServer] = useState(SERVER_URL);
  const [advanced, setAdvanced] = useState(false);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    let url = '';
    try {
      url = checkServerUrl(server.trim() || DEFAULT_SERVER_URL);
    } catch (e: any) {
      setError(e?.message || '地址不正确');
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
      const user = res.data.user;
      await adoptSession({
        token: res.data.token,
        id: user.id,
        username: user.username,
        isAdmin: !!user.is_admin,
        serverOrigin: serverOriginOf(url),
      });
      await purgeUnscopedPrivateCache();
      await syncDevicePush();
      router.replace('/(tabs)');
    } catch (e: any) {
      setError(e?.response?.data?.error || e?.message || '登录失败');
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={s.page} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Text style={s.title}>登录</Text>
      <TouchableOpacity onPress={() => setAdvanced(open => !open)}>
        <Text style={s.advanced}>{advanced ? '收起高级' : '高级'}</Text>
      </TouchableOpacity>
      {advanced ? (
        <TextInput style={s.input} value={server} onChangeText={setServer} placeholder="后端地址 https://..." placeholderTextColor={C.textMute} autoCapitalize="none" autoCorrect={false} />
      ) : null}
      <TextInput style={s.input} value={username} onChangeText={setUsername} placeholder="用户名" placeholderTextColor={C.textMute} autoCapitalize="none" autoCorrect={false} />
      <TextInput style={s.input} value={password} onChangeText={setPassword} placeholder="密码" placeholderTextColor={C.textMute} secureTextEntry autoCapitalize="none" />
      {error ? <Text style={s.error}>{error}</Text> : null}
      <TouchableOpacity style={s.button} onPress={submit} disabled={busy}>
        {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.buttonText}>登录</Text>}
      </TouchableOpacity>
      <TouchableOpacity onPress={() => router.push('/register')}>
        <Text style={s.link}>没有账号？用邀请码注册</Text>
      </TouchableOpacity>
    </KeyboardAvoidingView>
  );
}

const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: C.bg, justifyContent: 'center', padding: 24 },
  title: { color: C.text, fontSize: 28, fontWeight: '800', marginBottom: 20 },
  input: {
    color: C.text, backgroundColor: C.card, borderColor: C.border, borderWidth: 1,
    borderRadius: 10, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16, marginBottom: 12,
  },
  button: { backgroundColor: C.accent, borderRadius: 12, paddingVertical: 14, alignItems: 'center', marginTop: 8 },
  buttonText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  error: { color: C.expense, marginBottom: 8 },
  link: { color: C.accent2, textAlign: 'center', marginTop: 18 },
  advanced: { color: C.textMute, marginBottom: 12 },
});
