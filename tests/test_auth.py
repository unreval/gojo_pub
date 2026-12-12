"""账号、邀请码和令牌语义。"""
import threading

from fastapi import FastAPI
from fastapi.testclient import TestClient


def _app():
    import auth
    from route_auth import router
    auth.init_auth_tables()
    app = FastAPI()
    app.include_router(router)
    return app


def _invite(uses=1, days=2):
    import auth
    return auth.create_invite(uses, days, 'test')


def _reg(client, code, username, password='password12'):
    return client.post('/auth/register', json={
        'invite_code': code, 'username': username, 'password': password,
    })


def test_invite_race_only_one_succeeds(database):
    import auth
    auth.init_auth_tables()
    code = _invite(uses=1)
    barrier = threading.Barrier(2)
    results = []

    def go(name):
        barrier.wait(timeout=10)
        try:
            auth.register(code, name, 'password12')
            results.append(201)
        except auth.AuthError as exc:
            results.append(exc.status)

    threads = [threading.Thread(target=go, args=(name,)) for name in ('race_a', 'race_b')]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert sorted(results) == [201, 400]


def test_register_duplicate_username_is_409(database):
    client = TestClient(_app())
    code1, code2 = _invite(), _invite()
    assert _reg(client, code1, 'same_name').status_code == 200
    res = _reg(client, code2, 'Same_Name')
    assert res.status_code == 409
    assert res.json()['error'] == '用户名已存在'


def test_login_failure_is_401_for_unknown_and_wrong_password(database, monkeypatch):
    import auth
    client = TestClient(_app())
    code = _invite()
    assert _reg(client, code, 'known_user').status_code == 200
    calls = []
    real = auth._scrypt

    def wrapped(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(auth, '_scrypt', wrapped)
    missing = client.post('/auth/login', json={'username': 'no_such_user', 'password': 'password12'})
    wrong = client.post('/auth/login', json={'username': 'known_user', 'password': 'wrong-pass'})
    assert missing.status_code == 401 and wrong.status_code == 401
    assert missing.json() == wrong.json() == {'error': auth.LOGIN_FAIL}
    assert len(calls) == 2


def test_token_semantics(database):
    import auth
    client = TestClient(_app())
    reg = _reg(client, _invite(uses=2), 'token_user')
    assert reg.status_code == 200
    body = reg.json()
    assert body['user']['username'] == 'token_user'
    assert body['user']['is_admin'] is False
    token = body['token']
    me = client.get('/auth/me', headers={'Authorization': f'Bearer {token}'})
    assert me.status_code == 200
    assert me.json()['id'].startswith('u_')

    other = client.post('/auth/login', json={'username': 'token_user', 'password': 'password12'})
    other_token = other.json()['token']
    assert other.status_code == 200
    assert auth.session_count(body['user']['id']) == 2

    changed = client.post('/auth/password', json={
        'old_password': 'password12', 'new_password': 'new-password',
    }, headers={'Authorization': f'Bearer {token}'})
    assert changed.status_code == 200
    assert client.get('/auth/me', headers={'Authorization': f'Bearer {token}'}).status_code == 200
    assert client.get('/auth/me', headers={'Authorization': f'Bearer {other_token}'}).status_code == 401

    third = client.post('/auth/login', json={'username': 'token_user', 'password': 'new-password'})
    third_token = third.json()['token']
    auth.reset_password('token_user')
    assert client.get('/auth/me', headers={'Authorization': f'Bearer {token}'}).status_code == 401
    assert client.get('/auth/me', headers={'Authorization': f'Bearer {third_token}'}).status_code == 401
    assert auth.session_count(body['user']['id']) == 0

    # 重置后的随机密码只打印给管理员。这里换成已知哈希，才能接着测禁用和启用。
    conn_password = 'reset-pass-1'
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                'UPDATE users SET password_hash = %s WHERE id = %s',
                (auth.hash_password(conn_password), body['user']['id']),
            )
    finally:
        conn.close()
    again = client.post('/auth/login', json={'username': 'token_user', 'password': conn_password})
    live = again.json()['token']
    auth.set_disabled('token_user', True)
    assert client.get('/auth/me', headers={'Authorization': f'Bearer {live}'}).status_code == 401
    refused = client.post('/auth/login', json={'username': 'token_user', 'password': conn_password})
    assert refused.status_code == 401
    auth.set_disabled('token_user', False)
    assert client.get('/auth/me', headers={'Authorization': f'Bearer {live}'}).status_code == 401
    restored = client.post('/auth/login', json={'username': 'token_user', 'password': conn_password})
    assert restored.status_code == 200
    kept = restored.json()['token']

    client.post('/auth/logout', headers={'Authorization': f'Bearer {kept}'})
    assert client.get('/auth/me', headers={'Authorization': f'Bearer {kept}'}).status_code == 401

    fresh = client.post('/auth/login', json={'username': 'token_user', 'password': conn_password}).json()['token']
    auth.expire_session(fresh)
    assert client.get('/auth/me', headers={'Authorization': f'Bearer {fresh}'}).status_code == 401


def test_last_used_does_not_extend_expiry(database):
    import auth
    from db import get_conn
    client = TestClient(_app())
    token = _reg(client, _invite(), 'expiry_user').json()['token']
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''UPDATE auth_sessions
                   SET last_used_at = now() - interval '2 hours'
                   WHERE token_hash = %s
                   RETURNING expires_at''',
                (auth.hash_token(token),),
            )
            expires_at = cur.fetchone()[0]
    finally:
        conn.close()
    assert client.get('/auth/me', headers={'Authorization': f'Bearer {token}'}).status_code == 200
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT expires_at, last_used_at FROM auth_sessions WHERE token_hash = %s',
                (auth.hash_token(token),),
            )
            new_expires, last_used = cur.fetchone()
    finally:
        conn.close()
    assert new_expires == expires_at
    assert (expires_at - last_used).total_seconds() > 20 * 24 * 3600


def test_old_scrypt_params_are_rehashed(database):
    import auth
    from db import get_conn
    client = TestClient(_app())
    reg = _reg(client, _invite(), 'rehash_user').json()
    old = auth.hash_password('password12', n=1024, r=8, p=1)
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute('UPDATE users SET password_hash = %s WHERE id = %s', (old, reg['user']['id']))
    finally:
        conn.close()
    assert client.post('/auth/login', json={
        'username': 'rehash_user', 'password': 'password12',
    }).status_code == 200
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT password_hash FROM users WHERE id = %s', (reg['user']['id'],))
            stored = cur.fetchone()[0]
    finally:
        conn.close()
    assert stored.startswith('scrypt$n=16384,r=8,p=5$')


def test_health_is_public_and_minimal(database, monkeypatch):
    import config
    monkeypatch.setattr(config, 'RUN_BACKGROUND_JOBS', '0')
    from gojo_server import app
    with TestClient(app) as client:
        assert client.get('/health').json() == {'ok': True}
