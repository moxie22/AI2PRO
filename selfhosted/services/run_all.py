# -*- coding: utf-8 -*-
"""一键启动服务拆分模式：四个业务服务 + 统一网关。

本地验证用。Ctrl+C 时统一关闭所有子进程。
单体 server.py 不由此脚本启动——它是回滚开关，单独运行。
"""
import os
import sys
import time
import signal
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent

# 先起业务服务，再起网关；网关起来前转发会短暂 502，属正常。
SCRIPTS = [
    "chat_service.py",
    "kb_service.py",
    "product_service.py",
    "admin_service.py",
    "file_service.py",
    "gateway.py",
]

procs = []


def stop_all(*_):
    print("\nstopping all services...")
    for p in procs:
        if p.poll() is None:
            p.terminate()
    for p in procs:
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
    print("all stopped")


def main():
    signal.signal(signal.SIGINT, stop_all)
    signal.signal(signal.SIGTERM, stop_all)
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    for script in SCRIPTS:
        p = subprocess.Popen([sys.executable, script], cwd=str(HERE), env=env)
        procs.append(p)
        print("started %s (pid %d)" % (script, p.pid))
        time.sleep(0.4)
    print("all services up. Ctrl+C to stop.")
    try:
        for p in procs:
            p.wait()
    except KeyboardInterrupt:
        stop_all()


if __name__ == "__main__":
    main()
