"""找不到角色时停止拼 prompt：接口 404，后台任务跳过。"""


def test_prompt_builder_raises_when_character_missing(database):
    from prompt import CharacterMissing, build_system_prompt
    try:
        build_system_prompt('u_missing', 'c_missing', 'hi')
    except CharacterMissing as exc:
        assert 'c_missing' in str(exc)
    else:
        raise AssertionError('应该抛出 CharacterMissing')


def test_chat_returns_404_when_prompt_character_disappears(database, monkeypatch):
    import auth
    import prompt
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import route_chat

    called = []
    monkeypatch.setattr(route_chat, '_generate_reply', lambda *a, **k: called.append(1))
    monkeypatch.setattr(prompt, 'get_character', lambda character_id: None)

    user = auth.register(auth.create_invite(1, 2, 't'), 'prompt_miss', 'password12')
    token = user['token']
    uid = user['user']['id']
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO characters (id, name, core_prompt, owner_id)
                   VALUES ('c_prompt_miss', '缺失', 'persona', %s)''',
                (uid,),
            )
    finally:
        conn.close()

    app = FastAPI()
    app.include_router(route_chat.router)
    client = TestClient(app)
    res = client.post('/chat/text', json={
        'character_id': 'c_prompt_miss', 'text': 'hi', 'tts': False,
    }, headers={'Authorization': 'Bearer ' + token})
    assert res.status_code == 404
    assert called == []


def test_diary_skips_when_character_row_disappears(database, monkeypatch):
    import auth
    import diary_engine
    user = auth.register(auth.create_invite(1, 2, 't'), 'diary_miss', 'password12')
    uid = user['user']['id']
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO characters (id, name, core_prompt, owner_id)
                   VALUES ('c_diary_miss', '缺失', 'persona', %s)''',
                (uid,),
            )
    finally:
        conn.close()
    monkeypatch.setattr(diary_engine, 'get_character', lambda character_id: None)
    assert diary_engine.generate_char_diary('c_diary_miss', uid) is None
    assert diary_engine.maybe_write_diary_on_event('c_diary_miss', uid, '你好', '嗯') is None
    import characters
    import user_memory
    monkeypatch.setattr(characters, 'get_character', lambda character_id: None)
    assert user_memory.extract_and_save_memory(uid, '你好', '嗯', 'c_diary_miss') is False
