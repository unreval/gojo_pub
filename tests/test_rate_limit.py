"""限流、文档页、客户端 IP、图片大小。密码哈希和模型调用都被挡住，不会真的跑。"""
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient


def _auth_app():
    from route_auth import router
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def _chat_app():
    from route_character import router as character_router
    from route_chat import router as chat_router
    from route_image import router as image_router
    app = FastAPI()
    app.include_router(character_router)
    app.include_router(chat_router)
    app.include_router(image_router)
    return TestClient(app)


def _user(name):
    import auth
    code = auth.create_invite(1, 2, 'rate')
    out = auth.register(code, name, 'password12')
    return out['token'], out['user']['id']


def _character(client, token):
    res = client.post('/characters', json={
        'name': '限流角色', 'core_prompt': '安静',
    }, headers={'Authorization': 'Bearer ' + token})
    assert res.status_code == 200, res.text
    return res.json()['id']


def _quiet_chat(monkeypatch):
    import diary_engine
    import route_chat
    monkeypatch.setattr(route_chat, '_fire_relationship_update', lambda *a, **k: None)
    monkeypatch.setattr(diary_engine, 'maybe_write_diary_on_event', lambda *a, **k: None)


def test_login_ip_bucket_stops_before_password(monkeypatch):
    import auth
    import rate_limit
    rate_limit.reset()
    monkeypatch.setattr('route_auth.client_ip', lambda request: '203.0.113.10')
    calls = []

    def fake_login(username, password, device=None):
        calls.append(username)
        raise auth.AuthError(401, '用户名或密码错误')

    monkeypatch.setattr(auth, 'login', fake_login)
    client = _auth_app()
    body = {'password': 'password12'}
    for i in range(10):
        res = client.post('/auth/login', json={'username': f'ip{i}', **body})
        assert res.status_code == 401
    blocked = client.post('/auth/login', json={'username': 'ip_new', **body})
    assert blocked.status_code == 429
    assert int(blocked.headers['retry-after']) >= 1
    assert len(calls) == 10
    monkeypatch.setattr('route_auth.client_ip', lambda request: '203.0.113.11')
    again = client.post('/auth/login', json={'username': 'ip_new', **body})
    assert again.status_code == 401
    assert len(calls) == 11


def test_login_username_bucket(monkeypatch):
    import auth
    import rate_limit
    rate_limit.reset()
    seq = {'n': 0}

    def next_ip(request):
        seq['n'] += 1
        return f'198.51.100.{seq["n"]}'

    monkeypatch.setattr('route_auth.client_ip', next_ip)
    calls = []

    def fake_login(username, password, device=None):
        calls.append(1)
        raise auth.AuthError(401, '用户名或密码错误')

    monkeypatch.setattr(auth, 'login', fake_login)
    client = _auth_app()
    body = {'username': 'same_person', 'password': 'password12'}
    for _ in range(10):
        assert client.post('/auth/login', json=body).status_code == 401
    blocked = client.post('/auth/login', json=body)
    assert blocked.status_code == 429
    assert int(blocked.headers['retry-after']) >= 1
    assert len(calls) == 10


def test_register_ip_bucket_stops_before_register(monkeypatch):
    import auth
    import rate_limit
    rate_limit.reset()
    monkeypatch.setattr('route_auth.client_ip', lambda request: '203.0.113.20')
    calls = []

    def fake_register(*args, **kwargs):
        calls.append(1)
        return {'token': 't', 'user': {'id': 'u', 'username': 'a', 'is_admin': False}}

    monkeypatch.setattr(auth, 'register', fake_register)
    client = _auth_app()
    body = {'invite_code': 'x', 'username': 'someone', 'password': 'password12'}
    for _ in range(5):
        assert client.post('/auth/register', json=body).status_code == 200
    blocked = client.post('/auth/register', json=body)
    assert blocked.status_code == 429
    assert int(blocked.headers['retry-after']) >= 1
    assert len(calls) == 5


