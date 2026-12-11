"""账号、会话、邀请码。

令牌只在签发时以明文返回，数据库存 sha256。
密码用 hashlib.scrypt，参数写在哈希字符串里，登录时发现是旧参数就重新哈希。
"""
import hashlib
import hmac
import re
import secrets
import threading
import uuid
from datetime import datetime, timezone

from psycopg2 import errors as pg_errors

from fastapi import Depends, Header, HTTPException

from db import get_conn

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 5
SCRYPT_DKLEN = 64
SCRYPT_MAXMEM = 64 * 1024 * 1024
SALT_BYTES = 16
SESSION_DAYS = 30
USERNAME_RE = re.compile(r'^[a-z0-9_]{3,32}$')
LOGIN_FAIL = '用户名或密码错误'
_SCRYPT_SLOTS = threading.Semaphore(4)

# 用户不存在时拿来比对的固定哈希。明文不保留，只为了让失败路径也跑一次 scrypt。
_DUMMY_HASH = (
    'scrypt$n=16384,r=8,p=5$'
    '00112233445566778899aabbccddeeff$'
    '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef'
    '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef'
)


class AuthError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class User:
    def __init__(self, id, username, is_admin, disabled=False):
        self.id = id
        self.username = username
        self.is_admin = bool(is_admin)
        self.disabled = bool(disabled)

    def public(self):
        return {'id': self.id, 'username': self.username, 'is_admin': self.is_admin}


def init_auth_tables():
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute('''CREATE TABLE IF NOT EXISTS users (
                id            TEXT PRIMARY KEY,
                username      TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                is_admin      BOOLEAN NOT NULL DEFAULT false,
                disabled      BOOLEAN NOT NULL DEFAULT false,
                created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
            )''')
            cur.execute('''CREATE TABLE IF NOT EXISTS auth_sessions (
                token_hash    TEXT PRIMARY KEY,
                user_id       TEXT NOT NULL REFERENCES users(id),
                created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
                expires_at    TIMESTAMPTZ NOT NULL,
                last_used_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
                device        TEXT
            )''')
            cur.execute('''CREATE INDEX IF NOT EXISTS idx_auth_sessions_user
                            ON auth_sessions(user_id)''')
            cur.execute('''CREATE TABLE IF NOT EXISTS invite_codes (
                code_hash     TEXT PRIMARY KEY,
                created_by    TEXT,
                max_uses      INTEGER NOT NULL DEFAULT 1,
                used_count    INTEGER NOT NULL DEFAULT 0,
                expires_at    TIMESTAMPTZ,
                note          TEXT
            )''')
    finally:
        conn.close()


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    with _SCRYPT_SLOTS:
        return hashlib.scrypt(
            password.encode('utf-8'), salt=salt, n=n, r=r, p=p,
            dklen=SCRYPT_DKLEN, maxmem=SCRYPT_MAXMEM,
        )


def _parse_hash(stored: str):
    try:
        kind, params, salt_hex, hash_hex = stored.split('$')
        if kind != 'scrypt':
            raise ValueError('kind')
        got = {}
        for part in params.split(','):
            key, value = part.split('=')
            got[key] = int(value)
        return got['n'], got['r'], got['p'], bytes.fromhex(salt_hex), bytes.fromhex(hash_hex)
    except (ValueError, KeyError):
        raise AuthError(500, '密码哈希无法识别')


