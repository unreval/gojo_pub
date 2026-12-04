"""登录限流记录的每日清理。只在 worker 里启动。"""
import threading
import time

_thread = None


def start_auth_maintenance():
    global _thread
    if _thread is not None and _thread.is_alive():
        return

    def _loop():
        while True:
            try:
                from auth_db import purge_old_auth_rate_events
                purge_old_auth_rate_events()
            except Exception as exc:
                print(f'[auth] 清理限流记录失败：{exc}')
            time.sleep(24 * 3600)

    _thread = threading.Thread(target=_loop, name='auth-maintenance', daemon=True)
    _thread.start()