def test_password_bucket(database, monkeypatch):
    import auth
    import rate_limit
    rate_limit.reset()
    token, uid = _user('pw_limit')
    calls = []

    def fake_change(*args, **kwargs):
        calls.append(1)
        return None

    monkeypatch.setattr(auth, 'change_password', fake_change)
    client = _auth_app()
    headers = {'Authorization': 'Bearer ' + token}
    body = {'old_password': 'password12', 'new_password': 'password123'}
    for _ in range(5):
        assert client.post('/auth/password', json=body, headers=headers).status_code == 200
    blocked = client.post('/auth/password', json=body, headers=headers)
    assert blocked.status_code == 429
    assert int(blocked.headers['retry-after']) >= 1
    assert len(calls) == 5
    assert uid


def test_chat_bucket_is_shared_and_miss_does_not_count(database, monkeypatch):
    import rate_limit
    import route_chat
    import route_image
    rate_limit.reset()
    _quiet_chat(monkeypatch)
    generated = []

    def fake_reply(ctx, attempts=3):
        generated.append(1)
        return {'emotion': '平静', 'messages': [{'jp': 'うん', 'zh': '嗯'}]}

    def forbidden(*args, **kwargs):
        raise AssertionError('模型不该被调用')

    monkeypatch.setattr(route_chat, '_generate_reply', fake_reply)
    monkeypatch.setattr(route_chat, '_create_json', forbidden)
    monkeypatch.setattr(route_chat, '_stream_turn', forbidden)
    monkeypatch.setattr(route_image, 'anthropic_create', forbidden)
    monkeypatch.setattr(route_image, 'build_system_blocks', forbidden)

    token, _uid = _user('chat_lim')
    client = _chat_app()
    headers = {'Authorization': 'Bearer ' + token}
    cid = _character(client, token)
    for _ in range(4):
        missed = client.post('/chat/text', json={
            'character_id': 'c_missing', 'text': 'hi', 'tts': False,
        }, headers=headers)
        assert missed.status_code == 404
    for _ in range(12):
        ok = client.post('/chat/text', json={
            'character_id': cid, 'text': 'hi', 'tts': False,
        }, headers=headers)
        assert ok.status_code == 200, ok.text
    assert len(generated) == 12
    for path, payload in (
        ('/chat/text', {'character_id': cid, 'text': 'hi', 'tts': False}),
        ('/chat/image', {'character_id': cid, 'image_base64': 'abcd', 'text': 'hi'}),
        ('/chat/stream', {'character_id': cid, 'text': 'hi'}),
        ('/chat/proactive', {'character_id': cid, 'task_title': '喝水'}),
    ):
        blocked = client.post(path, json=payload, headers=headers)
        assert blocked.status_code == 429, path
        assert int(blocked.headers['retry-after']) >= 1
    assert len(generated) == 12


def test_stream_slot_and_release(database, monkeypatch):
    import rate_limit
    import route_chat
    rate_limit.reset()
    _quiet_chat(monkeypatch)
    token, uid = _user('stream_lim')
    client = _chat_app()
    headers = {'Authorization': 'Bearer ' + token}
    cid = _character(client, token)
    body = {'character_id': cid, 'text': 'hi', 'tts': False}
    assert rate_limit.acquire_stream(uid) is None
    assert rate_limit.acquire_stream(uid) is None
    blocked = client.post('/chat/stream', json=body, headers=headers)
    assert blocked.status_code == 429
    assert blocked.headers['retry-after'] == '1'

    def boom(payload, emit):
        raise RuntimeError('boom')

    monkeypatch.setattr(route_chat, '_stream_turn', boom)
    rate_limit.release_stream(uid)
    res = client.post('/chat/stream', json=body, headers=headers)
    assert res.status_code == 200
    assert 'error' in res.text
    for _ in range(50):
        if rate_limit._STREAMS.get(uid, 0) == 1:
            break
        time.sleep(0.01)
    assert rate_limit._STREAMS.get(uid, 0) == 1
    rate_limit.release_stream(uid)
    assert rate_limit._STREAMS.get(uid, 0) == 0


