"""角色 CRUD + 背景记忆检索（通用逻辑）
角色人设在 characters_data/<id>/ 下,加新角色只需新建文件夹,不动本文件。

★ v2 改动：
  - seed 只在该角色背景记忆为空时预置，不再每次启动清空重灌
    → 保护你在 app 记忆页里对背景记忆的修改
    → 想强制按 memories.py 重灌某角色：手动删掉他的 character_memory 再重启
  - list_characters 返回 voice_id（设置页音色编辑用）
"""
from db import get_conn



def seed_all_characters():
    """不再自动创建角色。每个角色从创建起就有主人，不存在没有 owner_id 的行。"""
    return


# 兼容 gojo_server.py 的旧入口
def seed_gojo_character():
    seed_all_characters()


def get_character(character_id: str):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
        '''SELECT id, name, name_en, avatar_url, voice_id, core_prompt, greeting,
                  COALESCE(canon_lock, '')
           FROM characters WHERE id = %s''', (character_id,))
        row = cur.fetchone()
        cur.close(); conn.close()
        if not row: return None
        return {'id': row[0], 'name': row[1], 'name_en': row[2],
            'avatar_url': row[3], 'voice_id': row[4],
            'core_prompt': row[5], 'greeting': row[6],
            'canon_lock': row[7] or ''}
    finally:
        conn.close()


def get_owned_character(character_id: str, user_id: str):
    """角色不存在或不属于这个用户，都返回 None。调用方统一回 404。"""
    if not character_id or not user_id:
        return None
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
        '''SELECT id, name, name_en, avatar_url, voice_id, core_prompt, greeting,
                  COALESCE(canon_lock, '')
           FROM characters WHERE id = %s AND owner_id = %s''',
        (character_id, user_id))
        row = cur.fetchone()
        cur.close(); conn.close()
        if not row:
            return None
        return {'id': row[0], 'name': row[1], 'name_en': row[2],
            'avatar_url': row[3], 'voice_id': row[4],
            'core_prompt': row[5], 'greeting': row[6],
            'canon_lock': row[7] or ''}
    finally:
        conn.close()


def list_characters(owner_id=None):
    conn = get_conn()
    try:
        cur = conn.cursor()
        if owner_id is None:
            cur.execute('SELECT id, name, name_en, avatar_url, voice_id, greeting FROM characters ORDER BY created_at')
        else:
            cur.execute(
                '''SELECT id, name, name_en, avatar_url, voice_id, greeting
                   FROM characters WHERE owner_id = %s ORDER BY created_at''',
                (owner_id,))
        rows = cur.fetchall()
        cur.close(); conn.close()
        return [{'id': r[0], 'name': r[1], 'name_en': r[2], 'avatar_url': r[3],
             'voice_id': r[4], 'greeting': r[5]} for r in rows]
    finally:
        conn.close()


def delete_character(character_id: str) -> bool:
    """删除角色本体 + 它的角色背景记忆。
    聊天记录/长期记忆等按 user_id+character_id 存的数据不动——
    重建同名角色时还能接上，也避免误删用户数据。"""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('DELETE FROM character_memory WHERE character_id = %s', (character_id,))
        cur.execute('DELETE FROM characters WHERE id = %s', (character_id,))
        deleted = cur.rowcount > 0
        conn.commit(); cur.close(); conn.close()
        return deleted
    finally:
        conn.close()


def list_character_memory(character_id: str):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
        '''SELECT id, content, category, keywords, importance, timestamp
           FROM character_memory WHERE character_id = %s
           ORDER BY category, importance DESC''', (character_id,))
        rows = cur.fetchall()
        cur.close(); conn.close()
        return [{'id': r[0], 'content': r[1], 'category': r[2] or '其他',
             'keywords': r[3] or '', 'importance': float(r[4] or 0.5),
             'timestamp': str(r[5]) if r[5] else None} for r in rows]
    finally:
        conn.close()


def add_character_memory(character_id, content, category='其他', keywords='', importance=0.5):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
        '''INSERT INTO character_memory (character_id, content, category, keywords, importance)
           VALUES (%s, %s, %s, %s, %s) RETURNING id''',
        (character_id, content, category, keywords, importance))
        new_id = cur.fetchone()[0]
        conn.commit(); cur.close(); conn.close()
        return new_id
    finally:
        conn.close()


def update_character_memory(mem_id, fields, user_id):
    cols, vals = [], []
    for k in ['content', 'category', 'keywords', 'importance']:
        if k in fields: cols.append(f'{k} = %s'); vals.append(fields[k])
    if not cols:
        return None
    vals.extend([mem_id, user_id])
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''UPDATE character_memory SET {", ".join(cols)}
                WHERE id = %s AND character_id IN (
                    SELECT id FROM characters WHERE owner_id = %s)''',
            vals)
        ok = cur.rowcount > 0
        conn.commit(); cur.close(); conn.close()
        return ok
    finally:
        conn.close()


def delete_character_memory(mem_id, user_id):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''DELETE FROM character_memory
               WHERE id = %s AND character_id IN (
                   SELECT id FROM characters WHERE owner_id = %s)''',
            (mem_id, user_id))
        ok = cur.rowcount > 0
        conn.commit(); cur.close(); conn.close()
        return ok
    finally:
        conn.close()


def retrieve_character_memory(character_id, query_text, limit=4):
    if not query_text: return []
    matched = []
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT content, keywords, importance FROM character_memory WHERE character_id = %s',
                (character_id,))
        rows = cur.fetchall()
        cur.close(); conn.close()
        for content, keywords, importance in rows:
            kws = [k.strip() for k in (keywords or '').split(',') if k.strip()]
            hit = sum(1 for kw in kws if kw and kw in query_text)
            if hit > 0:
                matched.append((hit * 1.0 + (importance or 0.5) * 0.5, content))
    
        matched.sort(key=lambda x: x[0], reverse=True)
        result, seen = [], []
        for _, content in matched:
            if any((content in s) or (s in content) for s in seen): continue
            seen.append(content); result.append(content)
            if len(result) >= limit: break
        return result
    finally:
        conn.close()