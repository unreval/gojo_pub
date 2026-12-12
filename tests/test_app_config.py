"""GET /app/config 只报能力开关；不能看图时 /chat/image 在调用模型前拒绝。"""
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _user(name):
    import auth
    out = auth.register(auth.create_invite(1, 2, 't'), name, 'password12')
    return out['token'], out['user']['id']


def _settings(monkeypatch, values):
    import config

    def fake(key):
        return values.get(key, '')

    monkeypatch.setattr(config, 'get_setting', fake)


def test_app_config_is_login_only_and_has_no_secrets(database, monkeypatch):
    from route_config import router
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.get('/app/config').status_code == 401

    _settings(monkeypatch, {
        'LLM_PROVIDER': 'claude',
        'ANTHROPIC_KEY': 'sk-test-anthropic-secret',
        'FISH_KEY': 'sk-test-fish-secret',
        'DEEPSEEK_BASE_URL': 'https://api.deepseek.com',
    })
    token, _uid = _user('cfg_on')
    headers = {'Authorization': 'Bearer ' + token}
    body = client.get('/app/config', headers=headers)
    assert body.status_code == 200
    assert body.json() == {'vision': True, 'tts': True}
    text = body.text
    assert 'sk-test-anthropic-secret' not in text
    assert 'sk-test-fish-secret' not in text
    assert 'http' not in text
    assert 'claude' not in text

    def official_must_not_list_models(*args, **kwargs):
        raise AssertionError('官方接口不该查模型列表')

    monkeypatch.setattr('net_guard.guarded_get', official_must_not_list_models)
    _settings(monkeypatch, {
        'LLM_PROVIDER': 'deepseek',
        'ANTHROPIC_KEY': 'sk-test-anthropic-secret',
        'FISH_KEY': '   ',
        'DEEPSEEK_BASE_URL': 'https://api.deepseek.com',
        'DEEPSEEK_KEY': 'sk-deepseek-secret',
        'DEEPSEEK_MODEL': 'deepseek-chat',
    })
    off = client.get('/app/config', headers=headers)
    assert off.json() == {'vision': False, 'tts': False}
    assert 'sk-deepseek-secret' not in off.text
    assert 'http' not in off.text

    _settings(monkeypatch, {
        'LLM_PROVIDER': 'claude',
        'ANTHROPIC_KEY': '',
        'FISH_KEY': 'sk-test-fish-secret',
    })
    no_key = client.get('/app/config', headers=headers)
    assert no_key.json() == {'vision': False, 'tts': True}


def test_image_rejected_before_model_when_vision_off(database, monkeypatch):
    import route_image
    from route_character import router as character_router
    from route_image import router as image_router
    called = []

    def forbidden(*args, **kwargs):
        called.append('model')
        raise AssertionError('模型不该被调用')

    monkeypatch.setattr(route_image, 'anthropic_create', forbidden)
    monkeypatch.setattr(route_image, '_get_claude_client', forbidden)
    monkeypatch.setattr(route_image, 'build_system_blocks', forbidden)

    app = FastAPI()
    app.include_router(character_router)
    app.include_router(image_router)
    client = TestClient(app)
    token, _uid = _user('img_off')
    headers = {'Authorization': 'Bearer ' + token}
    created = client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=headers)
    assert created.status_code == 200
    cid = created.json()['id']
    payload = {'character_id': cid, 'image_base64': 'abcd', 'text': '看这个'}

    _settings(monkeypatch, {'LLM_PROVIDER': 'claude', 'ANTHROPIC_KEY': ''})
    missing_key = client.post('/chat/image', json=payload, headers=headers)
    assert missing_key.status_code == 400
    assert missing_key.json() == {'error': '当前模型不支持看图'}

    monkeypatch.setattr('net_guard.guarded_get', forbidden)
    _settings(monkeypatch, {
        'LLM_PROVIDER': 'deepseek',
        'ANTHROPIC_KEY': 'sk-test-anthropic-secret',
        'DEEPSEEK_BASE_URL': 'https://api.deepseek.com',
        'DEEPSEEK_KEY': 'sk-deepseek-secret',
        'DEEPSEEK_MODEL': 'deepseek-chat',
    })
    other_model = client.post('/chat/image', json=payload, headers=headers)
    assert other_model.status_code == 400
    assert other_model.json() == {'error': '当前模型不支持看图'}
    assert called == []


def _models(items):
    class Response:
        status_code = 200

        def json(self):
            return {'data': items}

        def close(self):
            pass

    return Response()


def test_openrouter_vision_is_cached_and_failure_is_not(database, monkeypatch):
    import capabilities
    from route_config import router
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    token, _uid = _user('cfg_or')
    headers = {'Authorization': 'Bearer ' + token}
    calls = {'n': 0, 'fail': True}

    def fake_get(session, url, **kwargs):
        calls['n'] += 1
        assert url == 'https://openrouter.ai/api/v1/models'
        assert kwargs['headers']['Authorization'] == 'Bearer sk-or-test'
        if calls['fail']:
            raise RuntimeError('模型列表暂时失败')
        return _models([
            {'id': 'test/sees', 'architecture': {'input_modalities': ['text', 'image']}},
        ])

    capabilities.clear_vision_cache()
    monkeypatch.setattr('net_guard.guarded_get', fake_get)
    _settings(monkeypatch, {
        'LLM_PROVIDER': 'deepseek',
        'DEEPSEEK_BASE_URL': 'https://openrouter.ai/api/v1',
        'DEEPSEEK_KEY': 'sk-or-test',
        'DEEPSEEK_MODEL': 'test/sees',
    })
    failed = client.get('/app/config', headers=headers)
    assert failed.json()['vision'] is False
    assert 'sk-or-test' not in failed.text
    assert 'openrouter' not in failed.text
    calls['fail'] = False
    recovered = client.get('/app/config', headers=headers)
    assert recovered.json()['vision'] is True
    again = client.get('/app/config', headers=headers)
    assert again.json()['vision'] is True
    assert calls['n'] == 2
    capabilities.clear_vision_cache()
