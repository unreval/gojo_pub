"""邮箱验证码登录。发码接口一律只返回 ok，避免探测邮箱是否注册。"""
import hashlib
import hmac
import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from auth import current_user, issue_token, require_admin
from db import get_conn

router = APIRouter()

_CODE_TTL = timedelta(minutes=10)
_VERIFY_LOCK = 7412003


def _normalize_email(value):
    return (value or '').strip().lower()


def _client_ip(request: Request):
    forwarded = request.headers.get('x-forwarded-for', '')
    if forwarded:
        # Caddy 会把真实地址追加在最后，不用客户端自己填的那一段。
        return forwarded.split(',')[-1].strip() or 'unknown'
    if request.client and request.client.host:
        return request.client.host
    return 'unknown'


def _pepper():
    return os.environ.get('AUTH_CODE_PEPPER', '')


def _hash_code(email, code):
    return hmac.new(_pepper().encode(), f'{email}:{code}'.encode(), hashlib.sha256).hexdigest()


def _registration_mode():
    return os.environ.get('REGISTRATION_MODE', 'invite').strip().lower() or 'invite'


def _count_since(cur, scope, subject, since):
    cur.execute(
        '''SELECT COUNT(*) FROM auth_rate_events
           WHERE scope = %s AND subject = %s AND created_at >= %s''',
        (scope, subject, since),
    )
    return cur.fetchone()[0]


@router.post('/auth/send-code')
def send_code(data: dict, request: Request):
    email = _normalize_email((data or {}).get('email'))
    if '@' not in email:
        return JSONResponse({'ok': True})
    now = datetime.now(timezone.utc)
    ip = _client_ip(request)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT pg_advisory_xact_lock(%s, hashtext(%s))', (_VERIFY_LOCK, email))
        if _count_since(cur, 'send_email', email, now - timedelta(seconds=60)) >= 1:
            conn.rollback()
            cur.close()
            conn.close()
            return JSONResponse({'error': '发送太频繁'}, status_code=429)
        if _count_since(cur, 'send_email', email, now - timedelta(days=1)) >= 10:
            conn.rollback()
            cur.close()
            conn.close()
            return JSONResponse({'error': '发送太频繁'}, status_code=429)
        if _count_since(cur, 'send_ip', ip, now - timedelta(hours=1)) >= 20:
            conn.rollback()
            cur.close()
            conn.close()
            return JSONResponse({'error': '发送太频繁'}, status_code=429)
        cur.execute(
            '''UPDATE email_codes
               SET superseded_at = now()
               WHERE email = %s AND used_at IS NULL AND superseded_at IS NULL''',
            (email,),
        )
        code = f'{secrets.randbelow(1000000):06d}'
        cur.execute(
            '''INSERT INTO email_codes (email, code_hash, expires_at)
               VALUES (%s, %s, %s)''',
            (email, _hash_code(email, code), now + _CODE_TTL),
        )
        cur.execute(
            'INSERT INTO auth_rate_events (scope, subject) VALUES (%s, %s), (%s, %s)',
            ('send_email', email, 'send_ip', ip),
        )
        conn.commit()
        cur.close()
        conn.close()
    finally:
        conn.close()
    try:
        from mailer import send_login_code
        send_login_code(email, code)
    except Exception as exc:
        logging.getLogger(__name__).error(
            'send code failed email=%s error=%s', email, type(exc).__name__,
        )
    return JSONResponse({'ok': True})


def _allow_new_user(cur, email, user_id, invite_code):
    mode = _registration_mode()
    if mode == 'closed':
        return False
    if mode == 'open':
        return True
    if mode == 'allowlist':
        allowed = {
            item.strip().lower()
            for item in os.environ.get('REGISTRATION_ALLOWLIST', '').split(',')
            if item.strip()
        }
        return email in allowed
    if not invite_code:
        return False
    cur.execute(
        '''UPDATE invite_codes
           SET used_by = %s, used_at = now()
           WHERE code = %s AND used_by IS NULL
             AND (expires_at IS NULL OR expires_at > now())
           RETURNING code''',
        (user_id, invite_code.strip()),
    )
    return cur.fetchone() is not None


