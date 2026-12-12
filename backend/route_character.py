"""角色 & 角色背景记忆路由"""
import uuid
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

import auth
from db import get_conn
from characters import (
    list_characters, get_owned_character,
    list_character_memory, add_character_memory,
    update_character_memory, delete_character_memory,
    retrieve_character_memory,
)

router = APIRouter()


# ────────── 角色列表 / 详情 ──────────

def _missing():
    return JSONResponse({'error': 'not found'}, status_code=404)


@router.get('/characters')
def get_characters(user: auth.User = Depends(auth.current_user), user_id: str = ''):
    return JSONResponse({'characters': list_characters(user.id)})


@router.get('/characters/{character_id}')
def get_character_detail(character_id: str, user: auth.User = Depends(auth.current_user)):
    char = get_owned_character(character_id, user.id)
    if not char:
        return _missing()
    return JSONResponse(char)


# ────────── 新建 / 修改角色（★ 新增）──────────

@router.post('/characters')
def create_character(data: dict, user: auth.User = Depends(auth.current_user)):
    """新建角色。id 由服务器生成，客户端传来的 id 不使用，也不覆盖已有行。"""
    name = (data.get('name') or '').strip()
    core_prompt = (data.get('core_prompt') or '').strip()
    if not name or not core_prompt:
        return JSONResponse({'error': 'name、core_prompt 必填'}, status_code=400)
    cid = 'c_' + uuid.uuid4().hex[:12]

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
        '''INSERT INTO characters (id, name, name_en, avatar_url, voice_id, core_prompt, greeting, owner_id)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)''',
        (cid, name, data.get('name_en'), data.get('avatar_url'),
         data.get('voice_id'), core_prompt, data.get('greeting'), user.id)
    )
        conn.commit()
        cur.close()
        conn.close()
        print(f'[character] 已写入角色 id={cid} name={name}')
        return JSONResponse({'ok': True, 'id': cid})
    finally:
        conn.close()


@router.put('/characters/{character_id}')
def update_character(character_id: str, data: dict, user: auth.User = Depends(auth.current_user)):
    """改角色的某些字段（最常用：换 voice_id）。只传要改的字段即可。"""
    fields, vals = [], []
    for k in ['name', 'name_en', 'avatar_url', 'voice_id', 'core_prompt', 'greeting', 'canon_lock']:
        if k in data:
            fields.append(f'{k} = %s')
            vals.append(data[k])
    if not fields:
        return JSONResponse({'error': 'nothing to update'}, status_code=400)
    vals.extend([character_id, user.id])

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'UPDATE characters SET {", ".join(fields)} WHERE id = %s AND owner_id = %s',
            vals)
        updated = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        if not updated:
            return _missing()
        return JSONResponse({'ok': True, 'id': character_id})
    finally:
        conn.close()


@router.delete('/character/{character_id}')
@router.delete('/characters/{character_id}')
def remove_character(character_id: str, user: auth.User = Depends(auth.current_user)):
    # Old APKs promise to retain history: never upgrade that request to a purge.
    if not get_owned_character(character_id, user.id):
        return _missing()
    return JSONResponse({'error': '请更新 App，使用带管理凭证和永久删除确认的新接口'}, status_code=409)


@router.post('/characters/{character_id}/delete')
def delete_owned_character(character_id: str, data: dict, user: auth.User = Depends(auth.current_user)):
    """主人确认名字后，走现有的永久删除。"""
    char = get_owned_character(character_id, user.id)
    if not char:
        return _missing()
    if (data.get('confirm_name') or '') != char['name']:
        return JSONResponse({'error': '确认名字不匹配'}, status_code=400)
    from character_deletion import PurgeBlocked, purge_character
    try:
        return purge_character(character_id, uuid.uuid4())
    except PurgeBlocked as exc:
        return JSONResponse({'error': str(exc)}, status_code=409)


# ────────── 角色背景记忆 CRUD ──────────

@router.get('/character_memory')
def list_cm(character_id: str = '', user: auth.User = Depends(auth.current_user)):
    if not get_owned_character(character_id, user.id):
        return _missing()
    items = list_character_memory(character_id)
    return JSONResponse({'memories': items, 'total': len(items)})


@router.post('/character_memory')
def add_cm(data: dict, user: auth.User = Depends(auth.current_user)):
    content = (data.get('content') or '').strip()
    if not content:
        return JSONResponse({'error': '内容不能为空'}, status_code=400)
    character_id = data.get('character_id') or ''
    if not get_owned_character(character_id, user.id):
        return _missing()
    new_id = add_character_memory(
        character_id=character_id,
        content=content,
        category=data.get('category', '其他'),
        keywords=data.get('keywords', ''),
        importance=float(data.get('importance', 0.5)),
    )
    return JSONResponse({'ok': True, 'id': new_id})


@router.put('/character_memory/{mem_id}')
def edit_cm(mem_id: int, data: dict, user: auth.User = Depends(auth.current_user)):
    result = update_character_memory(mem_id, data, user.id)
    if result is None:
        return JSONResponse({'error': 'nothing to update'}, status_code=400)
    if not result:
        return _missing()
    return JSONResponse({'ok': True})


@router.delete('/character_memory/{mem_id}')
def del_cm(mem_id: int, user: auth.User = Depends(auth.current_user)):
    if not delete_character_memory(mem_id, user.id):
        return _missing()
    return JSONResponse({'ok': True})


@router.post('/character_memory/test_recall')
def test_recall_cm(data: dict, user: auth.User = Depends(auth.current_user)):
    query = data.get('query', '')
    limit = int(data.get('limit', 4))
    character_id = data.get('character_id') or ''
    if not get_owned_character(character_id, user.id):
        return _missing()
    results = retrieve_character_memory(character_id, query, limit)
    return JSONResponse({
        'query': query, 'character_id': character_id,
        'matched': results, 'count': len(results),
    })
