import { applyChatEvent, emptyTurn, feedSse } from '../services/chatStream';

function eventsOf(chunks: string[]) {
  let buffer = '';
  const events = [];
  for (const chunk of chunks) {
    const fed = feedSse(buffer, chunk);
    buffer = fed.buffer;
    events.push(...fed.events);
  }
  return events;
}

test('one event split across chunks still parses', () => {
  const raw = 'event: message\ndata: {"index":0,"jp":"こんにちは","zh":"你好"}\n\n';
  const events = eventsOf([raw.slice(0, 11), raw.slice(11, 28), raw.slice(28)]);
  expect(events).toEqual([
    { event: 'message', data: '{"index":0,"jp":"こんにちは","zh":"你好"}' },
  ]);
});

test('one chunk can hold several events, including done and error', () => {
  const chunk = [
    'event: done',
    'data: {"ok":true,"note":"结束"}',
    '',
    'event: error',
    'data: {"error":"失败了"}',
    '',
    '',
  ].join('\n');
  const events = eventsOf([chunk]);
  expect(events.map((item) => item.event)).toEqual(['done', 'error']);
  expect(JSON.parse(events[0].data).note).toBe('结束');
  expect(JSON.parse(events[1].data).error).toBe('失败了');
});

test('replace drops old bubbles and the next audio uses the new index', () => {
  let state = emptyTurn();
  state = applyChatEvent(state, 'message', JSON.stringify({ index: 0, jp: '古い', zh: '旧' }));
  state = applyChatEvent(state, 'message', JSON.stringify({ index: 1, jp: 'もう一つ', zh: '另一条' }));
  state = applyChatEvent(state, 'audio', JSON.stringify({ index: 1, audio_b64: 'OLD' }));
  state = applyChatEvent(state, 'replace', JSON.stringify({
    emotion: '平静',
    messages: [{ jp: '新しい一文', zh: '换成这一句' }],
  }));
  expect(state.bubbles).toEqual([{ jp: '新しい一文', zh: '换成这一句', emotion: '平静' }]);
  state = applyChatEvent(state, 'audio', JSON.stringify({ index: 0, audio_b64: 'NEW' }));
  expect(state.bubbles[0].audio_b64).toBe('NEW');
  expect(state.bubbles).toHaveLength(1);
});
