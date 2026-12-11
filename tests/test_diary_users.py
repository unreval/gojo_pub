"""日记排程按最近聊过天的用户和角色来写，内容不串。"""
import json


def _user(name):
    import auth
    return auth.register(auth.create_invite(1, 2, 't'), name, 'password12')['user']['id']


def _character(owner_id, cid, name):
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO characters (id, name, core_prompt, owner_id)
                   VALUES (%s, %s, %s, %s)''',
                (cid, name, 'persona', owner_id),
            )
    finally:
        conn.close()


def _short(user_id, character_id, content):
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO short_memory (user_id, character_id, role, content)
                   VALUES (%s, %s, 'user', %s)''',
                (user_id, character_id, content),
            )
    finally:
        conn.close()


def _diaries(user_id):
    from db import get_conn
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT content FROM char_diary WHERE user_id=%s', (user_id,))
            return [row[0] for row in cur.fetchall()]
    finally:
        conn.close()


def test_tick_writes_each_active_user_without_the_other_canary(database, monkeypatch):
    import ai_client
    import diary_scheduler

    monkeypatch.setattr(diary_scheduler.random, 'random', lambda: 0)
    monkeypatch.setattr(diary_scheduler, '_maybe_peek_diary', lambda *a, **k: None)
    monkeypatch.setattr(diary_scheduler, '_maybe_react_to_comments', lambda *a, **k: None)
    monkeypatch.setattr(diary_scheduler, '_maybe_generate_schedule', lambda *a, **k: None)

    def fake_chat(*args, **kwargs):
        messages = kwargs.get('messages') or (args[2] if len(args) > 2 else [])
        text = messages[0]['content']
        if '最近和她的对话' not in text:
            return '日记', None
        found = [mark for mark in ('CANARY_A_7d3f', 'CANARY_B_91c2') if mark in text]
        body = ' '.join(found) or 'empty'
        return json.dumps({'content': body, 'emotion': '平静'}, ensure_ascii=False), None

    monkeypatch.setattr(ai_client, 'create_chat', fake_chat)

    user_a = _user('diary_user_a')
    user_b = _user('diary_user_b')
    _character(user_a, 'c_diary_a', '角色甲')
    _character(user_b, 'c_diary_b', '角色乙')
    _short(user_a, 'c_diary_a', 'CANARY_A_7d3f')
    _short(user_b, 'c_diary_b', 'CANARY_B_91c2')

    diary_scheduler._tick()

    diaries_a = _diaries(user_a)
    diaries_b = _diaries(user_b)
    assert len(diaries_a) == 1
    assert len(diaries_b) == 1
    assert 'CANARY_A_7d3f' in diaries_a[0]
    assert 'CANARY_B_91c2' not in diaries_a[0]
    assert 'CANARY_B_91c2' in diaries_b[0]
    assert 'CANARY_A_7d3f' not in diaries_b[0]
