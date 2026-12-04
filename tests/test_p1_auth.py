"""P1-A：登录、token、隔离、后台额度和旧数据迁移。"""
import asyncio
import importlib.util
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def _sql(statement, params=None, fetch=False):
    from db import get_conn
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(statement, params)
        rows = cur.fetchall() if fetch else None
        conn.commit()
        cur.close()
        conn.close()
        return rows
    finally:
        conn.close()


def _app():
    from gojo_server import app
    return app


def _code(client, email, capsys):
    capsys.readouterr()
    response = client.post('/auth/send-code', json={'email': email})
    assert response.status_code == 200, response.text
    assert response.json()['ok'] is True
    match = re.search(r'AUTH_DEV_CODE email=\S+ code=(\d{6})', capsys.readouterr().out)
    assert match, '验证码没有打到日志'
    return match.group(1)


def _login(client, email, capsys):
    code = _code(client, email, capsys)
    response = client.post('/auth/verify', json={'email': email, 'code': code})
    assert response.status_code == 200, response.text
    return response.json()


def _auth(token):
    return {'Authorization': f'Bearer {token}'}


def test_t1_login_flow(database, capsys):
    email = f'p1-{uuid.uuid4().hex[:8]}@example.com'
    with TestClient(_app()) as client:
        unknown = client.post('/auth/send-code', json={'email': 'nobody@example.com', 'invite_code': 'nope'})
        assert unknown.status_code == 200 and unknown.json() == {'ok': True}
        body = _login(client, email, capsys)
        assert body['user']['email'] == email
        assert body['user']['id'].startswith('u_')
        me = client.get('/auth/me', headers=_auth(body['token']))
        assert me.status_code == 200
        assert me.json()['email'] == email

        bad_email = f'bad-{uuid.uuid4().hex[:8]}@example.com'
        good = _code(client, bad_email, capsys)
        for _ in range(5):
            failed = client.post('/auth/verify', json={'email': bad_email, 'code': '000000'})
            assert failed.status_code == 400
        assert client.post('/auth/verify', json={'email': bad_email, 'code': good}).status_code == 400

        expired_email = f'exp-{uuid.uuid4().hex[:8]}@example.com'
        expired = _code(client, expired_email, capsys)
        _sql('UPDATE email_codes SET expires_at = now() - interval \'1 minute\' WHERE email = %s', (expired_email,))
        assert client.post('/auth/verify', json={'email': expired_email, 'code': expired}).status_code == 400

        used_email = f'used-{uuid.uuid4().hex[:8]}@example.com'
        used = _login(client, used_email, capsys)
        old = _code(client, used_email, capsys) if False else None
        # 第二次发送要绕过 60 秒冷却，才能让旧码作废。
        _sql("UPDATE auth_rate_events SET created_at = now() - interval '2 minutes'")
        capsys.readouterr()
        assert client.post('/auth/send-code', json={'email': used_email}).status_code == 200
        fresh = re.search(r'code=(\d{6})', capsys.readouterr().out).group(1)
        assert client.post('/auth/verify', json={'email': used_email, 'code': '000000'}).status_code == 400
        assert client.post('/auth/verify', json={'email': used_email, 'code': fresh}).status_code == 200
        # 已使用的码不能再用。再发一个并立刻用掉，然后重放。
        _sql("UPDATE auth_rate_events SET created_at = now() - interval '2 minutes'")
        replay = _code(client, used_email, capsys)
        assert client.post('/auth/verify', json={'email': used_email, 'code': replay}).status_code == 200
        assert client.post('/auth/verify', json={'email': used_email, 'code': replay}).status_code == 400
        assert used['user']['id']

        super_email = f'sup-{uuid.uuid4().hex[:8]}@example.com'
        first = _code(client, super_email, capsys)
        _sql("UPDATE auth_rate_events SET created_at = now() - interval '2 minutes'")
        second = _code(client, super_email, capsys)
        assert client.post('/auth/verify', json={'email': super_email, 'code': first}).status_code == 400
        assert client.post('/auth/verify', json={'email': super_email, 'code': second}).status_code == 200

        race_email = f'race-{uuid.uuid4().hex[:8]}@example.com'
        race_code = _code(client, race_email, capsys)
        results = []

        def once():
            async def run():
                transport = httpx.ASGITransport(app=_app())
                async with httpx.AsyncClient(transport=transport, base_url='http://test') as other:
                    response = await other.post(
                        '/auth/verify', json={'email': race_email, 'code': race_code},
                    )
                    return response.status_code
            try:
                results.append(asyncio.run(run()))
            except Exception as exc:
                results.append(repr(exc))

        threads = [threading.Thread(target=once) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert sorted(results) == [200, 400]
        assert _sql('SELECT count(*) FROM users WHERE email = %s', (race_email,), fetch=True) == [(1,)]

        same_email = f'same-{uuid.uuid4().hex[:8]}@example.com'
        _code(client, same_email, capsys)
        # 同一个码只能成功一次。再准备一个码，让第二个请求走「用户已存在」的登录。
        _sql("UPDATE auth_rate_events SET created_at = now() - interval '2 minutes'")
        other_code = _code(client, same_email, capsys)
        # 上面这行会把 same_code 标成 superseded。并发注册改用两个不同请求抢同一个未使用的码。
        assert other_code
        results.clear()

        def claim():
            async def run():
                transport = httpx.ASGITransport(app=_app())
                async with httpx.AsyncClient(transport=transport, base_url='http://test') as other:
                    response = await other.post(
                        '/auth/verify', json={'email': same_email, 'code': other_code},
                    )
                    return response.status_code
            try:
                results.append(asyncio.run(run()))
            except Exception as exc:
                results.append(repr(exc))

        threads = [threading.Thread(target=claim) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert results.count(200) == 1
        assert _sql('SELECT count(*) FROM users WHERE email = %s', (same_email,), fetch=True) == [(1,)]


def test_t2_token(database, capsys):
    with TestClient(_app()) as client:
        body = _login(client, f'tok-{uuid.uuid4().hex[:8]}@example.com', capsys)
        token = body['token']
        assert client.get('/auth/me', headers=_auth(token + 'x')).status_code == 401
        expired = jwt.encode(
            {'sub': body['user']['id'], 'tv': 0, 'iat': 1, 'exp': 2},
            os.environ['JWT_SECRET'],
            algorithm='HS256',
        )
        assert client.get('/auth/me', headers=_auth(expired)).status_code == 401
        _sql('UPDATE users SET token_version = token_version + 1 WHERE id = %s', (body['user']['id'],))
        assert client.get('/auth/me', headers=_auth(token)).status_code == 401
        _sql("UPDATE auth_rate_events SET created_at = now() - interval '2 minutes'")
        fresh = _login(client, body['user']['email'], capsys)
        _sql("UPDATE users SET status = 'banned' WHERE id = %s", (fresh['user']['id'],))
        assert client.get('/auth/me', headers=_auth(fresh['token'])).status_code == 401

        admin = _login(client, f'adm-{uuid.uuid4().hex[:8]}@example.com', capsys)
        _sql("UPDATE users SET role = 'admin' WHERE id = %s", (admin['user']['id'],))
        assert client.post('/admin/invite-codes', json={'count': 1}, headers=_auth(admin['token'])).status_code == 200
        _sql("UPDATE users SET role = 'user' WHERE id = %s", (admin['user']['id'],))
        assert client.post('/admin/invite-codes', json={'count': 1}, headers=_auth(admin['token'])).status_code == 403


def test_t3_isolation_and_t4_forged_owner(database, capsys):
    with TestClient(_app()) as client:
        user_a = _login(client, f'a-{uuid.uuid4().hex[:8]}@example.com', capsys)
        user_b = _login(client, f'b-{uuid.uuid4().hex[:8]}@example.com', capsys)
        headers_a = _auth(user_a['token'])
        headers_b = _auth(user_b['token'])
        created = client.post('/characters', json={
            'id': 'priv-a', 'name': '私人', 'core_prompt': '只属于 A',
            'owner_id': user_b['user']['id'], 'is_public': True, 'role': 'admin', 'user_id': 'default',
        }, headers=headers_a)
        assert created.status_code == 200, created.text
        owner = _sql('SELECT owner_id, is_public FROM characters WHERE id = %s', ('priv-a',), fetch=True)
        assert owner == [(user_a['user']['id'], False)]
        assert client.get('/characters/priv-a', headers=headers_b).status_code == 404

        _sql(
            '''INSERT INTO characters (id, name, core_prompt, owner_id, is_public)
               VALUES ('pub-1', '公开', 'public persona', %s, true)''',
            (user_a['user']['id'],),
        )
        secret = 'A的秘密记忆-' + uuid.uuid4().hex
        _sql(
            'INSERT INTO long_memory (user_id, character_id, content) VALUES (%s, %s, %s)',
            (user_a['user']['id'], 'pub-1', secret),
        )
        _sql(
            'INSERT INTO bond_memory (user_id, character_id, content) VALUES (%s, %s, %s)',
            (user_a['user']['id'], 'pub-1', secret),
        )
        diary_id = _sql(
            'INSERT INTO char_diary (character_id, user_id, content) VALUES (%s, %s, %s) RETURNING id',
            ('pub-1', user_a['user']['id'], secret),
            fetch=True,
        )[0][0]
        promise_id = _sql(
            '''INSERT INTO proactive_promise (character_id, user_id, trigger_kind, context)
               VALUES (%s, %s, 'once', %s) RETURNING id''',
            ('pub-1', user_a['user']['id'], secret),
            fetch=True,
        )[0][0]
        schedule_id = _sql(
            '''INSERT INTO char_schedule
               (character_id, user_id, sched_date, start_time, end_time, title)
               VALUES (%s, %s, '2026-12-04', '09:00', '10:00', %s) RETURNING id''',
            ('pub-1', user_a['user']['id'], secret),
            fetch=True,
        )[0][0]
        msg_id = _sql(
            '''INSERT INTO proactive_msg (character_id, user_id, jp) VALUES (%s, %s, %s) RETURNING id''',
            ('pub-1', user_a['user']['id'], secret),
            fetch=True,
        )[0][0]
        account_id = _sql(
            'INSERT INTO accounts (user_id, name) VALUES (%s, %s) RETURNING id',
            (user_a['user']['id'], secret),
            fetch=True,
        )[0][0]
        course_id = _sql(
            'INSERT INTO courses (user_id, name) VALUES (%s, %s) RETURNING id',
            (user_a['user']['id'], secret),
            fetch=True,
        )[0][0]
        session_id = _sql(
            '''INSERT INTO course_sessions (course_id, weekday, start_time, end_time)
               VALUES (%s, 1, '09:00', '10:00') RETURNING id''',
            (course_id,),
            fetch=True,
        )[0][0]
        period_id = _sql(
            'INSERT INTO period_records (user_id, start_date) VALUES (%s, %s) RETURNING id',
            (user_a['user']['id'], '2026-12-01'),
            fetch=True,
        )[0][0]
        task_id = _sql(
            'INSERT INTO tasks (user_id, title) VALUES (%s, %s) RETURNING id',
            (user_a['user']['id'], secret),
            fetch=True,
        )[0][0]

        listed = client.get('/long_memory', params={'character_id': 'pub-1'}, headers=headers_b).json()
        assert secret not in json.dumps(listed, ensure_ascii=False)
        assert client.put(f'/long_memory/{_sql("SELECT id FROM long_memory WHERE content=%s", (secret,), fetch=True)[0][0]}',
                          json={'content': '改掉'}, headers=headers_b).status_code == 404
        assert client.get(f'/diary/char/pub-1', headers=headers_b).json()['diaries'] == [] or secret not in client.get('/diary/char/pub-1', headers=headers_b).text
        assert client.post(f'/diary/char/{diary_id}/comment', json={'content': '偷看'}, headers=headers_b).status_code == 404
        pending = client.get('/proactive/pending', params={'character_id': 'pub-1'}, headers=headers_b).text
        assert secret not in pending
        assert client.post('/proactive/read', json={'msg_ids': [msg_id]}, headers=headers_b).status_code == 404
        assert secret not in client.get('/accounts', headers=headers_b).text
        assert client.delete(f'/accounts/{account_id}', headers=headers_b).status_code == 404
        assert secret not in client.get('/courses', headers=headers_b).text
        assert client.delete(f'/courses/{course_id}', headers=headers_b).status_code == 404
        assert client.delete(f'/course/sessions/{session_id}', headers=headers_b).status_code == 404
        assert secret not in client.get('/period/records', headers=headers_b).text
        assert client.delete(f'/period/record/{period_id}', headers=headers_b).status_code == 404
        assert client.put(f'/tasks/{task_id}', json={'title': '改掉'}, headers=headers_b).status_code == 404
        assert _sql('SELECT context FROM proactive_promise WHERE id = %s', (promise_id,), fetch=True)[0][0] == secret
        assert _sql('SELECT title FROM char_schedule WHERE id = %s', (schedule_id,), fetch=True)[0][0] == secret

        from prompt import build_system_blocks
        rendered = json.dumps(build_system_blocks(user_b['user']['id'], 'pub-1', '你好'), ensure_ascii=False)
        assert secret not in rendered
        own = json.dumps(build_system_blocks(user_a['user']['id'], 'pub-1', '你好'), ensure_ascii=False)
        assert secret in own


def test_t5_routes_require_login(database):
    public = {('GET', '/health'), ('POST', '/auth/send-code'), ('POST', '/auth/verify')}
    with TestClient(_app()) as client:
        for route in client.app.routes:
            methods = getattr(route, 'methods', None) or set()
            path = getattr(route, 'path', '')
            for method in methods:
                if method in ('HEAD', 'OPTIONS') or (method, path) in public:
                    continue
                url = re.sub(r'\{[^}]+\}', '1', path)
                response = client.request(method, url, json={})
                assert response.status_code == 401, (method, path, response.status_code, response.text)


def test_t6_admin_bootstrap_once(database, capsys, monkeypatch):
    legacy = 'user_mofpiyd7442ia7'
    monkeypatch.setenv('ADMIN_EMAIL', 'owner@example.com')
    monkeypatch.setenv('ADMIN_LEGACY_USER_ID', legacy)
    with TestClient(_app()) as client:
        normal = _login(client, f'user-{uuid.uuid4().hex[:8]}@example.com', capsys)
        assert client.get('/settings', headers=_auth(normal['token'])).status_code == 403
        admin = _login(client, 'owner@example.com', capsys)
        assert admin['user']['id'] == legacy
        assert admin['user']['role'] == 'admin'
        monkeypatch.setenv('ADMIN_EMAIL', 'other@example.com')
        monkeypatch.setenv('ADMIN_LEGACY_USER_ID', 'user_other_legacy')
        other = _login(client, 'other@example.com', capsys)
        assert other['user']['id'] != 'user_other_legacy'
        assert other['user']['role'] == 'user'
        assert _sql('SELECT count(*) FROM admin_bootstrap', fetch=True) == [(1,)]
        assert _sql('SELECT user_id FROM admin_bootstrap', fetch=True) == [(legacy,)]


def test_admin_bind_ignores_registration_mode(database, capsys, monkeypatch):
    monkeypatch.setenv('REGISTRATION_MODE', 'invite')
    monkeypatch.setenv('ADMIN_EMAIL', 'owner@example.com')
    monkeypatch.setenv('ADMIN_LEGACY_USER_ID', 'user_mofpiyd7442ia7')
    with TestClient(_app()) as client:
        admin = _login(client, 'owner@example.com', capsys)
        assert admin['user']['id'] == 'user_mofpiyd7442ia7'
        assert admin['user']['role'] == 'admin'
        email = f'nope-{uuid.uuid4().hex[:8]}@example.com'
        code = _code(client, email, capsys)
        refused = client.post('/auth/verify', json={'email': email, 'code': code})
        assert refused.status_code == 403
        assert _sql('SELECT count(*) FROM users WHERE email = %s', (email,), fetch=True) == [(0,)]


def test_admin_cannot_read_another_users_private_character(database, capsys, monkeypatch):
    monkeypatch.setenv('ADMIN_EMAIL', 'owner@example.com')
    monkeypatch.setenv('ADMIN_LEGACY_USER_ID', 'user_mofpiyd7442ia7')
    _sql("INSERT INTO users (id, email) VALUES ('u_other', 'other-private@example.com')")
    _sql(
        '''INSERT INTO characters (id, name, core_prompt, owner_id, is_public)
           VALUES ('secret-char', '秘密', 'hidden persona', 'u_other', false)'''
    )
    with TestClient(_app()) as client:
        admin = _login(client, 'owner@example.com', capsys)
        assert admin['user']['role'] == 'admin'
        response = client.get('/characters/secret-char', headers=_auth(admin['token']))
        assert response.status_code == 404


def test_memory_extract_runs_after_llm_cap_is_full(database, monkeypatch):
    from bg_budget import claim_bg_run
    import memory_jobs
    import user_memory
    user_id = 'u_memcap'
    _sql(
        "INSERT INTO users (id, email, role, status) VALUES (%s, %s, 'user', 'active')",
        (user_id, 'memcap@example.com'),
    )
    monkeypatch.setenv('BACKGROUND_JOBS_ENABLED', '1')
    monkeypatch.setenv('BG_GLOBAL_LLM_CALLS_PER_DAY', '2')
    assert claim_bg_run(user_id, 'proactive', 'proactive:cap') is True
    assert claim_bg_run(user_id, 'diary', 'diary:cap') is True
    assert claim_bg_run(user_id, 'proactive', 'proactive:over') is False
    assert claim_bg_run(user_id, 'diary', 'diary:over') is False
    called = []
    monkeypatch.setattr(
        user_memory, 'extract_and_save_memory', lambda *_a, **_k: called.append(True) or True,
    )
    job_id = _sql(
        '''INSERT INTO memory_jobs (kind, user_id, character_id, user_text, assistant_text, status)
           VALUES ('private', %s, 'budget-char', 'hi', 'yo', 'pending') RETURNING id''',
        (user_id,),
        fetch=True,
    )[0][0]
    assert memory_jobs._run_job(memory_jobs._claim_one()) != 'defer'
    assert called == [True]
    assert _sql('SELECT status FROM memory_jobs WHERE id = %s', (job_id,), fetch=True) == [('done',)]

    monkeypatch.setenv('BG_GLOBAL_MEMORY_JOBS_PER_DAY', '0')
    blocked_id = _sql(
        '''INSERT INTO memory_jobs (kind, user_id, character_id, user_text, assistant_text, status)
           VALUES ('private', %s, 'budget-char', 'later', 'yo', 'pending') RETURNING id''',
        (user_id,),
        fetch=True,
    )[0][0]
    assert memory_jobs._run_job(memory_jobs._claim_one()) == 'defer'
    status, last_error, attempts, available_at = _sql(
        'SELECT status, last_error, attempts, available_at FROM memory_jobs WHERE id = %s',
        (blocked_id,),
        fetch=True,
    )[0]
    assert (status, last_error, attempts) == ('pending', 'budget', 0)
    assert _is_next_midnight(available_at)
    _sql('UPDATE memory_jobs SET available_at = NULL WHERE id = %s', (blocked_id,))

    monkeypatch.setenv('BACKGROUND_JOBS_ENABLED', '0')
    assert memory_jobs._run_job(memory_jobs._claim_one()) == 'skipped'
    assert _sql('SELECT status, last_error FROM memory_jobs WHERE id = %s', (blocked_id,), fetch=True) == [
        ('skipped', 'disabled'),
    ]
    monkeypatch.setenv('BACKGROUND_JOBS_ENABLED', '1')
    _sql("INSERT INTO users (id, email, status) VALUES ('u_mem_banned', 'mem-banned@example.com', 'banned')")
    banned_id = _sql(
        '''INSERT INTO memory_jobs (kind, user_id, character_id, user_text, assistant_text, status)
           VALUES ('private', 'u_mem_banned', 'budget-char', 'no', 'yo', 'pending') RETURNING id''',
        fetch=True,
    )[0][0]
    assert memory_jobs._run_job(memory_jobs._claim_one()) == 'skipped'
    assert _sql('SELECT status, last_error FROM memory_jobs WHERE id = %s', (banned_id,), fetch=True) == [
        ('skipped', 'banned'),
    ]


def _is_next_midnight(value):
    from datetime import datetime, timedelta
    from config import CN_TZ
    got = value if value.tzinfo is not None else value.replace(tzinfo=CN_TZ)
    got = got.astimezone(CN_TZ).replace(microsecond=0)
    tomorrow = datetime.now(CN_TZ).date() + timedelta(days=1)
    expected = datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=CN_TZ)
    return got == expected


def _wait_until(predicate, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError('timed out')


def _stop_memory_worker():
    import memory_jobs
    memory_jobs._STOP.set()
    memory_jobs._WAKE.set()
    thread = memory_jobs._THREAD
    if thread is not None:
        thread.join(timeout=5)
        assert not thread.is_alive()
    memory_jobs._THREAD = None
    memory_jobs._STOP.clear()


def test_memory_retry_after_error_is_not_deferred(database, monkeypatch):
    import memory_jobs
    import user_memory
    user_id = 'u_retry'
    _sql(
        "INSERT INTO users (id, email, role, status) VALUES (%s, %s, 'user', 'active')",
        (user_id, 'retry@example.com'),
    )
    monkeypatch.setenv('BACKGROUND_JOBS_ENABLED', '1')
    calls = {'n': 0}

    def flaky(*_args, **_kwargs):
        calls['n'] += 1
        if calls['n'] == 1:
            raise RuntimeError('boom')
        return True

    monkeypatch.setattr(user_memory, 'extract_and_save_memory', flaky)
    job_id = _sql(
        '''INSERT INTO memory_jobs (kind, user_id, character_id, user_text, assistant_text, status)
           VALUES ('private', %s, 'retry-char', 'hi', 'yo', 'pending') RETURNING id''',
        (user_id,),
        fetch=True,
    )[0][0]
    assert memory_jobs._run_job(memory_jobs._claim_one()) is None
    status, available_at = _sql(
        'SELECT status, available_at FROM memory_jobs WHERE id = %s', (job_id,), fetch=True,
    )[0]
    assert status == 'pending'
    assert available_at is None
    assert memory_jobs._run_job(memory_jobs._claim_one()) is None
    assert calls['n'] == 2
    assert _sql('SELECT status, available_at FROM memory_jobs WHERE id = %s', (job_id,), fetch=True) == [
        ('done', None),
    ]


def test_missing_user_job_is_skipped_and_other_user_finishes(database, monkeypatch):
    import memory_jobs
    import user_memory
    _sql(
        "INSERT INTO users (id, email, role, status) VALUES ('u_live', 'live@example.com', 'user', 'active')"
    )
    monkeypatch.setenv('BACKGROUND_JOBS_ENABLED', '1')
    monkeypatch.setattr(user_memory, 'extract_and_save_memory', lambda *_a, **_k: True)
    missing_id = _sql(
        '''INSERT INTO memory_jobs (kind, user_id, character_id, user_text, assistant_text, status)
           VALUES ('private', 'ghost', 'c', 'hi', 'yo', 'pending') RETURNING id''',
        fetch=True,
    )[0][0]
    live_id = _sql(
        '''INSERT INTO memory_jobs (kind, user_id, character_id, user_text, assistant_text, status)
           VALUES ('private', 'u_live', 'c', 'hi', 'yo', 'pending') RETURNING id''',
        fetch=True,
    )[0][0]
    assert memory_jobs._run_job(memory_jobs._claim_one()) == 'skipped'
    assert _sql('SELECT status, last_error FROM memory_jobs WHERE id = %s', (missing_id,), fetch=True) == [
        ('skipped', 'missing'),
    ]
    assert memory_jobs._run_job(memory_jobs._claim_one()) is None
    assert _sql('SELECT status FROM memory_jobs WHERE id = %s', (live_id,), fetch=True) == [('done',)]


def test_deferred_job_is_not_reclaimed_while_the_cap_is_full(database, monkeypatch):
    import memory_jobs
    import user_memory
    user_id = 'u_hold'
    _sql(
        "INSERT INTO users (id, email, role, status) VALUES (%s, %s, 'user', 'active')",
        (user_id, 'hold@example.com'),
    )
    monkeypatch.setenv('BACKGROUND_JOBS_ENABLED', '1')
    monkeypatch.setenv('BG_GLOBAL_MEMORY_JOBS_PER_DAY', '1')
    calls = []
    monkeypatch.setattr(user_memory, 'extract_and_save_memory', lambda *_a, **_k: calls.append(1) or True)
    claimed = []
    real_claim = memory_jobs._claim_one

    def wrapped():
        row = real_claim()
        if row:
            claimed.append(row[0])
        return row

    monkeypatch.setattr(memory_jobs, '_claim_one', wrapped)
    memory_jobs.start_memory_worker()
    try:
        done_id = memory_jobs.enqueue_private_extraction(user_id, 'hi', 'yo', 'hold-char')
        _wait_until(lambda: _sql(
            'SELECT status FROM memory_jobs WHERE id = %s', (done_id,), fetch=True,
        ) == [('done',)])
        deferred_id = memory_jobs.enqueue_private_extraction(user_id, 'later', 'yo', 'hold-char')
        _wait_until(lambda: _sql(
            'SELECT status, available_at FROM memory_jobs WHERE id = %s', (deferred_id,), fetch=True,
        )[0][0] == 'pending' and _sql(
            'SELECT available_at FROM memory_jobs WHERE id = %s', (deferred_id,), fetch=True,
        )[0][0] is not None)
        available_at = _sql(
            'SELECT available_at FROM memory_jobs WHERE id = %s', (deferred_id,), fetch=True,
        )[0][0]
        assert _is_next_midnight(available_at)
        assert claimed.count(deferred_id) == 1
        extra = [
            memory_jobs.enqueue_private_extraction(user_id, f'more-{i}', 'yo', 'hold-char')
            for i in range(3)
        ]
        memory_jobs._WAKE.set()

        def extras_are_waiting():
            rows = _sql(
                'SELECT status, available_at FROM memory_jobs WHERE id = ANY(%s) ORDER BY id',
                (extra,),
                fetch=True,
            )
            return len(rows) == 3 and all(status == 'pending' and moment is not None for status, moment in rows)

        _wait_until(extras_are_waiting)
        time.sleep(0.4)
        assert claimed.count(deferred_id) == 1
        assert calls == [1]
    finally:
        _stop_memory_worker()


def test_send_code_logs_mail_failure_without_the_code(database, monkeypatch, caplog):
    import logging
    import mailer

    def boom(_email, code):
        raise RuntimeError('smtp down code=' + code)

    monkeypatch.setattr(mailer, 'send_login_code', boom)
    email = f'mail-{uuid.uuid4().hex[:8]}@example.com'
    with caplog.at_level(logging.ERROR):
        with TestClient(_app()) as client:
            response = client.post('/auth/send-code', json={'email': email})
    assert response.status_code == 200 and response.json() == {'ok': True}
    assert email in caplog.text
    assert 'RuntimeError' in caplog.text
    assert 'code=' not in caplog.text


def test_t7_background_budget(database, monkeypatch):
    from bg_budget import claim_bg_run
    import memory_jobs
    user_id = 'u_budget'
    _sql("INSERT INTO users (id, email, role, status) VALUES (%s, %s, 'user', 'active')",
         (user_id, 'budget@example.com'))
    monkeypatch.setenv('BACKGROUND_JOBS_ENABLED', '1')
    assert claim_bg_run(user_id, 'proactive', 'proactive:a:2026-12-04') is True
    assert claim_bg_run(user_id, 'proactive', 'proactive:a:2026-12-04') is False
    assert claim_bg_run(user_id, 'proactive', 'proactive:b:2026-12-04') is True
    assert claim_bg_run(user_id, 'proactive', 'proactive:c:2026-12-04') is True
    assert claim_bg_run(user_id, 'proactive', 'proactive:d:2026-12-04') is False
    monkeypatch.setenv('BG_GLOBAL_LLM_CALLS_PER_DAY', '3')
    assert claim_bg_run(user_id, 'memory_extract', 'memory_job:1', count_user_limit=False) is True

    _sql("INSERT INTO users (id, email, status) VALUES ('u_banned', 'banned@example.com', 'banned')")
    assert claim_bg_run('u_banned', 'diary', 'diary:c:2026-12-04') is False
    monkeypatch.setenv('BACKGROUND_JOBS_ENABLED', '0')
    assert claim_bg_run(user_id, 'diary', 'diary:c:2026-12-05') is False

    import diary_scheduler
    import diary_engine
    calls = []
    monkeypatch.setattr(diary_scheduler.random, 'random', lambda: 0)
    monkeypatch.setattr(diary_engine, 'generate_char_diary', lambda *_a, **_k: calls.append(1))
    _sql(
        '''INSERT INTO characters (id, name, core_prompt, owner_id, is_public)
           VALUES ('budget-char', '预算', 'x', %s, false)''',
        (user_id,),
    )
    _sql(
        '''INSERT INTO user_stats (user_id, first_chat_date, last_chat_date, total_days)
           VALUES (%s, '2026-12-04', '2026-12-04', 1)''',
        (user_id,),
    )
    diary_scheduler._maybe_write_diary('budget-char', user_id)
    assert calls == []
    assert 'u_banned' not in diary_scheduler._active_user_ids()

    _sql(
        '''INSERT INTO memory_jobs (kind, user_id, character_id, user_text, assistant_text, status)
           VALUES ('private', %s, 'budget-char', 'hi', 'yo', 'pending')''',
        (user_id,),
    )
    claimed = []

    def grab():
        claimed.append(memory_jobs._claim_one())

    threads = [threading.Thread(target=grab) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sum(item is not None for item in claimed) == 1


def _migrate():
    path = ROOT / 'backend' / 'scripts' / 'migrate_default_user.py'
    spec = importlib.util.spec_from_file_location('migrate_default_user', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _backup():
    folder = ROOT / 'deploy' / 'backups'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"gojo-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.dump"
    path.write_bytes(b'not-a-real-dump-but-non-empty')
    return path


def _bind_admin():
    _sql("INSERT INTO users (id, email, role) VALUES ('admin-1', 'admin@example.com', 'admin')")
    _sql("INSERT INTO admin_bootstrap (user_id) VALUES ('admin-1')")


def test_t8_migration(database):
    from db import close_pool
    module = _migrate()
    _bind_admin()
    _sql("INSERT INTO tasks (user_id, title) VALUES ('default', '旧待办')")
    _sql("INSERT INTO characters (id, name, core_prompt) VALUES ('old-char', '旧角色', 'persona')")
    backup = _backup()
    before = _sql("SELECT count(*) FROM tasks WHERE user_id = 'default'", fetch=True)
    close_pool()
    try:
        module.main([])
        assert _sql("SELECT count(*) FROM tasks WHERE user_id = 'default'", fetch=True) == before
        close_pool()
        module.main(['--apply'])
        assert _sql("SELECT count(*) FROM tasks WHERE user_id = 'default'", fetch=True) == [(0,)]
        assert _sql("SELECT user_id FROM tasks WHERE title = '旧待办'", fetch=True) == [('admin-1',)]
        assert _sql("SELECT owner_id, is_public FROM characters WHERE id = 'old-char'", fetch=True) == [('admin-1', False)]
        defaulted = _sql(
            '''SELECT count(*) FROM information_schema.columns
               WHERE table_schema = 'public' AND column_name = 'user_id' AND column_default IS NOT NULL''',
            fetch=True,
        )
        assert defaulted == [(0,)]
    finally:
        backup.unlink(missing_ok=True)


def test_t8_refuses_without_backup_or_with_other_connections(database):
    import psycopg2
    from db import close_pool
    module = _migrate()
    _bind_admin()
    close_pool()
    with pytest.raises(SystemExit) as no_backup:
        module.main([])
    assert no_backup.value.code == 2
    backup = _backup()
    extra = psycopg2.connect(database)
    close_pool()
    try:
        with pytest.raises(SystemExit) as busy:
            module.main(['--apply'])
        assert busy.value.code == 2
    finally:
        extra.close()
        backup.unlink(missing_ok=True)


def test_t8_unique_conflict_rolls_back(database):
    from db import close_pool
    module = _migrate()
    _bind_admin()
    _sql('CREATE TABLE mig_uq (id serial PRIMARY KEY, user_id text, title text, UNIQUE (user_id, title))')
    _sql("INSERT INTO mig_uq (user_id, title) VALUES ('default', 'same'), ('admin-1', 'same')")
    backup = _backup()
    close_pool()
    try:
        with pytest.raises(SystemExit) as conflict:
            module.main(['--apply'])
        assert conflict.value.code == 3
        assert _sql("SELECT user_id FROM mig_uq WHERE title = 'same' ORDER BY user_id", fetch=True) == [
            ('admin-1',), ('default',)
        ]
    finally:
        backup.unlink(missing_ok=True)
