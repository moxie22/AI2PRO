# -*- coding: utf-8 -*-
"""统一网关：纯 API 网关，唯一入口。

规格 022 前后端完全分离后：
- 对外 8000 由 Caddy 监听，静态走 frontend/dist，/api/* 反代到本网关新端口 8100。
- 本网关只响应 /api/*，按路径转发到四个业务服务，不再拼装 HTML、不再服务静态页面。
- 容器内仍监听 8000（由 compose 的 PORT 环境变量指定），宿主机映射 8100。

回滚：STATIC_FALLBACK=on 时恢复原静态直出（首页/客服/后台），
配合 Caddy 停用、宿主机映射改回 8000，即回到拆分前的网关直出模式。
原 admin_view.py 与 public/admin/ 源文件保留作应急回滚，不参与新链路。
"""
import os
import sys
import json
import threading
import time
import http.client
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

from common import PUBLIC, SERVICE_PORTS, route_service, service_host
import admin_view
import auth
import site_config

PORT = int(os.environ.get("PORT", "8100"))
# 请求体上限 80MB：覆盖首页视频上传（≤80MB）与 30MB 本体导入 multipart，阻断超大请求耗尽内存
MAX_BODY = 80 * 1024 * 1024
# 静态回退开关：默认关闭（纯 API）；回滚时置 on 恢复原直出。
STATIC_FALLBACK = os.environ.get("STATIC_FALLBACK", "off").strip().lower() == "on"

# 统一安全响应头：API 与静态回退共用，Caddy 侧对页面同样下发。
SECURITY_HEADERS = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "SAMEORIGIN"),
    ("Referrer-Policy", "no-referrer"),
    ("Permissions-Policy", "camera=(), microphone=(self), geolocation=()"),
    ("Strict-Transport-Security", "max-age=31536000; includeSubDomains"),
    ("X-Permitted-Cross-Domain-Policies", "none"),
)

# 公开接口限流：按来源 IP 滑动窗口，阻断模型额度刷取、垃圾文件上传与登录爆破。
# (路径前缀, 方法或 None, 窗口内最大次数, 窗口秒数)
# 登录爆破防护由 auth 模块按失败次数统计（成功登录不占额度），此处只限公开业务接口。
RATE_LIMITS = (
    ("/api/auth/login", "POST", 30, 60),
    ("/api/site-config", "POST", 10, 60),
    ("/api/chat/file/upload", "POST", 20, 60),
    ("/api/kb/wiki/upload", "POST", 12, 60),
    ("/api/chat", "POST", 60, 60),
    ("/api/go", None, 120, 60),
    ("/api/video/extract", "POST", 12, 60),
    ("/api/video/stream", "GET", 200, 60),
    ("/api/stock/query", "POST", 60, 60),
    ("/api/stock/codes", "POST", 30, 60),
    ("/api/products/guide/chat", "POST", 60, 60),
    ("/api/product-audit/run", "POST", 10, 60),
    ("/api/product-audit", "GET", 120, 60),
)
_RATE_BUCKETS = {}
_RATE_LOCK = threading.Lock()
RATE_BUCKET_MAX_KEYS = 5000


def client_ip(headers, peer):
    """仅采信回环转发方（Caddy）写入的 X-Forwarded-For 最后一段。

    客户端可伪造 XFF 第一段绕过限流与登录锁定；直连非回环来源一律取 TCP 对端 IP。
    """
    host = (peer[0] if isinstance(peer, (tuple, list)) and peer else str(peer or ""))
    if host not in ("127.0.0.1", "::1", "localhost"):
        return host
    parts = [x.strip() for x in headers.get("X-Forwarded-For", "").split(",") if x.strip()]
    return parts[-1] if parts else host


