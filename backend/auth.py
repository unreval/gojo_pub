"""JWT 与登录态。密钥不够长时，web 和 worker 都拒绝启动。"""
import logging
import os
import re
import time

import jwt
from fastapi import Depends, Header, HTTPException

from db import get_conn

_TOKEN_TTL = 30 * 24 * 3600
_BEARER = re.compile(r'Bearer\s+[A-Za-z0-9._\-]+', re.IGNORECASE)
_LONG_SECRET = re.compile(r'(sk-[A-Za-z0-9_\-]{8,}|key["\s:=]+[A-Za-z0-9_\-]{12,})', re.IGNORECASE)


class _RedactFilter(logging.Filter):
    def filter(self, record):
        message = record.getMessage()
        if message.startswith('AUTH_DEV_CODE'):
            return True
        cleaned = _BEARER.sub('Bearer ****', message)
        cleaned = _LONG_SECRET.sub('****', cleaned)
        if cleaned != message:
            record.msg = cleaned
            record.args = ()
        return True


def install_log_filter():
    redact = _RedactFilter()
    root = logging.getLogger()
    if not any(isinstance(item, _RedactFilter) for item in root.filters):
        root.addFilter(redact)
    logging.getLogger('uvicorn').addFilter(redact)


install_log_filter()


def _secret(name):
    value = os.environ.get(name, '') or ''
    if len(value.encode()) < 32:
        raise SystemExit(f'{name} 为空或短于 32 字节，拒绝启动')
    return value


def assert_runtime_config():
    """web 和 worker 启动时调用。导入模块本身不会退出。"""
    _secret('JWT_SECRET')
    _secret('AUTH_CODE_PEPPER')
    if os.environ.get('APP_ENV') == 'production' and os.environ.get('AUTH_DEV_LOG_CODE') == '1':
        raise SystemExit('APP_ENV=production 时不能打开 AUTH_DEV_LOG_CODE')


def issue_token(user_id, token_version):
    secret = _secret('JWT_SECRET')
    now = int(time.time())
    return jwt.encode(
        {'sub': user_id, 'tv': int(token_version), 'iat': now, 'exp': now + _TOKEN_TTL},
        secret,
        algorithm='HS256',
    )


def current_user(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.lower().startswith('bearer '):
        raise HTTPException(401, '未登录')
    token = authorization.split(' ', 1)[1].strip()
    try:
        payload = jwt.decode(token, _secret('JWT_SECRET'), algorithms=['HS256'])
    except jwt.PyJWTError:
        raise HTTPException(401, '未登录')
    user_id = payload.get('sub')
    tv = payload.get('tv')
    if not user_id or tv is None:
        raise HTTPException(401, '未登录')
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT id, email, role, status, token_version FROM users WHERE id = %s', (user_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
    finally:
        conn.close()
    if not row or row[3] != 'active' or int(row[4]) != int(tv):
        raise HTTPException(401, '未登录')
    return {'id': row[0], 'email': row[1], 'role': row[2]}


def require_admin(user=Depends(current_user)):
    if user.get('role') != 'admin':
        raise HTTPException(403, '需要管理员')
    return user
