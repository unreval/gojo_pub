"""角色必须有主人。"""
import psycopg2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _rows(query, params=()):
    from db import get_conn
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchall()
    finally:
        conn.close()


def test_init_creates_no_ownerless_character(database):
    assert _rows('SELECT count(*) FROM characters') == [(0,)]
    assert _rows('SELECT count(*) FROM characters WHERE owner_id IS NULL') == [(0,)]
    with pytest.raises(psycopg2.Error):
        from db import get_conn
        conn = get_conn()
        try:
            with conn, conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO characters (id, name, core_prompt) VALUES ('x', 'n', 'p')"
                )
        finally:
            conn.close()


def test_new_character_owner_is_current_user(database):
    import auth
    from route_character import router
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    first = auth.register(auth.create_invite(1, 2, 't'), 'owner_a', 'password12')
    second = auth.register(auth.create_invite(1, 2, 't'), 'owner_b', 'password12')
    created = client.post(
        '/characters',
        json={'id': 'from-client', 'name': '甲', 'core_prompt': '人设', 'user_id': second['user']['id']},
        headers={'Authorization': 'Bearer ' + first['token']},
    )
    assert created.status_code == 200
    new_id = created.json()['id']
    assert new_id.startswith('c_') and len(new_id) == 14
    assert new_id != 'from-client'
    assert _rows('SELECT owner_id FROM characters WHERE id = %s', (new_id,)) == [
        (first['user']['id'],)
    ]
    assert client.post(
        '/characters', json={'id': 'no-token', 'name': '乙', 'core_prompt': '人设'},
    ).status_code == 401
    assert _rows('SELECT count(*) FROM characters WHERE owner_id IS NULL') == [(0,)]


def _client():
    from route_character import router
    app = FastAPI()
    app.include_router(router)
    return TestClient(app, raise_server_exceptions=False)


def test_user_and_admin_each_list_only_their_characters(database):
    import auth
    client = _client()
    user = auth.register(auth.create_invite(1, 2, 't'), 'list_user', 'password12')
    password = auth.create_admin('list_admin')
    admin = auth.login('list_admin', password)
    hu = {'Authorization': 'Bearer ' + user['token']}
    ha = {'Authorization': 'Bearer ' + admin['token']}
    assert client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=hu).status_code == 200
    assert client.post('/characters', json={'name': '乙', 'core_prompt': 'p'}, headers=ha).status_code == 200

    user_list = client.get('/characters', headers=hu)
    admin_list = client.get('/characters', headers=ha)
    assert user_list.status_code == 200
    assert admin_list.status_code == 200
    assert [row['name'] for row in user_list.json()['characters']] == ['甲']
    assert [row['name'] for row in admin_list.json()['characters']] == ['乙']
    assert client.get('/characters').status_code == 401


def test_old_characters_table_without_created_at_lists_after_migration(database):
    """旧表没有 created_at 时，ORDER BY 会让 GET /characters 变成 500。启动迁移补上这一列。"""
    import auth
    from db import get_conn, init_db
    client = _client()
    user = auth.register(auth.create_invite(1, 2, 't'), 'old_user', 'password12')
    password = auth.create_admin('old_admin')
    admin = auth.login('old_admin', password)
    hu = {'Authorization': 'Bearer ' + user['token']}
    ha = {'Authorization': 'Bearer ' + admin['token']}
    assert client.post('/characters', json={'name': '甲', 'core_prompt': 'p'}, headers=hu).status_code == 200
    assert client.post('/characters', json={'name': '乙', 'core_prompt': 'p'}, headers=ha).status_code == 200

    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute('ALTER TABLE characters DROP COLUMN created_at')
    finally:
        conn.close()

    assert client.get('/characters', headers=hu).status_code == 500
    assert client.get('/characters', headers=ha).status_code == 500

    init_db()
    user_list = client.get('/characters', headers=hu)
    admin_list = client.get('/characters', headers=ha)
    assert user_list.status_code == 200
    assert admin_list.status_code == 200
    assert [row['name'] for row in user_list.json()['characters']] == ['甲']
    assert [row['name'] for row in admin_list.json()['characters']] == ['乙']
