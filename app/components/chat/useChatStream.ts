import AsyncStorage from '@react-native-async-storage/async-storage';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Alert, Platform } from 'react-native';
import * as FileSystem from 'expo-file-system/legacy';
import { Audio } from 'expo-av';
import * as Clipboard from 'expo-clipboard';
import * as IntentLauncher from 'expo-intent-launcher';
import * as Notifications from 'expo-notifications';
import { useRouter } from 'expo-router';
import { api, apiFetch, apiFetchStream } from '../../services/api';
import { lastServerId, mergeHistory, pullUntilEmpty, type ServerBubble } from '../../services/chatHistory';
import { pickCameraPhoto, pickLibraryPhoto } from '../../services/chatImages';
import { applyChatEvent, busyLine, emptyTurn, feedSse, type TurnState } from '../../services/chatStream';
import {
  Scope, audioDirectory, captureWriteScope, ensureAudioDirectory, guardedWrite, imageDirectory,
  isBlocked, messageKey, migrateLegacy, proactiveKey, scopeKey, setUnread, subscribeDeletion, writeAudioFile, writeMessages,
} from '../../services/characterStorage';
import { dueProactive, type RemindFlags } from '../../services/proactiveTasks';
import { activeUserId, nowTime, SERVER_URL } from '../../constants/theme';
import { linkSignal, sessionEpoch, subscribeSessionEnd } from '../../services/session';
import type { Account } from '../PendingTransactionCard';
import type { Message } from '../../types/message';

type Character = { id: string; name: string; voice_id?: string; avatar_url?: string | null };

const OFFLINE_STATE_RE = /<<<\s*OFFLINE_CHARACTER_STATES\s*>>>[\s\S]*$/i;

function clean(text?: string | null): string {
  if (!text) return '';
  return text.replace(OFFLINE_STATE_RE, '').trim();
}

function sanitize(message: Message): Message {
  if (message.role === 'user') return message;
  return { ...message, text: clean(message.text), subtitle: message.subtitle ? clean(message.subtitle) : message.subtitle };
}

async function readStream(response: Response, signal: AbortSignal, onState: (state: TurnState) => void) {
  const reader = response.body?.getReader();
  if (!reader) throw new Error('no stream');
  const decoder = new TextDecoder();
  let buffer = '';
  let state = emptyTurn();
  while (!signal.aborted) {
    const step = await reader.read();
    if (step.done) break;
    const fed = feedSse(buffer, decoder.decode(step.value, { stream: true }));
    buffer = fed.buffer;
    for (const event of fed.events) {
      state = applyChatEvent(state, event.event, event.data);
      onState(state);
    }
  }
  return state;
}