def hash_password(password: str, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _scrypt(password, salt, n, r, p)
    return f'scrypt$n={n},r={r},p={p}${salt.hex()}${digest.hex()}'


def verify_password(password: str, stored: str) -> bool:
    n, r, p, salt, expected = _parse_hash(stored)
    digest = _scrypt(password, salt, n, r, p)
    return hmac.compare_digest(digest, expected)


def needs_rehash(stored: str) -> bool:
    n, r, p, _salt, _expected = _parse_hash(stored)
    return (n, r, p) != (SCRYPT_N, SCRYPT_R, SCRYPT_P)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _check_username(username: str) -> str:
    name = (username or '').strip().lower()
    if not USERNAME_RE.match(name):
        raise AuthError(400, '用户名需要 3 到 32 位小写字母、数字或下划线')
    return name


def _check_password(password: str):
    if not isinstance(password, str) or not 8 <= len(password) <= 256:
        raise AuthError(400, '密码长度需要 8 到 256 位')


def _new_user_id() -> str:
    return 'u_' + uuid.uuid4().hex


def _issue_session(cur, user_id: str, device: str | None) -> str:
    token = secrets.token_urlsafe(32)
    cur.execute(
        '''INSERT INTO auth_sessions (token_hash, user_id, expires_at, device)
           VALUES (%s, %s, now() + interval '30 days', %s)''',
        (hash_token(token), user_id, (device or '')[:200] or None),
    )
    return token


def create_invite(uses: int, days: int, note: str = '', created_by: str | None = None) -> str:
    if uses < 1 or days < 1:
        raise AuthError(400, '邀请码的次数和天数至少为 1')
    code = secrets.token_urlsafe(18)
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO invite_codes (code_hash, created_by, max_uses, expires_at, note)
                   VALUES (%s, %s, %s, now() + (%s || ' days')::interval, %s)''',
                (hash_token(code), created_by, uses, str(int(days)), note or None),
            )
    finally:
        conn.close()
    return code


def register(invite_code: str, username: str, password: str, device: str | None = None):
    name = _check_username(username)
    _check_password(password)
    if not invite_code:
        raise AuthError(400, '邀请码无效')
    conn = get_conn()
    try:
        cur = conn.cursor()
        try:
            cur.execute(
                '''SELECT max_uses, used_count, expires_at
                   FROM invite_codes WHERE code_hash = %s FOR UPDATE''',
                (hash_token(invite_code),),
            )
            row = cur.fetchone()
            if not row:
                raise AuthError(400, '邀请码无效')
            max_uses, used_count, expires_at = row
            now = datetime.now(timezone.utc)
            if expires_at is not None and expires_at <= now:
                raise AuthError(400, '邀请码无效')
            if used_count >= max_uses:
                raise AuthError(400, '邀请码无效')
            cur.execute('SELECT 1 FROM users WHERE username = %s', (name,))
            if cur.fetchone():
                raise AuthError(409, '用户名已存在')
            user_id = _new_user_id()
            cur.execute(
                '''INSERT INTO users (id, username, password_hash)
                   VALUES (%s, %s, %s)''',
                (user_id, name, hash_password(password)),
            )
            cur.execute(
                '''UPDATE invite_codes SET used_count = used_count + 1
                   WHERE code_hash = %s''',
                (hash_token(invite_code),),
            )
            token = _issue_session(cur, user_id, device)
            conn.commit()
        except AuthError:
            conn.rollback()
            raise
        except pg_errors.UniqueViolation:
            conn.rollback()
            raise AuthError(409, '用户名已存在')
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
    finally:
        conn.close()
    return {'token': token, 'user': {'id': user_id, 'username': name, 'is_admin': False}}


def _login_fail():
    raise AuthError(401, LOGIN_FAIL)


def login(username: str, password: str, device: str | None = None):
    name = (username or '').strip().lower()
    password = password if isinstance(password, str) else ''
    conn = get_conn()
    try:
        cur = conn.cursor()
        try:
            cur.execute(
                'SELECT id, username, password_hash, is_admin, disabled FROM users WHERE username = %s',
                (name,),
            )
            row = cur.fetchone()
            stored = row[2] if row else _DUMMY_HASH
            # 长度不合法也照样跑 scrypt，避免用耗时区分“没这个人”和“密码太短”。
            ok = False
            try:
                ok = verify_password(password, stored)
            except AuthError:
                ok = False
            if not row or not ok or not 8 <= len(password) <= 256 or row[4]:
                _login_fail()
            user_id, uname, stored, is_admin, _disabled = row
            if needs_rehash(stored):
                cur.execute(
                    'UPDATE users SET password_hash = %s WHERE id = %s',
                    (hash_password(password), user_id),
                )
            token = _issue_session(cur, user_id, device)
            conn.commit()
        except AuthError:
            conn.rollback()
            raise
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
    finally:
        conn.close()
    return {
        'token': token,
        'user': {'id': user_id, 'username': uname, 'is_admin': bool(is_admin)},
    }


def resolve_token(token: str) -> User | None:
    if not token:
        return None
    conn = get_conn()
    try:
        cur = conn.cursor()
        try:
            cur.execute(
                '''SELECT u.id, u.username, u.is_admin, u.disabled, s.expires_at
                   FROM auth_sessions s JOIN users u ON u.id = s.user_id
                   WHERE s.token_hash = %s''',
                (hash_token(token),),
            )
            row = cur.fetchone()
            if not row:
                return None
            user_id, username, is_admin, disabled, expires_at = row
            now = datetime.now(timezone.utc)
            if disabled or expires_at <= now:
                return None
            cur.execute(
                '''UPDATE auth_sessions SET last_used_at = now()
                   WHERE token_hash = %s AND last_used_at < now() - interval '1 hour' ''',
                (hash_token(token),),
            )
            conn.commit()
            return User(user_id, username, is_admin, disabled)
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
    finally:
        conn.close()


def revoke_token(token: str):
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute('DELETE FROM auth_sessions WHERE token_hash = %s', (hash_token(token),))
    finally:
        conn.close()


def revoke_other_sessions(user_id: str, keep_token: str):
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                'DELETE FROM auth_sessions WHERE user_id = %s AND token_hash <> %s',
                (user_id, hash_token(keep_token)),
            )
    finally:
        conn.close()


def revoke_all_sessions(user_id: str):
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute('DELETE FROM auth_sessions WHERE user_id = %s', (user_id,))
    finally:
        conn.close()


def change_password(user: User, token: str, old_password: str, new_password: str):
    _check_password(new_password)
    conn = get_conn()
    try:
        cur = conn.cursor()
        try:
            cur.execute('SELECT password_hash, disabled FROM users WHERE id = %s', (user.id,))
            row = cur.fetchone()
            if not row or row[1] or not verify_password(old_password or '', row[0]):
                raise AuthError(401, LOGIN_FAIL)
            cur.execute(
                'UPDATE users SET password_hash = %s WHERE id = %s',
                (hash_password(new_password), user.id),
            )
            cur.execute(
                'DELETE FROM auth_sessions WHERE user_id = %s AND token_hash <> %s',
                (user.id, hash_token(token)),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
    finally:
        conn.close()


def _bearer(authorization: str | None) -> str:
    if not authorization:
        return ''
    parts = authorization.split(' ', 1)
    if len(parts) != 2 or parts[0].lower() != 'bearer' or not parts[1].strip():
        return ''
    return parts[1].strip()


def current_user(authorization: str | None = Header(default=None)) -> User:
    user = resolve_token(_bearer(authorization))
    if user is None:
        raise HTTPException(status_code=401, detail='未登录')
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail='需要管理员')
    return user


def create_admin(username: str, user_id: str | None = None) -> str:
    """建管理员并返回一次性明文密码。"""
    name = _check_username(username)
    password = secrets.token_urlsafe(18)
    uid = (user_id or '').strip() or _new_user_id()
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''INSERT INTO users (id, username, password_hash, is_admin)
                   VALUES (%s, %s, %s, true)''',
                (uid, name, hash_password(password)),
            )
    except pg_errors.UniqueViolation:
        raise AuthError(409, '用户名已存在')
    finally:
        conn.close()
    return password