def test_image_too_large_is_413(database, monkeypatch):
    import rate_limit
    import route_image
    rate_limit.reset()
    monkeypatch.setattr(route_image, 'anthropic_create', lambda *a, **k: (_ for _ in ()).throw(AssertionError('model')))
    token, _uid = _user('img_lim')
    client = _chat_app()
    headers = {'Authorization': 'Bearer ' + token}
    cid = _character(client, token)
    res = client.post('/chat/image', json={
        'character_id': cid, 'image_base64': 'a' * 6_000_001,
    }, headers=headers)
    assert res.status_code == 413
    import route_chat
    _quiet_chat(monkeypatch)
    monkeypatch.setattr(route_chat, '_generate_reply', lambda ctx, attempts=3: {
        'emotion': '平静', 'messages': [{'jp': 'うん', 'zh': '嗯'}],
    })
    ok = client.post('/chat/text', json={
        'character_id': cid, 'text': 'hi', 'tts': False,
    }, headers=headers)
    assert ok.status_code == 200, ok.text


def test_images_array_over_cap_is_413(database, monkeypatch):
    import route_image
    monkeypatch.setattr(route_image, 'anthropic_create', lambda *a, **k: (_ for _ in ()).throw(AssertionError('model')))
    token, _uid = _user('img_many')
    client = _chat_app()
    headers = {'Authorization': 'Bearer ' + token}
    cid = _character(client, token)
    one = client.post('/chat/image', json={
        'character_id': cid,
        'images': [{'data': 'a' * 6_000_001}],
    }, headers=headers)
    assert one.status_code == 413
    both = client.post('/chat/image', json={
        'character_id': cid,
        'images': [{'data': 'a' * 3_000_001}, {'data': 'b' * 3_000_001}],
    }, headers=headers)
    assert both.status_code == 413


def test_tts_bucket(database, monkeypatch):
    import config
    import rate_limit
    import route_tts
    from route_tts import router
    rate_limit.reset()
    calls = []
    monkeypatch.setattr(config, 'get_setting', lambda key, default='': {
        'FISH_KEY': 'sk-test', 'FISH_VOICE_ID': 'voice',
    }.get(key, default))
    monkeypatch.setattr(route_tts, 'tts_to_b64', lambda *a, **k: calls.append(1) or 'QQ==')
    token, _uid = _user('tts_lim')
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    headers = {'Authorization': 'Bearer ' + token}
    cid = _character(_chat_app(), token)
    body = {'character_id': cid, 'text': 'こんにちは'}
    for _ in range(30):
        res = client.post('/tts/resynth', json=body, headers=headers)
        assert res.status_code == 200, res.text
    blocked = client.post('/tts/resynth', json=body, headers=headers)
    assert blocked.status_code == 429
    assert int(blocked.headers['retry-after']) >= 1
    assert len(calls) == 30


def test_admin_trigger_bucket(database, monkeypatch):
    import auth
    import diary_scheduler
    import rate_limit
    from route_diary import router
    rate_limit.reset()
    calls = []
    monkeypatch.setattr(diary_scheduler, 'catch_up', lambda *a, **k: calls.append(1) or {'wrote': False})
    password = auth.create_admin('adm_rate')
    token = auth.login('adm_rate', password)['token']
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    headers = {'Authorization': 'Bearer ' + token}
    for _ in range(5):
        res = client.post('/diary/catch_up', json={'character_id': ''}, headers=headers)
        assert res.status_code == 200, res.text
    blocked = client.post('/diary/catch_up', json={'character_id': ''}, headers=headers)
    assert blocked.status_code == 429
    assert int(blocked.headers['retry-after']) >= 1
    assert len(calls) == 5