@router.post('/auth/verify')
def verify_code(data: dict, request: Request):
    email = _normalize_email((data or {}).get('email'))
    code = ((data or {}).get('code') or '').strip()
    invite_code = (data or {}).get('invite_code')
    now = datetime.now(timezone.utc)
    ip = _client_ip(request)
    if '@' not in email or not code:
        return JSONResponse({'error': '验证码无效'}, status_code=400)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT pg_advisory_xact_lock(%s)', (_VERIFY_LOCK,))
        if _count_since(cur, 'verify_email', email, now - timedelta(hours=1)) >= 20:
            conn.rollback()
            cur.close()
            conn.close()
            return JSONResponse({'error': '尝试太频繁'}, status_code=429)
        if _count_since(cur, 'verify_ip', ip, now - timedelta(hours=1)) >= 60:
            conn.rollback()
            cur.close()
            conn.close()
            return JSONResponse({'error': '尝试太频繁'}, status_code=429)
        cur.execute(
            'INSERT INTO auth_rate_events (scope, subject) VALUES (%s, %s), (%s, %s)',
            ('verify_email', email, 'verify_ip', ip),
        )
        cur.execute(
            '''SELECT id, code_hash, attempts FROM email_codes
               WHERE email = %s AND used_at IS NULL AND superseded_at IS NULL
                 AND expires_at > now()
               ORDER BY created_at DESC
               LIMIT 1
               FOR UPDATE''',
            (email,),
        )
        row = cur.fetchone()
        if not row or row[2] >= 5:
            conn.commit()
            cur.close()
            conn.close()
            return JSONResponse({'error': '验证码无效'}, status_code=400)
        code_id, code_hash, attempts = row
        if not hmac.compare_digest(code_hash, _hash_code(email, code)):
            cur.execute('UPDATE email_codes SET attempts = attempts + 1 WHERE id = %s', (code_id,))
            conn.commit()
            cur.close()
            conn.close()
            return JSONResponse({'error': '验证码无效'}, status_code=400)
        cur.execute('UPDATE email_codes SET used_at = now() WHERE id = %s', (code_id,))
        cur.execute('SELECT id FROM users WHERE email = %s', (email,))
        existing = cur.fetchone()
        if existing:
            cur.execute(
                '''UPDATE users SET last_login_at = now()
                   WHERE id = %s AND status = 'active'
                   RETURNING id, email, role, token_version, status''',
                (existing[0],),
            )
            user = cur.fetchone()
            if not user:
                conn.commit()
                cur.close()
                conn.close()
                return JSONResponse({'error': '账号不可用'}, status_code=403)
            conn.commit()
            cur.close()
            conn.close()
            token = issue_token(user[0], user[3])
            return JSONResponse({'token': token, 'user': {'id': user[0], 'email': user[1], 'role': user[2]}})

        new_id = 'u_' + uuid.uuid4().hex
        role = 'user'
        cur.execute('SELECT user_id FROM admin_bootstrap')
        boot = cur.fetchone()
        legacy = os.environ.get('ADMIN_LEGACY_USER_ID', '')
        admin_email = _normalize_email(os.environ.get('ADMIN_EMAIL', ''))
        if not boot and admin_email and email == admin_email and legacy:
            cur.execute('SELECT 1 FROM users WHERE id = %s', (legacy,))
            if not cur.fetchone():
                new_id = legacy
                role = 'admin'
        cur.execute(
            '''INSERT INTO users (id, email, role)
               VALUES (%s, %s, %s)
               ON CONFLICT (email) DO NOTHING
               RETURNING id, email, role, token_version, status''',
            (new_id, email, role),
        )
        created = cur.fetchone()
        if not created:
            cur.execute(
                '''SELECT id, email, role, token_version, status FROM users WHERE email = %s''',
                (email,),
            )
            created = cur.fetchone()
            if not created or created[4] != 'active':
                conn.rollback()
                cur.close()
                conn.close()
                return JSONResponse({'error': '账号不可用'}, status_code=403)
            conn.commit()
            cur.close()
            conn.close()
            token = issue_token(created[0], created[3])
            return JSONResponse({'token': token, 'user': {'id': created[0], 'email': created[1], 'role': created[2]}})
        if role != 'admin' and not _allow_new_user(cur, email, created[0], invite_code):
            conn.rollback()
            cur.close()
            conn.close()
            return JSONResponse({'error': '现在不能注册'}, status_code=403)
        if role == 'admin':
            cur.execute(
                'INSERT INTO admin_bootstrap (singleton, user_id) VALUES (TRUE, %s)',
                (created[0],),
            )
        cur.execute('UPDATE users SET last_login_at = now() WHERE id = %s', (created[0],))
        conn.commit()
        cur.close()
        conn.close()
        token = issue_token(created[0], created[3])
        return JSONResponse({'token': token, 'user': {'id': created[0], 'email': created[1], 'role': created[2]}})
    finally:
        conn.close()


@router.get('/auth/me')
def me(user=Depends(current_user)):
    return JSONResponse({'id': user['id'], 'email': user['email'], 'role': user['role']})


@router.post('/auth/logout-all')
def logout_all(user=Depends(current_user)):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            'UPDATE users SET token_version = token_version + 1 WHERE id = %s RETURNING token_version',
            (user['id'],),
        )
        conn.commit()
        cur.close()
        conn.close()
    finally:
        conn.close()
    return JSONResponse({'ok': True})


@router.post('/admin/invite-codes')
def create_invite_codes(data: dict, user=Depends(require_admin)):
    count = int((data or {}).get('count') or 1)
    if count < 1 or count > 100:
        return JSONResponse({'error': 'count 要在 1 到 100 之间'}, status_code=400)
    codes = []
    conn = get_conn()
    try:
        cur = conn.cursor()
        for _ in range(count):
            code = secrets.token_hex(8)
            cur.execute(
                'INSERT INTO invite_codes (code, created_by) VALUES (%s, %s)',
                (code, user['id']),
            )
            codes.append(code)
        conn.commit()
        cur.close()
        conn.close()
    finally:
        conn.close()
    return JSONResponse({'codes': codes})
