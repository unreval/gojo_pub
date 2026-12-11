"""Explicit, authenticated permanent deletion; credentials never go in URLs."""
import hmac
import os
import uuid
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from psycopg2.errors import LockNotAvailable, DeadlockDetected

import auth
from character_deletion import PurgeBlocked, get_receipt, purge_character
from characters import get_owned_character
from db import get_conn

router = APIRouter()


def _bearer(authorization: str | None) -> str:
    if not authorization:
        return ''
    parts = authorization.split(' ', 1)
    if len(parts) != 2 or parts[0].lower() != 'bearer' or not parts[1].strip():
        return ''
    return parts[1].strip()


def require_delete_admin(
    authorization: str | None = Header(default=None),
    x_character_delete_key: str = Header(default=''),
):
    """管理员令牌或服务器删除凭证，二选一。凭证仍然只放在环境变量里。"""
    user = auth.resolve_token(_bearer(authorization))
    if user is not None and user.is_admin:
        return
    expected = os.environ.get('CHARACTER_DELETE_ADMIN_KEY', '')
    if len(expected) < 32:
        raise HTTPException(503, '服务器未配置永久删除管理凭证（至少32字符）')
    provided = x_character_delete_key or ''
    if not hmac.compare_digest(provided.encode(), expected.encode()):
        raise HTTPException(403, '永久删除需要服务器管理凭证')


class DeleteRequest(BaseModel):
    operation_id: uuid.UUID
    confirmed_character_id: str
    confirm_all_users: bool


@router.get('/character-deletion/capabilities', dependencies=[Depends(require_delete_admin)])
def capabilities():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT server_id FROM character_deletion_meta WHERE singleton')
            row = cur.fetchone()
            return {'protocol': 'gojo-pub-character-delete-v1', 'server_id': str(row[0]),
                    'scope': 'all_users', 'admin_configured': len(os.getenv('CHARACTER_DELETE_ADMIN_KEY', '')) >= 32}
    finally:
        conn.close()


@router.post('/characters/{character_id}/permanent-deletion', dependencies=[Depends(require_delete_admin)])
def permanent_delete(character_id: str, data: DeleteRequest):
    if data.confirmed_character_id != character_id or not data.confirm_all_users:
        raise HTTPException(400, '必须确认精确角色ID及服务器上所有用户的数据范围')
    try:
        return purge_character(character_id, data.operation_id)
    except PurgeBlocked as exc:
        message = str(exc)
    except (LockNotAvailable, DeadlockDetected):
        message = '后台写入尚未结束；请用同一操作ID查询或重试'
    # These exceptions escape only after the transaction context has rolled
    # back (or before it started). This says nothing about an EARLIER request.
    raise HTTPException(409, {
        'code': 'character_delete_rolled_back', 'message': message,
        'operation_id': str(data.operation_id), 'character_id': character_id,
    }) from None


@router.get('/character-deletions/{operation_id}', dependencies=[Depends(require_delete_admin)])
def deletion_result(operation_id: uuid.UUID):
    return get_receipt(operation_id)


@router.get('/characters/{character_id}/deletion-state')
def deletion_state(character_id: str, user: auth.User = Depends(auth.current_user)):
    # 墓碑没有主人。角色还在且属于当前用户才返回；其余情况一律 404，避免枚举已删除 id。
    if not get_owned_character(character_id, user.id):
        raise HTTPException(404, 'not found')
    return {'character_id': character_id, 'deleted': False}