def test_long_window_refills_gradually_and_survives_sweep(monkeypatch):
    import rate_limit
    now = {'t': 1_000_000.0}
    monkeypatch.setattr(rate_limit, '_now', lambda: now['t'])
    rate_limit.reset()

    def spend():
        for _ in range(5):
            assert rate_limit.hit(rate_limit.REGISTER_IP, '203.0.113.9')[0] is True
        assert rate_limit.hit(rate_limit.REGISTER_IP, '203.0.113.9')[0] is False

    spend()
    now['t'] += 600
    assert rate_limit.hit(rate_limit.REGISTER_IP, '203.0.113.9')[0] is False

    rate_limit.reset()
    now['t'] = 2_000_000.0
    spend()
    now['t'] += 12 * 60
    assert rate_limit.hit(rate_limit.REGISTER_IP, '203.0.113.9')[0] is True
    assert rate_limit.hit(rate_limit.REGISTER_IP, '203.0.113.9')[0] is False

    rate_limit.reset()
    now['t'] = 3_000_000.0
    spend()
    now['t'] += 24 * 60
    assert rate_limit.hit(rate_limit.REGISTER_IP, '203.0.113.9')[0] is True
    assert rate_limit.hit(rate_limit.REGISTER_IP, '203.0.113.9')[0] is True
    assert rate_limit.hit(rate_limit.REGISTER_IP, '203.0.113.9')[0] is False


def test_client_ip_trusts_only_caddy(monkeypatch):
    from client_ip import DEFAULT_CIDRS, client_ip
    monkeypatch.delenv('TRUSTED_PROXY_CIDRS', raising=False)
    assert DEFAULT_CIDRS == '172.30.0.2/32'

    class Client:
        def __init__(self, host):
            self.host = host

    class Req:
        def __init__(self, host, forwarded=None):
            self.client = Client(host)
            self.headers = {'x-forwarded-for': forwarded} if forwarded else {}

    assert client_ip(Req('172.30.0.2', '203.0.113.8')) == '203.0.113.8'
    assert client_ip(Req('172.30.0.5', '203.0.113.8')) == '172.30.0.5'
    assert client_ip(Req('10.1.2.3', '203.0.113.9')) == '10.1.2.3'
    assert client_ip(Req('8.8.8.8', '1.2.3.4')) == '8.8.8.8'
    assert client_ip(Req('testclient', '1.2.3.4')) == 'testclient'


def test_compose_publishes_only_caddy():
    import re
    root = Path(__file__).resolve().parents[1]
    compose = (root / 'deploy' / 'docker-compose.yml').read_text(encoding='utf-8')
    dockerfile = (root / 'Dockerfile').read_text(encoding='utf-8')
    caddy = (root / 'deploy' / 'Caddyfile').read_text(encoding='utf-8')
    assert '172.30.0.0/24' in compose
    assert '172.30.0.2' in compose
    published = re.findall(r'-\s*"(\d+):(\d+)"', compose)
    assert published == [('80', '80'), ('443', '443')]
    assert '--no-proxy-headers' in dockerfile and '--workers", "1"' in dockerfile
    assert 'header_up X-Forwarded-For {remote_host}' in caddy


def test_docs_off_and_cors(database, monkeypatch):
    import os
    import config
    monkeypatch.setattr(config, 'RUN_BACKGROUND_JOBS', '0')
    from gojo_server import app
    assert os.environ.get('ENABLE_DOCS') != '1'
    cors = next(m for m in app.user_middleware if m.cls.__name__ == 'CORSMiddleware')
    origins = cors.kwargs['allow_origins']
    assert origins and '*' not in origins
    with TestClient(app) as client:
        for path in ('/docs', '/redoc', '/openapi.json'):
            assert client.get(path).status_code == 404
        allowed = client.get('/health', headers={'Origin': origins[0]})
        assert allowed.headers['access-control-allow-origin'] == origins[0]
        blocked = client.get('/health', headers={'Origin': 'https://evil.example'})
        assert blocked.headers.get('access-control-allow-origin') != 'https://evil.example'
        assert blocked.headers.get('access-control-allow-origin') != '*'


def test_caddy_body_limit():
    text = (Path(__file__).resolve().parents[1] / 'deploy' / 'Caddyfile').read_text(encoding='utf-8')
    assert 'max_size 8MB' in text
