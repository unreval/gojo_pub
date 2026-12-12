"""超长文本不能打到 Fish。"""
import base64

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_tts_to_b64_stops_before_fish_and_retries(monkeypatch, capsys):
    import tts
    calls = []
    monkeypatch.setattr(tts, 'fish_tts', lambda *a, **k: calls.append(a[0]) or b'x')
    secret = 'あ' * 301
    assert tts.tts_to_b64(secret, '平静', 'voice') == ''
    assert calls == []
    logged = capsys.readouterr().out
    assert secret not in logged
    assert '未调用 Fish' in logged
    assert tts.tts_to_b64('あ' * 300, '平静', 'voice') == base64.b64encode(b'x').decode()
    assert calls == ['あ' * 300]


def test_resynth_long_text_is_413(database, monkeypatch):
    import auth
    import route_tts
    from route_tts import router
    calls = []
    monkeypatch.setattr(route_tts, 'tts_to_b64', lambda *a, **k: calls.append(1) or 'QQ==')
    token = auth.register(auth.create_invite(1, 2, 'tts'), 'tts_len', 'password12')['token']
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    res = client.post(
        '/tts/resynth',
        json={'character_id': 'none', 'text': 'あ' * 301},
        headers={'Authorization': 'Bearer ' + token},
    )
    assert res.status_code == 413
    assert calls == []