def reset_password(username: str) -> str:
    name = _check_username(username)
    password = secrets.token_urlsafe(18)
    conn = get_conn()
    try:
        cur = conn.cursor()
        try:
            cur.execute('SELECT id FROM users WHERE username = %s', (name,))
            row = cur.fetchone()
            if not row:
                raise AuthError(404, '没有这个用户')
            cur.execute(
                'UPDATE users SET password_hash = %s WHERE id = %s',
                (hash_password(password), row[0]),
            )
            cur.execute('DELETE FROM auth_sessions WHERE user_id = %s', (row[0],))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
    finally:
        conn.close()
    return password


def user_is_active(user_id: str) -> bool:
    """账号不存在或已禁用时，后台不再替他生成内容、也不再推送。"""
    if not user_id:
        return False
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT disabled FROM users WHERE id = %s', (user_id,))
        row = cur.fetchone()
        cur.close()
        return bool(row) and not row[0]
    finally:
        conn.close()


def set_disabled(username: str, disabled: bool):
    name = _check_username(username)
    conn = get_conn()
    try:
        cur = conn.cursor()
        try:
            cur.execute('SELECT id FROM users WHERE username = %s', (name,))
            row = cur.fetchone()
            if not row:
                raise AuthError(404, '没有这个用户')
            cur.execute('UPDATE users SET disabled = %s WHERE id = %s', (disabled, row[0]))
            if disabled:
                cur.execute('DELETE FROM auth_sessions WHERE user_id = %s', (row[0],))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
    finally:
        conn.close()


def session_count(user_id: str) -> int:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT count(*) FROM auth_sessions WHERE user_id = %s', (user_id,))
            return cur.fetchone()[0]
    finally:
        conn.close()


def expire_session(token: str):
    """测试用：把这条会话的到期时间改到过去。"""
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                '''UPDATE auth_sessions SET expires_at = now() - interval '1 minute'
                   WHERE token_hash = %s''',
                (hash_token(token),),
            )
    finally:
        conn.close()
