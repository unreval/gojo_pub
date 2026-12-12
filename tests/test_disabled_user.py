"""停用的账号不再收到主动消息、推送和日记。推送令牌换绑后旧账号打不到这台设备。"""
import json
import urllib.request
from datetime import datetime


def _count(sql, params=()):
    from db import get_conn
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()[0]
    finally:
        conn.close()


def _user(name):
    import auth
    return auth.register(auth.create_invite(1, 2, 't'), name, 'password12')


def _character(owner_id, cid):
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO characters (id, name, core_prompt, owner_id)
                   VALUES (%s, %s, %s, %s)''',
                (cid, '停用角色', '安静', owner_id),
            )
    finally:
        conn.close()


def test_disabled_user_gets_no_diary_proactive_or_push(database, monkeypatch):
    import auth
    import diary_engine
    import diary_scheduler
    import proactive_scheduler
    import push_notify

    user = _user('disabled_one')
    uid = user['user']['id']
    _character(uid, 'c_disabled')
    push_notify.init_push_table()
    push_notify.save_token(uid, 'ExponentPushToken[disabled]')
    auth.set_disabled('disabled_one', True)

    sent = []

    def capture(req, timeout=10):
        sent.append(req.data)
        raise AssertionError('不该发出推送')

    monkeypatch.setattr(urllib.request, 'urlopen', capture)
    before = _count('SELECT COUNT(*) FROM char_diary WHERE user_id=%s', (uid,))
    assert diary_engine.generate_char_diary('c_disabled', uid) is None
    assert diary_engine.peek_user_diary('c_disabled', uid) is None
    assert diary_engine.maybe_write_diary_on_event('c_disabled', uid, '你好', '嗯') is None
    assert _count('SELECT COUNT(*) FROM char_diary WHERE user_id=%s', (uid,)) == before

    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO short_memory (user_id, character_id, role, content)
                   VALUES (%s, 'c_disabled', 'user', '还在聊')''',
                (uid,),
            )
    finally:
        conn.close()
    monkeypatch.setattr(diary_scheduler.random, 'random', lambda: 0)
    diary_scheduler._tick()
    assert _count('SELECT COUNT(*) FROM char_diary WHERE user_id=%s', (uid,)) == before

    assert proactive_scheduler._speak('c_disabled', uid, 'test', '说一句', datetime.now()) is None
    assert _count(
        'SELECT COUNT(*) FROM proactive_msg WHERE user_id=%s', (uid,),
    ) == 0
    push_notify.push_to_user(uid, '标题', '正文')
    assert sent == []
    assert push_notify.get_tokens(uid) == ['ExponentPushToken[disabled]']


def test_rebind_push_token_stops_the_previous_user(database, monkeypatch):
    import push_notify

    user_a = _user('push_owner_a')
    user_b = _user('push_owner_b')
    aid = user_a['user']['id']
    bid = user_b['user']['id']
    token = 'ExponentPushToken[same-phone]'
    push_notify.init_push_table()
    push_notify.save_token(aid, token)
    push_notify.save_token(bid, token)
    assert push_notify.get_tokens(aid) == []
    assert push_notify.get_tokens(bid) == [token]

    sent = []

    class Resp:
        def read(self):
            return b'{}'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def capture(req, timeout=10):
        sent.append(json.loads(req.data.decode()))
        return Resp()

    monkeypatch.setattr(urllib.request, 'urlopen', capture)
    push_notify.push_to_user(aid, '给A', '不该到这台手机')
    assert sent == []
    push_notify.push_to_user(bid, '给B', '只给新账号')
    assert sent[0]['to'] == token
