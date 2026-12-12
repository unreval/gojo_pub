"""后台任务不走 HTTP 令牌。执行前核对角色主人。"""
from db import get_conn


def owner_matches(character_id, user_id) -> bool:
    """任务里的角色主人必须就是任务里的用户。对不上就跳过。"""
    if not character_id or not user_id:
        print('[ownership] 跳过：任务缺少 user_id 或 character_id')
        return False
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT owner_id FROM characters WHERE id = %s', (character_id,))
            row = cur.fetchone()
    finally:
        conn.close()
    if not row or row[0] != user_id:
        print(f'[ownership] 跳过：角色 {character_id} 的主人与任务用户不一致')
        return False
    return True
