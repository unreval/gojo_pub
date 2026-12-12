"""主动消息数据层：存"角色主动发来、用户还没读"的消息 + 取未读接口。

用途：
  - 任务汇报（现在做）：五条按约定时间主动发一条任务报备。
  - 以后的主动消息（问候/想念等）：同一张表，kind 区分。
  前端拉 /proactive/pending 取未读；真推送下一轮接。

一张表：proactive_msg
  kind: 'report'（任务汇报）/ 'greeting' / 'miss' 等，方便以后扩展。
"""
from datetime import datetime
from config import CN_TZ
from db import get_conn


def init_proactive_table():
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('''CREATE TABLE IF NOT EXISTS proactive_msg (
        id SERIAL PRIMARY KEY,
        character_id TEXT NOT NULL DEFAULT 'gojo',
        user_id TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'report',
        jp TEXT NOT NULL,
        zh TEXT DEFAULT '',
        emotion TEXT DEFAULT '平静',
        audio_b64 TEXT DEFAULT '',
        is_read BOOLEAN DEFAULT FALSE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        cur.execute('ALTER TABLE proactive_msg ALTER COLUMN user_id DROP DEFAULT')
        conn.commit()
        cur.close()
        conn.close()
        print('[proactive] 主动消息表已就绪')
    finally:
        conn.close()


def _tombstoned(character_id) -> bool:
    """角色已删时仍要执行 INSERT，让删除围栏拒绝，而不是悄悄当成成功。"""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT to_regclass('public.character_tombstones')")
        if cur.fetchone()[0] is None:
            cur.close()
            return False
        cur.execute('SELECT 1 FROM character_tombstones WHERE character_id=%s', (character_id,))
        found = cur.fetchone() is not None
        cur.close()
        return found
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()


def _skip_proactive_write(character_id, user_id) -> bool:
    """写之前核对角色主人就是这个用户，并且账号没被停用。"""
    import auth
    from ownership import owner_matches
    if _tombstoned(character_id):
        return False
    if auth.user_is_active(user_id) and owner_matches(character_id, user_id):
        return False
    print(f'[proactive] 跳过：角色 {character_id} 的主人与用户不符，或账号已停用')
    return True


def add_proactive_msg(character_id, user_id, kind, jp, zh='', emotion='平静', audio_b64='', created_at=None):
    """proactive_msg 和 chat_messages 同一事务。聊天增量同步读的是后者。"""
    if _skip_proactive_write(character_id, user_id):
        return None, None
    conn = get_conn()
    try:
        cur = conn.cursor()
        if created_at is not None:
            cur.execute(
                '''INSERT INTO proactive_msg (character_id, user_id, kind, jp, zh, emotion, audio_b64, created_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, created_at''',
                (character_id, user_id, kind, jp, zh, emotion, audio_b64, created_at),
            )
        else:
            cur.execute(
                '''INSERT INTO proactive_msg (character_id, user_id, kind, jp, zh, emotion, audio_b64)
                   VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id, created_at''',
                (character_id, user_id, kind, jp, zh, emotion, audio_b64),
            )
        new_id, ts = cur.fetchone()
        if created_at is not None:
            cur.execute(
                '''INSERT INTO chat_messages (user_id, character_id, role, jp, zh, created_at)
                   VALUES (%s, %s, 'assistant', %s, %s, %s)''',
                (user_id, character_id, jp, zh or '', created_at),
            )
        else:
            cur.execute(
                '''INSERT INTO chat_messages (user_id, character_id, role, jp, zh)
                   VALUES (%s, %s, 'assistant', %s, %s)''',
                (user_id, character_id, jp, zh or ''),
            )
        conn.commit()
        cur.close()
        return new_id, ts
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_pending(user_id, character_id=None):
    """取未读的主动消息（按时间正序，先发的先显示）。"""
    conn = get_conn()
    try:
        cur = conn.cursor()
        if character_id:
            cur.execute(
            '''SELECT id, character_id, kind, jp, zh, emotion, audio_b64, created_at
               FROM proactive_msg
               WHERE user_id=%s AND character_id=%s AND is_read=FALSE
               ORDER BY created_at ASC''',
            (user_id, character_id)
        )
        else:
            cur.execute(
            '''SELECT id, character_id, kind, jp, zh, emotion, audio_b64, created_at
               FROM proactive_msg
               WHERE user_id=%s AND is_read=FALSE
               ORDER BY created_at ASC''',
            (user_id,)
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return [{
        'id': r[0], 'character_id': r[1], 'kind': r[2], 'jp': r[3], 'zh': r[4],
        'emotion': r[5], 'audio_b64': r[6], 'created_at': str(r[7]) if r[7] else None,
    } for r in rows]
    finally:
        conn.close()


def mark_read(msg_ids, user_id):
    if not msg_ids:
        return 0
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            'UPDATE proactive_msg SET is_read=TRUE WHERE id = ANY(%s) AND user_id = %s',
            (list(msg_ids), user_id))
        count = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        return count
    finally:
        conn.close()


def count_reports_since(character_id, user_id, since_dt):
    """since_dt 之后发过几条任务汇报（防同一天重复发）。"""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
        "SELECT COUNT(*) FROM proactive_msg WHERE character_id=%s AND user_id=%s AND kind='report' AND created_at >= %s",
        (character_id, user_id, since_dt)
    )
        n = cur.fetchone()[0]
        cur.close()
        conn.close()
        return n
    finally:
        conn.close()
