/** SSE 解析和一轮聊天的事件归并。不依赖界面。 */

export type RawEvent = { event: string; data: string };

export type StreamBubble = {
  jp: string;
  zh: string;
  emotion?: string;
  audio_b64?: string;
};

export type TurnState = {
  bubbles: StreamBubble[];
  done: Record<string, unknown> | null;
  error: string | null;
};

export function emptyTurn(): TurnState {
  return { bubbles: [], done: null, error: null };
}

function parseBlock(block: string): RawEvent | null {
  let event = 'message';
  const data: string[] = [];
  for (const line of block.split(/\r?\n/)) {
    if (!line || line.startsWith(':')) continue;
    if (line.startsWith('event:')) event = line.slice(6).trim();
    else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''));
  }
  if (!data.length) return null;
  return { event, data: data.join('\n') };
}

/** 把新到的文本并进缓冲，取出已经收齐的事件。半截事件留在 buffer。 */
export function feedSse(buffer: string, chunk: string): { buffer: string; events: RawEvent[] } {
  const rest = buffer + chunk;
  const events: RawEvent[] = [];
  let start = 0;
  while (start <= rest.length) {
    const lf = rest.indexOf('\n\n', start);
    const crlf = rest.indexOf('\r\n\r\n', start);
    let sep = -1;
    let sepLen = 0;
    if (lf >= 0 && (crlf < 0 || lf <= crlf)) {
      sep = lf;
      sepLen = 2;
    } else if (crlf >= 0) {
      sep = crlf;
      sepLen = 4;
    }
    if (sep < 0) break;
    const parsed = parseBlock(rest.slice(start, sep));
    if (parsed) events.push(parsed);
    start = sep + sepLen;
  }
  return { buffer: rest.slice(start), events };
}

export function applyChatEvent(state: TurnState, event: string, data: string): TurnState {
  let payload: Record<string, unknown> = {};
  try {
    payload = JSON.parse(data) as Record<string, unknown>;
  } catch {
    return state;
  }
  if (event === 'message') {
    const index = Number(payload.index);
    if (!Number.isInteger(index) || index < 0) return state;
    const bubbles = state.bubbles.slice();
    const prev = bubbles[index];
    bubbles[index] = {
      jp: String(payload.jp ?? ''),
      zh: String(payload.zh ?? ''),
      emotion: typeof payload.emotion === 'string' ? payload.emotion : prev?.emotion,
      audio_b64: prev?.audio_b64,
    };
    return { ...state, bubbles };
  }
  if (event === 'audio') {
    const index = Number(payload.index);
    const bubbles = state.bubbles.slice();
    const cur = bubbles[index];
    if (!cur) return state;
    bubbles[index] = { ...cur, audio_b64: String(payload.audio_b64 ?? '') };
    return { ...state, bubbles };
  }
  if (event === 'replace') {
    const list = Array.isArray(payload.messages) ? payload.messages : [];
    const emotion = typeof payload.emotion === 'string' ? payload.emotion : undefined;
    return {
      ...state,
      bubbles: list.map((item) => {
        const row = item as { jp?: string; zh?: string };
        return { jp: String(row.jp ?? ''), zh: String(row.zh ?? ''), emotion };
      }),
    };
  }
  if (event === 'done') return { ...state, done: payload };
  if (event === 'error') return { ...state, error: String(payload.error ?? 'error') };
  return state;
}

export function busyLine(data: { busy?: boolean; activity?: string; location?: string; until?: string } | null | undefined): string | null {
  if (!data?.busy) return null;
  const place = [data.activity, data.location].filter(Boolean).join(' · ');
  const until = data.until ? `，大概 ${data.until} 点有空` : '';
  return `他现在在忙：${place}${until}`;
}
