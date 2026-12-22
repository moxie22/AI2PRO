# -*- coding: utf-8 -*-
"""知识检索服务：知识库与本体接口。

/api/kb、/api/kb/search、/api/ontology/search、/api/ontology/list。
数据来自 rag 与 ontology_tool，经 db.py 读 MySQL/Redis，行为与 server.py 一致。
"""
import json
from urllib.parse import urlparse, parse_qs, unquote
from http.server import ThreadingHTTPServer

from common import ServiceHandler, SERVICE_PORTS, SERVICE_BIND, KB_FILE, ADMIN_TOKEN, SEMANTIC_SEARCH, FILE_SERVICE
import rag
import ontology_tool


class Handler(ServiceHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/kb":
            items = rag.load(KB_FILE)
            self._send(200, {"items": items, "total": len(items)})
        elif path == "/api/kb/search":
            qs = parse_qs(urlparse(self.path).query)
            query = unquote(qs.get("q", [""])[0])
            items = rag.load(KB_FILE)
            doc_enabled = bool(SEMANTIC_SEARCH and FILE_SERVICE)
            if query.strip() and SEMANTIC_SEARCH:
                hits = rag.all_search(query, items, top_k=3, doc_enabled=doc_enabled)
            else:
                hits = rag.search(query, items, top_k=3) if query.strip() else []
            self._send(200, {"query": query, "hits": hits,
                             "context": rag.fmt_context(hits),
                             "semantic": bool(SEMANTIC_SEARCH), "doc": doc_enabled})
        elif path == "/api/doc/search":
            qs = parse_qs(urlparse(self.path).query)
            query = unquote(qs.get("q", [""])[0])
            hits = rag.doc_hybrid_search(query, top_k=3) if query.strip() else []
            self._send(200, {"query": query, "hits": hits,
                             "context": rag.fmt_context(hits),
                             "enabled": bool(FILE_SERVICE)})
        elif path == "/api/ontology/search":
            qs = parse_qs(urlparse(self.path).query)
            query = unquote(qs.get("q", [""])[0])
            self._send(200, ontology_tool.query(query) if query.strip()
                       else {"ok": False, "error": "缺少查询内容"})
        elif path == "/api/ontology/list":
            qs = parse_qs(urlparse(self.path).query)
            page = qs.get("page", ["1"])[0]
            size = qs.get("size", ["20"])[0]
            query = unquote(qs.get("q", [""])[0])
            self._send(200, ontology_tool.paginate(page=page, size=size, q=query))
        else:
            self._send(404, {"error": "not found", "service": "kb"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/kb":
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
            items = rag.clean_items(data.get("items", []))
            rag.save(KB_FILE, items)
            self._send(200, {"ok": True, "total": len(items), "items": items})
            return
        self._send(404, {"error": "not found", "service": "kb"})


if __name__ == "__main__":
    port = SERVICE_PORTS["kb"]
    print("kb service on 127.0.0.1:%d" % port)
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()
