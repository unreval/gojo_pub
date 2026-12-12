"""金丝雀：一边用户的回复链路里不能出现另一边的私人文本。模型和语音都是假的。"""
import json
from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient


CANARY_A = 'CANARY_A_7d3f'
CANARY_B = 'CANARY_B_91c2'
REPLY = json.dumps(
    {'emotion': '平静', 'messages': [{'jp': 'うん', 'zh': '嗯'}]},
    ensure_ascii=False,
)


def _headers(token):
    return {'Authorization': 'Bearer ' + token}


def _q(sql, params=(), fetch=False):
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(sql, params)
            if fetch:
                return cur.fetchall()
    finally:
        conn.close()


def _blob(system_blocks, messages):
    parts = []
    blocks = system_blocks or []
    if isinstance(blocks, dict):
        blocks = [blocks]
    for block in blocks:
        if isinstance(block, dict):
            parts.append(str(block.get('text', '')))
        else:
            parts.append(str(block))
    parts.append(json.dumps(messages, ensure_ascii=False, default=str))
    return '\n'.join(parts)


def _client():
    from route_character import router as character_router
    from route_chat import router as chat_router
    from route_image import router as image_router
    app = FastAPI()
    app.include_router(character_router)
    app.include_router(chat_router)
    app.include_router(image_router)
    return TestClient(app)


def _snapshot(user_id, character_id):
    queries = [
        ('SELECT * FROM long_memory WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM bond_memory WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM short_memory WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM char_diary WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM user_diary WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM diary_visit WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM char_diary_comment WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM rel_state WHERE user_id=%s ORDER BY character_id', (user_id,)),
        ('SELECT * FROM rel_declared_stance WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM tasks WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM accounts WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM period_records WHERE user_id=%s ORDER BY id', (user_id,)),
        ('SELECT * FROM character_memory WHERE character_id=%s ORDER BY id', (character_id,)),
        ('SELECT id, role, jp, zh FROM chat_messages WHERE user_id=%s ORDER BY id', (user_id,)),
    ]
    return [_q(sql, params, fetch=True) for sql, params in queries]


def _seed(user_id, own_character, other_character, canary, today):
    """自己的行写自己的金丝雀。挂在对方角色上的行，用来抓住漏掉 user_id 的查询。"""
    _q('INSERT INTO long_memory (user_id, character_id, content, category) VALUES (%s,%s,%s,%s)',
       (user_id, own_character, canary, '身份'))
    _q('INSERT INTO long_memory (user_id, character_id, content, category) VALUES (%s,%s,%s,%s)',
       (user_id, other_character, canary, '身份'))
    _q('INSERT INTO bond_memory (user_id, character_id, kind, content) VALUES (%s,%s,%s,%s)',
       (user_id, own_character, 'between', canary))
    _q('INSERT INTO bond_memory (user_id, character_id, kind, content) VALUES (%s,%s,%s,%s)',
       (user_id, other_character, 'between', canary))
    _q('INSERT INTO short_memory (user_id, character_id, role, content) VALUES (%s,%s,%s,%s)',
       (user_id, other_character, 'user', canary))
    _q('INSERT INTO chat_messages (user_id, character_id, role, jp, zh) VALUES (%s,%s,%s,%s,%s)',
       (user_id, own_character, 'assistant', canary, canary))
    _q('INSERT INTO chat_messages (user_id, character_id, role, jp, zh) VALUES (%s,%s,%s,%s,%s)',
       (user_id, other_character, 'assistant', canary, canary))
    _q('INSERT INTO character_memory (character_id, content, keywords) VALUES (%s,%s,%s)',
       (own_character, canary, '你好'))
    _q('INSERT INTO accounts (user_id, name) VALUES (%s,%s)', (user_id, canary))
    _q('INSERT INTO tasks (user_id, title, category, due_date) VALUES (%s,%s,%s,%s)',
       (user_id, canary, '纪念日', today))
    _q('''INSERT INTO rel_declared_stance (user_id, character_id, stance_type, content, status)
          VALUES (%s,%s,%s,%s,'active')''',
       (user_id, own_character, 'boundary', canary))
    _q('''INSERT INTO rel_declared_stance (user_id, character_id, stance_type, content, status)
          VALUES (%s,%s,%s,%s,'active')''',
       (user_id, other_character, 'boundary', canary))
    diary_id = _q(
        'INSERT INTO char_diary (character_id, user_id, content) VALUES (%s,%s,%s) RETURNING id',
        (own_character, user_id, canary), fetch=True)[0][0]
    _q('INSERT INTO char_diary_comment (diary_id, user_id, content) VALUES (%s,%s,%s)',
       (diary_id, user_id, canary))
    user_diary = _q(
        'INSERT INTO user_diary (user_id, content, visibility) VALUES (%s,%s,%s) RETURNING id',
        (user_id, canary, 'open'), fetch=True)[0][0]
    _q('INSERT INTO diary_visit (diary_id, character_id, user_id) VALUES (%s,%s,%s)',
       (user_diary, other_character, user_id))
    _q('INSERT INTO period_records (user_id, start_date) VALUES (%s,%s)', (user_id, today))


def _run_pending():
    from memory_jobs import _run_job
    rows = _q(
        '''SELECT id, kind, user_id, character_id, user_text, assistant_text,
                  extra_json, attempts
           FROM memory_jobs WHERE status = 'pending' ORDER BY id''',
        fetch=True)
    for row in rows:
        _run_job(row)


