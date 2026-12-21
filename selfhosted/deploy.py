# -*- coding: utf-8 -*-
"""带版本核对的部署入口（规格 021 阶段四）。

职责：
  up        部署（docker compose up -d）后请求 /api/baseline 核对版本，不一致则回滚
  verify    只核对线上版本与 baseline.py 期望是否一致
  rollback  回滚：停容器，切回单机脚本模式
  status    打印期望版本与线上版本对照

密钥与连接参数从 .env 注入，脚本不读、不打印密钥；运行态数据走卷。
runner 可注入，便于无 Docker 的机器做演练（--dry-run）。

用法：
  python deploy.py up --url http://127.0.0.1:8000
  python deploy.py verify --url http://127.0.0.1:8000
  python deploy.py up --dry-run            # 演练：只打印 would-run，不执行 docker
  python deploy.py rollback --dry-run
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import baseline

COMPOSE_FILE = BASE / "docker-compose.yml"
ENV_FILE = BASE / ".env"


class Runner:
    """真实命令执行器。"""

    def __init__(self, dry_run=False):
        self.dry_run = dry_run
        self.calls = []

    def run(self, cmd, cwd=None):
        self.calls.append((cmd, cwd))
        if self.dry_run:
            print("  [dry-run] " + " ".join(cmd))
            return 0
        print("  $ " + " ".join(cmd))
        return subprocess.call(cmd, cwd=str(cwd or BASE))


def expected_versions():
    """期望版本：baseline.py 的权威基线，key -> version。"""
    return {m["key"]: m["version"] for m in baseline.payload()["modules"]}


def fetch_baseline(url, timeout=5):
    """请求 /api/baseline，返回 key -> version；失败抛异常。"""
    req = urllib.request.Request(url.rstrip("/") + "/api/baseline")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return {m["key"]: m["version"] for m in data.get("modules", [])}


def compare(expected, actual):
    """返回差异列表；空列表表示一致。"""
    diffs = []
    for key in expected:
        if key not in actual:
            diffs.append("%s: 缺失（期望 %s）" % (key, expected[key]))
        elif actual[key] != expected[key]:
            diffs.append("%s: 线上 %s != 期望 %s" % (key, actual[key], expected[key]))
    return diffs


def verify(url, retries=0, interval=1.0):
    """核对线上版本；返回 (是否一致, 差异列表, 实际版本)。"""
    expected = expected_versions()
    last = None
    for attempt in range(retries + 1):
        try:
            actual = fetch_baseline(url)
            diffs = compare(expected, actual)
            return (not diffs), diffs, actual
        except Exception as e:
            last = "无法读取 %s/api/baseline：%s" % (url, e)
            if attempt < retries:
                time.sleep(interval)
    return False, [last], {}


def compose_cmd(runner, *args):
    cmd = ["docker", "compose", "-f", str(COMPOSE_FILE)]
    if ENV_FILE.exists():
        cmd += ["--env-file", str(ENV_FILE)]
    cmd += list(args)
    return runner.run(cmd, cwd=BASE)


def do_up(args, runner):
    print("[1/3] 启动容器…")
    if compose_cmd(runner, "up", "-d", "--build") != 0:
        print("部署失败：容器启动命令返回非零")
        return 1
    print("[2/3] 等待服务就绪并核对版本…")
    ok, diffs, actual = verify(args.url, retries=args.retries, interval=args.interval)
    print("  期望 %s" % json.dumps(expected_versions(), ensure_ascii=False, sort_keys=True))
    print("  线上 %s" % json.dumps(actual, ensure_ascii=False, sort_keys=True))
    if ok:
        print("[3/3] 版本核对通过，部署完成")
        return 0
    print("[3/3] 版本核对失败：%s" % "; ".join(diffs))
    if not args.no_rollback:
        print("  执行回滚…")
        do_rollback(args, runner, reason="版本核对失败")
    return 2


def do_verify(args, runner):
    ok, diffs, actual = verify(args.url, retries=args.retries, interval=args.interval)
    print("期望 %s" % json.dumps(expected_versions(), ensure_ascii=False, sort_keys=True))
    print("线上 %s" % json.dumps(actual, ensure_ascii=False, sort_keys=True))
    if ok:
        print("版本核对通过")
        return 0
    print("版本核对失败：%s" % "; ".join(diffs))
    return 1


def do_status(args, runner):
    print("期望版本（baseline.py）：%s" % json.dumps(expected_versions(), ensure_ascii=False, sort_keys=True))
    try:
        actual = fetch_baseline(args.url)
        print("线上版本：%s" % json.dumps(actual, ensure_ascii=False, sort_keys=True))
    except Exception as e:
        print("线上版本：读取失败 %s" % e)


def do_rollback(args, runner, reason=""):
    if reason:
        print("回滚原因：%s" % reason)
    print("[1/2] 停止容器…")
    compose_cmd(runner, "down")
    print("[2/2] 切回单机脚本模式（保留的单机脚本不改动）…")
    if not runner.dry_run:
        print("  手动执行单机启动：python server.py（或运行 启动客服.bat）")
    else:
        print("  [dry-run] 单机脚本启动命令")
    return 0


def main():
    ap = argparse.ArgumentParser(description="带版本核对的部署入口")
    ap.add_argument("action", choices=["up", "verify", "status", "rollback"])
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--dry-run", action="store_true", help="演练：不执行 docker，不回滚")
    ap.add_argument("--no-rollback", action="store_true", help="核对失败时不回滚")
    ap.add_argument("--retries", type=int, default=5)
    ap.add_argument("--interval", type=float, default=1.0)
    args = ap.parse_args()

    runner = Runner(dry_run=args.dry_run)
    if args.action == "up":
        return do_up(args, runner)
    if args.action == "verify":
        return do_verify(args, runner)
    if args.action == "status":
        do_status(args, runner)
        return 0
    if args.action == "rollback":
        return do_rollback(args, runner)
    return 1


if __name__ == "__main__":
    sys.exit(main())
