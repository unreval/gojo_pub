"""聊天气泡落库，以及 GET /chat/messages 只拉自己的。"""
from fastapi import FastAPI
from fastapi.testclient import TestClient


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


def _user(name):
    import auth
    out = auth.register(auth.create_invite(1, 2, 't'), name, 'password12')
    return out['token'], out['user']['id']


def _client():
    from route_character import router as character_router
    from route_chat import router as chat_router
    app = FastAPI()
    app.include_router(character_router)
    app.include_router(chat_router)
    return TestClient(app)


def _quiet(monkeypatch, reply):
    import diary_engine
    import route_chat
    monkeypatch.setattr(route_chat, '_generate_reply', lambda ctx, attempts=3: reply)
    monkeypatch.setattr(route_chat, '_create_json', lambda *a, **k: (_ for _ in ()).throw(AssertionError('model')))
    monkeypatch.setattr(route_chat, '_stream_json', _empty_stream)
    monkeypatch.setattr(route_chat, 'enqueue_private_extraction', lambda *a, **k: None)
    monkeypatch.setattr(route_chat, '_start_relationship_update', lambda *a, **k: None)
    monkeypatch.setattr(route_chat, 'tts_to_b64', lambda *a, **k: '')
    monkeypatch.setattr(diary_engine, 'maybe_write_diary_on_event', lambda *a, **k: None)


def _empty_stream(*args, **kwargs):
    return
    yield ''


REPLY = {'emotion': '平静', 'messages': [
    {'jp': '今日はいい天気だね。', 'zh': '今天天气不错。'},
    {'jp': 'どこか行きたい。', 'zh': '想去哪儿？'},
]}


def _count(user_id):
    return _q('SELECT count(*) FROM chat_messages WHERE user_id=%s', (user_id,), fetch=True)[0][0]


def test_text_and_stream_store_each_bubble(database, monkeypatch):
    _quiet(monkeypatch, REPLY)
    client = _client()
    token, uid = _user('bubbles')
    headers = {'Authorization': 'Bearer ' + token}
    created = client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=headers)
    cid = created.json()['id']
    body = {'character_id': cid, 'text': '你好', 'tts': False}

    text = client.post('/chat/text', json=body, headers=headers)
    assert text.status_code == 200, text.text
    stream = client.post('/chat/stream', json=body, headers=headers)
    assert stream.status_code == 200, stream.text
    assert 'error' not in stream.text

    rows = _q(
        'SELECT role, jp, zh FROM chat_messages WHERE user_id=%s AND character_id=%s ORDER BY id',
        (uid, cid), fetch=True)
    assert rows == [
        ('user', None, '你好'),
        ('assistant', '今日はいい天気だね。', '今天天气不错。'),
        ('assistant', 'どこか行きたい。', '想去哪儿？'),
        ('user', None, '你好'),
        ('assistant', '今日はいい天気だね。', '今天天气不错。'),
        ('assistant', 'どこか行きたい。', '想去哪儿？'),
    ]


def test_busy_and_errors_do_not_store(database, monkeypatch):
    import route_chat
    calls = []

    def fake_reply(ctx, attempts=3):
        calls.append('reply')
        return REPLY

    _quiet(monkeypatch, REPLY)
    monkeypatch.setattr(route_chat, '_generate_reply', fake_reply)
    client = _client()
    token, uid = _user('no_store')
    headers = {'Authorization': 'Bearer ' + token}
    created = client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=headers)
    cid = created.json()['id']

    empty = client.post('/chat/text', json={'character_id': cid, 'text': ''}, headers=headers)
    assert empty.status_code == 400
    missing = client.post('/chat/text', json={'character_id': 'c_missing', 'text': '你好'}, headers=headers)
    assert missing.status_code == 404

    monkeypatch.setattr('db_schedule.get_current_activity', lambda *a, **k: {
        'can_reply': False, 'title': '上课', 'end_time': '18:00', 'location': '',
    })
    monkeypatch.setattr('db_schedule.get_next_free_time', lambda *a, **k: '18:00')
    busy = client.post('/chat/text', json={'character_id': cid, 'text': '在吗', 'tts': False}, headers=headers)
    assert busy.status_code == 200 and busy.json().get('busy') is True

    monkeypatch.setattr('db_schedule.get_current_activity', lambda *a, **k: None)

    def boom(ctx, attempts=3):
        calls.append('boom')
        raise RuntimeError('model down')

    monkeypatch.setattr(route_chat, '_generate_reply', boom)
    broken = TestClient(client.app, raise_server_exceptions=False)
    failed = broken.post('/chat/text', json={'character_id': cid, 'text': '再说', 'tts': False}, headers=headers)
    assert failed.status_code == 500

    def stream_boom(payload, emit):
        raise RuntimeError('stream down')

    monkeypatch.setattr(route_chat, '_stream_turn', stream_boom)
    streamed = client.post('/chat/stream', json={'character_id': cid, 'text': '流式', 'tts': False}, headers=headers)
    assert streamed.status_code == 200 and 'error' in streamed.text
    assert _count(uid) == 0
    assert calls == ['boom']


