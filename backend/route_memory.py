"""用户记忆相关路由（★ 记忆列表包含 shared 共享桶）"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

import auth
from characters import get_owned_character
from db import get_conn
from user_memory import (
    get_short_memory, get_long_memory, get_chat_days,
    get_bond_memories, delete_bond_memory, notify_memory_changed,
)

router = APIRouter()


def _missing():
    return JSONResponse({'error': 'not found'}, status_code=404)


@router.get('/memories')
def get_memories(user: auth.User = Depends(auth.current_user), user_id: str = '',
                 character_id: str = ''):
    if not get_owned_character(character_id, user.id):
        return _missing()
    short = get_short_memory(user.id, 20, character_id)
    long_mems = get_long_memory(user.id, character_id)   # 底层已含 shared 桶
    return JSONResponse({
        'short_memory': [{'role': r, 'content': c} for r, c in short],
        'long_memory': [{'content': c, 'date': ts.strftime('%Y-%m-%d') if ts else None, 'category': cat}
                        for c, ts, cat in long_mems]
    })


@router.get('/stats')
def get_stats(user: auth.User = Depends(auth.current_user), user_id: str = ''):
    """★ total_days 改成"陪伴的日历天数"（首页显示用）——
    以前返回的是"聊过天的天数"，没说话的日子不算，所以会停住不动。"""
    from user_memory import get_companion_days
    return JSONResponse({
        'total_days': get_companion_days(user.id),   # 首页「悟陪伴你的日子」
        'active_days': get_chat_days(user.id),       # 实际开口聊过的天数（备用）
    })


@router.get('/long_memory')
def list_long_memory(user: auth.User = Depends(auth.current_user), user_id: str = '',
                     character_id: str = ''):
    if not get_owned_character(character_id, user.id):
        return _missing()
    user_id = user.id
    conn = get_conn()
    try:
        cur = conn.cursor()
        # ★ 把 shared 共享桶一起查出来，不然记忆页看不到新提取的共享记忆
        cur.execute(
        '''SELECT id, content, category, timestamp FROM long_memory
           WHERE user_id = %s AND character_id IN (%s, %s)
           ORDER BY timestamp DESC''',
        (user_id, character_id, SHARED_CHARACTER_ID)
    )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        memories = [{
        'id': r[0], 'content': r[1],
        'category': r[2] or '其他',
        'timestamp': str(r[3]) if r[3] else None,
    } for r in rows]
        return JSONResponse({'memories': memories})
    finally:
        conn.close()


@router.put('/long_memory/{memory_id}')
def update_long_memory(memory_id: int, data: dict, user: auth.User = Depends(auth.current_user)):
    content = (data.get('content') or '').strip()
    category = data.get('category')
    if not content:
        return JSONResponse({'error': '内容不能为空'}, status_code=400)
    conn = get_conn()
    try:
        cur = conn.cursor()
        if category:
            cur.execute(
                'UPDATE long_memory SET content = %s, category = %s WHERE id = %s AND user_id = %s',
                (content, category, memory_id, user.id))
        else:
            cur.execute(
                'UPDATE long_memory SET content = %s WHERE id = %s AND user_id = %s',
                (content, memory_id, user.id))
        if cur.rowcount == 0:
            conn.rollback()
            cur.close()
            conn.close()
            return _missing()
        conn.commit()
        cur.close()
        conn.close()
        notify_memory_changed('long_memory', row_id=memory_id, content=content)
        return JSONResponse({'ok': True, 'id': memory_id})
    finally:
        conn.close()


@router.delete('/long_memory/{memory_id}')
def delete_long_memory(memory_id: int, user: auth.User = Depends(auth.current_user)):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('DELETE FROM long_memory WHERE id = %s AND user_id = %s', (memory_id, user.id))
        if cur.rowcount == 0:
            conn.rollback()
            cur.close()
            conn.close()
            return _missing()
        conn.commit()
        cur.close()
        conn.close()
        notify_memory_changed('long_memory', deleted=True)
        return JSONResponse({'ok': True, 'id': memory_id})
    finally:
        conn.close()


@router.get('/bond_memory')
def list_bond_memory(user: auth.User = Depends(auth.current_user), user_id: str = '',
                     character_id: str = '', kind: str = ''):
    """★ 查看某角色的羁绊记忆。kind 传 between / told，不传返回全部。"""
    if not get_owned_character(character_id, user.id):
        return _missing()
    rows = get_bond_memories(user.id, character_id, kind=kind or None, limit=100)
    return JSONResponse({'memories': [{
        'id': r[0], 'content': r[1],
        'timestamp': str(r[2]) if r[2] else None,
    } for r in rows]})


@router.put('/bond_memory/{memory_id}')
def edit_bond_memory(memory_id: int, data: dict, user: auth.User = Depends(auth.current_user)):
    """★ 修改一条羁绊记忆（记忆页编辑用）。"""
    content = (data.get('content') or '').strip()
    if not content:
        return JSONResponse({'error': '内容不能为空'}, status_code=400)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            'UPDATE bond_memory SET content = %s WHERE id = %s AND user_id = %s',
            (content, memory_id, user.id))
        updated = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        if not updated:
            return JSONResponse({'error': 'not found'}, status_code=404)
        notify_memory_changed('bond_memory', row_id=memory_id, content=content)
        return JSONResponse({'ok': True, 'id': memory_id})
    finally:
        conn.close()


@router.delete('/bond_memory/{memory_id}')
def remove_bond_memory(memory_id: int, user: auth.User = Depends(auth.current_user)):
    """★ 删除一条羁绊记忆（想让角色忘掉某个剧透/约定时用）。"""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('DELETE FROM bond_memory WHERE id = %s AND user_id = %s', (memory_id, user.id))
        if cur.rowcount == 0:
            conn.rollback()
            cur.close()
            conn.close()
            return _missing()
        conn.commit()
        cur.close()
        conn.close()
    finally:
        conn.close()
    notify_memory_changed('bond_memory', deleted=True)
    return JSONResponse({'ok': True, 'id': memory_id})
