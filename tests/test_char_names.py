"""记忆提取的违禁角色名只包含当前用户自己的角色。"""


def test_character_names_stay_inside_one_user(database):
    import auth
    import user_memory
    from db import get_conn

    def user(name):
        return auth.register(auth.create_invite(1, 2, 't'), name, 'password12')['user']['id']

    def character(owner_id, cid, name):
        conn = get_conn()
        try:
            with conn, conn.cursor() as cur:
                cur.execute(
                    '''INSERT INTO characters (id, name, core_prompt, owner_id)
                       VALUES (%s, %s, %s, %s)''',
                    (cid, name, 'persona', owner_id),
                )
        finally:
            conn.close()

    user_a = user('names_a')
    user_b = user('names_b')
    character(user_a, 'c_names_a', '甲角色名')
    character(user_b, 'c_names_b', '乙角色名')
    user_memory._char_names_cache = None
    names_a = user_memory._character_names_for(user_a)
    names_b = user_memory._character_names_for(user_b)
    assert '甲角色名' in names_a
    assert '乙角色名' not in names_a
    assert '乙角色名' in names_b
    assert '甲角色名' not in names_b
