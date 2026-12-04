"""后台 LLM 的开关、每用户上限、全局上限和幂等，都记在 bg_task_runs。"""
import os
from datetime import datetime

from config import CN_TZ
from db import get_conn

_LOCK_NS = 7412002


def init_bg_tables():
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('''CREATE TABLE IF NOT EXISTS bg_task_runs (
        user_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        run_key TEXT NOT NULL,
        run_date DATE NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (user_id, run_key))''')
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_bg_runs_day
                   ON bg_task_runs(run_date, kind)''')
        conn.commit()
        cur.close()
        conn.close()
    finally:
        conn.close()


def _limit_for(kind):
    if kind == 'proactive':
        return int(os.environ.get('BG_LIMIT_PROACTIVE_PER_USER_DAY', '3'))
    if kind == 'diary':
        return int(os.environ.get('BG_LIMIT_DIARY_PER_USER_DAY', '1'))
    return None


def claim_bg_run(user_id, kind, run_key, count_user_limit=True):
    """全部通过才返回 True。调用方必须在真正请求 LLM 之前调用。"""
    return decide_bg_run(user_id, kind, run_key, count_user_limit=count_user_limit) == 'ok'


def decide_bg_run(user_id, kind, run_key, count_user_limit=True):
    """返回 ok，或 disabled / banned / missing / inactive / user_limit / global_limit / duplicate。"""
    if os.environ.get('BACKGROUND_JOBS_ENABLED') != '1':
        return 'disabled'
    today = datetime.now(CN_TZ).date()
    conn = get_conn()
    try:
        cur = conn.cursor()

        def stop(reason):
            conn.rollback()
            cur.close()
            conn.close()
            return reason

        cur.execute('SELECT status FROM users WHERE id = %s', (user_id,))
        row = cur.fetchone()
        if not row:
            return stop('missing')
        if row[0] == 'banned':
            return stop('banned')
        if row[0] != 'active':
            return stop('inactive')
        day_number = int(today.strftime('%Y%m%d'))
        cur.execute('SELECT pg_advisory_xact_lock(%s, %s)', (_LOCK_NS, day_number))
        per_user = _limit_for(kind) if count_user_limit else None
        if per_user is not None:
            cur.execute(
                '''SELECT COUNT(*) FROM bg_task_runs
                   WHERE user_id = %s AND kind = %s AND run_date = %s''',
                (user_id, kind, today),
            )
            if cur.fetchone()[0] >= per_user:
                return stop('user_limit')
        if kind == 'memory_extract':
            global_limit = int(os.environ.get('BG_GLOBAL_MEMORY_JOBS_PER_DAY', '5000'))
            cur.execute(
                '''SELECT COUNT(*) FROM bg_task_runs
                   WHERE run_date = %s AND kind = %s''',
                (today, 'memory_extract'),
            )
        else:
            global_limit = int(os.environ.get('BG_GLOBAL_LLM_CALLS_PER_DAY', '300'))
            cur.execute(
                '''SELECT COUNT(*) FROM bg_task_runs
                   WHERE run_date = %s AND kind <> %s''',
                (today, 'memory_extract'),
            )
        if cur.fetchone()[0] >= global_limit:
            return stop('global_limit')
        cur.execute(
            '''INSERT INTO bg_task_runs (user_id, kind, run_key, run_date)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT DO NOTHING
               RETURNING user_id''',
            (user_id, kind, run_key, today),
        )
        if not cur.fetchone():
            return stop('duplicate')
        conn.commit()
        cur.close()
        conn.close()
        return 'ok'
    finally:
        conn.close()