def test_history_is_owned_ordered_and_capped(database, monkeypatch):
    _quiet(monkeypatch, REPLY)
    client = _client()
    token, uid = _user('hist_a')
    other_token, _other = _user('hist_b')
    headers = {'Authorization': 'Bearer ' + token}
    created = client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=headers)
    cid = created.json()['id']
    assert client.post('/chat/text', json={
        'character_id': cid, 'text': '第一句', 'tts': False,
    }, headers=headers).status_code == 200

    denied = client.get('/chat/messages', params={'character_id': cid}, headers={
        'Authorization': 'Bearer ' + other_token,
    })
    assert denied.status_code == 404
    assert '第一句' not in denied.text

    page = client.get('/chat/messages', params={'character_id': cid}, headers=headers)
    assert page.status_code == 200
    messages = page.json()['messages']
    assert [item['role'] for item in messages] == ['user', 'assistant', 'assistant']
    assert [item['zh'] for item in messages] == ['第一句', '今天天气不错。', '想去哪儿？']
    assert [item['id'] for item in messages] == sorted(item['id'] for item in messages)
    first = messages[0]['id']
    rest = client.get('/chat/messages', params={'character_id': cid, 'after_id': first}, headers=headers)
    assert [item['id'] for item in rest.json()['messages']] == [m['id'] for m in messages[1:]]
    one = client.get('/chat/messages', params={'character_id': cid, 'limit': 1}, headers=headers)
    assert len(one.json()['messages']) == 1 and one.json()['messages'][0]['id'] == first

    for i in range(120):
        _q('INSERT INTO chat_messages (user_id, character_id, role, zh) VALUES (%s,%s,%s,%s)',
           (uid, cid, 'user', str(i)))
    capped = client.get('/chat/messages', params={'character_id': cid, 'limit': 1000}, headers=headers)
    assert len(capped.json()['messages']) == 100
    default = client.get('/chat/messages', params={'character_id': cid, 'limit': 0}, headers=headers)
    assert len(default.json()['messages']) == 50
    assert 'image_url' not in messages[0]

    seen = []
    after = 0
    while True:
        batch = client.get('/chat/messages', params={
            'character_id': cid, 'after_id': after, 'limit': 40,
        }, headers=headers).json()['messages']
        if not batch:
            break
        ids = [item['id'] for item in batch]
        assert ids == sorted(ids)
        assert ids[0] > after
        seen.extend(ids)
        after = ids[-1]
        if len(batch) < 40:
            break
    expected = [row[0] for row in _q(
        'SELECT id FROM chat_messages WHERE user_id=%s AND character_id=%s ORDER BY id',
        (uid, cid), fetch=True)]
    assert seen == expected
    assert len(seen) > 100


def test_proactive_lands_in_the_owner_history_only(database, monkeypatch):
    import auth
    import route_chat
    from proactive_msg import add_proactive_msg

    client = _client()
    token, uid = _user('pro_owner')
    other_token, other = _user('pro_other')
    headers = {'Authorization': 'Bearer ' + token}
    created = client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=headers)
    cid = created.json()['id']

    new_id, _ts = add_proactive_msg(cid, uid, 'report', 'おはよう', '早安')
    assert new_id
    page = client.get('/chat/messages', params={'character_id': cid}, headers=headers)
    assert page.status_code == 200
    body = page.json()['messages']
    assert [(item['role'], item['jp'], item['zh']) for item in body] == [('assistant', 'おはよう', '早安')]
    assert 'image_url' not in body[0]
    denied = client.get('/chat/messages', params={'character_id': cid}, headers={
        'Authorization': 'Bearer ' + other_token,
    })
    assert denied.status_code == 404
    assert 'おはよう' not in denied.text

    monkeypatch.setattr(
        route_chat, '_create_json',
        lambda *args, **kwargs: ('{"emotion":"平静","messages":[{"jp":"水を飲んで。","zh":"喝水。"}]}', None),
    )
    monkeypatch.setattr(route_chat, 'log_cache_usage', lambda *args, **kwargs: None)
    monkeypatch.setattr(route_chat, 'tts_to_b64', lambda *args, **kwargs: '')
    generated = client.post('/chat/proactive', json={
        'character_id': cid, 'task_title': '喝水', 'mode': 'remind', 'user_id': 'someone-else',
    }, headers=headers)
    assert generated.status_code == 200, generated.text
    rows = _q(
        '''SELECT role, jp, zh FROM chat_messages
           WHERE user_id=%s AND character_id=%s ORDER BY id''',
        (uid, cid), fetch=True)
    assert rows == [
        ('assistant', 'おはよう', '早安'),
        ('assistant', '水を飲んで。', '喝水。'),
    ]
    assert _q(
        'SELECT kind, jp FROM proactive_msg WHERE user_id=%s ORDER BY id',
        (uid,), fetch=True,
    ) == [('report', 'おはよう'), ('remind', '水を飲んで。')]

    auth.set_disabled('pro_owner', True)
    assert add_proactive_msg(cid, uid, 'report', '停用期间', '停用期间') == (None, None)
    assert add_proactive_msg(cid, other, 'report', '别人的话', '别人的话') == (None, None)
    assert _count(uid) == 2
    assert _count(other) == 0
