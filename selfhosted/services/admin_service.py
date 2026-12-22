# -*- coding: utf-8 -*-
"""后台管理服务：配置读写、运行快照、版本基线。

/api/config、/api/status、/api/baseline。
build_status 逻辑与 server.py 一致，START_TIME 用本服务进程启动时间。
"""
import json
import time
import datetime
from urllib.parse import urlparse
from http.server import ThreadingHTTPServer

from common import (
    ServiceHandler, SERVICE_PORTS, SERVICE_BIND, ADMIN_TOKEN, CONFIG_FILE, KB_FILE,
    DEFAULT_CONFIG, DEEPSEEK_KEY, load_config, save_config,
)
import tools
import rag
import ontology_tool
import baseline
import visitlog

START_TIME = time.time()


def build_status():
    """给驾驶舱总览用的运行快照，全部只读，不需要口令。"""
    cfg = load_config()
    kb_items = rag.load(KB_FILE)
    checks = {
        "客服名称": bool(str(cfg.get("bot_name", "")).strip()),
        "欢迎语": bool(str(cfg.get("welcome", "")).strip()),
        "知识库": bool(kb_items),
        "模型": bool(str(cfg.get("model", "")).strip()),
    }
    enabled = set(cfg.get("tools_enabled", []))
    by_cat = {}
    for t in tools.catalog():
        c = t["category"]
        slot = by_cat.setdefault(c, {"total": 0, "enabled": 0})
        slot["total"] += 1
        if t["name"] in enabled:
            slot["enabled"] += 1
    updated = None
    if CONFIG_FILE.exists():
        updated = datetime.datetime.fromtimestamp(
            CONFIG_FILE.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    status = {
        "ok": True,
        "now": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "uptime": int(time.time() - START_TIME),
        "key_ready": bool(DEEPSEEK_KEY),
        "kb": {"count": len(kb_items), "ready": len(kb_items) > 0},
        "ontology": {"count": ontology_tool.count(), "ready": ontology_tool.count() > 0},
        "config": {
            "checks": checks,
            "done": sum(1 for v in checks.values() if v),
            "total": len(checks),
            "updated_at": updated,
        },
        "tools": {
            "total": len(tools.TOOLS),
            "enabled": len(enabled),
            "by_category": by_cat,
        },
    }
    status["dashboard"] = visitlog.dashboard_stats(status)
    return status


class Handler(ServiceHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/config":
            self._send(200, load_config())
        elif path == "/api/status":
            self._send(200, build_status())
        elif path == "/api/baseline":
            self._send(200, baseline.payload())
        else:
            self._send(404, {"error": "not found", "service": "admin"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/config":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw or b"{}")
            except Exception:
                self._send(400, {"error": "invalid json"})
                return
            if self.headers.get("X-Admin-Token") != ADMIN_TOKEN:
                self._send(401, {"error": "unauthorized"})
                return
            cfg = load_config()
            for key in DEFAULT_CONFIG:
                if key in data:
                    cfg[key] = data[key]
            save_config(cfg)
            self._send(200, {"ok": True, "config": cfg})
            return
        self._send(404, {"error": "not found", "service": "admin"})


if __name__ == "__main__":
    port = SERVICE_PORTS["admin"]
    print("admin service on 127.0.0.1:%d" % port)
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()
