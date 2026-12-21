# -*- coding: utf-8 -*-
"""统一网关：对外 8000，唯一入口。

静态资源（首页/客服/后台/样式/脚本/视频）直接处理，逻辑逐字对齐 server.py；
/api/* 按路径转发到本地四个业务服务，转发保留 method、body、headers、query。
调用方只认 8000，对外地址与拆分前完全一致。
"""
import os
import json
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

from common import PUBLIC, SERVICE_PORTS, route_service, service_host
import admin_view

PORT = int(os.environ.get("PORT", "8000"))


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[gateway] %s" % (fmt % args))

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
        ext = fp.suffix.lower()
        cache = "no-store" if ext in (".html", ".css", ".js") else None

        range_hdr = self.headers.get("Range", "")
        total = fp.stat().st_size
        if ext in (".mp4", ".webm") and range_hdr.startswith("bytes="):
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
                pass
        self._send(200, fp.read_bytes(), ctype, cache_control=cache)

    def _forward(self, service):
        """把当前请求原样转发到目标服务，并原样回传响应。"""
        port = SERVICE_PORTS[service]
        host = service_host(service)
        url = "http://%s:%d%s" % (host, port, self.path)
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else None
        headers = {}
        for h in ("Content-Type", "X-Admin-Token"):
            v = self.headers.get(h)
            if v:
                headers[h] = v
        req = urllib.request.Request(url, data=body, headers=headers, method=self.command)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                payload = resp.read()
                ctype = resp.headers.get("Content-Type", "application/json; charset=utf-8")
                self._send(resp.status, payload, ctype)
        except urllib.error.HTTPError as e:
            payload = e.read()
            ctype = e.headers.get("Content-Type", "application/json; charset=utf-8")
            self._send(e.code, payload, ctype)
        except urllib.error.URLError as e:
            self._send(502, {"error": "service unavailable", "service": service,
                             "detail": str(e.reason)[:200]})

    def _static(self, path):
        if path in ("/", "/home.html"):
            self._send_file(PUBLIC / "home.html")
        elif path in ("/chat", "/index.html"):
            self._send_file(PUBLIC / "index.html")
        elif path in ("/admin.html", "/admin"):
            # 021 阶段三：按视图组装返回，与单体 admin.html 逐字节一致；ADMIN_SHELL=off 回滚单体
            self._send(200, admin_view.dispatch(), "text/html; charset=utf-8", cache_control="no-store")
        elif path.startswith("/admin/"):
            # 拆分的源文件按路径放行，便于协作与调试；白名单防目录穿越
            rel = path[len("/admin/"):]
            allowed = {"shell.html", "style.css", "style-tail.css", "app.js", "app-tail.js"}
            allowed |= {"views/" + f for f in admin_view.VIEW_FILES}
            # 视图级 js/css 独立放行：协作人改商品中心只碰 views/03-products.*
            allowed |= {"views/" + f for f in admin_view.VIEW_CSS_ORDER}
            allowed |= {"views/" + f for f in admin_view.VIEW_JS_ORDER}
            if rel in allowed:
                self._send_file(admin_view.ADMIN_DIR / rel)
            elif rel in admin_view.VIEW_NAMES:
                # history 路由：/admin/{view} 是前端视图路径，刷新直达时回退到后台页，
                # 由 app.js 按 pathname 定位到具体视图；非法路径仍走 404。
                self._send(200, admin_view.dispatch(), "text/html; charset=utf-8", cache_control="no-store")
            else:
                self._send(404, {"error": "not found"})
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

    def do_OPTIONS(self):
        self._send(204, "")

    def do_GET(self):
        path = urlparse(self.path).path
        service = route_service(path)
        if service:
            self._forward(service)
        else:
            self._static(path)

    def do_POST(self):
        path = urlparse(self.path).path
        service = route_service(path)
        if service:
            self._forward(service)
        else:
            self._send(404, {"error": "not found"})


if __name__ == "__main__":
    print("gateway on 0.0.0.0:%d" % PORT)
    print("routes -> chat:%d kb:%d product:%d admin:%d" % (
        SERVICE_PORTS["chat"], SERVICE_PORTS["kb"],
        SERVICE_PORTS["product"], SERVICE_PORTS["admin"]))
    ThreadingHTTPServer(("0.0.0.0", PORT), Gateway).serve_forever()
