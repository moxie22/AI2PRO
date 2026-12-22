# -*- coding: utf-8 -*-
"""商品中台服务：商品列表/详情、Excel 导入、商品治理、对外只读 API。

路由归属 /api/products（含子路径），由网关统一转发。
写操作（导入、治理回填）需请求头 X-Admin-Token 与 ADMIN_TOKEN 一致。
"""
import json
from urllib.parse import urlparse, parse_qs, unquote
from http.server import ThreadingHTTPServer

from common import ServiceHandler, SERVICE_PORTS, SERVICE_BIND, ADMIN_TOKEN
import product_center
import governance_center


def _judge(data):
    return isinstance(data, dict)


class Handler(ServiceHandler):
    def _authorized(self):
        return self.headers.get("X-Admin-Token", "") == ADMIN_TOKEN

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except Exception:
            return None
        return data if _judge(data) else None

    def _send_xlsx(self, blob, filename):
        self.send_response(200)
        self.send_header("Content-Type",
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("Content-Disposition", 'attachment; filename="%s"' % filename)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(blob)

    def do_GET(self):
        path = urlparse(self.path).path
        qs = parse_qs(urlparse(self.path).query)
        if path == "/api/products":
            page = qs.get("page", ["1"])[0]
            size = qs.get("size", ["20"])[0]
            query = unquote(qs.get("q", [""])[0])
            bound = qs.get("bound", ["all"])[0]
            status = qs.get("status", ["all"])[0]
            self._send(200, product_center.list_products(
                page=page, size=size, q=query, bound=bound, status=status))
            return
        if path == "/api/products/detail":
            pid = unquote(qs.get("id", [""])[0])
            self._send(200, product_center.detail_payload(pid))
            return
        if path == "/api/products/template":
            try:
                blob = product_center.build_template_xlsx()
            except Exception as e:
                self._send(500, {"error": str(e)})
                return
            self._send_xlsx(blob, "products_import_template.xlsx")
            return
        if path == "/api/products/governance/stats":
            q = unquote(qs.get("q", [""])[0])
            self._send(200, product_center.governance_stats(q=q))
            return
        if path == "/api/products/categories":
            q = unquote(qs.get("q", [""])[0])
            limit = qs.get("limit", ["100"])[0]
            self._send(200, product_center.categories(q=q, limit=limit))
            return
        if path == "/api/products/governance/tasks":
            status = qs.get("status", ["all"])[0]
            q = unquote(qs.get("q", [""])[0])
            page = qs.get("page", ["1"])[0]
            size = qs.get("size", ["10"])[0]
            self._send(200, governance_center.list_tasks(status=status, q=q, page=page, size=size))
            return
        if path == "/api/products/governance/tasks/detail":
            tid = qs.get("id", [""])[0]
            self._send(200, governance_center.get_task(tid))
            return
        if path == "/api/products/governance/category":
            self._send(200, governance_center.category_list(
                q=unquote(qs.get("q", [""])[0]), bucket=qs.get("bucket", ["all"])[0],
                review=qs.get("review", ["all"])[0], page=qs.get("page", ["1"])[0],
                size=qs.get("size", ["10"])[0]))
            return
        if path == "/api/products/governance/attrs":
            self._send(200, governance_center.attr_list(
                q=unquote(qs.get("q", [""])[0]), route=qs.get("route", ["all"])[0],
                source=qs.get("source", ["all"])[0], page=qs.get("page", ["1"])[0],
                size=qs.get("size", ["15"])[0]))
            return
        if path == "/api/products/governance/anomalies":
            self._send(200, governance_center.anomaly_list(
                q=unquote(qs.get("q", [""])[0]), atype=qs.get("type", ["all"])[0],
                severity=qs.get("severity", ["all"])[0], status=qs.get("status", ["all"])[0],
                page=qs.get("page", ["1"])[0], size=qs.get("size", ["10"])[0]))
            return
        if path == "/api/products/governance/titles":
            self._send(200, governance_center.title_list(
                q=unquote(qs.get("q", [""])[0]), status=qs.get("status", ["all"])[0],
                page=qs.get("page", ["1"])[0], size=qs.get("size", ["10"])[0]))
            return
        self._send(404, {"error": "not found", "service": "product"})

    def do_POST(self):
        path = urlparse(self.path).path
        data = self._read_json()
        if data is None:
            self._send(400, {"error": "invalid json"})
            return
        if path == "/api/products/import":
            if not self._authorized():
                self._send(401, {"error": "unauthorized"})
                return
            content = data.get("content") or data.get("content_base64") or ""
            if not str(content).strip():
                self._send(400, {"error": "缺少文件内容"})
                return
            result = product_center.import_excel(
                content, filename=data.get("filename", ""), mode=data.get("mode", "upsert"))
            self._send(200 if result.get("ok") else 400, result)
            return
        if path == "/api/products/governance/preview":
            ids = data.get("ids") or []
            if not isinstance(ids, list):
                self._send(400, {"error": "ids 必须是数组"})
                return
            use_llm = bool(data.get("use_llm"))
            self._send(200, product_center.governance_preview(ids, use_llm=use_llm))
            return
        if path == "/api/products/governance/extract":
            pid = str(data.get("id", "")).strip()
            code = str(data.get("categoryCode", "")).strip()
            use_llm = bool(data.get("use_llm"))
            if not pid or not code:
                self._send(400, {"error": "缺少商品编码或本体类目"})
                return
            self._send(200, product_center.governance_extract(pid, code, use_llm=use_llm))
            return
        if path == "/api/products/governance/apply":
            if not self._authorized():
                self._send(401, {"error": "unauthorized"})
                return
            items = data.get("items") or []
            if not isinstance(items, list):
                self._send(400, {"error": "items 必须是数组"})
                return
            result = product_center.governance_apply(items)
            self._send(200 if result.get("ok") else 400, result)
            return
        # ---- 治理任务中心（批次/专项治理/异常检测/标题治理）----
        gov_post = {
            "/api/products/governance/tasks/create": lambda d: governance_center.create_task(d),
            "/api/products/governance/tasks/run": lambda d: governance_center.run_task(d.get("id")),
            "/api/products/governance/tasks/accept": lambda d: governance_center.accept_task(d.get("id")),
            "/api/products/governance/tasks/rollback": lambda d: governance_center.rollback_task(d.get("id"), d.get("reason", "")),
            "/api/products/governance/tasks/terminate": lambda d: governance_center.terminate_task(d.get("id"), d.get("reason", "")),
            "/api/products/governance/category/review": lambda d: governance_center.category_review(d.get("id"), d.get("decision"), d.get("categoryCode", "")),
            "/api/products/governance/category/auto_accept": lambda d: governance_center.category_auto_accept(d.get("ids")),
            "/api/products/governance/category/commit": lambda d: governance_center.category_commit(d.get("ids")),
            "/api/products/governance/attrs/fill": lambda d: governance_center.attr_fill(d.get("id"), d.get("attrName"), d.get("value")),
            "/api/products/governance/attrs/rerun_ai": lambda d: governance_center.attr_rerun_ai(d.get("id"), d.get("attrName")),
            "/api/products/governance/anomalies/action": lambda d: governance_center.anomaly_action(d.get("id"), d.get("key"), d.get("action"), d.get("value", "")),
            "/api/products/governance/titles/adopt": lambda d: governance_center.title_adopt(d.get("id"), d.get("title", "")),
            "/api/products/governance/titles/rollback": lambda d: governance_center.title_rollback(d.get("id")),
        }
        if path in gov_post:
            if not self._authorized():
                self._send(401, {"error": "unauthorized"})
                return
            result = gov_post[path](data)
            self._send(200 if result.get("ok") else 400, result)
            return
        if path == "/api/products/governance/tasks/judge":
            if not self._authorized():
                self._send(401, {"error": "unauthorized"})
                return
            result = governance_center.judge_sample(data.get("id"), data.get("productId"),
                                                     data.get("conclusion"), data.get("note", ""))
            self._send(200 if result.get("ok") else 400, result)
            return
        if path == "/api/products/governance/titles/generate":
            result = governance_center.title_generate(data.get("ids"))
            self._send(200, result)
            return
        self._send(404, {"error": "not found", "service": "product"})


if __name__ == "__main__":
    port = SERVICE_PORTS["product"]
    print("product service on 127.0.0.1:%d" % port)
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()