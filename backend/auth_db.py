"""登录、邀请码、管理员绑定用的表。由 init_all() 调用。"""
from db import get_conn


def init_auth_tables():
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('''CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        email TEXT NOT NULL UNIQUE,
        role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user','admin')),
        status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','banned')),
        token_version INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        last_login_at TIMESTAMPTZ)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS email_codes (
        id BIGSERIAL PRIMARY KEY,
        email TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        expires_at TIMESTAMPTZ NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        used_at TIMESTAMPTZ,
        superseded_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now())''')
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_email_codes_email
                   ON email_codes(email, created_at DESC)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS auth_rate_events (
        id BIGSERIAL PRIMARY KEY,
        scope TEXT NOT NULL,
        subject TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now())''')
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_auth_rate
                   ON auth_rate_events(scope, subject, created_at DESC)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS invite_codes (
        code TEXT PRIMARY KEY,
        created_by TEXT,
        used_by TEXT,
        used_at TIMESTAMPTZ,
        expires_at TIMESTAMPTZ)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS admin_bootstrap (
        singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
        user_id TEXT NOT NULL,
        bound_at TIMESTAMPTZ NOT NULL DEFAULT now())''')
        cur.execute('ALTER TABLE characters ADD COLUMN IF NOT EXISTS owner_id TEXT')
        cur.execute(
            "ALTER TABLE characters ADD COLUMN IF NOT EXISTS is_public BOOLEAN NOT NULL DEFAULT false"
        )
        conn.commit()
        cur.close()
        conn.close()
    finally:
        conn.close()


def purge_old_auth_rate_events():
    """worker 每天清一次，只留近两天的限流记录。"""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM auth_rate_events WHERE created_at < now() - interval '2 days'")
        conn.commit()
        cur.close()
        conn.close()
    finally:
        conn.close()
