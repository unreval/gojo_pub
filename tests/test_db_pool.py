"""连接池：数量、每次取出都重设会话变量、事务中途归还不把脏状态留给下一次。"""
import pytest
import psycopg2.extensions as pg_ext


def test_pool_does_not_grow_past_maxconn(database, monkeypatch):
    monkeypatch.setenv('DB_POOL_MAX', '5')
    import db
    db.close_pool()
    from db import get_conn

    for _ in range(100):
        conn = get_conn()
        conn.close()

    pool = db._pool
    assert pool is not None
    assert pool.maxconn == 5
    assert len(pool._pool) + len(pool._used) <= 5

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            'SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()'
        )
        backends = cur.fetchone()[0]
        cur.close()
    finally:
        conn.close()
    assert backends <= 5


def test_configure_connection_runs_on_every_checkout(database, monkeypatch):
    import character_lifecycle
    calls = {'n': 0}
    real = character_lifecycle.configure_connection

    def wrapped(conn):
        calls['n'] += 1
        return real(conn)

    monkeypatch.setattr(character_lifecycle, 'configure_connection', wrapped)
    from db import get_conn
    for _ in range(4):
        conn = get_conn()
        conn.close()
    assert calls['n'] == 4


def test_close_during_transaction_resets_next_connection(database):
    from character_lifecycle import source_scope
    from db import get_conn

    with source_scope(['alpha-id']):
        first = get_conn()
        cur = first.cursor()
        cur.execute(
            "INSERT INTO settings (key, value) VALUES ('pool_dirty_marker', 'yes')"
        )
        assert first.status != pg_ext.STATUS_READY
        first.close()
        first.close()

    with source_scope(['beta-id']):
        second = get_conn()
        try:
            cur = second.cursor()
            cur.execute("SELECT current_setting('gojo.source_characters', true)")
            setting = cur.fetchone()[0] or ''
            cur.execute("SELECT count(*) FROM settings WHERE key = 'pool_dirty_marker'")
            assert cur.fetchone()[0] == 0
            assert 'beta-id' in setting
            assert 'alpha-id' not in setting
            assert second.info.transaction_status != pg_ext.TRANSACTION_STATUS_INERROR
        finally:
            second.close()


def test_cursor_after_close_raises(database):
    from db import get_conn
    conn = get_conn()
    conn.close()
    with pytest.raises(RuntimeError, match='connection already returned to pool'):
        conn.cursor()
