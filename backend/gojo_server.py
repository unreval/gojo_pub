"""GojoAssistant Simple —— FastAPI 入口

相比完整版去掉了：群聊、睡前故事、语音通话流。
保留：聊天、图片、TTS、日记（含角色写/偷看/留言反应）、
      记忆（长期/羁绊/角色背景）、日程、记账、生理期、主动消息、头像。
"""
import os
import uvicorn
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

import auth
import config
from db import init_db
from characters import seed_all_characters

# ── 路由 ──
from route_accounting import router as accounting_router
from route_auth import router as auth_router
from route_avatar import router as avatar_router
from route_character import router as character_router
from route_character_deletion import router as character_deletion_router
from route_chat import router as chat_router
from route_config import router as config_router
from route_diary import router as diary_router
from route_image import router as image_router
from route_memory import router as memory_router
from route_period import router as period_router, init_period_table
from route_stats import router as stats_router
from route_tasks import router as tasks_router
from route_tts import router as tts_router
from route_proactive import router as proactive_router
from route_settings import router as settings_router
from db_diary import init_diary_tables
from db_promise import init_promise_table
from db_schedule import init_schedule_table
from migrate_two_level_recall import migrate_two_level
from proactive_msg import init_proactive_table
from push_notify import init_push_table
from route_courses import router as courses_router
from db_course import init_course_tables
from relationship_db import init_relationship_tables

_docs_on = os.environ.get('ENABLE_DOCS') == '1'
app = FastAPI(
    title='GojoAssistant Simple',
    docs_url='/docs' if _docs_on else None,
    redoc_url='/redoc' if _docs_on else None,
    openapi_url='/openapi.json' if _docs_on else None,
)


def _cors_origins():
    raw = os.environ.get(
        'CORS_ORIGINS',
        'https://dreamlightgj.com,https://www.dreamlightgj.com',
    )
    return [item.strip() for item in raw.split(',') if item.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_methods=['*'],
    allow_headers=['*'],
)


def init_all():
    """建表、迁移、种子数据。web 和 worker 都调用这一份。

    会话级咨询锁让 app 和 worker 同时启动时串行建表，避免抢着 seed。
    这根连接不进池：autocommit，结束时关闭，锁随会话释放。
    """
    import psycopg2
    import db
    lock_conn = psycopg2.connect(db.DATABASE_URL)
    lock_conn.autocommit = True
    try:
        lock_cur = lock_conn.cursor()
        lock_cur.execute('SELECT pg_advisory_lock(7412001)')
        lock_cur.close()
        from character_deletion import init_deletion_metadata, init_deletion_guards
        from memory_jobs import init_memory_jobs_table
        init_deletion_metadata()
        init_db()
        init_diary_tables()
        init_promise_table()
        init_schedule_table()          # ★ 角色日程表（"已读不回"依赖）
        init_proactive_table()
        init_push_table()
        init_period_table()
        init_course_tables()
        init_relationship_tables()
        init_memory_jobs_table()
        migrate_two_level()
        auth.init_auth_tables()
        init_deletion_guards()
        seed_all_characters()

        # RAG（可选，没配就自动退回关键词检索）
        try:
            import memory_search
            memory_search.init_vector_support()
        except Exception as e:
            print(f'[startup] RAG 初始化跳过：{e}')
    finally:
        try:
            lock_cur = lock_conn.cursor()
            lock_cur.execute('SELECT pg_advisory_unlock(7412001)')
            lock_cur.close()
        except Exception:
            pass
        lock_conn.close()


def start_background_jobs():
    # 日记排程（角色定期写日记 / 偷看你日记 / 反应你的留言）
    try:
        from diary_scheduler import start_diary_scheduler
        start_diary_scheduler()
    except Exception as e:
        print(f'[startup] 日记排程启动失败：{e}')

    # 主动消息排程
    try:
        from proactive_scheduler import start_proactive_scheduler
        start_proactive_scheduler()
    except Exception as e:
        print(f'[startup] 主动消息排程启动失败：{e}')

    try:
        from memory_jobs import start_memory_worker
        start_memory_worker()
    except Exception as e:
        print(f'[startup] memory_jobs 启动失败：{e}')


@app.on_event('startup')
async def startup():
    import anyio
    anyio.to_thread.current_default_thread_limiter().total_tokens = int(os.environ.get('WEB_THREADS', '100'))
    init_all()
    if config.RUN_BACKGROUND_JOBS == '1':
        start_background_jobs()

    print('=' * 60)
    print('  GojoAssistant Simple 已启动')
    print(f'  Provider: {config.LLM_PROVIDER}')
    print(f'  主模型: {config.MODEL_MAIN}')
    print(f'  辅助模型: {config.MODEL_JP_AUX}')
    if not config.ANTHROPIC_KEY and config.LLM_PROVIDER == 'claude':
        print('  ⚠️  ANTHROPIC_KEY 未设置')
    if not config.DEEPSEEK_KEY and config.LLM_PROVIDER == 'deepseek':
        print('  ⚠️  DEEPSEEK_KEY 未设置')
    if not config.DATABASE_URL:
        print('  ⚠️  DATABASE_URL 未设置')
    print('=' * 60)


# ── 注册路由 ──
# 永久删除那组接口不套登录：只拿删除凭证的调用还要能用（见权限矩阵「待决定」第 2 条）。
_login = [Depends(auth.current_user)]
app.include_router(auth_router)
app.include_router(character_router, dependencies=_login)
app.include_router(character_deletion_router)
app.include_router(avatar_router, dependencies=_login)
app.include_router(chat_router, dependencies=_login)
app.include_router(image_router, dependencies=_login)
app.include_router(tts_router, dependencies=_login)
app.include_router(diary_router, dependencies=_login)
app.include_router(memory_router, dependencies=_login)
app.include_router(tasks_router, dependencies=_login)
app.include_router(accounting_router, dependencies=_login)
app.include_router(period_router, dependencies=_login)
app.include_router(proactive_router, dependencies=_login)
app.include_router(stats_router, dependencies=_login)
app.include_router(config_router, dependencies=_login)
app.include_router(settings_router, dependencies=_login)
app.include_router(courses_router, dependencies=_login)

@app.get('/health')
async def health():
    return {'ok': True}


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    uvicorn.run(app, host='0.0.0.0', port=port)