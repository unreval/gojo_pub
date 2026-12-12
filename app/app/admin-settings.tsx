// 设置 tab —— 后端地址 + 所有 API 配置
// ★ v5 最终版：
//   - 砍掉快速切换 PRESETS（DeepSeek/Gemini/Claude 一键按钮）
//   - Provider 只保留 claude / deepseek 二选一
//   - hint 改成功能描述不写具体模型名
//   - 身份 ID 改成 TextInput 可编辑（换手机找回数据）
//   - 不用 Alert.prompt（Android 不支持）
import { useRouter } from 'expo-router';
import { api } from '../services/api';
import React, {useEffect, useState, useMemo} from 'react';
import { usePageColors, type PageColors } from '../theme/pageColors';
import {
  ActivityIndicator, Alert, KeyboardAvoidingView, Platform,
  ScrollView, StatusBar, StyleSheet, Text, TextInput, TouchableOpacity, View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { SERVER_URL, DEFAULT_SERVER_URL, allowInsecureHttp, checkServerUrl, serverOriginOf, setServerUrl } from '../constants/theme';
import { currentIsAdmin, currentServerOrigin, currentToken, currentUsername, logout } from '../services/session';

// 所有可改字段（和后端 route_settings.py 的 ALLOWED 对齐）
const FIELDS = [
  { key: 'ANTHROPIC_KEY',     label: 'Claude API Key',        secret: true, hint: '直连 Claude 官方或中转 Anthropic 端点用' },
  { key: 'MODEL_MAIN',        label: '主聊天模型',              hint: '聊天正文用，推荐用最好的模型' },
  { key: 'MODEL_JP_AUX',      label: '日语辅助模型',            hint: '日语小任务用，便宜快的即可' },
  { key: 'DEEPSEEK_KEY',      label: '中转 / DeepSeek Key',    secret: true, hint: '走中转或 DeepSeek 官方的 key' },
  { key: 'DEEPSEEK_MODEL',    label: '中转模型名',              hint: '中转支持的模型名（如 claude-opus-4-6 / deepseek-chat）' },
  { key: 'DEEPSEEK_BASE_URL', label: '中转 Base URL',          hint: '中转地址（如 https://tdyun.ai/v1）' },
  { key: 'MODEL_CN_AUX',      label: '后台任务模型',            hint: '记忆提取/日记生成用，推荐 claude-haiku-4-5-20251001' },
  { key: 'FISH_KEY',          label: 'Fish Audio Key',        secret: true, hint: '语音 TTS 用，不用就不填' },
  { key: 'FISH_VOICE_ID',     label: '默认 Voice ID',          hint: '角色没单独配音色时用这个' },
  { key: 'USE_RAG',           label: '开启 RAG',               hint: '填 1 开启记忆向量检索。中转用户开这个即可，会复用上面的中转 Key 和地址' },
  { key: 'EMBED_API_KEY',     label: 'Embedding Key',         secret: true, hint: '可不填：默认用中转 Key。单独走智谱就填智谱 key' },
  { key: 'EMBED_BASE_URL',    label: 'Embedding Base URL',    hint: '可不填：默认用中转地址。智谱用 https://open.bigmodel.cn/api/paas/v4' },
  { key: 'EMBED_MODEL',       label: 'Embedding 模型',         hint: '中转上的 embedding 模型名；智谱默认 embedding-3' },
  { key: 'EMBED_DIM',         label: '向量维度',               hint: '默认 1024。中转模型不支持降维就改成模型原维度，或留空' },
] as const;

export default function SettingsScreen() {
  const { C, s } = usePageStyles();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const admin = currentIsAdmin();

  const [urlInput, setUrlInput] = useState(SERVER_URL);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState('');

  const [remote, setRemote] = useState<Record<string, string>>({});
  const [form, setForm] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const loadSettings = async (base?: string) => {
    const url = (base || SERVER_URL).replace(/\/+$/, '');
    if (!url) { setLoading(false); return; }
    setLoading(true);
    try {
      const r = await api.get(`${url}/settings`, { timeout: 10000 });
      const data = r.data || {};
      setRemote(data);
      setForm({ ...data });
    } catch (e: any) {
      console.warn('[settings] load failed', e?.message);
    } finally { setLoading(false); }
  };

  useEffect(() => {
    if (admin) loadSettings();
    else setLoading(false);
  }, [admin]);

  const testConnection = async () => {
    setTesting(true); setTestResult('');
    const url = urlInput.trim().replace(/\/+$/, '');
    if (!url) { setTestResult('❌ 请先填写后端地址'); setTesting(false); return; }
    try {
      const r = await api.get(`${url}/health`, { timeout: 8000 });
      setTestResult(r.data?.ok ? '✅ 连接正常' : '✅ 已连上');
    } catch (e: any) {
      setTestResult(`❌ ${e?.message || '连接失败'}`);
    } finally { setTesting(false); }
  };

  const commitUrl = async (next: string) => {
    const loggedIn = !!currentToken();
    if (loggedIn) await logout();
    await setServerUrl(next);
    setUrlInput(next);
    if (loggedIn) {
      router.replace('/login');
      return;
    }
    if (admin) await loadSettings(next);
    else Alert.alert('已保存', '后端地址已更新');
  };

  const saveCheckedUrl = (raw: string) => {
    let next = '';
    try { next = checkServerUrl(raw); }
    catch (e: any) { Alert.alert('提示', e?.message || '地址不正确'); return; }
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

  const saveUrl = () => saveCheckedUrl(urlInput);

  const resetUrl = () => {
    let next = '';
    try { next = checkServerUrl(DEFAULT_SERVER_URL); }
    catch (e: any) { Alert.alert('提示', e?.message || '没有默认地址，请手动填写'); return; }
    Alert.alert('恢复默认', `恢复为 ${next}？`, [
      { text: '取消', style: 'cancel' },
      { text: '确定', onPress: () => saveCheckedUrl(next) },
    ]);
  };

  const setVal = (key: string, v: string) => {
    setForm(prev => ({ ...prev, [key]: v }));
  };

  const onSecretFocus = (key: string) => {
    if ((form[key] || '').includes('****')) {
      setForm(prev => ({ ...prev, [key]: '' }));
    }
  };

  const save = async () => {
    const payload: Record<string, string> = {};
    for (const key of Object.keys(form)) {
      const v = (form[key] ?? '').trim();
      if (!v) continue;
      if (v.includes('****')) continue;
      if (v === (remote[key] ?? '')) continue;
      payload[key] = v;
    }
    if (Object.keys(payload).length === 0) {
      Alert.alert('提示', '没有需要保存的改动');
      return;
    }
    setSaving(true);
    try {
      const url = SERVER_URL.replace(/\/+$/, '');
      if (!url) { Alert.alert('错误', '请先在最上方填写并保存后端地址'); setSaving(false); return; }
      const r = await api.put(`${url}/settings`, payload, { timeout: 15000 });
      const updated = r.data?.updated || [];
      Alert.alert('✅ 已保存', `更新了 ${updated.length} 项，立刻生效\n\n${updated.join('、')}`);
      await loadSettings();
    } catch (e: any) {
      Alert.alert('保存失败', e?.response?.data?.error || e?.message);
    } finally { setSaving(false); }
  };

  const provider = (form.LLM_PROVIDER || 'claude').toLowerCase();

  return (
    <KeyboardAvoidingView
      style={{ flex: 1, backgroundColor: C.bg }}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <StatusBar barStyle={C.status} backgroundColor={C.bg} />
      <ScrollView
        contentContainerStyle={{ padding: 20, paddingTop: insets.top + 16, paddingBottom: 60 }}
        keyboardShouldPersistTaps="handled"
      >
        <TouchableOpacity accessibilityRole="button" onPress={() => router.back()} style={{ minHeight: 44, justifyContent: 'center', marginBottom: 8 }}>
          <Text style={{ color: C.text, fontSize: 16 }}>‹ 后台设置</Text>
        </TouchableOpacity>
        {/* ── 后端地址 ── */}
        <View style={s.card}>
          <Text style={s.cardTitle}>后端地址</Text>
          <TextInput
            style={s.input}
            value={urlInput} onChangeText={setUrlInput}
            placeholder="https://your-app.zeabur.app"
            placeholderTextColor={C.textMute}
            autoCapitalize="none" autoCorrect={false}
          />
          <View style={s.row}>
            <TouchableOpacity style={s.ghostBtn} onPress={testConnection} disabled={testing}>
              <Text style={s.ghostBtnText}>{testing ? '测试中…' : '测试连接'}</Text>
            </TouchableOpacity>
            <TouchableOpacity style={s.primaryBtn} onPress={saveUrl}>
              <Text style={s.primaryBtnText}>保存地址</Text>
            </TouchableOpacity>
          </View>
          {testResult ? <Text style={s.testResult}>{testResult}</Text> : null}
          <TouchableOpacity onPress={resetUrl}>
            <Text style={s.resetText}>恢复默认</Text>
          </TouchableOpacity>
        </View>

        {admin && loading ? (
          <View style={s.card}>
            <ActivityIndicator color={C.accent} />
            <Text style={[s.hint, { textAlign: 'center', marginTop: 10 }]}>
              加载后端配置中…{'\n'}连不上就先检查上面的地址（{allowInsecureHttp() ? '开发环境可以填 http://' : '必须以 https:// 开头'}）
            </Text>
          </View>
        ) : null}
        {admin && !loading ? (
          <>
            {/* ── Provider ── */}
            <View style={s.card}>
              <Text style={s.cardTitle}>当前 Provider</Text>
              <View style={s.providerRow}>
                {['claude', 'deepseek'].map(p => (
                  <TouchableOpacity
                    key={p}
                    style={[s.providerBtn, provider === p && s.providerBtnActive]}
                    onPress={() => setVal('LLM_PROVIDER', p)}
                  >
                    <Text style={[s.providerBtnText, provider === p && { color: '#fff', fontWeight: '700' }]}>
                      {p === 'claude' ? 'Claude 直连' : '中转 / DeepSeek'}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
              <Text style={s.hint}>
                Claude 官方 → 选 Claude 直连{'\n'}
                中转(tdyun/oneapi 等) / DeepSeek / Gemini → 选 中转
              </Text>
            </View>

            {/* ── API 配置 ── */}
            <View style={s.card}>
              <Text style={s.cardTitle}>API 配置</Text>
              {FIELDS.map(f => {
                const isSecret = (f as any).secret;
                const val = form[f.key] ?? '';
                const masked = isSecret && val.includes('****');
                return (
                  <View key={f.key} style={{ marginBottom: 14 }}>
                    <Text style={s.fieldLabel}>{f.label}</Text>
                    {f.hint ? <Text style={s.fieldHint}>{f.hint}</Text> : null}
                    <TextInput
                      style={[s.input, masked && s.inputMasked]}
                      value={val}
                      onChangeText={v => setVal(f.key, v)}
                      onFocus={() => isSecret && onSecretFocus(f.key)}
                      placeholder={f.hint}
                      placeholderTextColor={C.textMute}
                      autoCapitalize="none" autoCorrect={false} spellCheck={false}
                    />
                    {masked ? <Text style={s.maskedHint}>已配置 · 点输入框可填新值覆盖</Text> : null}
                  </View>
                );
              })}
            </View>

            <TouchableOpacity
              style={[s.bigSave, saving && { opacity: 0.5 }]}
              onPress={save} disabled={saving}
            >
              <Text style={s.bigSaveText}>{saving ? '保存中…' : '保存到后端'}</Text>
            </TouchableOpacity>
          </>
        ) : null}

        <View style={s.card}>
          <Text style={s.cardTitle}>账号</Text>
          <Text style={s.hint}>{currentUsername()}</Text>
          <TouchableOpacity
            style={[s.ghostBtn, { marginTop: 10, marginRight: 0 }]}
            onPress={async () => {
              await logout();
              router.replace('/login');
            }}
          >
            <Text style={s.ghostBtnText}>退出登录</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function usePageStyles() {
  const C = usePageColors();
  const s = useMemo(() => makeStyles(C), [C]);
  return { C, s };
}

function makeStyles(C: PageColors) {
  return StyleSheet.create({
  card: {
    backgroundColor: C.card, borderColor: C.border, borderWidth: 1,
    borderRadius: 14, padding: 16, marginBottom: 16,
  },
  cardTitle: { color: C.text, fontSize: 17, fontWeight: '700', marginBottom: 10 },
  hint: { color: C.textDim, fontSize: 12, lineHeight: 18, marginBottom: 8 },
  fieldLabel: { color: C.text, fontSize: 14, fontWeight: '600', marginBottom: 4 },
  fieldHint: { color: C.textMute, fontSize: 11, marginBottom: 5 },
  input: {
    color: C.text, backgroundColor: C.card2,
    borderColor: C.border, borderWidth: 1, borderRadius: 10,
    paddingHorizontal: 14, paddingVertical: 11, fontSize: 14,
  },
  inputMasked: { color: C.textDim },
  maskedHint: { color: C.textMute, fontSize: 10, marginTop: 4, fontStyle: 'italic' },
  row: { flexDirection: 'row', marginTop: 10 },
  ghostBtn: {
    flex: 1, borderColor: C.accent, borderWidth: 1, borderRadius: 10,
    paddingVertical: 11, alignItems: 'center' as const, marginRight: 8,
  },
  ghostBtnText: { color: C.accent2, fontSize: 14, fontWeight: '600' },
  primaryBtn: {
    flex: 1, backgroundColor: C.accent, borderRadius: 10,
    paddingVertical: 11, alignItems: 'center' as const,
  },
  primaryBtnText: { color: '#fff', fontSize: 14, fontWeight: '700' },
  testResult: { color: C.textDim, fontSize: 12, marginTop: 10 },
  resetText: {
    color: C.textMute, fontSize: 12, textAlign: 'center' as const, marginTop: 12,
    textDecorationLine: 'underline' as const,
  },
  providerRow: { flexDirection: 'row' as const, marginTop: 6, marginBottom: 8 },
  providerBtn: {
    flex: 1, paddingVertical: 10, borderRadius: 10, alignItems: 'center' as const,
    borderColor: C.border, borderWidth: 1, marginRight: 8, backgroundColor: C.card2,
  },
  providerBtnActive: { backgroundColor: C.accent, borderColor: C.accent },
  providerBtnText: { color: C.textDim, fontSize: 14 },
  bigSave: {
    backgroundColor: C.accent, borderRadius: 26,
    paddingVertical: 16, alignItems: 'center' as const, marginBottom: 16,
  },
  bigSaveText: { color: '#fff', fontSize: 17, fontWeight: '800' },
});
}
