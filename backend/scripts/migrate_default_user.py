"""把 user_id='default' 的旧数据迁给已绑定的管理员，或导出后删除。

只能手动执行。启动服务时不会调用这个脚本。
顺序见 deploy/RUNBOOK.md：停服 → 备份 → dry-run → 人工核对 → apply → 启动。

默认只打印，不改数据。--apply 和 --discard 都会先检查：
没有其他数据库连接、当天有非空备份、管理员已经登录绑定过。
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import psycopg2
from psycopg2 import errors

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))


def _connect():
    import db
    conn = psycopg2.connect(db.DATABASE_URL)
    conn.autocommit = False
    return conn


def _refuse(message):
    print(message)
    raise SystemExit(2)


def _preconditions(conn):
    cur = conn.cursor()
    cur.execute(
        '''SELECT count(*) FROM pg_stat_activity
           WHERE datname = current_database() AND pid <> pg_backend_pid()'''
    )
    others = cur.fetchone()[0]
    if others > 0:
        cur.close()
        _refuse(f'还有 {others} 个其他数据库连接，先停掉 app 和 worker')
    today = datetime.now().strftime('%Y%m%d')
    dumps = [
        path for path in (ROOT / 'deploy' / 'backups').glob(f'gojo-{today}*.dump')
        if path.is_file() and path.stat().st_size > 0
    ]
    if not dumps:
        cur.close()
        _refuse(f'没有当天的备份文件 deploy/backups/gojo-{today}*.dump')
    cur.execute('SELECT user_id FROM admin_bootstrap LIMIT 1')
    row = cur.fetchone()
    cur.close()
    if not row:
        _refuse('admin_bootstrap 还没有绑定，先用管理员邮箱登录一次')
    return row[0]


def _user_id_tables(cur):
    cur.execute(
        '''SELECT table_name FROM information_schema.columns
           WHERE table_schema = 'public' AND column_name = 'user_id'
           ORDER BY table_name'''
    )
    return [row[0] for row in cur.fetchall()]


def _time_column(cur, table):
    cur.execute(
        '''SELECT column_name FROM information_schema.columns
           WHERE table_schema = 'public' AND table_name = %s
             AND data_type IN ('timestamp without time zone', 'timestamp with time zone', 'date')
           ORDER BY ordinal_position LIMIT 1''',
        (table,),
    )
    row = cur.fetchone()
    return row[0] if row else None


def _text_column(cur, table):
    cur.execute(
        '''SELECT column_name FROM information_schema.columns
           WHERE table_schema = 'public' AND table_name = %s
             AND data_type IN ('text', 'character varying')
             AND column_name <> 'user_id'
           ORDER BY ordinal_position LIMIT 1''',
        (table,),
    )
    row = cur.fetchone()
    return row[0] if row else None


def _dry_run(cur):
    for table in _user_id_tables(cur):
        cur.execute(f'SELECT count(*) FROM {table} WHERE user_id = %s', ('default',))
        count = cur.fetchone()[0]
        earliest = latest = None
        time_col = _time_column(cur, table)
        if time_col and count:
            cur.execute(
                f'SELECT min({time_col}), max({time_col}) FROM {table} WHERE user_id = %s',
                ('default',),
            )
            earliest, latest = cur.fetchone()
        samples = []
        text_col = _text_column(cur, table)
        if text_col and count:
            cur.execute(
                f'SELECT {text_col} FROM {table} WHERE user_id = %s LIMIT 3',
                ('default',),
            )
            samples = [((row[0] or '')[:40]) for row in cur.fetchall()]
        print(f'{table}: rows={count} earliest={earliest} latest={latest} samples={samples}')
    cur.execute('SELECT id, name FROM characters ORDER BY id')
    print('characters:')
    for cid, name in cur.fetchall():
        print(f'  {cid} {name}')


def _drop_defaults(cur):
    cur.execute(
        '''SELECT table_name FROM information_schema.columns
           WHERE table_schema = 'public' AND column_name = 'user_id'
             AND column_default IS NOT NULL'''
    )
    for (table,) in cur.fetchall():
        cur.execute(f'ALTER TABLE {table} ALTER COLUMN user_id DROP DEFAULT')


def _apply(cur, admin_id):
    cur.execute('ALTER TABLE characters ADD COLUMN IF NOT EXISTS owner_id TEXT')
    cur.execute(
        '''ALTER TABLE characters ADD COLUMN IF NOT EXISTS is_public BOOLEAN NOT NULL DEFAULT false'''
    )
    for table in _user_id_tables(cur):
        cur.execute(f'UPDATE {table} SET user_id = %s WHERE user_id = %s', (admin_id, 'default'))
    cur.execute(
        '''UPDATE characters SET owner_id = %s
           WHERE owner_id IS NULL''',
        (admin_id,),
    )
    _drop_defaults(cur)


def _discard(cur):
    exported = {}
    for table in _user_id_tables(cur):
        cur.execute(f'SELECT * FROM {table} WHERE user_id = %s', ('default',))
        cols = [desc[0] for desc in cur.description]
        exported[table] = [dict(zip(cols, row)) for row in cur.fetchall()]
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    path = ROOT / 'deploy' / 'backups' / f'default-user-export-{stamp}.json'
    path.parent.mkdir(parents=True, exist_ok=True)

    def _default(value):
        return str(value)

    path.write_text(json.dumps(exported, ensure_ascii=False, default=_default), encoding='utf-8')
    for table in exported:
        cur.execute(f'DELETE FROM {table} WHERE user_id = %s', ('default',))
    _drop_defaults(cur)
    print(f'exported {path}')
    return path


def main(argv=None):
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--apply', action='store_true')
    group.add_argument('--discard', action='store_true')
    args = parser.parse_args(argv)
    conn = _connect()
    export_path = None
    try:
        admin_id = _preconditions(conn)
        cur = conn.cursor()
        if args.apply:
            _apply(cur, admin_id)
            conn.commit()
            print(f'applied to {admin_id}')
        elif args.discard:
            export_path = _discard(cur)
            conn.commit()
            print('discarded')
        else:
            _dry_run(cur)
            conn.rollback()
            print('dry-run only')
        cur.close()
    except errors.UniqueViolation as exc:
        conn.rollback()
        if export_path is not None:
            export_path.unlink(missing_ok=True)
        print(f'唯一约束冲突，已整体回滚 table={exc.diag.table_name} constraint={exc.diag.constraint_name}')
        raise SystemExit(3)
    except SystemExit:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        if export_path is not None and export_path.exists():
            export_path.unlink()
        raise
    finally:
        conn.close()


if __name__ == '__main__':
    main()
