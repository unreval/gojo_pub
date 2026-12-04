"""角色模板权限和聊天权限。不满足时一律 404，避免泄露角色是否存在。"""
from fastapi import HTTPException

from db import get_conn


def _load(character_id):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''SELECT id, name, name_en, avatar_url, voice_id, core_prompt, greeting,
                      COALESCE(canon_lock, ''), owner_id, COALESCE(is_public, false)
               FROM characters WHERE id = %s''',
            (character_id,),
        )
        row = cur.fetchone()
        cur.close()
        conn.close()
        if not row:
            return None
        return {
            'id': row[0], 'name': row[1], 'name_en': row[2], 'avatar_url': row[3],
            'voice_id': row[4], 'core_prompt': row[5], 'greeting': row[6],
            'canon_lock': row[7] or '', 'owner_id': row[8], 'is_public': bool(row[9]),
        }
    finally:
        conn.close()


def _is_admin(user):
    return user.get('role') == 'admin'


def require_character_template(user, character_id, write=False):
    """读写角色设定本身：人设、character_memory、头像。"""
    char = _load(character_id)
    if not char:
        raise HTTPException(404, 'not found')
    if write:
        if char['is_public']:
            allowed = _is_admin(user)
        else:
            allowed = char['owner_id'] == user['id']
    else:
        allowed = char['is_public'] or char['owner_id'] == user['id'] or _is_admin(user)
    if not allowed:
        raise HTTPException(404, 'not found')
    return char


def require_character_chat(user, character_id):
    """能读模板，就能和这个角色聊天。私人数据还要再按 user_id 过滤。"""
    return require_character_template(user, character_id, write=False)


def can_chat(user_id, character_id):
    """后台任务用。没有请求上下文，自己查这个用户的角色。"""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT role, status FROM users WHERE id = %s', (user_id,))
        user = cur.fetchone()
        cur.close()
        conn.close()
    finally:
        conn.close()
    if not user or user[1] != 'active':
        return False
    try:
        require_character_chat({'id': user_id, 'role': user[0]}, character_id)
        return True
    except HTTPException:
        return False
