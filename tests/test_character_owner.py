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
