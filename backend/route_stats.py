"""通用查询路由:
- /characters_all           → 列出所有角色(给日记列表页动态铺卡片用)

用了 /characters_all 这种带下划线的名字是为了避开 route_character.py 里
已经存在的 GET /characters/{id}——放同名字面路径可能会互相盖住,分开省心。

陪伴天数在 route_memory.py 的 GET /stats。这里曾经有一个同名接口，
注册更晚，从来没生效过，已删掉。
"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

import auth
from db import get_conn

router = APIRouter()


@router.get('/characters_all')
def list_all_characters(user: auth.User = Depends(auth.current_user)):
    """只列出当前用户自己的角色。"""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
        '''SELECT id, name, avatar_url FROM characters
           WHERE owner_id = %s ORDER BY created_at ASC, id ASC''',
        (user.id,)
    )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return JSONResponse({
        'characters': [{'id': r[0], 'name': r[1], 'avatar_url': r[2]} for r in rows],
    })
    finally:
        conn.close()
