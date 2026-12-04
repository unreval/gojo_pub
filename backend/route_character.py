"""角色 & 角色背景记忆路由（含旧 /gojo_memory 兼容别名）"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from db import get_conn
from characters import (
    list_characters,
    list_character_memory, add_character_memory,
    update_character_memory, delete_character_memory,
    retrieve_character_memory,
)
from auth import current_user, require_admin
from access import require_character_template

router = APIRouter(dependencies=[Depends(current_user)])


def _memory_character(mem_id):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT character_id FROM character_memory WHERE id = %s', (mem_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        return row[0] if row else None
    finally:
        conn.close()


def _require_memory(user, mem_id, write=False):
    character_id = _memory_character(mem_id)
    if not character_id:
        raise HTTPException(404, 'not found')
    require_character_template(user, character_id, write=write)
    return character_id


@router.get('/characters')
def get_characters(user: dict = Depends(current_user)):
    return JSONResponse({'characters': list_characters(user['id'])})


@router.get('/characters/{character_id}')
def get_character_detail(character_id: str, user: dict = Depends(current_user)):
    char = require_character_template(user, character_id, write=False)
    public = {key: char[key] for key in (
        'id', 'name', 'name_en', 'avatar_url', 'voice_id', 'core_prompt', 'greeting', 'canon_lock',
    )}
    return JSONResponse(public)


@router.post('/characters')
def create_character(data: dict, user: dict = Depends(current_user)):
    """新建角色。已有同 id 时，只有能改这个角色的人可以覆盖人设字段。"""
    data = data or {}
    cid = (data.get('id') or '').strip()
    name = (data.get('name') or '').strip()
    core_prompt = (data.get('core_prompt') or '').strip()
    if not cid or not name or not core_prompt:
        return JSONResponse({'error': 'id、name、core_prompt 必填'}, status_code=400)

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT 1 FROM character_tombstones WHERE character_id=%s', (cid,))
        if cid in ('shared', 'user') or cur.fetchone():
            cur.close()
            conn.close()
            return JSONResponse({'error': '此ID已删除或保留，请使用新ID创建角色'}, status_code=409)
        cur.execute('SELECT id FROM characters WHERE id = %s', (cid,))
        exists = cur.fetchone()
        if not exists:
            cur.execute(
                '''INSERT INTO characters
                   (id, name, name_en, avatar_url, voice_id, core_prompt, greeting, owner_id, is_public)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, false)''',
                (cid, name, data.get('name_en'), data.get('avatar_url'),
                 data.get('voice_id'), core_prompt, data.get('greeting'), user['id']),
            )
            conn.commit()
            cur.close()
            conn.close()
            return JSONResponse({'ok': True, 'id': cid})
        cur.close()
        conn.close()
    finally:
        conn.close()
    require_character_template(user, cid, write=True)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''UPDATE characters SET
                 name = %s, name_en = %s, avatar_url = %s, voice_id = %s,
                 core_prompt = %s, greeting = %s
               WHERE id = %s''',
            (name, data.get('name_en'), data.get('avatar_url'), data.get('voice_id'),
             core_prompt, data.get('greeting'), cid),
        )
        conn.commit()
        cur.close()
        conn.close()
        return JSONResponse({'ok': True, 'id': cid})
    finally:
        conn.close()


@router.put('/characters/{character_id}')
def update_character(character_id: str, data: dict, user: dict = Depends(current_user)):
    require_character_template(user, character_id, write=True)
    data = data or {}
    fields, vals = [], []
    for k in ['name', 'name_en', 'avatar_url', 'voice_id', 'core_prompt', 'greeting', 'canon_lock']:
        if k in data:
            fields.append(f'{k} = %s')
            vals.append(data[k])
    if not fields:
        return JSONResponse({'error': 'nothing to update'}, status_code=400)
    vals.append(character_id)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'UPDATE characters SET {", ".join(fields)} WHERE id = %s', vals)
        updated = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        if not updated:
            return JSONResponse({'error': 'not found'}, status_code=404)
        return JSONResponse({'ok': True, 'id': character_id})
    finally:
        conn.close()


@router.put('/admin/characters/{character_id}/public')
def set_character_public(character_id: str, data: dict, user: dict = Depends(require_admin)):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            'UPDATE characters SET is_public = %s WHERE id = %s',
            (bool((data or {}).get('is_public')), character_id),
        )
        updated = cur.rowcount
        conn.commit()
        cur.close()
        conn.close()
        if not updated:
            return JSONResponse({'error': 'not found'}, status_code=404)
        return JSONResponse({'ok': True, 'id': character_id})
    finally:
        conn.close()


@router.delete('/character/{character_id}')
@router.delete('/characters/{character_id}')
def remove_character(character_id: str, user: dict = Depends(current_user)):
    require_character_template(user, character_id, write=True)
    return JSONResponse({'error': '请更新 App，使用带管理凭证和永久删除确认的新接口'}, status_code=409)


@router.get('/character_memory')
def list_cm(character_id: str = '', user: dict = Depends(current_user)):
    if not character_id:
        return JSONResponse({'error': 'character_id required'}, status_code=400)
    require_character_template(user, character_id, write=False)
    items = list_character_memory(character_id)
    return JSONResponse({'memories': items, 'total': len(items)})


@router.post('/character_memory')
def add_cm(data: dict, user: dict = Depends(current_user)):
    data = data or {}
    content = (data.get('content') or '').strip()
    character_id = (data.get('character_id') or '').strip()
    if not character_id:
        return JSONResponse({'error': 'character_id required'}, status_code=400)
    if not content:
        return JSONResponse({'error': '内容不能为空'}, status_code=400)
    require_character_template(user, character_id, write=True)
    new_id = add_character_memory(
        character_id=character_id,
        content=content,
        category=data.get('category', '其他'),
        keywords=data.get('keywords', ''),
        importance=float(data.get('importance', 0.5)),
    )
    return JSONResponse({'ok': True, 'id': new_id})


@router.put('/character_memory/{mem_id}')
def edit_cm(mem_id: int, data: dict, user: dict = Depends(current_user)):
    _require_memory(user, mem_id, write=True)
    if not update_character_memory(mem_id, data or {}):
        return JSONResponse({'error': 'nothing to update'}, status_code=400)
    return JSONResponse({'ok': True})


@router.delete('/character_memory/{mem_id}')
def del_cm(mem_id: int, user: dict = Depends(current_user)):
    _require_memory(user, mem_id, write=True)
    delete_character_memory(mem_id)
    return JSONResponse({'ok': True})


@router.post('/character_memory/test_recall')
def test_recall_cm(data: dict, user: dict = Depends(current_user)):
    data = data or {}
    character_id = (data.get('character_id') or '').strip()
    if not character_id:
        return JSONResponse({'error': 'character_id required'}, status_code=400)
    require_character_template(user, character_id, write=False)
    query = data.get('query', '')
    limit = int(data.get('limit', 4))
    results = retrieve_character_memory(character_id, query, limit)
    return JSONResponse({
        'query': query, 'character_id': character_id,
        'matched': results, 'count': len(results),
    })


@router.get('/gojo_memory')
def list_gojo_alias(user: dict = Depends(current_user)):
    require_character_template(user, 'gojo', write=False)
    items = list_character_memory('gojo')
    return JSONResponse({'memories': items, 'total': len(items)})


@router.post('/gojo_memory')
def add_gojo_alias(data: dict, user: dict = Depends(current_user)):
    require_character_template(user, 'gojo', write=True)
    data = data or {}
    content = (data.get('content') or '').strip()
    if not content:
        return JSONResponse({'error': '内容不能为空'}, status_code=400)
    new_id = add_character_memory(
        character_id='gojo',
        content=content,
        category=data.get('category', '其他'),
        keywords=data.get('keywords', ''),
        importance=float(data.get('importance', 0.5)),
    )
    return JSONResponse({'ok': True, 'id': new_id})


@router.put('/gojo_memory/{mem_id}')
def edit_gojo_alias(mem_id: int, data: dict, user: dict = Depends(current_user)):
    _require_memory(user, mem_id, write=True)
    if not update_character_memory(mem_id, data or {}):
        return JSONResponse({'error': 'nothing to update'}, status_code=400)
    return JSONResponse({'ok': True})


@router.delete('/gojo_memory/{mem_id}')
def del_gojo_alias(mem_id: int, user: dict = Depends(current_user)):
    _require_memory(user, mem_id, write=True)
    delete_character_memory(mem_id)
    return JSONResponse({'ok': True})


@router.post('/gojo_memory/test_recall')
def test_recall_gojo_alias(data: dict, user: dict = Depends(current_user)):
    require_character_template(user, 'gojo', write=False)
    data = data or {}
    query = data.get('query', '')
    limit = int(data.get('limit', 4))
    results = retrieve_character_memory('gojo', query, limit)
    return JSONResponse({'query': query, 'matched': results, 'count': len(results)})
