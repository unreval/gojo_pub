"""看图按当前模型判断；图片存成文件，同步只给地址。"""
import base64
import io
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from PIL.TiffImagePlugin import IFDRational


PNG = (
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
)
REPLY = '{"emotion":"平静","messages":[{"jp":"今日はいい天気だね。","zh":"今天天气不错。"}]}'


def _user(name):
    import auth
    out = auth.register(auth.create_invite(1, 2, 't'), name, 'password12')
    return out['token'], out['user']['id']


def _settings(monkeypatch, values):
    import config

    def fake(key):
        return values.get(key, '')

    monkeypatch.setattr(config, 'get_setting', fake)


def _client():
    from route_character import router as character_router
    from route_config import router as config_router
    from route_image import router as image_router
    from route_chat import router as chat_router
    app = FastAPI()
    app.include_router(character_router)
    app.include_router(config_router)
    app.include_router(image_router)
    app.include_router(chat_router)
    return TestClient(app)


def test_oversized_image_is_rejected_before_the_model(database, monkeypatch):
    import route_image
    from PIL import Image

    def forbidden(*args, **kwargs):
        raise AssertionError('模型不该被调用')

    monkeypatch.setattr(Image, 'MAX_IMAGE_PIXELS', 1)
    monkeypatch.setattr(route_image, 'anthropic_create', forbidden)
    monkeypatch.setattr(route_image, '_get_claude_client', forbidden)
    monkeypatch.setattr(route_image, 'build_system_blocks', forbidden)
    _settings(monkeypatch, {'LLM_PROVIDER': 'claude', 'ANTHROPIC_KEY': 'sk-test'})
    client = _client()
    token, _uid = _user('too_big')
    headers = {'Authorization': 'Bearer ' + token}
    created = client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=headers)
    cid = created.json()['id']
    raw = io.BytesIO()
    Image.new('RGB', (8, 8), 'red').save(raw, format='PNG')
    rejected = client.post('/chat/image', json={
        'character_id': cid,
        'image_base64': base64.b64encode(raw.getvalue()).decode('ascii'),
        'media_type': 'image/png',
        'text': '太大',
    }, headers=headers)
    assert rejected.status_code == 400
    assert rejected.json() == {'error': '图片尺寸太大'}


def test_normalize_strips_exif_and_shrinks(database):
    from image_store import normalize_image
    img = Image.new('RGB', (3000, 20), (255, 0, 0))
    exif = img.getexif()
    exif[270] = 'SECRET-GPS-35N-139E'
    gps = exif.get_ifd(0x8825)
    gps[1] = 'N'
    gps[2] = (IFDRational(35, 1), IFDRational(0, 1), IFDRational(0, 1))
    gps[3] = 'E'
    gps[4] = (IFDRational(139, 1), IFDRational(0, 1), IFDRational(0, 1))
    raw = io.BytesIO()
    img.save(raw, format='JPEG', exif=exif, quality=95)
    assert 0x8825 in Image.open(io.BytesIO(raw.getvalue())).getexif()
    blob, media = normalize_image(raw.getvalue())
    assert media == 'image/jpeg'
    assert b'SECRET-GPS-35N-139E' not in blob
    again = Image.open(io.BytesIO(blob))
    assert 270 not in again.getexif()
    assert 0x8825 not in again.getexif()
    assert max(again.size) <= 2048

    gif = io.BytesIO()
    Image.new('RGB', (2, 2), 'blue').save(gif, format='GIF')
    try:
        normalize_image(gif.getvalue())
    except ValueError:
        pass
    else:
        raise AssertionError('gif 不该被接受')


def test_openrouter_sends_image_url_and_blind_model_is_not_called(database, monkeypatch):
    import capabilities
    posted = []

    class Models:
        status_code = 200

        def json(self):
            return {'data': [
                {'id': 'test/sees', 'architecture': {'input_modalities': ['text', 'image']}},
                {'id': 'test/blind', 'architecture': {'input_modalities': ['text']}},
            ]}

        def close(self):
            pass

    class Completion:
        status_code = 200
        text = json.dumps({'choices': [{
            'message': {'content': REPLY},
            'finish_reason': 'stop',
        }]})
        headers = {'content-type': 'application/json'}

        def close(self):
            pass

    def fake_get(session, url, **kwargs):
        assert 'openrouter.ai' in url
        assert kwargs['headers']['Authorization'] == 'Bearer sk-or-test'
        return Models()

    def fake_post(session, url, **kwargs):
        posted.append(kwargs['json'])
        return Completion()

    def forbidden(*args, **kwargs):
        raise AssertionError('不该走 Anthropic')

    capabilities.clear_vision_cache()
    monkeypatch.setattr('net_guard.guarded_get', fake_get)
    monkeypatch.setattr('ai_client.guarded_post', fake_post)
    monkeypatch.setattr('route_image.anthropic_create', forbidden)
    monkeypatch.setattr('route_image.enqueue_private_extraction', lambda *a, **k: None)
    monkeypatch.setattr('route_chat._attach_audio', lambda *a, **k: None)
    base = {
        'LLM_PROVIDER': 'deepseek',
        'DEEPSEEK_BASE_URL': 'https://openrouter.ai/api/v1',
        'DEEPSEEK_KEY': 'sk-or-test',
        'DEEPSEEK_MODEL': 'test/sees',
        'ANTHROPIC_KEY': '',
        'FISH_KEY': '',
    }
    _settings(monkeypatch, base)
    client = _client()
    token, _uid = _user('see_a')
    other, _other = _user('see_b')
    headers = {'Authorization': 'Bearer ' + token}
    created = client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=headers)
    assert created.status_code == 200
    cid = created.json()['id']

    config_body = client.get('/app/config', headers=headers)
    assert config_body.json()['vision'] is True
    assert 'sk-or-test' not in config_body.text
    assert 'openrouter' not in config_body.text

    sent = client.post('/chat/image', json={
        'character_id': cid, 'image_base64': PNG, 'media_type': 'image/png', 'text': '看这张',
    }, headers=headers)
    assert sent.status_code == 200, sent.text
    assert posted, '能看图的模型应该被调用'
    blob = json.dumps(posted[0])
    assert '"type": "image_url"' in blob or '"type":"image_url"' in blob
    assert 'data:image/png;base64,' in blob

    page = client.get('/chat/messages', params={'character_id': cid}, headers=headers)
    images = [item for item in page.json()['messages'] if item.get('image_url')]
    assert len(images) == 1
    assert images[0]['zh'] == '看这张'
    assert PNG not in page.text
    image_url = images[0]['image_url']
    own = client.get(image_url, headers=headers)
    assert own.status_code == 200
    assert own.headers['content-type'].startswith('image/png')
    assert own.content.startswith(b'\x89PNG')
    stolen = client.get(image_url, headers={'Authorization': 'Bearer ' + other})
    assert stolen.status_code == 404
    assert own.content not in stolen.content

    before = len(posted)
    _settings(monkeypatch, {**base, 'DEEPSEEK_MODEL': 'test/blind'})
    blind = client.get('/app/config', headers=headers)
    assert blind.json()['vision'] is False
    rejected = client.post('/chat/image', json={
        'character_id': cid, 'image_base64': PNG, 'text': '再看一张',
    }, headers=headers)
    assert rejected.status_code == 400
    assert rejected.json() == {'error': '当前模型不支持看图'}
    assert len(posted) == before
    capabilities.clear_vision_cache()
