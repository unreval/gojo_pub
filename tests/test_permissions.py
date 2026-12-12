"""权限矩阵：未登录、普通用户、管理员，三种身份的结果要和表格一致。"""
import importlib.util
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _rows():
    path = Path(__file__).resolve().parents[1] / 'scripts' / 'list_routes.py'
    spec = importlib.util.spec_from_file_location('list_routes', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ROWS


def _fill(path):
    values = {
        'character_id': 'c_missing',
        'mem_id': '1',
        'operation_id': '00000000-0000-0000-0000-000000000000',
        'diary_id': '1',
        'owner': 'user',
        'memory_id': '1',
        'task_id': '1',
        'account_id': '1',
        'record_id': '1',
        'course_id': '1',
        'session_id': '1',
        'exception_id': '1',
        'day_off_id': '1',
        'image_id': '1',
    }
    out = path
    for key, value in values.items():
        out = out.replace('{' + key + '}', value)
    assert '{' not in out, path
    return out


def _kind(label):
    if label.startswith('公开'):
        return 'public'
    if label == '登录':
        return 'user'
    if label == '管理员':
        return 'admin'
    if label.startswith('管理员或'):
        return 'either'
    raise AssertionError(label)


def _call(client, method, path, headers):
    kwargs = {'headers': headers}
    if method in ('POST', 'PUT', 'PATCH'):
        if path.endswith('/permanent-deletion'):
            kwargs['json'] = {
                'operation_id': str(uuid.uuid4()),
                'confirmed_character_id': 'c_missing',
                'confirm_all_users': True,
            }
        else:
            kwargs['json'] = {}
    return client.request(method, path, **kwargs)


def test_base_url_allowlist():
    from net_guard import UrlRejected, check_base_url, guarded_post
    check_base_url('https://api.deepseek.com/v1')
    for bad in (
        'http://api.deepseek.com',
        'https://evil.example',
        'https://user:pass@api.deepseek.com',
        '',
    ):
        with pytest.raises(UrlRejected):
            check_base_url(bad)

    class Resp:
        status_code = 302

        def close(self):
            pass

    class Sess:
        def post(self, url, **kwargs):
            assert kwargs['allow_redirects'] is False
            return Resp()

    with pytest.raises(RuntimeError):
        guarded_post(Sess(), 'https://api.deepseek.com/chat')
    import ai_client
    client = ai_client.anthropic_client('sk-test')
    assert client._client.follow_redirects is False
    with pytest.raises(UrlRejected):
        ai_client.anthropic_client('sk-test', 'https://evil.example')


def test_settings_mask_and_allowlist(database):
    import auth
    from route_settings import router
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    user = auth.register(auth.create_invite(1, 2, 't'), 'set_user', 'password12')
    password = auth.create_admin('set_admin')
    admin = auth.login('set_admin', password)
    hu = {'Authorization': 'Bearer ' + user['token']}
    ha = {'Authorization': 'Bearer ' + admin['token']}
    assert client.get('/settings').status_code == 401
    assert client.get('/settings', headers=hu).status_code == 403
    body = client.get('/settings', headers=ha)
    assert body.status_code == 200
    assert 'ANTHROPIC_KEY_CONFIGURED' in body.json()

    secret = 'sk-test-secret-value-1234'
    put = client.put('/settings', headers=ha, json={'ANTHROPIC_KEY': secret})
    assert put.status_code == 200 and 'ANTHROPIC_KEY' in put.json()['updated']
    masked = client.get('/settings', headers=ha).json()['ANTHROPIC_KEY']
    assert secret not in masked and '****' in masked
    again = client.put('/settings', headers=ha, json={'ANTHROPIC_KEY': masked})
    assert 'ANTHROPIC_KEY' not in (again.json()['updated'] or [])
    from db import get_conn
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT value FROM settings WHERE key='ANTHROPIC_KEY'")
            assert cur.fetchone()[0] == secret
    finally:
        conn.close()

    bad = client.put('/settings', headers=ha, json={
        'DEEPSEEK_BASE_URL': 'http://api.deepseek.com',
        'EMBED_BASE_URL': 'https://evil.example/v1',
    })
    assert 'DEEPSEEK_BASE_URL' in bad.json()['rejected']
    assert 'EMBED_BASE_URL' in bad.json()['rejected']
    userinfo = client.put('/settings', headers=ha, json={
        'DEEPSEEK_BASE_URL': 'https://user:pass@api.deepseek.com',
    })
    assert 'DEEPSEEK_BASE_URL' in userinfo.json()['rejected']
    ok = client.put('/settings', headers=ha, json={'DEEPSEEK_BASE_URL': 'https://api.deepseek.com/v1'})
    assert 'DEEPSEEK_BASE_URL' in ok.json()['updated']
    cleared = client.put('/settings', headers=ha, json={'DEEPSEEK_BASE_URL': ''})
    assert 'DEEPSEEK_BASE_URL' in cleared.json()['updated']
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT value FROM settings WHERE key='DEEPSEEK_BASE_URL'")
            assert cur.fetchone()[0] == ''
    finally:
        conn.close()
    import config
    config.clear_settings_cache()
    assert config.get_setting('DEEPSEEK_BASE_URL') == 'https://api.deepseek.com'


def test_admin_does_not_skip_ownership(database):
    import auth
    from route_character import router
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    user = auth.register(auth.create_invite(1, 2, 't'), 'own_user', 'password12')
    password = auth.create_admin('own_admin')
    admin = auth.login('own_admin', password)
    hu = {'Authorization': 'Bearer ' + user['token']}
    ha = {'Authorization': 'Bearer ' + admin['token']}
    created = client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=hu)
    assert created.status_code == 200
    cid = created.json()['id']
    assert client.get('/characters/' + cid, headers=ha).status_code == 404
    assert client.get('/characters/' + cid, headers=hu).status_code == 200