def test_private_job_skips_when_owner_differs(database, monkeypatch):
    import user_memory
    from memory_jobs import _run_job
    called = []
    monkeypatch.setattr(
        user_memory, 'extract_and_save_memory',
        lambda *a, **k: called.append(True) or True,
    )
    _q("INSERT INTO characters (id, name, core_prompt, owner_id) VALUES ('c_own','甲','p','u_owner')")
    job = _q(
        '''INSERT INTO memory_jobs
           (kind, user_id, character_id, user_text, assistant_text, status)
           VALUES ('private','u_other','c_own','hi','yo','pending') RETURNING id''',
        fetch=True)[0][0]
    _run_job((job, 'private', 'u_other', 'c_own', 'hi', 'yo', None, 1))
    assert called == []
    assert _q('SELECT status, last_error FROM memory_jobs WHERE id=%s', (job,), fetch=True) == [
        ('skipped', 'owner mismatch')]


def test_prompts_do_not_cross_users(database, monkeypatch):
    import auth
    import diary_engine
    import relationship_engine
    import route_chat
    import route_image
    import user_memory
    from config import CN_TZ

    captured = []

    def fake_json(model, max_tokens, system_blocks, messages):
        captured.append(_blob(system_blocks, messages))
        return REPLY, None

    def fake_stream(model, max_tokens, system_blocks, messages):
        captured.append(_blob(system_blocks, messages))
        yield REPLY

    def fake_anthropic(*args, **kwargs):
        captured.append(_blob(kwargs.get('system'), kwargs.get('messages')))
        return object(), REPLY

    def fake_main(model, max_tokens, system_blocks, messages):
        captured.append(_blob(system_blocks, messages))
        return REPLY, None

    def fake_extract(user_id, user_text, assistant_text, character_id='gojo'):
        _q('INSERT INTO long_memory (user_id, character_id, content, category) VALUES (%s,%s,%s,%s)',
           (user_id, character_id, 'job-' + user_id, '其他'))
        return True

    def fake_chat(model, max_tokens, messages, **kwargs):
        text = messages[0]['content']
        if '值得他写进私人日记' in text:
            return ('{"worth":true,"topic":"今天说了件事"}', None)
        return ('{"content":"今天随便写了一笔。","emotion":"平静"}', None)

    monkeypatch.setattr(route_chat, '_create_json', fake_json)
    monkeypatch.setattr(route_chat, '_stream_json', fake_stream)
    monkeypatch.setattr(route_chat, 'tts_to_b64', lambda *a, **k: '')
    monkeypatch.setattr(route_image, 'anthropic_create', fake_anthropic)
    monkeypatch.setattr('ai_client.chat_main', fake_main)
    monkeypatch.setattr(route_image, '_get_claude_client', lambda: object())
    import capabilities
    # 测试环境没有 Anthropic key。看图这条路仍要跑，金丝雀才进得了图片 prompt。
    monkeypatch.setattr(capabilities, 'vision_enabled', lambda: True)
    monkeypatch.setattr(route_image, '_get_main_model', lambda: 'test-model')
    monkeypatch.setattr(relationship_engine, 'process_turn', lambda **k: {
        'signals_extracted': 0, 'signals_applied': 0, 'applied': [], 'observer_error': None,
    })
    monkeypatch.setattr(user_memory, 'extract_and_save_memory', fake_extract)
    real_event = diary_engine.maybe_write_diary_on_event
    monkeypatch.setattr(diary_engine, 'maybe_write_diary_on_event', lambda *a, **k: None)
    monkeypatch.setattr('ai_client.create_chat', fake_chat)

    client = _client()
    user_a = auth.register(auth.create_invite(1, 2, 't'), 'canary_a', 'password12')
    user_b = auth.register(auth.create_invite(1, 2, 't'), 'canary_b', 'password12')
    ha, hb = _headers(user_a['token']), _headers(user_b['token'])
    aid, bid = user_a['user']['id'], user_b['user']['id']
    cid_a = client.post('/characters', json={'name': '甲', 'core_prompt': CANARY_A}, headers=ha).json()['id']
    cid_b = client.post('/characters', json={'name': '乙', 'core_prompt': CANARY_B}, headers=hb).json()['id']
    today = datetime.now(CN_TZ).date().isoformat()
    _seed(aid, cid_a, cid_b, CANARY_A, today)
    _seed(bid, cid_b, cid_a, CANARY_B, today)

    def run_chats(headers, character_id, forbidden, required):
        body = {'character_id': character_id, 'text': '你好', 'tts': False, 'user_id': 'someone-else'}
        image = dict(body, image_base64=(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
        ), media_type='image/png')
        proactive = {
            'character_id': character_id, 'task_title': '喝水', 'mode': 'remind',
            'user_id': 'someone-else',
        }
        calls = [
            ('/chat/text', body),
            ('/chat/stream', body),
            ('/chat/image', image),
            ('/chat/proactive', proactive),
        ]
        for _round in range(2):
            start = len(captured)
            for path, payload in calls:
                response = client.post(path, json=payload, headers=headers)
                assert response.status_code == 200, (path, response.status_code, response.text[:300])
            fresh = captured[start:]
            assert len(fresh) >= 4, (_round, len(fresh))
            for blob in fresh:
                assert forbidden not in blob
                assert required in blob

    snap_a = _snapshot(aid, cid_a)
    run_chats(hb, cid_b, 'CANARY_A', CANARY_B)
    _run_pending()
    real_event(cid_b, bid, '你好', '嗯')
    assert _snapshot(aid, cid_a) == snap_a

    snap_b = _snapshot(bid, cid_b)
    run_chats(ha, cid_a, 'CANARY_B', CANARY_A)
    _run_pending()
    real_event(cid_a, aid, '你好', '嗯')
    assert _snapshot(bid, cid_b) == snap_b
