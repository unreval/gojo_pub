// constants/theme.ts — 共享颜色和常量
export const C = {
  bg:        '#070d1a',
  card:      '#0d1a2e',
  card2:     '#0f2040',
  border:    '#1a3a5c',
  accent:    '#3b82f6',
  accent2:   '#60a5fa',
  accentDim: '#1d4ed8',
  text:      '#e8f4ff',
  textDim:   '#7ba8d0',
  textMute:  '#3d6080',
  userBubble:'#1d4ed8',
  income:    '#22c55e',
  expense:   '#ef4444',
};

export const EMOTION_COLORS: Record<string,string> = {
  平静:'#4a90a4', 自信:'#c9a84c', 嘲讽:'#8e6b9e',
  开心:'#3b82f6', 激动:'#e05c5c', 温柔:'#5ba88a',
  认真:'#2563eb', 疑惑:'#7c8fa6', 调皮:'#3b82f6',
  悲伤:'#3a5f7a', 愤怒:'#c0392b',
};

export const EMOTION_LABELS: Record<string,string> = {
  平静:'😐', 自信:'😏', 嘲讽:'🙄', 开心:'😄', 激动:'🔥',
  温柔:'🌸', 认真:'😤', 疑惑:'🤔', 调皮:'😝', 悲伤:'😔', 愤怒:'😠',
};

export const TAG_COLORS: Record<string,string> = {
  约定:'#3b82f6', 学习:'#8b5cf6', 运动:'#22c55e', 工作:'#f59e0b', 其他:'#6b7280',
};

export const TAGS = Object.keys(TAG_COLORS);
export const CATEGORIES = ['餐饮','购物','交通','娱乐','学习','医疗','收入','其他'];
export const WEEKDAYS = ['日','一','二','三','四','五','六'];
export const MONTHS = ['一月','二月','三月','四月','五月','六月','七月','八月','九月','十月','十一月','十二月'];

import AsyncStorage from '@react-native-async-storage/async-storage';
export const DEFAULT_SERVER_URL =
  process.env.EXPO_PUBLIC_API_URL || 'https://core.dreamlightgj.com';

export let SERVER_URL = DEFAULT_SERVER_URL;

// 登录之后才有。不再在本机随机生成，也不再让人在设置里手填。
export let FIXED_USER_ID = '';

export function adoptUser(id: string) {
  FIXED_USER_ID = id || '';
}

/** 读当前用户。用函数，避免页面拿到打包时的空值。 */
export function activeUserId() {
  return FIXED_USER_ID;
}

/** 正式包只接受 https。开发模式或 EXPO_PUBLIC_ALLOW_HTTP=1 才允许 http。 */
export function allowInsecureHttp(): boolean {
  if (process.env.EXPO_PUBLIC_ALLOW_HTTP === '1') return true;
  return (globalThis as { __DEV__?: boolean }).__DEV__ === true;
}

/** 登录、注册、设置、恢复默认和启动时读出的地址都走这里。 */
export function checkServerUrl(raw: string): string {
  const text = (raw || '').trim();
  if (!text) throw new Error('请填写后端地址');
  let url: URL;
  try {
    url = new URL(text);
  } catch {
    throw new Error(allowInsecureHttp() ? '地址必须以 http:// 或 https:// 开头' : '地址必须以 https:// 开头');
  }
  if (url.username || url.password) throw new Error('地址里不能带用户名或密码');
  const https = url.protocol === 'https:';
  const http = url.protocol === 'http:' && allowInsecureHttp();
  if (!https && !http) {
    throw new Error(allowInsecureHttp() ? '地址必须以 http:// 或 https:// 开头' : '地址必须以 https:// 开头');
  }
  const path = url.pathname.replace(/\/+$/, '');
  const port = url.port ? `:${url.port}` : '';
  return `${url.protocol}//${url.hostname}${port}${path === '/' ? '' : path}`;
}

export function serverOriginOf(raw: string): string {
  return new URL(checkServerUrl(raw)).origin;
}

/** 私人缓存键，带上服务器 origin 和用户。主题和服务器地址不要用这个。 */
export function scopedKey(name: string) {
  let origin = '';
  try { origin = new URL(SERVER_URL).origin; } catch { origin = SERVER_URL || ''; }
  return `u:${encodeURIComponent(origin)}:${FIXED_USER_ID}:${name}`;
}

function legacyScopedKey(name: string) {
  return `u:${FIXED_USER_ID}:${name}`;
}

/** 第一次读到旧键时迁到当前服务器，避免两台服务器串缓存。 */
export async function readScoped(name: string): Promise<string | null> {
  const next = scopedKey(name);
  const found = await AsyncStorage.getItem(next);
  if (found != null) return found;
  const old = legacyScopedKey(name);
  const legacy = await AsyncStorage.getItem(old);
  if (legacy == null) return null;
  await AsyncStorage.setItem(next, legacy);
  await AsyncStorage.removeItem(old);
  return legacy;
}

export async function writeScoped(name: string, value: string): Promise<void> {
  await AsyncStorage.setItem(scopedKey(name), value);
  await AsyncStorage.removeItem(legacyScopedKey(name));
}

export async function removeScoped(name: string): Promise<void> {
  await AsyncStorage.removeItem(scopedKey(name));
  await AsyncStorage.removeItem(legacyScopedKey(name));
}

export const setServerUrl = async (url: string) => {
  SERVER_URL = checkServerUrl(url);
  try { await AsyncStorage.setItem('server_url', SERVER_URL); } catch {}
  return SERVER_URL;
};

/** 启动时只恢复服务器地址。不合法的已存地址退回默认。 */
export async function loadAppConfig() {
  try {
    const saved = await AsyncStorage.getItem('server_url');
    SERVER_URL = checkServerUrl(saved || DEFAULT_SERVER_URL);
    if (saved && saved !== SERVER_URL) await AsyncStorage.setItem('server_url', SERVER_URL);
  } catch (e) {
    console.warn('[theme] loadAppConfig failed', e);
    try { SERVER_URL = checkServerUrl(DEFAULT_SERVER_URL); } catch { SERVER_URL = DEFAULT_SERVER_URL; }
  }
}

/** 当前登录用户。页面不要自己再生成一个 id。 */
export async function getCurrentUserId(): Promise<string> {
  return FIXED_USER_ID;
}

export function uid() { return Math.random().toString(36).slice(2); }
export function nowTime() {
  const d = new Date();
  return `${d.getHours().toString().padStart(2,'0')}:${d.getMinutes().toString().padStart(2,'0')}`;
}
export function dateKey(y:number, m:number, d:number) {
  return `${y}-${String(m+1).padStart(2,'0')}-${String(d).padStart(2,'0')}`;
}
export function todayStr() {
  const d = new Date();
  return `${d.getMonth()+1}月${d.getDate()}日`;
}