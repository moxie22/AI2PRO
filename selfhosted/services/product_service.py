# -*- coding: utf-8 -*-
"""商品服务：/api/products、/api/products/detail。

纯只读，数据来自 products.py，经 db.py 读 MySQL/Redis。
"""
from urllib.parse import urlparse, parse_qs, unquote
from http.server import ThreadingHTTPServer

from common import ServiceHandler, SERVICE_PORTS, SERVICE_BIND
import products


class Handler(ServiceHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/products":
            qs = parse_qs(urlparse(self.path).query)
            page = qs.get("page", ["1"])[0]
            size = qs.get("size", ["20"])[0]
            query = unquote(qs.get("q", [""])[0])
            self._send(200, products.payload(page=page, size=size, q=query))
        elif path == "/api/products/detail":
            qs = parse_qs(urlparse(self.path).query)
            pid = unquote(qs.get("id", [""])[0])
            self._send(200, products.detail_payload(pid))
        else:
            self._send(404, {"error": "not found", "service": "product"})


if __name__ == "__main__":
    port = SERVICE_PORTS["product"]
    print("product service on 127.0.0.1:%d" % port)
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()
