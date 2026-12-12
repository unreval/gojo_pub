import type { Message } from '../types/message';

export type ServerBubble = {
  id: number;
  role: string;
  jp?: string | null;
  zh?: string | null;
  created_at?: string | null;
  image_url?: string | null;
};

export function lastServerId(messages: Message[]): number {
  return messages.reduce((max, item) => Math.max(max, item.serverId || 0), 0);
}

function stamp(value?: string | null): number {
  if (!value) return Date.now();
  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? Date.now() : parsed;
}

/**
 * 按服务器 id 合并。本地还没对上号的气泡，用角色和正文对上之后写上 id。
 * 服务器有、本地没有的角色回复记入 unread。
 */
export function mergeHistory(local: Message[], incoming: ServerBubble[]): { messages: Message[]; unread: number } {
  const byServer = new Map<number, Message>();
  const pending: Message[] = [];
  for (const item of local) {
    if (typeof item.serverId === 'number') byServer.set(item.serverId, item);
    else pending.push(item);
  }
  const used = new Set<string>();
  let unread = 0;
  for (const row of incoming) {
    if (byServer.has(row.id)) continue;
    const role: Message['role'] = row.role === 'user' ? 'user' : 'gojo';
    const text = role === 'user' ? (row.zh || '') : (row.jp || '');
    const subtitle = role === 'gojo' ? (row.zh || undefined) : undefined;
    const match = pending.find((item) => !used.has(item.id) && item.role === role && item.text === text);
    if (match) {
      used.add(match.id);
      byServer.set(row.id, {
        ...match,
        serverId: row.id,
        failed: false,
        imageUrl: row.image_url || match.imageUrl,
        subtitle: match.subtitle || subtitle,
      });
      continue;
    }
    if (role === 'gojo') unread += 1;
    const when = stamp(row.created_at);
    const clock = new Date(when);
    byServer.set(row.id, {
      id: `srv_${row.id}`,
      serverId: row.id,
      role,
      text,
      subtitle,
      imageUrl: row.image_url || undefined,
      time: `${String(clock.getHours()).padStart(2, '0')}:${String(clock.getMinutes()).padStart(2, '0')}`,
      timestamp: when,
    });
  }
  const messages = [
    ...byServer.values(),
    ...pending.filter((item) => !used.has(item.id)),
  ];
  messages.sort((a, b) => {
    const left = a.serverId ?? Number.MAX_SAFE_INTEGER;
    const right = b.serverId ?? Number.MAX_SAFE_INTEGER;
    if (left !== right) return left - right;
    return (a.timestamp ?? 0) - (b.timestamp ?? 0);
  });
  return { messages, unread };
}

/** 一直拉到空页。调用方负责在换号后停掉 getPage。 */
export async function pullUntilEmpty(
  afterId: number,
  getPage: (afterId: number) => Promise<ServerBubble[]>,
  stopped: () => boolean,
): Promise<ServerBubble[]> {
  const all: ServerBubble[] = [];
  let after = afterId;
  while (!stopped()) {
    const batch = await getPage(after);
    if (stopped() || batch.length === 0) break;
    all.push(...batch);
    after = batch[batch.length - 1].id;
  }
  return all;
}
