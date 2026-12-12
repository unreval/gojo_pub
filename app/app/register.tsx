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

export default function RegisterScreen() {
  const router = useRouter();
  const [server, setServer] = useState(SERVER_URL);
  const [advanced, setAdvanced] = useState(false);
  const [invite, setInvite] = useState('');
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
    const name = username.trim().toLowerCase();
    if (!/^[a-z0-9_]{3,32}$/.test(name)) { setError('用户名要 3 到 32 位小写字母、数字或下划线'); return; }
    if (password.length < 8 || password.length > 256) { setError('密码要 8 到 256 位'); return; }
    setBusy(true);
    setError('');
    try {
      await setServerUrl(url);
      const res = await api.post(`${url}/auth/register`, {
        invite_code: invite.trim(),
        username: name,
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
      setError(e?.response?.data?.error || e?.message || '注册失败');
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={s.page} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Text style={s.title}>注册</Text>
      <TouchableOpacity onPress={() => setAdvanced(open => !open)}>
        <Text style={s.advanced}>{advanced ? '收起高级' : '高级'}</Text>
      </TouchableOpacity>
      {advanced ? (
        <TextInput style={s.input} value={server} onChangeText={setServer} placeholder="后端地址 https://..." placeholderTextColor={C.textMute} autoCapitalize="none" autoCorrect={false} />
      ) : null}
      <TextInput style={s.input} value={invite} onChangeText={setInvite} placeholder="邀请码" placeholderTextColor={C.textMute} autoCapitalize="none" autoCorrect={false} />
      <TextInput style={s.input} value={username} onChangeText={setUsername} placeholder="用户名" placeholderTextColor={C.textMute} autoCapitalize="none" autoCorrect={false} />
      <TextInput style={s.input} value={password} onChangeText={setPassword} placeholder="密码（至少 8 位）" placeholderTextColor={C.textMute} secureTextEntry autoCapitalize="none" />
      {error ? <Text style={s.error}>{error}</Text> : null}
      <TouchableOpacity style={s.button} onPress={submit} disabled={busy}>
        {busy ? <ActivityIndicator color="#fff" /> : <Text style={s.buttonText}>注册</Text>}
      </TouchableOpacity>
      <TouchableOpacity onPress={() => router.replace('/login')}>
        <Text style={s.link}>已有账号，去登录</Text>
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