def rate_check(path, method, ip):
    """返回 (是否放行, 需要等待的秒数)。仅对公开接口限流，后台已登录请求不受影响。"""
    for prefix, rule_method, limit, window in RATE_LIMITS:
        if (path == prefix or path.startswith(prefix + "/")) and (rule_method is None or method == rule_method):
            try:
                if prefix == "/api/auth/login":
                    limit = int(site_config.runtime("login_rate_limit", 30))
                elif prefix == "/api/product-audit/run":
                    limit = int(site_config.runtime("audit_rate_limit", 10))
            except Exception:
                pass
            now = time.monotonic()
            key = (prefix, ip)
            with _RATE_LOCK:
                if len(_RATE_BUCKETS) > RATE_BUCKET_MAX_KEYS:
                    # 先清过期，再按最近命中时间强制淘汰最旧一批，避免海量来源 IP 撑爆内存
                    for k in [k for k, v in _RATE_BUCKETS.items() if not v or now - v[-1] > 600]:
                        _RATE_BUCKETS.pop(k, None)
                    # 为当前请求预留一个槽位，确保写入后总量严格不超过上限
                    excess = len(_RATE_BUCKETS) + 1 - RATE_BUCKET_MAX_KEYS
                    if excess > 0:
                        for k in sorted(_RATE_BUCKETS, key=lambda x: _RATE_BUCKETS[x][-1])[:excess]:
                            _RATE_BUCKETS.pop(k, None)
                hits = [t for t in _RATE_BUCKETS.get(key, []) if now - t < window]
                if len(hits) >= limit:
                    _RATE_BUCKETS[key] = hits
                    return False, max(1, int(window - (now - hits[0])) + 1)
                hits.append(now)
                _RATE_BUCKETS[key] = hits
            return True, 0
    return True, 0

# 非登录访客可访问的接口：仅首页视频页的客服、围棋与视频提取所需，以及登录接口本身。
PUBLIC_API = (
    ("/api/auth/login", ("POST",)),
    ("/api/config", ("GET",)),
    ("/api/site-config", ("GET", "OPTIONS")),
    ("/api/widget-skin", ("GET", "OPTIONS")),
    ("/api/chat", ("POST",)),
    ("/api/chat/file/upload", ("POST",)),
    ("/api/go", ("GET", "POST", "PUT", "DELETE", "OPTIONS")),
    ("/api/video", ("GET", "POST", "OPTIONS")),
    ("/api/stock", ("GET", "POST", "OPTIONS")),
    ("/api/products/guide/chat", ("POST", "OPTIONS")),
    ("/api/product-audit/info", ("GET", "OPTIONS")),
    ("/api/product-audit/sample", ("GET", "OPTIONS")),
    ("/api/product-audit/sample/maturity", ("GET", "OPTIONS")),
)


def is_public_api(path, method):
    for prefix, methods in PUBLIC_API:
        if (path == prefix or path.startswith(prefix + "/")) and method in methods:
            return True
    return False


def is_public_path(path):
    return any(path == prefix or path.startswith(prefix + "/") for prefix, _ in PUBLIC_API)


def is_sensitive(path):
    return path.startswith(("/api/auth/", "/api/users", "/api/permissions", "/api/roles"))


# 线程本地上游长连接：复用业务服务 TCP 连接，避免每次转发新建连接与 TIME_WAIT 堆积。
_UPSTREAM_LOCAL = threading.local()


def _upstream_conn(host, port):
    conn = getattr(_UPSTREAM_LOCAL, "conn", None)
    if conn is not None and (conn.host, conn.port) != (host, port):
        try:
            conn.close()
        except Exception:
            pass
        conn = None
    if conn is None:
        conn = http.client.HTTPConnection(host, port, timeout=600)
        _UPSTREAM_LOCAL.conn = conn
    return conn


