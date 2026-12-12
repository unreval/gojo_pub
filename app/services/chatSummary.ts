import AsyncStorage from '@react-native-async-storage/async-storage';
import { api } from './api';
import {
  messageKey, migrateLegacy, Scope, setUnread, unreadKey, writeMessages,
} from './characterStorage';
import { lastServerId, mergeHistory, pullUntilEmpty, ServerBubble } from './chatHistory';
import type { Message } from '../types/message';

export type ChatSummary = { text: string; timeLabel: string; unread: number };

function formatListTime(timestamp?: number): string {
  if (!timestamp) return '';
  const date = new Date(timestamp);
  const now = new Date();
  if (date.toDateString() === now.toDateString()) {
    const hour = String(date.getHours()).padStart(2, '0');
    const minute = String(date.getMinutes()).padStart(2, '0');
    return `${hour}:${minute}`;
  }
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return '昨天';
  const days = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  if (now.getTime() - date.getTime() < 7 * 86400000) return days[date.getDay()];
  return `${date.getMonth() + 1}/${date.getDate()}`;
}

function previewText(message?: Message): string {
  if (!message) return '';
  if ((message.imageUrl || message.imageUri) && !message.text) return '[图片]';
  return message.text || '';
}

/** 把这个角色还没拉下来的消息补进本地，未读数字留给列表。预览失败不影响角色名单。 */
export async function loadChatSummary(scope: Scope): Promise<ChatSummary> {
  try { await migrateLegacy(scope); } catch { /* 旧记录搬不走就看现在这份 */ }
  let local: Message[] = [];
  try {
    const raw = await AsyncStorage.getItem(messageKey(scope));
    if (raw) local = JSON.parse(raw) as Message[];
  } catch {
    local = [];
  }
  let merged = local;
  try {
    const rows = await pullUntilEmpty(lastServerId(local), async (afterId) => {
      const page = await api.get(`${scope.server}/chat/messages`, {
        params: { character_id: scope.id, after_id: afterId, limit: 100 },
        timeout: 10000,
      });
      return (page.data?.messages || []) as ServerBubble[];
    }, () => false);
    const result = mergeHistory(local, rows);
    merged = result.messages;
    if (rows.length > 0) await writeMessages(scope, JSON.stringify(result.messages));
    if (result.unread > 0) await setUnread(scope, result.unread, true);
  } catch { /* 消息接口失败时仍显示本地最后一条 */ }
  const unread = Number(await AsyncStorage.getItem(unreadKey(scope)) || 0);
  const last = [...merged].reverse().find((item) => item.text || item.imageUrl || item.imageUri);
  return {
    text: previewText(last),
    timeLabel: formatListTime(last?.timestamp),
    unread: Number.isFinite(unread) && unread > 0 ? unread : 0,
  };
}
