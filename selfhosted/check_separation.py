# -*- coding: utf-8 -*-
"""规格 022 前后端完全分离静态验证。不产截图，全部静态/结构断言。

- 前端工程：源码骨架、7 视图组件、ui.css 令牌、设计令牌不丢
- 构建产物 dist：index.html 引用、模块分块、widget/媒体静态资源
- 路由边界：/ 首页、/chat 重定向首页（客服统一走悬浮组件）、/admin/{view}、/api/*
- 后端纯 API：网关默认不服务静态，回滚开关保留
- Caddy：8000 单入口，/api 反代 8100，history 回退
- 版本基线：FRONT 模块 FRONT1.0.0.4
- 仓库边界：node_modules/dist 不进仓库，密钥不进前端源码
"""
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
sys.path.insert(0, str(BASE))
import baseline

ok = 0


def check(name, cond, detail=""):
    global ok
    assert cond, "FAIL %s %s" % (name, detail)
    ok += 1
    print("  ok  %s" % name)


def main():
    FE = ROOT / "frontend"
    SRC = FE / "src"

    print("== 前端工程骨架 ==")
    for f in ("package.json", "vite.config.js", "index.html", "src/main.js", "src/router.js"):
        check("存在 " + f, (FE / f).exists())
    pkg = (FE / "package.json").read_text(encoding="utf-8")
    check("依赖 vue3", '"vue"' in pkg and '"vue-router"' in pkg)
    check("依赖 vite6", '"vite"' in pkg)
    check("构建脚本 build", '"build": "vite build"' in pkg)

    print("== 视图组件 ==")
    for v in ("HomeView", "AdminView"):
        check("页面组件 " + v, (SRC / "views" / (v + ".vue")).exists())
    check("独立 chat 页已关闭", not (SRC / "views" / "ChatView.vue").exists())
    for v in ("OverviewView", "ServiceView", "ConversationView", "ProductsView", "GovernanceView",
              "OntologyView", "KbView", "ToolsView"):
        check("后台视图 " + v, (SRC / "views" / "admin" / (v + ".vue")).exists())
    check("分页公共组件", (SRC / "components" / "Pager.vue").exists())
    check("全局状态层", (SRC / "store.js").exists())
    check("接口封装层", (SRC / "api.js").exists())
    check("widget 加载器", (SRC / "widget.js").exists())

    print("== 设计令牌迁入 ==")
    ui_src = (BASE / "public" / "ui.css").read_bytes()
    ui_dst = (SRC / "styles" / "ui.css").read_bytes()
    check("ui.css 逐字节一致", ui_src == ui_dst)
    for tok in ("--color-primary", "#3370ff", "--ant-color-primary", "--font-size-metric"):
        check("令牌保留 " + tok, tok in ui_dst.decode("utf-8"))

    print("== 路由边界 ==")
    router = (SRC / "router.js").read_text(encoding="utf-8")
    check("history 模式", "createWebHistory" in router)
    check("首页路径 /", "path: '/'" in router)
    check("对话路径 /chat 重定向首页", "path: '/chat', redirect: '/'" in router)
    check("后台入口 /admin", "path: '/admin'" in router)
    check("后台视图 /admin/:view", "path: '/admin/:view'" in router)
    check("首页视频别名回退", "'/home.html', redirect: '/'" in router)
    check("首页别名回退", "'/index.html', redirect: '/'" in router)

    print("== API 边界 ==")
    api = (SRC / "api.js").read_text(encoding="utf-8")
    for p in ("/api/config", "/api/tools", "/api/status", "/api/baseline",
              "/api/chat", "/api/tool/test", "/api/kb", "/api/kb/search",
              "/api/ontology/list", "/api/ontology/search", "/api/products",
              "/api/products/detail", "/api/conversations", "/api/conversations/detail"):
        check("接口路径 " + p, ("'" + p) in api or ('"' + p) in api)
    check("token 头 X-Admin-Token", "X-Admin-Token" in api)

    print("== 构建产物 dist ==")
    DIST = FE / "dist"
    if DIST.exists():
        idx = (DIST / "index.html").read_text(encoding="utf-8")
        check("dist index 有 app 挂载", 'id="app"' in idx)
        check("dist 引用模块 js", "assets/" in idx and ".js" in idx)
        check("dist 引用 css", ".css" in idx)
        assets = list((DIST / "assets").glob("*"))
        check("dist 有 JS 分块", any(f.suffix == ".js" for f in assets))
        check("dist 有 CSS", any(f.suffix == ".css" for f in assets))
        check("widget 静态资源", (DIST / "widget.js").exists())
        check("earth.gif 静态资源", (DIST / "earth.gif").exists())
        check("vue 分块独立", any(f.name.startswith("vue-") for f in assets))
    else:
        print("  -- dist 未构建（本地 npm run build 后重跑本脚本可校验产物）")

    print("== 后端纯 API ==")
    gw = (BASE / "services" / "gateway.py").read_text(encoding="utf-8")
    check("网关默认端口 8100", 'PORT = int(os.environ.get("PORT", "8100"))' in gw)
    check("纯 API 默认不服务静态", 'STATIC_FALLBACK = os.environ.get("STATIC_FALLBACK", "off")' in gw)
    check("回滚开关保留", 'STATIC_FALLBACK", "off").strip().lower() == "on"' in gw)
    check("非 API 请求 404", 'self._send(404, {"error": "not found"})' in gw)
    check("仅 /api 路由转发", "route_service(path)" in gw)
    check("admin_view 回滚保留", "import admin_view" in gw and (BASE / "admin_view.py").exists())

    print("== Caddy 单入口 ==")
    caddyfile = (BASE / "Caddyfile").read_text(encoding="utf-8")
    check("监听 8000", ":8000" in caddyfile)
    check("静态 root 指向 dist", "C:\\cs-bot\\web\\dist" in caddyfile)
    check("/api 反代 8100", "handle /api/*" in caddyfile and "reverse_proxy 127.0.0.1:8100" in caddyfile)
    check("history 回退 index.html", "try_files {path} /index.html" in caddyfile)
    check("widget 静态放行", "handle /widget.js" in caddyfile)
    check("开机自启脚本", (BASE / "setup_caddy.ps1").exists())

    print("== 版本基线 ==")
    payload = {m["key"]: m["version"] for m in baseline.payload()["modules"]}
    check("FRONT 模块存在", "front" in payload)
    check("FRONT 版本 FRONT1.0.0.4", payload["front"] == "FRONT1.0.0.4")
    # 规格 025/026 推进 WORK/CHAT；规格 027/028 推进 ITEM/FLOW，前端保持 FRONT1.0.0.4
    check("基线符合规格 025/026/027/028",
          payload["workspace"] == "WORK1.0.1.7" and payload["service"] == "CHAT1.0.0.8"
          and payload["product"] == "ITEM1.0.0.9" and payload["orchestration"] == "FLOW1.0.0.7")
    check("系统管理基线 SYST1.0.0.9", payload.get("system") == "SYST1.0.0.9")

    print("== 仓库边界 ==")
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    check("node_modules 排除", "frontend/node_modules/" in gi)
    check("dist 排除", "frontend/dist/" in gi)
    fe_src = "\n".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*") if p.is_file())
    check("前端源码无 sk- 密钥", "sk-" not in fe_src)
    check("前端源码无 ADMIN_TOKEN 明文", "change-me" not in fe_src)

    print("== 容器代码打包完整性 ==")
    # 服务代码 import 的根级模块，必须在两个 Dockerfile 的 COPY 清单里都出现，
    # 否则容器启动即 ModuleNotFoundError（025 visitlog.py 曾漏 COPY 导致 admin/chat 崩溃）。
    root_modules = {"db", "migrate", "rag", "embedding", "products", "ontology_tool",
                    "tools", "server", "docparse", "admin_view", "baseline", "visitlog",
                    "product_center", "product_import", "governance_center", "product_open_api"}
    for df in ("Dockerfile", "Dockerfile.windows"):
        text = (BASE / df).read_text(encoding="utf-8")
        copy_lines = "\n".join(l for l in text.splitlines() if l.strip().startswith("COPY ") and ".py" in l)
        for mod in sorted(root_modules):
            check("%s COPY %s.py" % (df, mod), re.search(r"\b%s\.py\b" % mod, copy_lines) is not None)

    print("\n规格 022 静态验证全部通过：%d 项断言" % ok)


if __name__ == "__main__":
    main()