def _bearer_token(headers):
    """仅接受 Authorization Bearer：不接受 Cookie 认证，消除跨站请求伪造入口。"""
    value = headers.get("Authorization", "")
    return value[7:].strip() if value.lower().startswith("bearer ") else ""


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[gateway] %s" % (fmt % args))

    def handle_error(self):
        # 客户端提前断开（如取消视频流/下载）时静默收尾，避免打印无意义的 traceback
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            self.close_connection = True
            return
        super().handle_error()

    def _send(self, code, body, ctype="application/json; charset=utf-8", cache_control=None,
              public=False, sensitive=False, extra_headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in SECURITY_HEADERS:
            self.send_header(k, v)
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        elif sensitive:
            self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or ()):
            self.send_header(k, v)
        # 后台接口与页面同源，不开放跨域；仅访客公开接口保留 CORS 供客服组件嵌入
        if public:
            self.send_header("Access-Control-Allow-Origin", "*")
            # 公开嵌入接口只接受内容类型，不向跨域页面宣告可携带凭证头
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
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
                for k, v in SECURITY_HEADERS:
                    self.send_header(k, v)
                if cache:
                    self.send_header("Cache-Control", cache)
                self.end_headers()
                self.wfile.write(chunk)
                return
            except (ValueError, OSError):
                pass
        self._send(200, fp.read_bytes(), ctype, cache_control=cache)

    def _forward(self, service, user=None, public=False, sensitive=False):
        """把当前请求原样转发到目标服务，并原样回传响应。"""
        port = SERVICE_PORTS[service]
        host = service_host(service)
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            self._send(400, {"error": "invalid content length"}, public=public)
            return
        try:
            max_body = int(site_config.runtime("max_body_mb", 80)) * 1024 * 1024
        except Exception:
            max_body = MAX_BODY
        if length < 0 or length > max_body:
            # 排空请求体（限量）再回 413，避免未读数据触发 TCP RST 使客户端收不到响应
            drain = min(length if length > 0 else 0, 64 * 1024 * 1024)
            while drain > 0:
                chunk = self.rfile.read(min(65536, drain))
                if not chunk:
                    break
                drain -= len(chunk)
            self._send(413, {"error": "request too large"}, public=public)
            self.close_connection = True
            return
        body = self.rfile.read(length) if length else None
        headers = {}
        for h in ("Content-Type", "X-API-Key",
                  "Authorization", "X-Forwarded-Proto", "Range"):
            v = self.headers.get(h)
            if v:
                headers[h] = v
        real_ip = client_ip(self.headers, self.client_address)
        headers["X-Forwarded-For"] = real_ip
        headers["X-Real-Client-IP"] = real_ip
        if user:
            headers["X-Auth-User"] = user["username"]
        incoming_host = self.headers.get("Host")
        if incoming_host:
            headers["X-Forwarded-Host"] = incoming_host
        for attempt in range(2):
            conn = _upstream_conn(host, port)
            try:
                conn.request(self.command, self.path, body=body, headers=headers)
                resp = conn.getresponse()
                payload = resp.read()
                ctype = resp.getheader("Content-Type", "application/json; charset=utf-8")
                extra = tuple((k, resp.getheader(k)) for k in
                              ("Content-Disposition", "Content-Range", "Accept-Ranges")
                              if resp.getheader(k))
                self._send(resp.status, payload, ctype, public=public, sensitive=sensitive,
                           extra_headers=extra)
                return
            except (http.client.HTTPException, OSError) as e:
                try:
                    conn.close()
                except Exception:
                    pass
                _UPSTREAM_LOCAL.conn = None
                if attempt:
                    self._send(502, {"error": "service unavailable", "service": service,
                                     "detail": str(e)[:200]}, public=public, sensitive=sensitive)
                    return

    def _static(self, path):
        """回滚专用：原静态直出逻辑，默认不参与新链路。"""
        if path in ("/", "/home.html"):
            self._send_file(PUBLIC / "home.html")
        elif path in ("/chat", "/index.html"):
            self._send_file(PUBLIC / "index.html")
        elif path in ("/admin.html", "/admin"):
            self._send(200, admin_view.dispatch(), "text/html; charset=utf-8", cache_control="no-store")
        elif path.startswith("/admin/"):
            rel = path[len("/admin/"):]
            allowed = {"shell.html", "style.css", "style-tail.css", "app.js", "app-tail.js"}
            allowed |= {"views/" + f for f in admin_view.VIEW_FILES}
            allowed |= {"views/" + f for f in admin_view.VIEW_CSS_ORDER}
            allowed |= {"views/" + f for f in admin_view.VIEW_JS_ORDER}
            if rel in allowed:
                self._send_file(admin_view.ADMIN_DIR / rel)
            elif rel in admin_view.VIEW_NAMES:
                self._send(200, admin_view.dispatch(), "text/html; charset=utf-8", cache_control="no-store")
            else:
                self._send(404, {"error": "not found"})
        elif path == "/earth.gif":
            self._send_file(PUBLIC / "earth.gif")
        elif path == "/hero.mp4":
            self._send_file(PUBLIC / "hero.mp4")
        elif path == "/hero-poster.jpg":
            self._send_file(PUBLIC / "hero-poster.jpg")
        elif path in ("/ui.css", "/widget.js", "/go.js"):
            self._send_file(PUBLIC / path.lstrip("/"))
        else:
            self._send(404, {"error": "not found"})

    def _auth_gate(self, path, method, real_ip=""):
        """后台接口统一验登录态与权限，返回 (user, error_response)。"""
        if is_public_api(path, method):
            # 公开接口一律按访客语义处理，不透传 X-Auth-User：
            # 股票自选、围棋席位等按 visitor_id 隔离，避免登录态覆盖访客归属。
            return None, None
        token = _bearer_token(self.headers)
        user = auth.get_session(token)
        if not user:
            return None, {"error": "未登录或登录已过期", "code": "UNAUTHORIZED"}
        needed = auth.required_permissions(path, method)
        if needed and not (needed & set(user["permissions"])):
            auth.log_security_event(user["username"], real_ip, "forbidden",
                                    "%s %s need=%s" % (method, path, ",".join(sorted(needed))))
            return None, {"error": "当前账号无权执行该操作", "code": "FORBIDDEN"}
        return user, None

    def _dispatch(self, path):
        method = self.command.upper()
        if path.startswith("/api/"):
            public = is_public_api(path, method)
            sensitive = is_sensitive(path)
            real_ip = client_ip(self.headers, self.client_address)
            allowed, wait = rate_check(path, method, real_ip)
            if not allowed:
                self._send(429, {"error": "请求过于频繁，请稍后重试", "retry_after": wait},
                           public=public, sensitive=sensitive,
                           extra_headers=(("Retry-After", str(wait)),))
                return
            user, err = self._auth_gate(path, method, real_ip)
            if err:
                self._send(401 if err["code"] == "UNAUTHORIZED" else 403, err,
                           public=public, sensitive=sensitive)
                return
            service = route_service(path)
            if service:
                self._forward(service, user, public=public, sensitive=sensitive)
            else:
                self._send(404, {"error": "not found"}, public=public, sensitive=sensitive)
        elif STATIC_FALLBACK:
            self._static(path)
        else:
            self._send(404, {"error": "not found"})

    def do_OPTIONS(self):
        self._send(204, "", public=is_public_path(urlparse(self.path).path))

    def do_GET(self):
        self._dispatch(urlparse(self.path).path)

    def do_POST(self):
        self._dispatch(urlparse(self.path).path)

    def do_PUT(self):
        self._dispatch(urlparse(self.path).path)

    def do_DELETE(self):
        self._dispatch(urlparse(self.path).path)


if __name__ == "__main__":
    print("gateway on 0.0.0.0:%d (static_fallback=%s)" % (PORT, STATIC_FALLBACK))
    print("routes -> chat:%d kb:%d product:%d admin:%d file:%d go:%d" % (
        SERVICE_PORTS["chat"], SERVICE_PORTS["kb"],
        SERVICE_PORTS["product"], SERVICE_PORTS["admin"],
        SERVICE_PORTS["file"], SERVICE_PORTS["go"]))
    ThreadingHTTPServer(("0.0.0.0", PORT), Gateway).serve_forever()
