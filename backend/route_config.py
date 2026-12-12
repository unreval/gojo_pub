"""配置状态路由（设置页用，只报"配没配"，绝不返回密钥本体）

在 gojo_server.py 里挂载：
    from route_config import router as config_router
    app.include_router(config_router)
"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

import auth

router = APIRouter()


@router.get('/app/config')
def app_config(user: auth.User = Depends(auth.current_user)):
    """前端用来决定看图按钮和语音。不含密钥、模型名或地址。"""
    import capabilities
    return capabilities.client_config()


@router.get('/config/status')
def config_status(user: auth.User = Depends(auth.require_admin)):
    import config as cfg

    def has(*names):
        return any(bool(getattr(cfg, n, None)) for n in names)

    # 数据库连通性
    db_ok = True
    try:
        from db import get_conn
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute('SELECT 1')
            cur.close()
            conn.close()
        finally:
            conn.close()
    except Exception:
        db_ok = False

    return JSONResponse({
        'anthropic_key': has('ANTHROPIC_KEY'),
        # TTS key 的变量名不同项目叫法不一，这里把常见几种都查一遍
        'tts_key': has('FISH_KEY', 'FISH_API_KEY', 'FISH_AUDIO_KEY', 'TTS_KEY', 'TTS_API_KEY'),
        'database': db_ok,
        'default_character': getattr(cfg, 'DEFAULT_CHARACTER_ID', 'gojo'),
    })
