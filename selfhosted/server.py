import os
import sys
import json
import time
import datetime
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

# 回滚入口复用 services 层配置，避免默认配置两处维护（规格 026）
sys.path.insert(0, str(Path(__file__).resolve().parent / "services"))
from common import DEFAULT_CONFIG, merge_defaults

import tools
import rag
import ontology_tool
import baseline
import products
import db
import admin_view
import visitlog

START_TIME = time.time()

BASE = Path(__file__).resolve().parent
PUBLIC = BASE / "public"
DATA = BASE / "data"
CONFIG_FILE = DATA / "config.json"
KB_FILE = DATA / "kb.json"

PORT = int(os.environ.get("PORT", "8000"))
DEEPSEEK_KEY = os.environ.get("DEEPSEEK_KEY", "")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "change-me")
MAX_TOOL_ROUNDS = 5

# 回答口径由编排层统一控制，不在后台暴露为可编辑配置。
# 业务事实走 RAG 知识库；命中时把检索内容拼进 system，未命中用本常量。
ORCHESTRATION_PROMPT = (
    "你是一名产品咨询客服。只依据知识库资料回答问题，语气友好、简洁。"
    "资料里没有的就说明不确定，不要编造。"
)

# DEFAULT_CONFIG 由 services.common 导入（规格 026 统一默认配置）


def load_config():
    """读取配置，并用默认值补齐缺失字段（兼容旧配置文件）。"""
    cfg = merge_defaults(db.load_config())
    if not isinstance(cfg.get("tools_enabled"), list):
        cfg["tools_enabled"] = list(DEFAULT_CONFIG["tools_enabled"])
    # 废弃字段：提示词已收归编排，读取时忽略旧配置里的残留（不改动用户文件）
    cfg.pop("system_prompt", None)
    cfg.pop("knowledge", None)
    return cfg


def save_config(cfg):
    db.save_config(cfg)


def build_status():
    """给驾驶舱总览用的运行快照：全部只读，不需要口令。"""
    cfg = load_config()
    kb_items = rag.load(KB_FILE)
    # 配置完整度：关键字段填了没
    checks = {
        "客服名称": bool(str(cfg.get("bot_name", "")).strip()),
        "欢迎语": bool(str(cfg.get("welcome", "")).strip()),
        "知识库": bool(kb_items),
        "模型": bool(str(cfg.get("model", "")).strip()),
    }
    # 工具统计与分类分布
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
        "kb": {
            "count": len(kb_items),
            "ready": len(kb_items) > 0,
        },
        "ontology": {
            "count": ontology_tool.count(),
            "ready": ontology_tool.count() > 0,
        },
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


