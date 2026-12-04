"""后台任务进程。日记、主动消息、memory_jobs 只在这里跑。

整个部署只能起一个本进程。多开会重复调用 LLM。
"""
import signal
import time


def main():
    from auth import assert_runtime_config
    from gojo_server import init_all, start_background_jobs
    assert_runtime_config()
    init_all()
    start_background_jobs()
    print('[worker] 后台任务已启动', flush=True)

    def _on_sigterm(signum, _frame):
        print('[worker] 收到 SIGTERM，退出', flush=True)
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _on_sigterm)
    while True:
        time.sleep(60)


if __name__ == '__main__':
    main()
