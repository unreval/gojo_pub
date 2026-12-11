"""日程提醒只找该用户最近聊过、且属于他的角色。"""
from datetime import datetime


def _user(name):
    import auth
    return auth.register(auth.create_invite(1, 2, 't'), name, 'password12')['user']['id']


def _character(owner_id, cid):
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO characters (id, name, core_prompt, owner_id)
                   VALUES (%s, %s, %s, %s)''',
                (cid, cid, 'persona', owner_id),
            )
    finally:
        conn.close()


def _short(user_id, character_id, content):
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO short_memory (user_id, character_id, role, content)
                   VALUES (%s, %s, 'user', %s)''',
                (user_id, character_id, content),
            )
    finally:
        conn.close()


def test_pick_uses_latest_owned_short_memory(database):
    import proactive_scheduler
    user_a = _user('pick_a')
    user_b = _user('pick_b')
    _character(user_a, 'c_pick_a')
    _character(user_b, 'c_pick_b')
    _short(user_a, 'c_pick_a', 'older')
    _short(user_a, 'c_pick_a', 'latest')
    assert proactive_scheduler._pick_character_for(user_a) == 'c_pick_a'
    _short(user_a, 'c_pick_b', '最近一条却是别人的角色')
    assert proactive_scheduler._pick_character_for(user_a) is None
    assert proactive_scheduler._pick_character_for(user_b) is None
    assert proactive_scheduler._pick_character_for('nobody') is None


def test_schedule_tick_skips_when_no_owned_character(database, monkeypatch):
    import proactive_scheduler
    spoken = []
    monkeypatch.setattr(
        proactive_scheduler, '_collect_schedule_triggers',
        lambda now: [('u_none', 'sched:1:day', 'scene')],
    )
    monkeypatch.setattr(proactive_scheduler, '_already_spoke_today', lambda *a, **k: False)
    monkeypatch.setattr(proactive_scheduler, '_speak', lambda *a, **k: spoken.append(a))
    proactive_scheduler._tick_schedule(datetime.now())
    assert spoken == []
