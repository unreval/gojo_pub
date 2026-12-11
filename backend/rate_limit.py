"""进程内令牌桶。线程安全。

只删已经能补满的桶。多进程时各算各的，换成共享存储（PostgreSQL 即可）之前只能单进程。
"""
import threading
import time

from fastapi.responses import JSONResponse

_LOCK = threading.Lock()
_BUCKETS = {}
_STREAMS = {}
_LAST_SWEEP = 0.0
_SWEEP_EVERY = 600


def _now():
    return time.monotonic()

# (名字, 次数, 窗口秒数)
CHAT = ('chat', 12, 60)
TTS = ('tts', 30, 60)
LOGIN_IP = ('login-ip', 10, 60)
LOGIN_NAME = ('login-name', 10, 15 * 60)
REGISTER_IP = ('register-ip', 5, 3600)
PASSWORD = ('password', 5, 3600)
ADMIN = ('admin', 5, 60)


def reset():
    global _LAST_SWEEP
    with _LOCK:
        _BUCKETS.clear()
        _STREAMS.clear()
        _LAST_SWEEP = 0.0


def _full_after(spec):
    """从空桶补到满额度要多少秒：容量 / 回复速率。"""
    amount, per_seconds = spec
    rate = amount / per_seconds
    return amount / rate


def _sweep(now):
    global _LAST_SWEEP
    if now - _LAST_SWEEP < _SWEEP_EVERY:
        return
    _LAST_SWEEP = now
    stale = []
    for key, bucket in _BUCKETS.items():
        spec, _tokens, updated = bucket
        if now - updated >= _full_after(spec):
            stale.append(key)
    for key in stale:
        del _BUCKETS[key]


def allow(key, amount, per_seconds):
    """取走 1 个令牌。不够就返回 (False, 要等的秒数)。"""
    now = _now()
    with _LOCK:
        _sweep(now)
        bucket = _BUCKETS.get(key)
        if bucket is None or bucket[0] != (amount, per_seconds):
            bucket = [(amount, per_seconds), float(amount), now]
            _BUCKETS[key] = bucket
        _spec, tokens, updated = bucket
        tokens = min(float(amount), tokens + (now - updated) * (amount / per_seconds))
        if tokens < 1:
            wait = (1 - tokens) * (per_seconds / amount)
            bucket[1] = tokens
            bucket[2] = now
            return False, max(1, int(wait + 0.999))
        bucket[1] = tokens - 1
        bucket[2] = now
        return True, 0


def hit(kind, identity):
    name, amount, per_seconds = kind
    return allow(f'{name}:{identity}', amount, per_seconds)


def reject(kind, identity):
    ok, retry_after = hit(kind, identity)
    if ok:
        return None
    return JSONResponse(
        {'error': '请求过于频繁'},
        status_code=429,
        headers={'Retry-After': str(retry_after)},
    )


def acquire_stream(user_id):
    """每人同时最多 2 个流式回复。占不到就返回 429。"""
    with _LOCK:
        current = _STREAMS.get(user_id, 0)
        if current >= 2:
            return JSONResponse(
                {'error': '请求过于频繁'},
                status_code=429,
                headers={'Retry-After': '1'},
            )
        _STREAMS[user_id] = current + 1
        return None


def release_stream(user_id):
    with _LOCK:
        current = _STREAMS.get(user_id, 0) - 1
        if current <= 0:
            _STREAMS.pop(user_id, None)
        else:
            _STREAMS[user_id] = current
