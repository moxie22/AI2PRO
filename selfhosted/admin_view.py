# -*- coding: utf-8 -*-
"""后台入口组装器（规格 021 阶段三）。

按视图把拆分的片段组装成完整后台 HTML，对外与单体 admin.html 逐字节一致。
源码物理拆成外壳 + 7 视图片段 + 样式 + 脚本，协作人改不同文件互不冲突；
入口路径 /admin、/admin.html 不变。

回滚开关：环境变量 ADMIN_SHELL=off 时网关改走原单体 admin.html。
"""
import os
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent / "public"
ADMIN_DIR = PUBLIC / "admin"
MONO = PUBLIC / "admin.html"

S_STYLE = "{{CS_STYLE}}"
S_VIEWS = "{{CS_VIEWS}}"
S_SCRIPT = "{{CS_SCRIPT}}"
VIEW_FILES = [
    "01-overview.html", "02-service.html", "03-products.html",
    "04-governance.html", "05-ontology.html", "06-kb.html", "07-tools.html",
]
# history 路由的合法视图名（/admin/{view}），与前端 app.js 的 VALID_VIEWS 一致
VIEW_NAMES = ["overview", "service", "products", "governance", "ontology", "kb", "tools"]

_cache = {"sig": None, "body": None}


def shell_enabled():
    """拆分入口是否启用；ADMIN_SHELL=off 时回退单体文件。"""
    return os.environ.get("ADMIN_SHELL", "on").strip().lower() != "off"


def _read_bytes(p):
    return p.read_bytes()


def _signature():
    files = [ADMIN_DIR / "shell.html", ADMIN_DIR / "style.css", ADMIN_DIR / "app.js"]
    files += [ADMIN_DIR / "views" / f for f in VIEW_FILES]
    sig = []
    for f in files:
        st = f.stat()
        sig.append((str(f), st.st_size, st.st_mtime_ns))
    return tuple(sig)


def render():
    """返回组装后的后台 HTML 字节；文件无变化时用缓存。"""
    sig = _signature()
    if _cache["sig"] == sig and _cache["body"] is not None:
        return _cache["body"]

    shell = _read_bytes(ADMIN_DIR / "shell.html").decode("utf-8")
    style = _read_bytes(ADMIN_DIR / "style.css").decode("utf-8")
    views = "".join(_read_bytes(ADMIN_DIR / "views" / f).decode("utf-8") for f in VIEW_FILES)
    script = _read_bytes(ADMIN_DIR / "app.js").decode("utf-8")

    html = (shell.replace(S_STYLE, style)
                 .replace(S_VIEWS, views)
                 .replace(S_SCRIPT, script))
    body = html.encode("utf-8")
    _cache["sig"] = sig
    _cache["body"] = body
    return body


def render_mono():
    """回滚入口：原单体快照字节。

    单体文件已从公开仓库移除（协作人只改拆分文件，避免同改一份大 HTML）；
    本地/服务器磁盘保留快照供应急回滚。快照缺失时降级到组装结果，保证开关不会 500。
    """
    if MONO.exists():
        return _read_bytes(MONO)
    return render()


def dispatch():
    """按开关返回入口字节。"""
    return render() if shell_enabled() else render_mono()
