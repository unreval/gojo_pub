"""数据库连接 + 初始化 + 自动迁移"""
import os
import threading
import time

import psycopg2
from psycopg2 import extensions as _pg_ext
from psycopg2.pool import PoolError, ThreadedConnectionPool

from config import DATABASE_URL

_pool = None
_pool_key = None
_pool_lock = threading.Lock()


def close_pool():
    """关掉当前池，让测试能在没有残留连接时克隆模板库。"""
    global _pool, _pool_key
    with _pool_lock:
        pool = _pool
        _pool = None
        _pool_key = None
    if pool is not None and not getattr(pool, 'closed', True):
        try:
            pool.closeall()
        except Exception:
            pass


def _maxconn():
    try:
        n = int(os.environ.get('DB_POOL_MAX', '30'))
    except (TypeError, ValueError):
        n = 30
    return n if n >= 2 else 2


def _get_pool():
    global _pool, _pool_key
    key = (DATABASE_URL, _maxconn())
    pool = _pool
    if pool is not None and _pool_key == key and not pool.closed:
        return pool
    with _pool_lock:
        pool = _pool
        if pool is not None and _pool_key == key and not pool.closed:
            return pool
        old = pool
        new = ThreadedConnectionPool(2, key[1], DATABASE_URL)
        _pool = new
        _pool_key = key
    if old is not None and old is not new and not old.closed:
        try:
            old.closeall()
        except Exception:
            pass
    return new


class PooledConnection:
    """把连接归还到池里。调用方仍然写 conn.close()，不会真的断开。"""

    def __init__(self, pool, conn):
        self._pool = pool
        self._conn = conn
        self._returned = False

    def __getattr__(self, name):
        if self._returned:
            raise RuntimeError('connection already returned to pool')
        return getattr(self._conn, name)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        # 现有代码用 `with conn` 表示事务结束：成功提交，失败回滚。
        # 退出 with 后再归还连接，重复 close() 是空操作。
        try:
            if not self._returned and not self._conn.closed:
                if exc_type is None:
                    self._conn.commit()
                else:
                    self._conn.rollback()
        finally:
            self.close()
        return False

    def close(self):
        if self._returned:
            return
        self._returned = True
        conn = self._conn
        if conn.closed:
            self._pool.putconn(conn, close=True)
            return
        if conn.status != _pg_ext.STATUS_READY:
            conn.rollback()
        self._pool.putconn(conn)


def get_conn():
    from character_lifecycle import configure_connection
    pool = _get_pool()
    started = time.monotonic()
    while True:
        try:
            raw = pool.getconn()
            break
        except PoolError:
            if time.monotonic() - started >= 10:
                print('[db] 连接池耗尽')
                raise
            time.sleep(0.1)
    try:
        # 会话变量 gojo.source_characters 会留在被复用的连接上，每次取出都要重设。
        configure_connection(raw)
    except Exception:
        try:
            if raw.closed:
                pool.putconn(raw, close=True)
            else:
                if raw.status != _pg_ext.STATUS_READY:
                    raw.rollback()
                pool.putconn(raw)
        except Exception:
            pass
        raise
    return PooledConnection(pool, raw)


