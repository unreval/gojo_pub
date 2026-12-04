"""主动消息路由 /proactive/*

GET  /proactive/pending?user_id=&character_id=   —— 拉未读的主动消息（前端轮询/进聊天时调）
POST /proactive/read                              —— 标记已读 {msg_ids:[...]}
POST /proactive/report_now                        —— 测试用：立刻让他生成一条任务汇报
"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from auth import current_user, require_admin

import proactive_msg
import proactive_scheduler
import push_notify

router = APIRouter(dependencies=[Depends(current_user)])


@router.post('/push/register')
def register_push(data: dict, user: dict = Depends(current_user)):
    """前端注册推送 token。"""
    user_id = user['id']
    token = (data.get('token') or '').strip()
    if not token:
        return JSONResponse({'ok': False, 'error': 'no token'}, status_code=400)
    push_notify.save_token(user_id, token)
    return JSONResponse({'ok': True})


@router.delete('/push/register')
def unregister_push(user: dict = Depends(current_user)):
    """退出登录时解绑当前用户的全部推送 token。"""
    push_notify.delete_tokens(user['id'])
    return JSONResponse({'ok': True})


@router.post('/push/debug')
def push_debug(data: dict, user: dict = Depends(require_admin)):
    """前端把推送注册每一步发来，打进日志方便排查。"""
    user_id = user['id']
    step = data.get('step', '')
    print(f'[pushDebug][{user_id}] {step}')
    return JSONResponse({'ok': True})


@router.get('/proactive/pending')
def pending( character_id: str = None, user: dict = Depends(current_user)):
    user_id = user['id']
    msgs = proactive_msg.get_pending(user_id, character_id)
    return JSONResponse({'messages': msgs})


@router.post('/proactive/read')
def mark_read(data: dict, user: dict = Depends(current_user)):
    ids = data.get('msg_ids') or []
    user_id = user['id']
    marked = proactive_msg.mark_read(ids, user_id)
    if marked is None:
        return JSONResponse({'error': 'not found'}, status_code=404)
    return JSONResponse({'ok': True, 'count': marked})


@router.post('/proactive/report_now')
def report_now(data: dict, user: dict = Depends(require_admin)):
    """测试用：立刻生成一条任务汇报，不等约定时间。"""
    user_id = user['id']
    character_id = (data.get('character_id') or '').strip()
    if not character_id:
        return JSONResponse({'error': 'character_id required'}, status_code=400)
    from access import require_character_chat
    from bg_budget import claim_bg_run
    from datetime import datetime
    from config import CN_TZ
    require_character_chat(user, character_id)
    day = datetime.now(CN_TZ).date().isoformat()
    if not claim_bg_run(user_id, 'proactive', f'proactive:report:{character_id}:{day}'):
        return JSONResponse({'ok': False, 'error': 'skipped'})
    fn = getattr(proactive_scheduler, 'generate_task_report', None)
    if fn is None:
        return JSONResponse({'ok': False, 'error': 'generate failed'})
    r = fn(character_id, user_id)
    if not r:
        return JSONResponse({'ok': False, 'error': 'generate failed'})
    mid, jp = r
    return JSONResponse({'ok': True, 'id': mid, 'jp': jp})
