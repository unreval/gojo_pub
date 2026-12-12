"""主动消息路由 /proactive/*

GET  /proactive/pending?user_id=&character_id=   —— 拉未读的主动消息（前端轮询/进聊天时调）
POST /proactive/read                              —— 标记已读 {msg_ids:[...]}
POST /proactive/report_now                        —— 测试用：立刻让他生成一条任务汇报
"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

import auth
import rate_limit
from characters import get_owned_character

import proactive_msg
import proactive_scheduler
import push_notify

router = APIRouter()

DEFAULT_USER = 'user_mofpiyd7442ia7'


@router.post('/push/register')
def register_push(data: dict, user: auth.User = Depends(auth.current_user)):
    """前端注册推送 token。"""
    token = (data.get('token') or '').strip()
    if not token:
        return JSONResponse({'ok': False, 'error': 'no token'}, status_code=400)
    push_notify.save_token(user.id, token)
    print(f'[push] 已保存设备（{user.id}）')
    return JSONResponse({'ok': True})


@router.post('/push/unregister')
def unregister_push(data: dict, user: auth.User = Depends(auth.current_user)):
    """退出登录时解除当前设备。只删属于当前用户的这一条令牌。"""
    token = (data.get('token') or '').strip()
    if not token:
        return JSONResponse({'ok': False, 'error': 'no token'}, status_code=400)
    removed = push_notify.delete_token(user.id, token)
    return JSONResponse({'ok': True, 'removed': removed})


@router.get('/proactive/pending')
def pending(user: auth.User = Depends(auth.current_user), user_id: str = '',
            character_id: str = None):
    if character_id and not get_owned_character(character_id, user.id):
        return JSONResponse({'error': 'not found'}, status_code=404)
    msgs = proactive_msg.get_pending(user.id, character_id)
    return JSONResponse({'messages': msgs})


@router.post('/proactive/read')
def mark_read(data: dict, user: auth.User = Depends(auth.current_user)):
    ids = data.get('msg_ids') or []
    count = proactive_msg.mark_read(ids, user.id)
    if ids and count != len(ids):
        return JSONResponse({'error': 'not found'}, status_code=404)
    return JSONResponse({'ok': True, 'count': count})


@router.post('/proactive/report_now')
def report_now(data: dict, user: auth.User = Depends(auth.require_admin)):
    """测试用：立刻生成一条任务汇报，不等约定时间。"""
    limited = rate_limit.reject(rate_limit.ADMIN, user.id)
    if limited:
        return limited
    character_id = data.get('character_id') or ''
    if not get_owned_character(character_id, user.id):
        return JSONResponse({'error': 'not found'}, status_code=404)
    r = proactive_scheduler.generate_task_report(character_id, user.id)
    if not r:
        return JSONResponse({'ok': False, 'error': 'generate failed'})
    mid, jp = r
    return JSONResponse({'ok': True, 'id': mid, 'jp': jp})