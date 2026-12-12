"""退出登录只解除自己的这一条推送令牌。"""
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_unregister_does_not_remove_someone_elses_token(database):
    import auth
    import push_notify
    from route_proactive import router

    push_notify.init_push_table()
    user_a = auth.register(auth.create_invite(1, 2, 't'), 'push_a', 'password12')
    user_b = auth.register(auth.create_invite(1, 2, 't'), 'push_b', 'password12')
    push_notify.save_token(user_a['user']['id'], 'ExponentPushToken[aaa]')
    push_notify.save_token(user_b['user']['id'], 'ExponentPushToken[bbb]')

    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    headers = {'Authorization': 'Bearer ' + user_b['token']}
    stolen = client.post('/push/unregister', json={'token': 'ExponentPushToken[aaa]'}, headers=headers)
    assert stolen.status_code == 200
    assert stolen.json()['removed'] == 0
    assert push_notify.get_tokens(user_a['user']['id']) == ['ExponentPushToken[aaa]']

    own = client.post('/push/unregister', json={'token': 'ExponentPushToken[bbb]'}, headers=headers)
    assert own.status_code == 200
    assert own.json()['removed'] == 1
    assert push_notify.get_tokens(user_b['user']['id']) == []