def call_model(messages, tool_schemas, cfg, timeout=90):
    """调用大模型一次，返回 (assistant消息, usage, 耗时毫秒)。不打印输入内容。"""
    payload = {
        "model": cfg.get("model", "deepseek-chat"),
        "messages": messages,
        "temperature": cfg.get("temperature", 0.3),
        "max_tokens": cfg.get("max_tokens", 800),
        "stream": False,
    }
    if tool_schemas:
        payload["tools"] = tool_schemas
        payload["tool_choice"] = "auto"
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + DEEPSEEK_KEY, "Content-Type": "application/json"},
        method="POST",
    )
    started = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    elapsed_ms = round((time.time() - started) * 1000)
    message = result["choices"][0]["message"]
    u = result.get("usage") or {}
    usage = {
        "prompt": u.get("prompt_tokens"),
        "completion": u.get("completion_tokens"),
        "total": u.get("total_tokens"),
    }
    return message, usage, elapsed_ms


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[%s] %s" % (self.log_date_time_string(), fmt % args))

    def _send(self, code, body, ctype="application/json; charset=utf-8", cache_control=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Admin-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        if isinstance(body, bytes) and len(body) > 1024 * 1024:
            self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, fp):
        if not fp.exists():
            self._send(404, {"error": "missing " + fp.name})
            return
        ctype = {
            ".gif": "image/gif",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".svg": "image/svg+xml",
            ".ico": "image/x-icon",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".mp4": "video/mp4",
            ".webm": "video/webm",
        }.get(fp.suffix.lower(), "text/html; charset=utf-8")

        # 会变的静态资源禁止浏览器缓存，避免样式/脚本改了线上仍是旧文件。
        # 视频、图片不设此头，保证首页大视频仍可缓存与 Range 分段加载。
        ext = fp.suffix.lower()
        cache = "no-store" if ext in (".html", ".css", ".js") else None

        # 视频走 Range 分块响应：浏览器边下边播、拖动、断线续传都依赖它。
        # 无 Range 头时仍整体返回，保持原有行为。
        range_hdr = self.headers.get("Range", "")
        total = fp.stat().st_size
        if fp.suffix.lower() in (".mp4", ".webm") and range_hdr.startswith("bytes="):
            spec = range_hdr[6:].split(",")[0].strip()
            try:
                if "-" in spec:
                    a, _, b = spec.partition("-")
                    start = int(a) if a else 0
                    end = int(b) if b else total - 1
                else:
                    start, end = 0, total - 1
                start = max(0, start)
                end = min(total - 1, end)
                if start > end:
                    raise ValueError("bad range")
                length = end - start + 1
                with fp.open("rb") as f:
                    f.seek(start)
                    chunk = f.read(length)
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(chunk)))
                self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, total))
                self.send_header("Accept-Ranges", "bytes")
                if cache:
                    self.send_header("Cache-Control", cache)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(chunk)
                return
            except (ValueError, OSError):
                pass  # 解析失败则退回整体返回
        self._send(200, fp.read_bytes(), ctype, cache_control=cache)

    def do_OPTIONS(self):
        self._send(204, "")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/config":
            self._send(200, load_config())
        elif path == "/api/status":
            self._send(200, build_status())
        elif path == "/api/baseline":
            self._send(200, baseline.payload())
        elif path == "/api/conversations":
            from urllib.parse import parse_qs
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            self._send(200, visitlog.list_conversations(qs))
        elif path == "/api/conversations/detail":
            from urllib.parse import parse_qs
            qs = parse_qs(parsed.query)
            self._send(200, visitlog.conversation_detail(qs.get("id", [""])[0]))
        elif path == "/api/tools":
            cfg = load_config()
            enabled = set(cfg.get("tools_enabled", []))
            items = []
            for t in tools.catalog():
                item = dict(t)
                item["enabled"] = t["name"] in enabled
                items.append(item)
            self._send(200, {"tools": items, "total": len(items),
                             "enabled_count": len(enabled)})
        elif path == "/api/kb":
            items = rag.load(KB_FILE)
            self._send(200, {"items": items, "total": len(items)})
        elif path == "/api/kb/search":
            # 只读检索预览：传 ?q=问题，看会命中哪些知识、拼成什么上下文
            from urllib.parse import parse_qs, unquote
            qs = parse_qs(urlparse(self.path).query)
            query = unquote(qs.get("q", [""])[0])
            items = rag.load(KB_FILE)
            hits = rag.search(query, items, top_k=3) if query.strip() else []
            self._send(200, {"query": query, "hits": hits,
                             "context": rag.fmt_context(hits)})
        elif path == "/api/ontology/search":
            # 只读本体检索预览：传 ?q=问题，看召回哪些品类、取到什么片段
            from urllib.parse import parse_qs, unquote
            qs = parse_qs(urlparse(self.path).query)
            query = unquote(qs.get("q", [""])[0])
            self._send(200, ontology_tool.query(query) if query.strip()
                       else {"ok": False, "error": "缺少查询内容"})
        elif path == "/api/ontology/list":
            # 后台浏览用：分页返回本体标准完整内容 ?page=&size=&q=
            from urllib.parse import parse_qs, unquote
            qs = parse_qs(urlparse(self.path).query)
            page = qs.get("page", ["1"])[0]
            size = qs.get("size", ["20"])[0]
            query = unquote(qs.get("q", [""])[0])
            self._send(200, ontology_tool.paginate(page=page, size=size, q=query))
        elif path == "/api/products":
            # 商品库列表：只读分页 ?page=&size=&q=
            from urllib.parse import parse_qs, unquote
            qs = parse_qs(urlparse(self.path).query)
            page = qs.get("page", ["1"])[0]
            size = qs.get("size", ["20"])[0]
            query = unquote(qs.get("q", [""])[0])
            self._send(200, products.payload(page=page, size=size, q=query))
        elif path == "/api/products/detail":
            # 商品库详情：只读 ?id=商品编码
            from urllib.parse import parse_qs, unquote
            qs = parse_qs(urlparse(self.path).query)
            pid = unquote(qs.get("id", [""])[0])
            self._send(200, products.detail_payload(pid))
        elif path in ("/", "/home.html"):
            self._send_file(PUBLIC / "home.html")
        elif path in ("/chat", "/index.html"):
            self._send_file(PUBLIC / "index.html")
        elif path in ("/admin.html", "/admin"):
            # 单体快照仅本地/服务器保留；协作人 clone 后无此文件，走拆分组装兜底。
            if (PUBLIC / "admin.html").exists():
                self._send_file(PUBLIC / "admin.html")
            else:
                self._send(200, admin_view.render().decode("utf-8"),
                           ctype="text/html; charset=utf-8")
        elif path.startswith("/admin/") and path[len("/admin/"):] in admin_view.VIEW_NAMES:
            # history 路由：/admin/{view} 刷新直达时回退到后台页，由前端按 pathname 定位
            if (PUBLIC / "admin.html").exists():
                self._send_file(PUBLIC / "admin.html")
            else:
                self._send(200, admin_view.render().decode("utf-8"),
                           ctype="text/html; charset=utf-8")
        elif path == "/earth.gif":
            self._send_file(PUBLIC / "earth.gif")
        elif path == "/hero.mp4":
            self._send_file(PUBLIC / "hero.mp4")
        elif path == "/hero-poster.jpg":
            self._send_file(PUBLIC / "hero-poster.jpg")
        elif path in ("/ui.css", "/widget.js"):
            self._send_file(PUBLIC / path.lstrip("/"))
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except Exception:
            self._send(400, {"error": "invalid json"})
            return

        if path == "/api/config":
            if self.headers.get("X-Admin-Token") != ADMIN_TOKEN:
                self._send(401, {"error": "unauthorized"})
                return
            cfg = merge_defaults(data)
            # 范围校验（与 admin_service.validate_config 保持一致）
            def clamp(v, lo, hi, fb):
                try: return max(lo, min(hi, float(v)))
                except Exception: return fb
            cfg["temperature"] = clamp(cfg.get("temperature"), 0, 2, 0.3)
            cfg["max_tokens"] = int(clamp(cfg.get("max_tokens"), 1, 4000, 800))
            for k in ("chitchat", "query", "clarify"):
                s = (cfg.get("scenes") or {}).get(k) or {}
                s["temperature"] = clamp(s.get("temperature"), 0, 2, 0.3)
                s["max_tokens"] = int(clamp(s.get("max_tokens"), 1, 4000, 800))
                cfg["scenes"][k] = s
            c = cfg["scenes"]["clarify"]
            c["options_count"] = int(clamp(c.get("options_count"), 2, 5, 4))
            c["max_rounds"] = int(clamp(c.get("max_rounds"), 1, 5, 3))
            cfg["intent_classifier"]["threshold"] = clamp(
                cfg["intent_classifier"].get("threshold"), 0, 1, 0.35)
            save_config(cfg)
            self._send(200, {"ok": True, "config": cfg})
            return

        if path == "/api/tool/test":
            if self.headers.get("X-Admin-Token") != ADMIN_TOKEN:
                self._send(401, {"error": "unauthorized"})
                return
            name = data.get("name", "")
            params = data.get("params", {})
            self._send(200, tools.execute(name, params))
            return

        if path == "/api/kb":
            if self.headers.get("X-Admin-Token") != ADMIN_TOKEN:
                self._send(401, {"error": "unauthorized"})
                return
            items = rag.clean_items(data.get("items", []))
            rag.save(KB_FILE, items)
            self._send(200, {"ok": True, "total": len(items), "items": items})
            return

        if path == "/api/chat":
            self._handle_chat(data)
            return

        self._send(404, {"error": "not found"})

    def _handle_chat(self, data):
        # 规格 026：回滚入口委托统一的 chat_core，保持单一链路实现
        from chat_core import handle_chat
        handle_chat(data, self._send)


if __name__ == "__main__":
    save_config(load_config())
    cfg = load_config()
    print("=" * 54)
    print("自建客服服务已启动（支持工具调用）")
    print("访客对话页:   http://<服务器IP>:%s/" % PORT)
    print("后台配置页:   http://<服务器IP>:%s/admin.html" % PORT)
    print("工具清单接口: http://<服务器IP>:%s/api/tools" % PORT)
    print("运行状态接口: http://<服务器IP>:%s/api/status" % PORT)
    print("知识库接口:   http://<服务器IP>:%s/api/kb" % PORT)
    print("本体检索接口: http://<服务器IP>:%s/api/ontology/search?q=养生壶" % PORT)
    print("已启用工具:   %d / %d" % (len(cfg.get("tools_enabled", [])), len(tools.TOOLS)))
    print("知识库条目:   %d" % len(rag.load(KB_FILE)))
    print("本体品类数:   %d" % ontology_tool.count())
    print("配置文件:     %s" % CONFIG_FILE)
    print("=" * 54)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
