# -*- coding: utf-8 -*-
"""对话编排服务：/api/chat、/api/tools、/api/tool/test。

监听本地回环，由网关转发。业务对象与 server.py 一致：
调 DeepSeek、多轮工具调用、拼 system、记 trace。
"""
import json
from urllib.parse import parse_qs, urlparse
from http.server import ThreadingHTTPServer

from common import ServiceHandler, SERVICE_PORTS, SERVICE_BIND, load_config
import tools
import visitlog
import embedding_rebuild
from agent_prompt import default_agent, preview_agent
from chat_core import handle_chat


class Handler(ServiceHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/agent/defaults":
            self._send(200, default_agent())
        elif path == "/api/tools":
            cfg = load_config()
            enabled = set(cfg.get("tools_enabled", []))
            counts = visitlog.tool_call_counts()
            items = []
            for t in tools.catalog():
                item = dict(t)
                item["enabled"] = t["name"] in enabled
                item["call_count"] = int(counts.get(t["name"], 0))
                items.append(item)
            self._send(200, {"tools": items, "total": len(items),
                             "enabled_count": len(enabled),
                             "total_calls": sum(int(v) for v in counts.values())})
        elif path == "/api/tool/usage":
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            name = str(qs.get("name", "") or "").strip()
            if not name:
                self._send(400, {"error": "name required"})
                return
            try:
                limit = int(qs.get("limit", "50"))
            except (TypeError, ValueError):
                limit = 50
            counts = visitlog.tool_call_counts()
            records = visitlog.tool_call_records(name, limit)
            self._send(200, {
                "name": name,
                "total_calls": int(counts.get(name, 0)),
                "records": records,
                "scope": "客服对话中实际触发的工具调用，按 chat_log.tool_calls 累计",
            })
        else:
            self._send(404, {"error": "not found", "service": "chat"})

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except Exception:
            self._send(400, {"error": "invalid json"})
            return

        if path == "/api/agent/preview":
            if str(data.get("agent") or "customer_service") != "customer_service":
                self._send(400, {"error": "unknown agent"})
                return
            result = preview_agent(load_config(), data)
            if result.get("error"):
                self._send(400, result)
                return
            self._send(200, result)
            return
        if path == "/api/chat":
            handle_chat(data, self._send)
            return
        if path == "/api/tool/test":
            name = data.get("name", "")
            params = data.get("params", {})
            self._send(200, tools.execute(name, params))
            return
        if path == "/api/embeddings/rebuild":
            ref_type = str(data.get("ref_type") or "product")
            result = embedding_rebuild.rebuild(ref_type)
            self._send(200 if result.get("ok") else 400, result)
            return
        self._send(404, {"error": "not found", "service": "chat"})


if __name__ == "__main__":
    port = SERVICE_PORTS["chat"]
    print("chat service on 127.0.0.1:%d" % port)
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()
