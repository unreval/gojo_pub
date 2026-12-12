"""用户 B 不能读、改、删用户 A 的数据。不存在和不属于他都是 404，A 的行保持原样。"""
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _headers(token):
    return {'Authorization': 'Bearer ' + token}


def _q(sql, params=(), fetch=False):
    from db import get_conn
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(sql, params)
            if fetch:
                return cur.fetchall()
    finally:
        conn.close()


def _client():
    from route_accounting import router as accounting_router
    from route_avatar import router as avatar_router
    from route_character import router as character_router
    from route_chat import router as chat_router
    from route_courses import router as courses_router
    from route_diary import router as diary_router
    from route_memory import router as memory_router
    from route_period import router as period_router
    from route_proactive import router as proactive_router
    from route_stats import router as stats_router
    from route_tasks import router as tasks_router
    app = FastAPI()
    for router in (
        character_router, avatar_router, chat_router, memory_router, tasks_router,
        accounting_router, period_router, diary_router, courses_router, stats_router,
        proactive_router,
    ):
        app.include_router(router)
    return TestClient(app)


def test_user_b_cannot_touch_user_a(database):
    import auth
    client = _client()
    user_a = auth.register(auth.create_invite(1, 2, 't'), 'iso_a', 'password12')
    user_b = auth.register(auth.create_invite(1, 2, 't'), 'iso_b', 'password12')
    ha, hb = _headers(user_a['token']), _headers(user_b['token'])
    aid, bid = user_a['user']['id'], user_b['user']['id']

    created = client.post('/characters', json={
        'id': 'client-picked', 'name': '甲的角色', 'core_prompt': '只属于甲', 'user_id': bid,
    }, headers=ha)
    assert created.status_code == 200
    cid = created.json()['id']
    assert cid.startswith('c_') and cid != 'client-picked'

    other = client.post('/characters', json={'name': '乙的角色', 'core_prompt': '乙'}, headers=hb)
    assert other.status_code == 200 and other.json()['id'] != cid

    _q('INSERT INTO short_memory (user_id, character_id, role, content) VALUES (%s,%s,%s,%s)',
       (aid, cid, 'user', '甲的聊天'))
    long_id = _q(
        'INSERT INTO long_memory (user_id, character_id, content) VALUES (%s,%s,%s) RETURNING id',
        (aid, cid, '甲的长期'), fetch=True)[0][0]
    bond_id = _q(
        'INSERT INTO bond_memory (user_id, character_id, content) VALUES (%s,%s,%s) RETURNING id',
        (aid, cid, '甲的羁绊'), fetch=True)[0][0]
    mem_id = _q(
        'INSERT INTO character_memory (character_id, content) VALUES (%s,%s) RETURNING id',
        (cid, '甲的人设记忆'), fetch=True)[0][0]
    account_id = _q(
        "INSERT INTO accounts (user_id, name) VALUES (%s,'甲的账户') RETURNING id",
        (aid,), fetch=True)[0][0]
    account_id_2 = _q(
        "INSERT INTO accounts (user_id, name) VALUES (%s,'甲的第二个账户') RETURNING id",
        (aid,), fetch=True)[0][0]
    record_id = _q(
        '''INSERT INTO accounting_records
           (user_id, account_id, type, description, amount, record_date)
           VALUES (%s,%s,'out','甲的流水',12,'2026-12-01') RETURNING id''',
        (aid, account_id), fetch=True)[0][0]
    course_id = _q(
        "INSERT INTO courses (user_id, name) VALUES (%s,'甲的课') RETURNING id",
        (aid,), fetch=True)[0][0]
    session_id = _q(
        '''INSERT INTO course_sessions (course_id, weekday, start_time, end_time)
           VALUES (%s,1,'09:00','10:00') RETURNING id''',
        (course_id,), fetch=True)[0][0]
    exception_id = _q(
        '''INSERT INTO course_exceptions (course_id, exception_date, exception_type)
           VALUES (%s,'2026-12-02','cancel') RETURNING id''',
        (course_id,), fetch=True)[0][0]
    day_off_id = _q(
        "INSERT INTO course_day_off (user_id, off_date) VALUES (%s,'2026-12-03') RETURNING id",
        (aid,), fetch=True)[0][0]
    diary_id = _q(
        'INSERT INTO char_diary (character_id, user_id, content) VALUES (%s,%s,%s) RETURNING id',
        (cid, aid, '甲的角色日记'), fetch=True)[0][0]
    user_diary_id = _q(
        "INSERT INTO user_diary (user_id, content) VALUES (%s,'甲的日记') RETURNING id",
        (aid,), fetch=True)[0][0]
    task_id = _q(
        "INSERT INTO tasks (user_id, title) VALUES (%s,'甲的任务') RETURNING id",
        (aid,), fetch=True)[0][0]
    period_id = _q(
        "INSERT INTO period_records (user_id, start_date) VALUES (%s,'2026-11-01') RETURNING id",
        (aid,), fetch=True)[0][0]
    msg_id = _q(
        "INSERT INTO proactive_msg (character_id, user_id, kind, jp) VALUES (%s,%s,'report','甲的主动消息') RETURNING id",
        (cid, aid), fetch=True)[0][0]
    bubble_id = _q(
        "INSERT INTO chat_messages (user_id, character_id, role, jp, zh) VALUES (%s,%s,'assistant','甲のバブル','甲的气泡') RETURNING id",
        (aid, cid), fetch=True)[0][0]
    _q('UPDATE characters SET avatar_url=%s WHERE id=%s', ('data:image/jpeg;base64,AAAA', cid))

    before = {
        'chat': _q('SELECT content FROM short_memory WHERE user_id=%s', (aid,), fetch=True),
        'long': _q('SELECT content FROM long_memory WHERE id=%s', (long_id,), fetch=True),
        'bond': _q('SELECT content FROM bond_memory WHERE id=%s', (bond_id,), fetch=True),
        'persona': _q('SELECT content FROM character_memory WHERE id=%s', (mem_id,), fetch=True),
        'account': _q('SELECT name FROM accounts WHERE id IN (%s,%s) ORDER BY id', (account_id, account_id_2), fetch=True),
        'record': _q('SELECT description FROM accounting_records WHERE user_id=%s ORDER BY id', (aid,), fetch=True),
        'course': _q('SELECT name FROM courses WHERE id=%s', (course_id,), fetch=True),
        'session': _q('SELECT id FROM course_sessions WHERE id=%s', (session_id,), fetch=True),
        'exception': _q('SELECT id FROM course_exceptions WHERE id=%s', (exception_id,), fetch=True),
        'dayoff': _q('SELECT id FROM course_day_off WHERE id=%s', (day_off_id,), fetch=True),
        'char_diary': _q('SELECT content FROM char_diary WHERE id=%s', (diary_id,), fetch=True),
        'user_diary': _q('SELECT content FROM user_diary WHERE id=%s', (user_diary_id,), fetch=True),
        'comments': _q('SELECT count(*) FROM char_diary_comment', fetch=True),
        'task': _q('SELECT title FROM tasks WHERE id=%s', (task_id,), fetch=True),
        'period': _q('SELECT start_date FROM period_records WHERE id=%s', (period_id,), fetch=True),
        'avatar': _q('SELECT avatar_url FROM characters WHERE id=%s', (cid,), fetch=True),
        'msg': _q('SELECT is_read FROM proactive_msg WHERE id=%s', (msg_id,), fetch=True),
        'bubble': _q('SELECT jp, zh FROM chat_messages WHERE id=%s', (bubble_id,), fetch=True),
        'character': _q('SELECT name, owner_id FROM characters WHERE id=%s', (cid,), fetch=True),
    }

    denied = [
        client.get(f'/characters/{cid}', headers=hb),
        client.put(f'/characters/{cid}', json={'name': '被改了'}, headers=hb),
        client.delete(f'/characters/{cid}', headers=hb),
        client.post(f'/characters/{cid}/delete', json={'confirm_name': '甲的角色'}, headers=hb),
        client.get('/character_memory', params={'character_id': cid}, headers=hb),
        client.put(f'/character_memory/{mem_id}', json={'content': '被改了'}, headers=hb),
        client.delete(f'/character_memory/{mem_id}', headers=hb),
        client.put(f'/characters/{cid}/avatar', json={'avatar_url': 'data:image/jpeg;base64,BBBB'}, headers=hb),
        client.delete(f'/characters/{cid}/avatar', headers=hb),
        client.post('/chat/text', json={'text': '你好', 'user_id': aid, 'character_id': cid}, headers=hb),
        client.get('/memories', params={'character_id': cid, 'user_id': aid}, headers=hb),
        client.get('/long_memory', params={'character_id': cid}, headers=hb),
        client.put(f'/long_memory/{long_id}', json={'content': '被改了'}, headers=hb),
        client.delete(f'/long_memory/{long_id}', headers=hb),
        client.get('/bond_memory', params={'character_id': cid}, headers=hb),
        client.put(f'/bond_memory/{bond_id}', json={'content': '被改了'}, headers=hb),
        client.delete(f'/bond_memory/{bond_id}', headers=hb),
        client.put(f'/accounts/{account_id}', json={'name': '被改了'}, headers=hb),
        client.delete(f'/accounts/{account_id}', headers=hb),
        client.post('/accounting/records', json={
            'user_id': aid, 'account_id': account_id, 'type': 'out', 'desc': '偷记',
            'amount': 1, 'date': '2026-12-04',
        }, headers=hb),
        client.delete(f'/accounting/records/{record_id}', headers=hb),
        client.post('/accounting/transfer', json={
            'from_account_id': account_id, 'to_account_id': account_id_2, 'amount': 1,
        }, headers=hb),
        client.get(f'/courses/{course_id}', headers=hb),
        client.put(f'/courses/{course_id}', json={'name': '被改了'}, headers=hb),
        client.delete(f'/courses/{course_id}', headers=hb),
        client.post('/course/sessions', json={
            'course_id': course_id, 'weekday': 2, 'start_time': '11:00', 'end_time': '12:00',
        }, headers=hb),
        client.delete(f'/course/sessions/{session_id}', headers=hb),
        client.post('/course/exceptions', json={
            'course_id': course_id, 'exception_date': '2026-12-05', 'exception_type': 'cancel',
        }, headers=hb),
        client.delete(f'/course/exceptions/{exception_id}', headers=hb),
        client.delete(f'/course/day-off/{day_off_id}', headers=hb),
        client.get(f'/diary/char/{cid}', headers=hb),
        client.post(f'/diary/char/{diary_id}/comment', json={'content': '偷评', 'user_id': aid}, headers=hb),
        client.put(f'/diary/user/{user_diary_id}', json={'content': '被改了'}, headers=hb),
        client.post(f'/diary/user/{user_diary_id}/password', json={'password': 'secret'}, headers=hb),
        client.delete(f'/diary/user/{user_diary_id}', headers=hb),
        client.get(f'/diary/book/{cid}', headers=hb),
        client.put(f'/tasks/{task_id}', json={'title': '被改了'}, headers=hb),
        client.delete(f'/tasks/{task_id}', headers=hb),
        client.delete(f'/period/record/{period_id}', headers=hb),
        client.post('/proactive/read', json={'msg_ids': [msg_id]}, headers=hb),
        client.get('/chat/messages', params={'character_id': cid}, headers=hb),
    ]
    for response in denied:
        assert response.status_code == 404, (response.request.method, response.request.url.path, response.status_code, response.text)

    listed = client.get('/characters', headers=hb).json()['characters']
    assert all(item['id'] != cid for item in listed)
    listed_all = client.get('/characters_all', headers=hb).json()['characters']
    assert all(item['id'] != cid for item in listed_all)
    assert '甲的聊天' not in client.get('/diary/user', headers=hb).text
    assert '甲的账户' not in client.get('/accounts', headers=hb).text
    assert '甲的任务' not in client.get('/tasks', headers=hb).text
    assert '甲的主动消息' not in client.get('/proactive/pending', headers=hb).text

    after = {
        'chat': _q('SELECT content FROM short_memory WHERE user_id=%s', (aid,), fetch=True),
        'long': _q('SELECT content FROM long_memory WHERE id=%s', (long_id,), fetch=True),
        'bond': _q('SELECT content FROM bond_memory WHERE id=%s', (bond_id,), fetch=True),
        'persona': _q('SELECT content FROM character_memory WHERE id=%s', (mem_id,), fetch=True),
        'account': _q('SELECT name FROM accounts WHERE id IN (%s,%s) ORDER BY id', (account_id, account_id_2), fetch=True),
        'record': _q('SELECT description FROM accounting_records WHERE user_id=%s ORDER BY id', (aid,), fetch=True),
        'course': _q('SELECT name FROM courses WHERE id=%s', (course_id,), fetch=True),
        'session': _q('SELECT id FROM course_sessions WHERE id=%s', (session_id,), fetch=True),
        'exception': _q('SELECT id FROM course_exceptions WHERE id=%s', (exception_id,), fetch=True),
        'dayoff': _q('SELECT id FROM course_day_off WHERE id=%s', (day_off_id,), fetch=True),
        'char_diary': _q('SELECT content FROM char_diary WHERE id=%s', (diary_id,), fetch=True),
        'user_diary': _q('SELECT content FROM user_diary WHERE id=%s', (user_diary_id,), fetch=True),
        'comments': _q('SELECT count(*) FROM char_diary_comment', fetch=True),
        'task': _q('SELECT title FROM tasks WHERE id=%s', (task_id,), fetch=True),
        'period': _q('SELECT start_date FROM period_records WHERE id=%s', (period_id,), fetch=True),
        'avatar': _q('SELECT avatar_url FROM characters WHERE id=%s', (cid,), fetch=True),
        'msg': _q('SELECT is_read FROM proactive_msg WHERE id=%s', (msg_id,), fetch=True),
        'bubble': _q('SELECT jp, zh FROM chat_messages WHERE id=%s', (bubble_id,), fetch=True),
        'character': _q('SELECT name, owner_id FROM characters WHERE id=%s', (cid,), fetch=True),
    }
    assert after == before
    own = client.get('/chat/messages', params={'character_id': other.json()['id']}, headers=hb)
    assert own.status_code == 200 and '甲的气泡' not in own.text
    mine = client.get('/chat/messages', params={'character_id': cid}, headers=ha)
    assert mine.status_code == 200
    assert any(item['zh'] == '甲的气泡' for item in mine.json()['messages'])