def test_admin_token_can_permanently_delete(database):
    import auth
    from route_character_deletion import router
    from db import get_conn
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    user = auth.register(auth.create_invite(1, 2, 't'), 'del_user', 'password12')
    password = auth.create_admin('del_admin')
    admin = auth.login('del_admin', password)
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO characters (id, name, core_prompt, owner_id) VALUES ('c_del','甲','p',%s)",
                (user['user']['id'],),
            )
    finally:
        conn.close()
    body = {
        'operation_id': str(uuid.uuid4()),
        'confirmed_character_id': 'c_del',
        'confirm_all_users': True,
    }
    denied = client.post(
        '/characters/c_del/permanent-deletion', json=body,
        headers={'Authorization': 'Bearer ' + user['token']},
    )
    assert denied.status_code == 403
    allowed = client.post(
        '/characters/c_del/permanent-deletion', json=body,
        headers={'Authorization': 'Bearer ' + admin['token']},
    )
    assert allowed.status_code == 200


def test_permission_matrix(database):
    import auth
    import gojo_server
    client = TestClient(gojo_server.app)
    user = auth.register(auth.create_invite(1, 2, 't'), 'matrix_user', 'password12')
    password = auth.create_admin('matrix_admin')
    admin = auth.login('matrix_admin', password)
    # 退出会吊销当前令牌。矩阵里用另一张令牌，避免把后面的请求一起登出。
    spare_user = auth.login('matrix_user', 'password12')
    spare_admin = auth.login('matrix_admin', password)
    hu = {'Authorization': 'Bearer ' + user['token']}
    ha = {'Authorization': 'Bearer ' + admin['token']}
    for method, path, _source, label, _check in _rows():
        filled = _fill(path)
        kind = _kind(label)
        if path == '/auth/logout':
            user_headers = {'Authorization': 'Bearer ' + spare_user['token']}
            admin_headers = {'Authorization': 'Bearer ' + spare_admin['token']}
        else:
            user_headers, admin_headers = hu, ha
        anon = _call(client, method, filled, {})
        as_user = _call(client, method, filled, user_headers)
        as_admin = _call(client, method, filled, admin_headers)
        if kind == 'public':
            if path != '/auth/login':
                assert anon.status_code != 401, (method, path, anon.status_code)
            assert as_user.status_code != 403, (method, path, as_user.status_code)
        elif kind == 'user':
            assert anon.status_code == 401, (method, path, anon.status_code)
            assert as_user.status_code not in (401, 403), (method, path, as_user.status_code)
            assert as_admin.status_code not in (401, 403), (method, path, as_admin.status_code)
        elif kind == 'admin':
            assert anon.status_code == 401, (method, path, anon.status_code)
            assert as_user.status_code == 403, (method, path, as_user.status_code)
            assert as_admin.status_code not in (401, 403), (method, path, as_admin.status_code)
        else:
            assert anon.status_code == 403, (method, path, anon.status_code)
            assert as_user.status_code == 403, (method, path, as_user.status_code)
            assert as_admin.status_code not in (401, 403, 503), (method, path, as_admin.status_code)
