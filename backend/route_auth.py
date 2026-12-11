"""注册、登录、退出、当前用户、修改密码。"""
from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

import auth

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
    return _run(lambda: auth.register(
        data.get('invite_code') or '',
        data.get('username') or '',
        data.get('password') or '',
        _device(request),
    ))


@router.post('/auth/login')
def post_login(data: dict, request: Request):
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
    token = auth._bearer(authorization)
    return _run(lambda: auth.change_password(
        user, token, data.get('old_password') or '', data.get('new_password') or '',
    ) or {'ok': True})
