# -*- coding: utf-8 -*-
"""对话编排服务：/api/chat、/api/tools、/api/tool/test、/api/skills。

监听本地回环，由网关转发。业务对象与 server.py 一致：
调 DeepSeek、多轮工具调用、拼 system、记 trace。
"""
import json
from urllib.parse import parse_qs, urlparse
from http.server import ThreadingHTTPServer

from common import ServiceHandler, SERVICE_PORTS, SERVICE_BIND, load_config
import tools
import visitlog
import skill_center
import embedding_rebuild
import video_extract
import stock_service
from agent_prompt import default_agent, preview_agent
from go_agent_prompt import AGENT_ID as GO_AGENT_ID, default_go_agent, preview_go_agent
from video_agent_prompt import (AGENT_ID as VIDEO_AGENT_ID,
                                default_video_agent, preview_video_agent)
from stock_agent_prompt import (AGENT_ID as STOCK_AGENT_ID,
                                default_stock_agent, preview_stock_agent)
from product_guide_prompt import (AGENT_ID as PRODUCT_GUIDE_AGENT_ID,
                                  default_product_guide_agent, preview_product_guide_agent)
from paper_writer_prompt import (AGENT_ID as PAPER_WRITER_AGENT_ID,
                                 default_paper_writer_agent, preview_paper_writer_agent)
from product_audit_prompt import (AGENT_ID as PRODUCT_AUDIT_AGENT_ID,
                                  default_product_audit_agent, preview_product_audit_agent)
import product_audit_service
import paper_service
from chat_core import handle_chat


