import fs from 'fs';
import path from 'path';
import { dueProactive } from '../services/proactiveTasks';

const now = new Date(2026, 11, 12, 15, 0, 0);
const task = {
  id: 7, title: '喝水', due_time: '15:00', due_date: '2026-12-12', completed: false, repeat_type: 'none',
};

test('a due task is reminded once, then asked again after an hour', () => {
  expect(dueProactive(task, {}, now)).toEqual({ mode: 'remind', stateKey: '7_2026-12-12' });
  expect(dueProactive(task, { '7_2026-12-12': { reminded: true } }, now)).toBeNull();
  const later = new Date(2026, 11, 12, 16, 30, 0);
  expect(dueProactive({ ...task, due_time: '15:00' }, { '7_2026-12-12': { reminded: true } }, later))
    .toEqual({ mode: 'overdue', stateKey: '7_2026-12-12' });
  expect(dueProactive(task, {}, later)?.mode).toBe('overdue');
});

test('finished tasks and tasks without a time are left alone', () => {
  expect(dueProactive({ ...task, completed: true }, {}, now)).toBeNull();
  expect(dueProactive({ ...task, due_time: null }, {}, now)).toBeNull();
  expect(dueProactive({
    ...task, repeat_type: 'daily', last_completed_date: '2026-12-12',
  }, {}, now)).toBeNull();
});

test('the chat screen syncs proactive replies instead of calling the old inbox', () => {
  const src = fs.readFileSync(path.join(__dirname, '../components/chat/useChatStream.ts'), 'utf8');
  expect(src).not.toContain('/proactive/pending');
  expect(src).not.toContain('/proactive/read');
  expect(src).toContain('/chat/proactive');
  expect(src).toContain('/tts/resynth');
});
