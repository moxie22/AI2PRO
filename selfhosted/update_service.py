# -*- coding: utf-8 -*-
"""单服务独立更新（规格 021 阶段四）。

源码已从镜像烘死改为卷挂载覆盖（services/ 与 public/ 整目录挂载）。
因此：
  - 前端改动（views/*.html|js|css、style*.css、app*.js）：刷新浏览器即生效，
    网关的 admin_view 缓存按文件 mtime 自动失效；无需重启任何容器。
  - 后端改动（services/*.py）：只重启对应服务容器，其它服务不受影响。
  - 共享模块（根级 db.py/tools.py/products.py 等）或依赖变更（requirements.txt）：
    不在单服务更新范围，需走 deploy.py up 全量重建。

用法：
  python update_service.py chat            # 只重启 chat 服务
  python update_service.py product         # 只重启 product 服务
  python update_service.py gateway         # 只重启网关（路由/静态逻辑改动）
  python update_service.py frontend        # 前端改动：清缓存提示，无需重启
  python update_service.py --list          # 列出可更新服务
  python update_service.py product --dry-run
"""
import argparse
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent

# 服务名 -> compose 服务键。前端刷新不需要重启；共享模块需全量重建（不在此列）。
SERVICES = {
    "gateway": "gateway",
    "chat": "chat",
    "kb": "kb",
    "product": "product",
    "admin": "admin",
    "go": "go",
}
# 服务代码挂载点：确认 compose 真的挂了 services，避免"以为能热更其实没挂"
SERVICE_MOUNT_LINUX = "./services:/app/services"
SERVICE_MOUNT_WIN = "./services:C:/app/services"


class Runner:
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


def pick_compose():
    """服务器上用 Windows compose；存在哪个用哪个，Windows 优先。"""
    win = BASE / "docker-compose.windows.yml"
    lin = BASE / "docker-compose.yml"
    return (win, "docker-compose") if win.exists() else (lin, "docker-compose")


def mount_ok():
    """两套 compose 至少有一套挂了 services 目录。"""
    for f in ("docker-compose.yml", "docker-compose.windows.yml"):
        p = BASE / f
        if p.exists():
            txt = p.read_text(encoding="utf-8")
            if SERVICE_MOUNT_LINUX in txt or SERVICE_MOUNT_WIN in txt:
                return True
    return False


def do_restart(name, runner):
    if not mount_ok():
        print("拒绝重启：compose 未挂载 services 目录，改代码不会生效，请改用 deploy.py up 全量重建")
        return 2
    compose_file, _ = pick_compose()
    cmd = ["docker", "compose", "-f", str(compose_file)]
    env = BASE / ".env"
    if env.exists():
        cmd += ["--env-file", str(env)]
    cmd += ["restart", SERVICES[name]]
    rc = runner.run(cmd, cwd=BASE)
    if rc != 0:
        print("重启失败：%s" % name)
        return 1
    print("已重启 %s（其它服务未受影响）" % name)
    return 0


def do_frontend(runner):
    print("前端文件通过卷实时挂载：保存 views/*.html|js|css 后刷新浏览器即生效。")
    print("若页面未更新，强制刷新（Ctrl+F5）；网关按文件 mtime 自动重建缓存，无需重启。")
    if not runner.dry_run:
        print("未重启任何容器。")
    return 0


def main():
    ap = argparse.ArgumentParser(description="单服务独立更新")
    ap.add_argument("target", nargs="?", help="服务名，或 frontend；--list 时省略")
    ap.add_argument("--dry-run", action="store_true", help="演练：不执行 docker")
    ap.add_argument("--list", action="store_true", help="列出可更新目标")
    args = ap.parse_args()

    if args.list:
        print("后端服务（重启单个容器）：" + ", ".join(sorted(SERVICES)))
        print("前端（刷新即生效）：frontend")
        print("共享模块/依赖变更：不用本脚本，走 deploy.py up 全量重建")
        return 0

    if not args.target:
        ap.error("请指定服务名，或用 --list 查看")

    runner = Runner(dry_run=args.dry_run)
    if args.target == "frontend":
        return do_frontend(runner)
    if args.target in SERVICES:
        return do_restart(args.target, runner)
    ap.error("未知目标：%s（用 --list 查看）" % args.target)
    return 1


if __name__ == "__main__":
    sys.exit(main())
