"""私人数据的 user_id 必须由调用方传入，不能再落到 default。"""
import pytest
from psycopg2 import errors


def test_every_user_id_is_required_and_has_no_default(database):
    from db import get_conn
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                '''SELECT table_name, is_nullable, column_default
                   FROM information_schema.columns
                   WHERE table_schema = 'public' AND column_name = 'user_id'
                   ORDER BY table_name'''
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    assert rows
    for table, nullable, default in rows:
        assert nullable == 'NO', table
        assert default is None, (table, default)

    missing_user = {
        'short_memory': "INSERT INTO short_memory (character_id, role, content) VALUES ('c', 'user', 'x')",
        'long_memory': "INSERT INTO long_memory (content) VALUES ('x')",
        'tasks': "INSERT INTO tasks (title) VALUES ('t')",
        'accounts': "INSERT INTO accounts (name) VALUES ('现金')",
        'char_diary': "INSERT INTO char_diary (content) VALUES ('x')",
        'user_diary': "INSERT INTO user_diary (content) VALUES ('x')",
        'diary_book': "INSERT INTO diary_book (owner, title) VALUES ('user', '本')",
        'courses': "INSERT INTO courses (name) VALUES ('数学')",
        'course_day_off': "INSERT INTO course_day_off (off_date) VALUES ('2026-01-01')",
        'proactive_promise': "INSERT INTO proactive_promise (trigger_kind, context) VALUES ('once', 'x')",
        'proactive_msg': "INSERT INTO proactive_msg (jp) VALUES ('x')",
        'chat_messages': "INSERT INTO chat_messages (character_id, role) VALUES ('c', 'user')",
        'chat_images': "INSERT INTO chat_images (character_id, media_type) VALUES ('c', 'image/png')",
    }
    for table, statement in missing_user.items():
        conn = get_conn()
        try:
            with pytest.raises(errors.NotNullViolation):
                with conn.cursor() as cur:
                    cur.execute(statement)
                conn.commit()
        finally:
            conn.rollback()
            conn.close()