class Handler(ServiceHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8",
              cache_control=None, extra_headers=None):
        """扩展响应头支持：视频流代理需要透传 Content-Disposition / Content-Range。"""
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", cache_control or "no-store")
        for k, v in (extra_headers or ()):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/agent/defaults":
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if qs.get("agent") == GO_AGENT_ID:
                self._send(200, default_go_agent())
            elif qs.get("agent") == VIDEO_AGENT_ID:
                self._send(200, default_video_agent())
            elif qs.get("agent") == STOCK_AGENT_ID:
                self._send(200, default_stock_agent())
            elif qs.get("agent") == PRODUCT_GUIDE_AGENT_ID:
                self._send(200, default_product_guide_agent())
            elif qs.get("agent") == PAPER_WRITER_AGENT_ID:
                self._send(200, default_paper_writer_agent())
            elif qs.get("agent") == PRODUCT_AUDIT_AGENT_ID:
                self._send(200, default_product_audit_agent())
            else:
                self._send(200, default_agent())
        elif path.startswith("/api/product-audit"):
            code, payload, ctype, extra = product_audit_service.handle(
                "GET", path, parse_qs(parsed.query),
                owner=self.headers.get("X-Auth-User", ""))
            self._send(code, payload, ctype, extra_headers=extra)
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
                "scope": "客服对话及各智能体实际触发的工具调用，按 chat_log.tool_calls 与智能体调用累计",
            })
        elif path == "/api/skills":
            cfg = load_config()
            catalog = tools.catalog()
            items = skill_center.get_skills(cfg)
            self._send(200, {
                "skills": items,
                "tools": [{"name": t["name"], "description": t["description"],
                           "category": t["category"]} for t in catalog],
                "total": len(items),
                "usage": skill_center.usage_stats(),
            })
        elif path == "/api/skills/usage":
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            try:
                limit = int(qs.get("limit", "1000"))
            except (TypeError, ValueError):
                limit = 1000
            self._send(200, skill_center.usage_stats(limit))
        elif path == "/api/video/stream":
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            token = str(qs.get("id", "") or "").strip()
            download = str(qs.get("download", "") or "").strip().lower() in ("1", "true", "yes")
            status, headers, body = video_extract.proxy_stream(
                token, self.headers.get("Range", ""), download)
            ctype = "application/json; charset=utf-8"
            for k, v in headers:
                if k.lower() == "content-type":
                    ctype = v
            self._send(status, body, ctype, extra_headers=headers)
        elif path == "/api/video/status":
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            entry = video_extract.get_cached(qs.get("id", ""))
            if not entry:
                self._send(404, {"error": "视频链接已过期"})
                return
            self._send(200, {"title": entry["title"], "author": entry["author"],
                             "aweme_id": entry["aweme_id"], "duration": entry["duration"],
                             "size": entry["size"], "platform": "抖音"})
        elif path == "/api/stock/codes":
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            result = stock_service.get_codes(
                self.headers.get("X-Auth-User", ""), qs.get("visitor_id", ""))
            self._send(200 if result.get("ok") else 400, result)
        elif path == "/api/paper/attachments/download":
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            res = paper_service.get_attachment_file(
                self.headers.get("X-Auth-User", ""), qs)
            if len(res) == 4:
                code, blob, filename, mime = res
                from urllib.parse import quote
                self._send(code, blob, mime, extra_headers=(
                    ("Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename)),))
            else:
                code, body = res
                self._send(code, body)
        elif path.startswith("/api/paper"):
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            code, body = paper_service.handle(
                "GET", path, qs, {}, self.headers.get("X-Auth-User", ""))
            self._send(code, body)
        else:
            self._send(404, {"error": "not found", "service": "chat"})

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/paper") and path != "/api/skills":
            self._send(404, {"error": "not found", "service": "chat"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            self._send(400, {"error": "invalid json"})
            return
        if not isinstance(data, dict):
            self._send(400, {"error": "invalid payload"})
            return
        if path.startswith("/api/paper"):
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            code, body = paper_service.handle(
                "PUT", path, qs, data, self.headers.get("X-Auth-User", ""))
            self._send(code, body)
            return
        code, body = skill_center.save_skill(data, skill_id=data.get("id"))
        self._send(code, body)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/paper"):
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            code, body = paper_service.handle(
                "DELETE", parsed.path, qs, {}, self.headers.get("X-Auth-User", ""))
            self._send(code, body)
            return
        if parsed.path != "/api/skills":
            self._send(404, {"error": "not found", "service": "chat"})
            return
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        skill_id = str(qs.get("id", "") or "").strip()
        if not skill_id:
            self._send(400, {"error": "id required"})
            return
        code, body = skill_center.delete_skill(skill_id)
        self._send(code, body)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        if path.startswith("/api/product-audit"):
            code, payload, ctype, extra = product_audit_service.handle(
                "POST", path, {}, raw, self.headers.get("Content-Type") or "",
                owner=self.headers.get("X-Auth-User", ""))
            self._send(code, payload, ctype, extra_headers=extra)
            return
        try:
            data = json.loads(raw or b"{}")
        except Exception:
            self._send(400, {"error": "invalid json"})
            return

        if path == "/api/agent/preview":
            agent_id = str(data.get("agent") or "customer_service")
            if agent_id not in ("customer_service", GO_AGENT_ID, VIDEO_AGENT_ID, STOCK_AGENT_ID,
                               PRODUCT_GUIDE_AGENT_ID, PAPER_WRITER_AGENT_ID, PRODUCT_AUDIT_AGENT_ID):
                self._send(400, {"error": "unknown agent"})
                return
            cfg = load_config()
            if agent_id == GO_AGENT_ID:
                result = preview_go_agent(cfg, data)
            elif agent_id == VIDEO_AGENT_ID:
                result = preview_video_agent(cfg, data)
            elif agent_id == STOCK_AGENT_ID:
                result = preview_stock_agent(cfg, data)
            elif agent_id == PRODUCT_GUIDE_AGENT_ID:
                result = preview_product_guide_agent(cfg, data)
            elif agent_id == PAPER_WRITER_AGENT_ID:
                result = preview_paper_writer_agent(cfg, data)
            elif agent_id == PRODUCT_AUDIT_AGENT_ID:
                result = preview_product_audit_agent(cfg, data)
            else:
                result = preview_agent(cfg, data)
            if result.get("error"):
                self._send(400, result)
                return
            self._send(200, result)
            return
        if path == "/api/video/extract":
            raw_url = str(data.get("url") or "").strip()
            result = tools.execute("extract_video", {"url": raw_url})
            visitlog.record_tool_call("extract_video", {"url": raw_url[:300]}, result,
                                      question=raw_url[:300],
                                      visitor_id=str(data.get("visitor_id") or "")[:64])
            self._send(200 if result.get("ok") else 400, result)
            return
        if path == "/api/stock/query":
            raw_code = str(data.get("code") or "").strip()
            period = str(data.get("period") or "day").lower()
            if period not in stock_service.PERIODS:
                self._send(400, {"ok": False, "error": "不支持的周期"})
                return
            quote_result = tools.execute("get_stock_quote", {"code": raw_code})
            visitlog.record_tool_call("get_stock_quote", {"code": raw_code[:32]}, quote_result,
                                      question=raw_code[:200],
                                      visitor_id=str(data.get("visitor_id") or "")[:64])
            kline_result = tools.execute("get_stock_kline", {"code": raw_code, "period": period})
            visitlog.record_tool_call("get_stock_kline", {"code": raw_code[:32], "period": period},
                                      kline_result, question=raw_code[:200],
                                      visitor_id=str(data.get("visitor_id") or "")[:64])
            if not quote_result.get("ok"):
                self._send(400, quote_result)
                return
            self._send(200, {
                "ok": True,
                "quote": quote_result,
                "kline": kline_result if kline_result.get("ok") else None,
                "kline_error": None if kline_result.get("ok") else kline_result.get("error"),
            })
            return
        if path == "/api/stock/codes":
            action = str(data.get("action") or "add").lower()
            auth_user = self.headers.get("X-Auth-User", "")
            vid = str(data.get("visitor_id") or "")[:64]
            if action == "add":
                result = stock_service.add_code(data.get("code"), auth_user, vid)
            elif action == "remove":
                result = stock_service.remove_code(data.get("code"), auth_user, vid)
            elif action == "set":
                result = stock_service.save_codes(data.get("codes") or [], auth_user, vid)
            else:
                result = {"ok": False, "error": "不支持的操作"}
            self._send(200 if result.get("ok") else 400, result)
            return
        if path in ("/api/paper/export", "/api/paper/export/check-report"):
            if path == "/api/paper/export/check-report":
                res = paper_service.export_check_report(self.headers.get("X-Auth-User", ""), data)
            else:
                res = paper_service.export_document(self.headers.get("X-Auth-User", ""), data)
            if len(res) == 4:
                code, blob, filename, mime = res
                from urllib.parse import quote
                self._send(code, blob, mime, extra_headers=(
                    ("Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename)),))
            else:
                code, body = res
                self._send(code, body)
            return
        if path.startswith("/api/paper"):
            qs = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
            code, body = paper_service.handle(
                "POST", path, qs, data, self.headers.get("X-Auth-User", ""))
            self._send(code, body)
            return
        if path == "/api/chat":
            handle_chat(data, self._send)
            return
        if path == "/api/tool/test":
            name = data.get("name", "")
            params = data.get("params", {})
            self._send(200, tools.execute(name, params))
            return
        if path == "/api/skills/preview":
            skill = data.get("skill")
            if not isinstance(skill, dict):
                self._send(400, {"error": "skill required"})
                return
            code, body = skill_center.preview_skill(skill, data.get("sample_input", ""))
            self._send(code, body)
            return
        if path == "/api/skills":
            if not isinstance(data, dict):
                self._send(400, {"error": "invalid payload"})
                return
            sid = str(data.get("id") or "")
            if sid and any(x["id"] == sid for x in skill_center.get_skills()):
                self._send(409, {"error": "技能标识已存在"})
                return
            code, body = skill_center.save_skill(data)
            self._send(code, body)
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
