"""注册、登录、退出、当前用户、修改密码。"""
from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

import auth
import rate_limit
from client_ip import client_ip

router = APIRouter()


def _device(request: Request) -> str:
    return (request.headers.get('user-agent') or '')[:200]


def _run(fn):
    try:
        return fn()
    except auth.AuthError as exc:
        return JSONResponse({'error': exc.message}, status_code=exc.status)


@router.post('/auth/register')
def post_register(data: dict, request: Request):
    limited = rate_limit.reject(rate_limit.REGISTER_IP, client_ip(request))
    if limited:
        return limited
    return _run(lambda: auth.register(
        data.get('invite_code') or '',
        data.get('username') or '',
        data.get('password') or '',
        _device(request),
    ))


@router.post('/auth/login')
def post_login(data: dict, request: Request):
    limited = rate_limit.reject(rate_limit.LOGIN_IP, client_ip(request))
    if limited:
        return limited
    username = (data.get('username') or '').strip().lower()
    limited = rate_limit.reject(rate_limit.LOGIN_NAME, username)
    if limited:
        return limited
    return _run(lambda: auth.login(
        data.get('username') or '',
        data.get('password') or '',
        _device(request),
    ))


@router.post('/auth/logout')
def post_logout(authorization: str | None = Header(default=None)):
    auth.current_user(authorization)
    auth.revoke_token(auth._bearer(authorization))
    return {'ok': True}


@router.get('/auth/me')
def get_me(authorization: str | None = Header(default=None)):
    user = auth.current_user(authorization)
    return user.public()


@router.post('/auth/password')
def post_password(data: dict, authorization: str | None = Header(default=None)):
    user = auth.current_user(authorization)
    limited = rate_limit.reject(rate_limit.PASSWORD, user.id)
    if limited:
        return limited
    token = auth._bearer(authorization)
    return _run(lambda: auth.change_password(
        user, token, data.get('old_password') or '', data.get('new_password') or '',
    ) or {'ok': True})