def init_db():
    conn = get_conn()
    try:
        cur = conn.cursor()

        # ── 角色表(核心新增)──
        cur.execute('''CREATE TABLE IF NOT EXISTS characters (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        name_en TEXT,
        avatar_url TEXT,
        voice_id TEXT,
        core_prompt TEXT NOT NULL,
        greeting TEXT,
        owner_id TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

        cur.execute("ALTER TABLE characters ADD COLUMN IF NOT EXISTS canon_lock TEXT DEFAULT ''")
        cur.execute('ALTER TABLE characters ADD COLUMN IF NOT EXISTS owner_id TEXT')
        cur.execute('ALTER TABLE characters ALTER COLUMN owner_id SET NOT NULL')
        # 旧库的 characters 是 CREATE TABLE IF NOT EXISTS 建的，后来才加 created_at。
        # 缺这一列时 GET /characters 的 ORDER BY 会 500。
        cur.execute('ALTER TABLE characters ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP')

        cur.execute('''CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

        # ★ 羁绊记忆：她和某角色之间的事（between）/ 她告诉角色的事（told）
        cur.execute('''CREATE TABLE IF NOT EXISTS bond_memory (
        id SERIAL PRIMARY KEY,
        user_id TEXT NOT NULL,
        character_id TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'between',
        content TEXT NOT NULL,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_bond_mem
                   ON bond_memory (user_id, character_id, kind, timestamp DESC)''')

        # ── 角色背景记忆表(替代 gojo_memory)──
        cur.execute('''CREATE TABLE IF NOT EXISTS character_memory (
        id SERIAL PRIMARY KEY,
        character_id TEXT NOT NULL,
        content TEXT NOT NULL,
        category TEXT DEFAULT '其他',
        keywords TEXT DEFAULT '',
        importance REAL DEFAULT 0.5,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

        # ── 短期记忆 ──
        cur.execute('''CREATE TABLE IF NOT EXISTS short_memory (
        id SERIAL PRIMARY KEY,
        user_id TEXT NOT NULL,
        character_id TEXT NOT NULL DEFAULT 'gojo',
        role TEXT,
        content TEXT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

        # ── 用户长期记忆 ──
        cur.execute('''CREATE TABLE IF NOT EXISTS long_memory (
        id SERIAL PRIMARY KEY,
        user_id TEXT NOT NULL,
        character_id TEXT NOT NULL DEFAULT 'gojo',
        content TEXT,
        category TEXT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

        # ── 用户统计 ──
        cur.execute('''CREATE TABLE IF NOT EXISTS user_stats (
        user_id TEXT PRIMARY KEY,
        first_chat_date TEXT NOT NULL,
        last_chat_date TEXT NOT NULL,
        total_days INTEGER DEFAULT 1)''')

        # ── 日程任务 ──
        cur.execute('''CREATE TABLE IF NOT EXISTS tasks (
        id SERIAL PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT '个人',
        due_date TEXT,
        due_time TEXT,
        reminder_minutes INTEGER,
        completed BOOLEAN DEFAULT FALSE,
        notification_id VARCHAR(255) DEFAULT NULL,
        repeat_type TEXT DEFAULT 'none',
        last_completed_date TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

        # ── ★ 记账·账户 ──
        cur.execute('''CREATE TABLE IF NOT EXISTS accounts (
        id SERIAL PRIMARY KEY,
        user_id TEXT NOT NULL,
        name TEXT NOT NULL,
        initial_balance REAL DEFAULT 0,
        icon TEXT DEFAULT '💰',
        sort_order INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

        # ── ★ 记账·收支记录 ──
        # type: 'in' 收入 / 'out' 支出。转账走 is_transfer=TRUE + transfer_id 配对。
        cur.execute('''CREATE TABLE IF NOT EXISTS accounting_records (
        id SERIAL PRIMARY KEY,
        user_id TEXT NOT NULL,
        account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        type TEXT NOT NULL,
        category TEXT DEFAULT '其他',
        description TEXT NOT NULL,
        amount REAL NOT NULL,
        record_date DATE NOT NULL,
        record_time TEXT,
        is_transfer BOOLEAN DEFAULT FALSE,
        transfer_id TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

        # 查询多按 user + 日期倒序,加索引
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_accounting_records_user_date
                   ON accounting_records (user_id, record_date DESC)''')
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_accounting_records_account
                   ON accounting_records (account_id)''')

        # ── ★ 角色自己的一天(日程表)──
        # 让角色有自己的生活节奏 —— 上课/出任务/洗澡时是真的走不开,
        # 消息只会显示已读,忙完才回。can_reply=false 的时段就是"只已读不回"。
        cur.execute('''CREATE TABLE IF NOT EXISTS char_schedule (
        id SERIAL PRIMARY KEY,
        character_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        sched_date DATE NOT NULL,
        start_time TEXT NOT NULL,        -- 'HH:MM'
        end_time TEXT NOT NULL,          -- 'HH:MM'
        title TEXT NOT NULL,             -- 做什么
        location TEXT DEFAULT '',        -- 在哪
        note TEXT DEFAULT '',            -- 角色口吻的一句碎碎念
        can_reply BOOLEAN DEFAULT TRUE,  -- 这段时间能不能回消息
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_sched_lookup
                   ON char_schedule (character_id, user_id, sched_date, start_time)''')
        cur.execute('''CREATE UNIQUE INDEX IF NOT EXISTS idx_sched_uniq
                   ON char_schedule (character_id, user_id, sched_date, start_time)''')

        # 聊天记录按气泡存。拉历史用，不进 prompt / 召回 / 主动消息。
        cur.execute('''CREATE TABLE IF NOT EXISTS chat_messages (
        id BIGSERIAL PRIMARY KEY,
        user_id TEXT NOT NULL,
        character_id TEXT NOT NULL,
        role TEXT NOT NULL,
        jp TEXT,
        zh TEXT,
        image_id BIGINT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now())''')
        cur.execute('ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS image_id BIGINT')
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_chat_messages_lookup
                   ON chat_messages (user_id, character_id, id)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS chat_images (
        id BIGSERIAL PRIMARY KEY,
        user_id TEXT NOT NULL,
        character_id TEXT NOT NULL,
        media_type TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now())''')
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_chat_images_lookup
                   ON chat_images (user_id, character_id, id)''')

        # ── 老表自动加列(向后兼容)──
        cur.execute("ALTER TABLE short_memory ADD COLUMN IF NOT EXISTS character_id TEXT DEFAULT 'gojo'")
        cur.execute("ALTER TABLE long_memory ADD COLUMN IF NOT EXISTS character_id TEXT DEFAULT 'gojo'")
        cur.execute("ALTER TABLE long_memory ADD COLUMN IF NOT EXISTS category VARCHAR(50) DEFAULT NULL")
        cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS notification_id VARCHAR(255) DEFAULT NULL")
        cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS repeat_type TEXT DEFAULT 'none'")
        cur.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS last_completed_date TEXT")
        cur.execute("UPDATE long_memory SET content = REPLACE(content, '用户', '她') WHERE content LIKE '用户%'")
        for table in (
            'short_memory', 'long_memory', 'tasks', 'accounts', 'accounting_records',
            'bond_memory', 'char_schedule',
        ):
            cur.execute(f'ALTER TABLE {table} ALTER COLUMN user_id DROP DEFAULT')

        conn.commit()
        cur.close()
        conn.close()
    finally:
        conn.close()


def migrate_old_gojo_memory():
    """如果存在老的 gojo_memory 表,把数据迁到 character_memory(id='gojo')"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM character_tombstones WHERE character_id='gojo'")
        if cur.fetchone():
            return
        cur.execute("SELECT to_regclass('public.gojo_memory')")
        exists = cur.fetchone()[0]
        if not exists:
            cur.close()
            conn.close()
            return

        cur.execute("SELECT COUNT(*) FROM character_memory WHERE character_id = 'gojo'")
        new_count = cur.fetchone()[0]
        if new_count > 0:
            print(f'[migrate] character_memory 已有 {new_count} 条 gojo 数据,跳过迁移')
            cur.close()
            conn.close()
            return

        cur.execute('''
            INSERT INTO character_memory (character_id, content, category, keywords, importance, timestamp)
            SELECT 'gojo', content, category, keywords, importance, timestamp FROM gojo_memory
        ''')
        moved = cur.rowcount
        conn.commit()
        print(f'[migrate] 已从 gojo_memory 迁移 {moved} 条到 character_memory')
    except Exception as e:
        print(f'[migrate] 跳过:{e}')
    finally:
        cur.close()
        conn.close()