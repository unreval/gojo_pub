export type TaskSnap = {
  id: number | string;
  title?: string;
  due_time?: string | null;
  due_date?: string | null;
  repeat_type?: string | null;
  completed?: boolean;
  last_completed_date?: string | null;
};

export type RemindFlags = { reminded?: boolean; askedOverdue?: boolean };

export function todayKey(now: Date): string {
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

/** 到点提醒，或过了一小时还没做的追问。已经记过的不再触发。 */
export function dueProactive(
  task: TaskSnap,
  state: Record<string, RemindFlags>,
  now: Date,
): { mode: 'remind' | 'overdue'; stateKey: string } | null {
  if (!task.due_time || !task.title) return null;
  const today = todayKey(now);
  const daily = task.repeat_type === 'daily';
  const done = daily ? task.last_completed_date === today : !!task.completed;
  if (done) return null;
  const dueDate = daily ? today : task.due_date;
  if (!dueDate) return null;
  const [year, month, day] = dueDate.split('-').map(Number);
  const [hour, minute] = task.due_time.split(':').map(Number);
  if ([year, month, day, hour, minute].some((value) => Number.isNaN(value))) return null;
  const due = new Date(year, month - 1, day, hour, minute, 0);
  const minsSince = (now.getTime() - due.getTime()) / 60000;
  const stateKey = `${task.id}_${dueDate}`;
  const flags = state[stateKey] || {};
  if (minsSince >= -3 && minsSince < 60 && !flags.reminded) return { mode: 'remind', stateKey };
  if (minsSince >= 60 && minsSince < 1440 && !flags.askedOverdue) return { mode: 'overdue', stateKey };
  return null;
}