export function useChatStream(chatId: string, textPath: string) {
  const router = useRouter();
  const epochAtMount = useRef(sessionEpoch());
  const scope = useMemo<Scope>(() => captureWriteScope({ server: SERVER_URL, user: activeUserId(), id: chatId }), [chatId]);
  const alive = useCallback(() => !isBlocked(scope) && sessionEpoch() === epochAtMount.current, [scope]);

  const [character, setCharacter] = useState<Character | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [ready, setReady] = useState(false);
  const [sending, setSending] = useState(false);
  const [vision, setVision] = useState(true);
  const [autoplay, setAutoplay] = useState(true);
  const [plusOpen, setPlusOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [resynthingId, setResynthingId] = useState<string | null>(null);

  const messagesRef = useRef<Message[]>([]);
  const focusedRef = useRef(true);
  const soundRef = useRef<Audio.Sound | null>(null);
  const playIndex = useRef(0);
  const playAudio = useRef<(string | undefined)[]>([]);
  const pumping = useRef(false);
  const lastSent = useRef({ text: '', at: 0 });
  const checkingProactive = useRef(false);

  const sameEpoch = () => sessionEpoch() === epochAtMount.current;

  const remember = useCallback((next: Message[]) => {
    messagesRef.current = next;
    if (!sameEpoch()) return;
    writeMessages(scope, JSON.stringify(next)).catch(() => {});
  }, [scope]);

  const replaceMessages = useCallback((updater: (prev: Message[]) => Message[]) => {
    if (!alive() || !sameEpoch()) return;
    setMessages((prev) => {
      const next = updater(prev).map(sanitize);
      remember(next);
      return next;
    });
  }, [alive, remember]);

  const stopAudio = useCallback(() => {
    playAudio.current = [];
    playIndex.current = 0;
    pumping.current = false;
    soundRef.current?.unloadAsync().catch(() => {});
    soundRef.current = null;
  }, []);

  useEffect(() => subscribeSessionEnd(() => {
    focusedRef.current = false;
    stopAudio();
  }), [stopAudio]);

  useEffect(() => subscribeDeletion((deleted) => {
    if (deleted.server !== scope.server || deleted.id !== scope.id) return;
    focusedRef.current = false;
    stopAudio();
    router.replace('/(tabs)/chat' as never);
  }), [scope, router, stopAudio]);

  const playOne = useCallback((uri: string) => new Promise<void>((resolve) => {
    if (!Audio.Sound?.createAsync) { resolve(); return; }
    Audio.Sound.createAsync({ uri }, { shouldPlay: true, volume: 1 }).then(({ sound }) => {
      if (!sameEpoch() || !focusedRef.current) { sound.unloadAsync().catch(() => {}); resolve(); return; }
      soundRef.current = sound;
      sound.setOnPlaybackStatusUpdate((status) => {
        if (status.isLoaded && status.didJustFinish) {
          sound.unloadAsync().catch(() => {});
          if (soundRef.current === sound) soundRef.current = null;
          resolve();
        }
      });
    }).catch(() => resolve());
  }), []);

  const pump = useCallback(async () => {
    if (pumping.current || !autoplay || !focusedRef.current) return;
    pumping.current = true;
    while (sameEpoch() && focusedRef.current && autoplay) {
      const uri = playAudio.current[playIndex.current];
      if (uri == null) break;
      playIndex.current += 1;
      if (uri) await playOne(uri);
    }
    pumping.current = false;
  }, [autoplay, playOne]);

  const noteAudio = useCallback((index: number, uri: string) => {
    playAudio.current[index] = uri;
    void pump();
  }, [pump]);

  const refreshAccounts = useCallback(() => {
    api.get(`${scope.server}/accounts?user_id=${scope.user}`)
      .then((response) => { if (sameEpoch()) setAccounts(response.data?.accounts || []); })
      .catch(() => {});
  }, [scope]);

  const scheduleReminder = useCallback(async (reminder: { date: string; time: string; content: string; notification?: string; task_id?: number }) => {
    try {
      const permission = await Notifications.getPermissionsAsync();
      if (permission.status !== 'granted') {
        const asked = await Notifications.requestPermissionsAsync();
        if (asked.status !== 'granted') return;
      }
      const [hour, minute] = (reminder.time || '00:00').split(':').map(Number);
      const [year, month, day] = (reminder.date || '').split('-').map(Number);
      const when = new Date(year, month - 1, day, hour, minute, 0);
      if (when <= new Date()) return;
      const notifId = await guardedWrite(scope, () => Notifications.scheduleNotificationAsync({
        content: {
          title: character?.name || '提醒',
          body: reminder.notification || `おい、${reminder.content}の時間だよ。\n（喂，该${reminder.content}了。）`,
          sound: 'default',
          data: { character_scope: scopeKey(scope), task_id: reminder.task_id || null },
          ...(Platform.OS === 'android' ? { channelId: 'gojo-reminders' } : {}),
        },
        trigger: { type: Notifications.SchedulableTriggerInputTypes.DATE, date: when } as Notifications.NotificationTriggerInput,
      }));
      if (reminder.task_id && notifId) {
        await api.put(`${scope.server}/tasks/${reminder.task_id}`, { notification_id: notifId }).catch(() => {});
      }
      if (Platform.OS === 'android' && sameEpoch()) {
        const [y, m, d] = reminder.date.split('-').map(Number);
        const triggerDate = new Date(y, m - 1, d, hour, minute, 0);
        const hours = (triggerDate.getTime() - Date.now()) / 3600000;
        if (hours <= 24 && hours >= -0.1) {
          await IntentLauncher.startActivityAsync('android.intent.action.SET_ALARM', {
            extra: {
              'android.intent.extra.alarm.HOUR': hour,
              'android.intent.extra.alarm.MINUTES': minute,
              'android.intent.extra.alarm.MESSAGE': `🔔 ${reminder.content}`,
              'android.intent.extra.alarm.SKIP_UI': true,
              'android.intent.extra.alarm.VIBRATE': true,
            },
          }).catch(() => {});
        }
      }
    } catch (error) { console.warn('reminder error', error); }
  }, [character?.name, scope]);

  const applyExtras = useCallback(async (data: Record<string, unknown> | null | undefined) => {
    if (!data || !sameEpoch()) return;
    const cancelled = data.cancelled_tasks as { notification_id?: string }[] | undefined;
    if (Array.isArray(cancelled) && cancelled.length) {
      for (const item of cancelled) {
        for (const id of String(item.notification_id || '').split(',').map((part) => part.trim()).filter(Boolean)) {
          try { await Notifications.cancelScheduledNotificationAsync(id); } catch { /* 通知可能已经没了 */ }
        }
      }
      Alert.alert('提醒已取消', 'App 内的提醒已删除。如果之前设了系统闹钟，请到手机的时钟 App 里手动删除哦', [{ text: '知道了' }]);
    }
    const reminder = data.reminder as { date?: string; time?: string; content?: string; notification?: string; task_id?: number; duplicate?: boolean } | undefined;
    if (reminder?.date && reminder.time && !reminder.duplicate) {
      await scheduleReminder({ date: reminder.date, time: reminder.time, content: reminder.content || '', notification: reminder.notification, task_id: reminder.task_id });
    }
    const pending = data.pending_transaction as { type?: string; category?: string; amount?: number; desc?: string; account_hint?: string; date?: string | null; time?: string | null } | undefined;
    if (pending && (pending.type === 'in' || pending.type === 'out') && sameEpoch()) {
      const card: Message = {
        id: `${Date.now()}_pt`,
        role: 'gojo',
        text: '',
        timestamp: Date.now(),
        pendingTx: {
          type: pending.type,
          category: pending.category || '其他',
          amount: Number(pending.amount) || 0,
          desc: pending.desc || '',
          account_hint: pending.account_hint || '',
          date: pending.date || null,
          time: pending.time || null,
        },
        pendingStatus: 'pending',
      };
      replaceMessages((prev) => [...prev, card]);
      refreshAccounts();
    }
  }, [refreshAccounts, replaceMessages, scheduleReminder]);

  const bubblesToMessages = useCallback(async (bubbles: { jp: string; zh: string; audio_b64?: string }[], base: string) => {
    const made: Message[] = [];
    playAudio.current = [];
    playIndex.current = 0;
    for (let index = 0; index < bubbles.length; index += 1) {
      if (!sameEpoch()) return;
      const bubble = bubbles[index];
      const id = `${base}_${index}`;
      let audioUri = '';
      if (bubble.audio_b64 && bubble.audio_b64.length > 100) {
        audioUri = (await writeAudioFile(scope, id, bubble.audio_b64)) || '';
      }
      made.push({ id, role: 'gojo', text: bubble.jp, subtitle: bubble.zh || undefined, time: nowTime(), timestamp: Date.now() });
      if (audioUri) noteAudio(index, audioUri);
      else if (bubble.audio_b64 === '') noteAudio(index, '');
    }
    if (sameEpoch()) replaceMessages((prev) => [...prev, ...made]);
  }, [noteAudio, replaceMessages, scope]);

  const postTurn = useCallback(async (text: string) => {
    const epoch = sessionEpoch();
    const signal = linkSignal();
    const body = JSON.stringify({ text, user_id: scope.user, character_id: chatId });
    try {
      const response = await apiFetchStream(`${scope.server}/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body,
        signal,
      });
      if (signal.aborted || sessionEpoch() !== epoch) return { aborted: true as const };
      if (response.status !== 200) throw new Error(String(response.status));
      let latest = emptyTurn();
      latest = await readStream(response, signal, (state) => { latest = state; });
      if (signal.aborted || sessionEpoch() !== epoch) return { aborted: true as const };
      if (latest.error) return { error: latest.error };
      const done = latest.done || {};
      const fromDone = Array.isArray(done.messages) ? done.messages as { jp?: string; zh?: string; audio_b64?: string }[] : [];
      const bubbles = latest.bubbles.length
        ? latest.bubbles
        : fromDone.map((item) => ({ jp: item.jp || '', zh: item.zh || '', audio_b64: item.audio_b64 }));
      return { data: done, bubbles };
    } catch (error) {
      if (signal.aborted || sessionEpoch() !== epoch) return { aborted: true as const };
      try {
        const response = await api.post(`${scope.server}${textPath}`, {
          text, user_id: scope.user, character_id: chatId,
        });
        if (sessionEpoch() !== epoch) return { aborted: true as const };
        const data = response.data || {};
        const list = Array.isArray(data.messages) ? data.messages : (data.jp ? [{ jp: data.jp, zh: data.zh ?? '', audio_b64: data.audio_b64 ?? '' }] : []);
        return { data, bubbles: list.map((item: { jp?: string; zh?: string; audio_b64?: string }) => ({ jp: item.jp || '', zh: item.zh || '', audio_b64: item.audio_b64 || '' })) };
      } catch (fallback) {
        if (signal.aborted || sessionEpoch() !== epoch) return { aborted: true as const };
        return { error: fallback instanceof Error ? fallback.message : '发送失败' };
      }
    }
  }, [chatId, scope, textPath]);

  const deliver = useCallback(async (text: string, existingId?: string) => {
    if (!alive()) return;
    const id = existingId || String(Date.now());
    if (existingId) replaceMessages((prev) => prev.map((item) => item.id === id ? { ...item, failed: false } : item));
    else replaceMessages((prev) => [...prev, { id, role: 'user', text, time: nowTime(), timestamp: Date.now() }]);
    setSending(true);
    const epoch = sessionEpoch();
    try {
      const outcome = await postTurn(text);
      if (!alive() || !sameEpoch() || epoch !== sessionEpoch()) return;
      if ('aborted' in outcome) return;
      if ('error' in outcome) {
        replaceMessages((prev) => prev.map((item) => item.id === id ? { ...item, failed: true } : item));
        return;
      }
      const line = busyLine(outcome.data as { busy?: boolean; activity?: string; location?: string; until?: string });
      if (line) {
        replaceMessages((prev) => [...prev, { id: `${id}_busy`, role: 'gojo', text: line, time: nowTime(), timestamp: Date.now() }]);
      } else if (outcome.bubbles.length) {
        await bubblesToMessages(outcome.bubbles, `${id}_r`);
      }
      if (sameEpoch()) await applyExtras(outcome.data as Record<string, unknown>);
    } finally {
      if (sessionEpoch() === epoch) setSending(false);
    }
  }, [alive, applyExtras, bubblesToMessages, postTurn, replaceMessages]);

  const sendText = useCallback((textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending || !alive()) return;
    const now = Date.now();
    if (text === lastSent.current.text && now - lastSent.current.at < 2000) return;
    lastSent.current = { text, at: now };
    setInput('');
    void deliver(text);
  }, [alive, deliver, input, sending]);

  const retry = useCallback((message: Message) => {
    if (!message.failed || message.role !== 'user') return;
    lastSent.current = { text: '', at: 0 };
    void deliver(message.text, message.id);
  }, [deliver]);

  const sendImage = useCallback(async (photo: { uri: string; base64: string; mediaType: string }, caption: string) => {
    if (!alive() || sending) return;
    const id = String(Date.now());
    replaceMessages((prev) => [...prev, {
      id, role: 'user', text: caption || '📷 [图片]', time: nowTime(), timestamp: Date.now(), imageUri: photo.uri,
    }]);
    setSending(true);
    const epoch = sessionEpoch();
    try {
      const response = await api.post(`${scope.server}/chat/image`, {
        user_id: scope.user, character_id: chatId, text: caption,
        image_base64: photo.base64, media_type: photo.mediaType,
      });
      if (!alive() || sessionEpoch() !== epoch) return;
      const list = response.data?.messages || [];
      await bubblesToMessages(list.map((item: { jp?: string; zh?: string; audio_b64?: string }) => ({
        jp: item.jp || '', zh: item.zh || '', audio_b64: item.audio_b64 || '',
      })), `${id}_r`);
      if (sameEpoch()) await applyExtras(response.data);
    } catch {
      if (sessionEpoch() === epoch) replaceMessages((prev) => prev.map((item) => item.id === id ? { ...item, failed: true } : item));
    } finally {
      if (sessionEpoch() === epoch) setSending(false);
    }
  }, [alive, applyExtras, bubblesToMessages, chatId, replaceMessages, scope, sending]);

  const choosePhoto = useCallback(async (camera: boolean) => {
    if (!vision) {
      Alert.alert('当前模型不支持看图');
      return;
    }
    setPlusOpen(false);
    const picked = camera ? await pickCameraPhoto(scope) : await pickLibraryPhoto(scope);
    if (picked === 'denied') { Alert.alert('需要相机权限', '请在设置中允许访问相机'); return; }
    if (!picked || !sameEpoch()) return;
    const caption = input.trim();
    setInput('');
    await sendImage(picked, caption);
  }, [input, scope, sendImage, vision]);

  const syncHistory = useCallback(async (signal: AbortSignal, stopped: () => boolean) => {
    if (stopped() || !alive()) return;
    const saved = await AsyncStorage.getItem(messageKey(scope));
    let local: Message[] = [];
    if (saved) {
      try { local = (JSON.parse(saved) as Message[]).map(sanitize); } catch { local = []; }
    }
    if (stopped() || !alive()) return;
    const rows = await pullUntilEmpty(lastServerId(local), async (afterId) => {
      if (stopped() || !alive()) return [];
      const page = await api.get(`${scope.server}/chat/messages`, {
        params: { character_id: chatId, after_id: afterId, limit: 100 },
        signal,
      });
      return (page.data?.messages || []) as ServerBubble[];
    }, () => stopped() || !alive());
    if (stopped() || !alive()) return;
    const merged = mergeHistory(local, rows);
    for (const item of merged.messages) {
      if (!item.imageUrl || item.imageUri) continue;
      try {
        const absolute = item.imageUrl.startsWith('http') ? item.imageUrl : `${scope.server}${item.imageUrl}`;
        const file = await apiFetch(absolute, { signal });
        if (!file.ok || !sameEpoch()) continue;
        const bytes = new Uint8Array(await file.arrayBuffer());
        let binary = '';
        bytes.forEach((value) => { binary += String.fromCharCode(value); });
        const b64 = globalThis.btoa(binary);
        const dir = imageDirectory(scope);
        await FileSystem.makeDirectoryAsync(dir, { intermediates: true });
        const uri = `${dir}${item.serverId}.img`;
        await FileSystem.writeAsStringAsync(uri, b64, { encoding: FileSystem.EncodingType.Base64 });
        item.imageUri = uri;
      } catch { /* 图片下次进来再下 */ }
    }
    if (stopped() || !sameEpoch()) return;
    setMessages(merged.messages);
    remember(merged.messages);
    if (focusedRef.current) await setUnread(scope, 0);
    else if (merged.unread > 0) await setUnread(scope, merged.unread, true);
  }, [alive, chatId, remember, scope]);

  const replay = useCallback(async (message: Message) => {
    if (!alive() || message.role === 'user' || !message.text || resynthingId) return;
    const existing = `${audioDirectory(scope)}${encodeURIComponent(message.id)}.mp3`;
    const info = await FileSystem.getInfoAsync(existing);
    if (!alive()) return;
    if (info.exists) { await playOne(existing); return; }
    setResynthingId(message.id);
    try {
      const response = await api.post(`${scope.server}/tts/resynth`, {
        text: message.text, character_id: chatId,
      });
      if (!alive()) return;
      const b64 = response.data?.audio_b64 as string | undefined;
      if (!b64) { Alert.alert('语音合成失败', '稍后再试'); return; }
      const uri = await writeAudioFile(scope, message.id, b64);
      if (uri && alive()) await playOne(uri);
    } catch (error) {
      const code = (error as { response?: { data?: { error?: string } } })?.response?.data?.error;
      Alert.alert('语音合成失败', code === 'tts_failed' ? '语音服务忙，过几秒再点一次' : '稍后再试');
    } finally {
      if (sameEpoch()) setResynthingId(null);
    }
  }, [alive, chatId, playOne, resynthingId, scope]);

  useEffect(() => {
    const controller = new AbortController();
    const signal = linkSignal(controller.signal);
    let cancel = false;
    (async () => {
      try {
        await migrateLegacy(scope);
        if (cancel || !alive()) return;
        await Audio.setAudioModeAsync({
          allowsRecordingIOS: false, playsInSilentModeIOS: true,
          staysActiveInBackground: false, shouldDuckAndroid: true, playThroughEarpieceAndroid: false,
        }).catch(() => {});
        try {
          const response = await api.get(`${scope.server}/characters/${chatId}`, { signal });
          if (sameEpoch()) setCharacter(response.data);
        } catch { /* 角色信息缺失时仍显示 id */ }
        refreshAccounts();
        try {
          const config = await api.get(`${scope.server}/app/config`, { signal });
          if (typeof config.data?.vision === 'boolean' && sameEpoch()) setVision(config.data.vision);
        } catch { /* 读不到就先不置灰 */ }
        await syncHistory(signal, () => cancel);
        await ensureAudioDirectory(scope).catch(() => {});
        try {
          const files = await FileSystem.readDirectoryAsync(audioDirectory(scope));
          void files;
        } catch { /* 没有语音目录也没关系 */ }
      } catch (error) {
        console.warn('init chat', error);
      } finally {
        if (!cancel && sameEpoch()) setReady(true);
      }
    })();
    return () => { cancel = true; controller.abort(); };
  }, [alive, chatId, refreshAccounts, scope, syncHistory]);

  useEffect(() => {
    if (!ready) return;
    let cancel = false;
    const timer = setTimeout(() => {
      void (async () => {
        if (cancel || !alive() || checkingProactive.current) return;
        checkingProactive.current = true;
        try {
          const response = await api.get(`${scope.server}/tasks?user_id=${scope.user}`);
          if (cancel || !alive()) return;
          const tasks = (response.data?.tasks || []) as Parameters<typeof dueProactive>[0][];
          const raw = await AsyncStorage.getItem(proactiveKey(scope));
          const state: Record<string, RemindFlags> = raw ? JSON.parse(raw) : {};
          for (const task of tasks) {
            if (cancel || !alive()) return;
            const hit = dueProactive(task, state, new Date());
            if (!hit) continue;
            const prev = state[hit.stateKey] || {};
            state[hit.stateKey] = hit.mode === 'remind'
              ? { ...prev, reminded: true }
              : { ...prev, askedOverdue: true };
            await guardedWrite(scope, () => AsyncStorage.setItem(proactiveKey(scope), JSON.stringify(state)));
            if (cancel || !alive()) return;
            await api.post(`${scope.server}/chat/proactive`, {
              user_id: scope.user, character_id: chatId, task_title: task.title, mode: hit.mode,
            });
            if (cancel || !alive()) return;
            await syncHistory(linkSignal(), () => cancel || !alive());
            break;
          }
        } catch (error) {
          console.warn('proactive check', error);
        } finally {
          checkingProactive.current = false;
        }
      })();
    }, 600);
    return () => { cancel = true; clearTimeout(timer); };
  }, [alive, chatId, ready, scope, syncHistory]);

  const clearHistory = useCallback(() => {
    Alert.alert('清空记录', '只清空这个会话的记录，确认？', [
      { text: '取消', style: 'cancel' },
      { text: '清空', style: 'destructive', onPress: async () => {
        stopAudio();
        setMessages([]);
        remember([]);
        await FileSystem.deleteAsync(audioDirectory(scope), { idempotent: true }).catch(() => {});
        await FileSystem.deleteAsync(imageDirectory(scope), { idempotent: true }).catch(() => {});
      } },
    ]);
  }, [remember, scope, stopAudio]);

  const onLongPress = useCallback((message: Message) => {
    Alert.alert('这条消息', '', [
      { text: '复制', onPress: () => { void Clipboard.setStringAsync(message.subtitle ? `${message.text}\n${message.subtitle}` : message.text); } },
      { text: '删除', style: 'destructive', onPress: () => replaceMessages((prev) => prev.filter((item) => item.id !== message.id)) },
      { text: '取消', style: 'cancel' },
    ]);
  }, [replaceMessages]);

  return {
    scope, character, accounts, messages, input, setInput, ready, sending, vision, autoplay, setAutoplay,
    plusOpen, setPlusOpen, settingsOpen, setSettingsOpen, deleting, setDeleting,
    sendText, retry, replay, resynthingId, choosePhoto, clearHistory, onLongPress, refreshAccounts,
    setMessageStatus: (id: string, status: Message['pendingStatus']) => {
      replaceMessages((prev) => prev.map((item) => item.id === id ? { ...item, pendingStatus: status } : item));
    },
  };
}
