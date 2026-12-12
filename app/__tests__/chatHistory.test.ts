import { mergeHistory, pullUntilEmpty, type ServerBubble } from '../services/chatHistory';
import type { Message } from '../types/message';

test('sync walks pages until an empty one and counts unseen replies', async () => {
  const pages: ServerBubble[][] = [
    [
      { id: 1, role: 'user', zh: '第一句' },
      { id: 2, role: 'assistant', jp: 'こんにちは', zh: '你好' },
    ],
    [
      { id: 3, role: 'assistant', jp: 'まだ起きてる', zh: '还没睡' },
    ],
    [],
  ];
  const calls: number[] = [];
  const rows = await pullUntilEmpty(0, async (afterId) => {
    calls.push(afterId);
    return pages.shift() || [];
  }, () => false);
  expect(calls).toEqual([0, 2, 3]);
  const local: Message[] = [{ id: 'local', role: 'user', text: '第一句', timestamp: 1 }];
  const merged = mergeHistory(local, rows);
  expect(merged.messages.map((item) => item.serverId)).toEqual([1, 2, 3]);
  expect(merged.messages[0].id).toBe('local');
  expect(merged.unread).toBe(2);
  expect(merged.messages[1].text).toBe('こんにちは');
  expect(merged.messages[1].subtitle).toBe('你好');
});
