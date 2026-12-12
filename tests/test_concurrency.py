"""同步路由放进线程池后，多个聊天请求应重叠执行，而不是在事件循环里排队。"""
import asyncio
import inspect
import json
import threading
import time


def test_chat_text_wrapper_is_sync():
    import route_chat
    assert not inspect.iscoroutinefunction(route_chat.chat_text)


def test_five_chat_text_requests_overlap(database, monkeypatch):
    import diary_engine
    import route_chat
    from fastapi import FastAPI
    import httpx

    from db import get_conn

    conn = get_conn()
    try:
        cur = conn.cursor()
        import auth
        reg = auth.register(auth.create_invite(1, 2, 't'), 'conc_user', 'password12')
        token = reg['token']
        uid = reg['user']['id']
        cur.execute(
            """INSERT INTO characters (id, name, core_prompt, owner_id)
               VALUES ('default', '助手', 'test', %s)
               ON CONFLICT (id) DO NOTHING""",
            (uid,)
        )
        cur.execute(
            """INSERT INTO user_stats (user_id, first_chat_date, last_chat_date, total_days)
               VALUES (%s, '2026-12-04', '2026-12-04', 1)
               ON CONFLICT (user_id) DO NOTHING""",
            (uid,)
        )
        conn.commit()
    finally:
        conn.close()

    def slow_llm(*_args, **_kwargs):
        time.sleep(2)
        raw = json.dumps(
            {'emotion': '平静', 'messages': [{'jp': '固定文本', 'zh': '固定文本'}]},
            ensure_ascii=False,
        )
        return raw, None

    monkeypatch.setattr(route_chat, '_create_json', slow_llm)
    monkeypatch.setattr(route_chat, 'tts_to_b64', lambda *_a, **_k: '')
    monkeypatch.setattr(route_chat, '_start_relationship_update', lambda *_a, **_k: None)
    monkeypatch.setattr(diary_engine, 'maybe_write_diary_on_event', lambda *_a, **_k: None)

    app = FastAPI()
    app.include_router(route_chat.router)
    payload = {'text': 'hello', 'user_id': 'someone-else', 'character_id': 'default'}
    headers = {'Authorization': 'Bearer ' + token}

    async def fire():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
            started = time.perf_counter()
            responses = await asyncio.gather(*[
                client.post('/chat/text', json=payload, headers=headers) for _ in range(5)
            ])
            return time.perf_counter() - started, responses

    elapsed, responses = asyncio.run(fire())
    assert elapsed < 5, elapsed
    for response in responses:
        assert response.status_code == 200, response.text
        assert '固定文本' in response.text


def test_init_all_from_two_threads(database):
    from gojo_server import init_all

    errors = []
    start = threading.Barrier(2)

    def run():
        try:
            start.wait(timeout=30)
            init_all()
        except Exception as exc:
            errors.append(exc)

    threads = [
        threading.Thread(target=run, name='init-all-a'),
        threading.Thread(target=run, name='init-all-b'),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(120)
    assert not any(thread.is_alive() for thread in threads)
    assert errors == []
