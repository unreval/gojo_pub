"""进程内限频。

登录相关的发送验证码、验证验证码不走这里，它们写在 PostgreSQL 的 auth_rate_events，
用来防暴力破解和滥发邮件。

聊天和 TTS 的限频先放在本进程内存里。web 目前只有一个进程，计数是准的。
以后如果开多个 web 进程，必须先把这里改成和登录一样写入 PostgreSQL，再放量。
"""
import threading
import time


class MemoryRateLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._hits = {}

    def allow(self, key, limit, window_seconds):
        now = time.monotonic()
        with self._lock:
            recent = [stamp for stamp in self._hits.get(key, []) if now - stamp < window_seconds]
            if len(recent) >= limit:
                self._hits[key] = recent
                return False
            recent.append(now)
            self._hits[key] = recent
            return True
