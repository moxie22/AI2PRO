# -*- coding: utf-8 -*-
"""后台管理服务：配置读写、运行快照、版本基线。

/api/config、/api/status、/api/baseline。
build_status 逻辑与 server.py 一致，START_TIME 用本服务进程启动时间。
"""
import json
import re
import time
import datetime
import urllib.request
import urllib.error
from urllib.parse import urlparse
from http.server import ThreadingHTTPServer
from pathlib import Path

from common import (
    ServiceHandler, SERVICE_PORTS, SERVICE_BIND, CONFIG_FILE, KB_FILE,
    DEFAULT_CONFIG, DEEPSEEK_KEY, load_config, save_config, merge_defaults,
    service_host,
)
import tools
import rag
import ontology_tool
import baseline
import visitlog
import changelog_service
import auth
import widget_skin
import site_config

START_TIME = time.time()


def _parse_multipart(body, boundary):
    """解析 multipart/form-data，返回 {field: bytes}。仅用于站点配置上传。"""
    if not boundary:
        raise ValueError("缺少 multipart boundary")
    delim = b"--" + boundary.encode("latin-1")
    parts = {}
    for chunk in body.split(delim):
        if not chunk or chunk in (b"--\r\n", b"--", b"\r\n"):
            continue
        head, sep, data = chunk.lstrip(b"\r\n").partition(b"\r\n\r\n")
        if not sep:
            continue
        m = re.search(rb'name="([^"]+)"', head)
        if not m:
            continue
        if data.endswith(b"\r\n"):
            data = data[:-2]
        parts[m.group(1).decode("utf-8", "ignore")] = data
    return parts


def _file_service_request(method, path, payload=None, timeout=30):
    """服务内部调用文件服务（不经网关），返回 (status, headers, body bytes)。"""
    url = "http://%s:%d%s" % (service_host("file"), SERVICE_PORTS["file"], path)
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()
    except Exception as e:
        body = json.dumps({"error": "file service unavailable", "detail": str(e)[:120]},
                          ensure_ascii=False).encode("utf-8")
        return 502, {}, body


def _clamp(value, lo, hi, default):
    try:
        return max(lo, min(hi, float(value)))
    except Exception:
        return default


def validate_config(data):
    """按 spec 对新增字段做范围校验，返回清洗后的配置。"""
    cfg = merge_defaults(data)
    cfg["bot_name"] = str(cfg.get("bot_name", "") or "")
    cfg["welcome"] = str(cfg.get("welcome", "") or "")
    cfg["model"] = str(cfg.get("model", "") or "")
    cfg["temperature"] = _clamp(cfg.get("temperature"), 0, 2, 0.3)
    cfg["max_tokens"] = int(_clamp(cfg.get("max_tokens"), 1, 4000, 800))
    scenes = cfg.get("scenes") or {}
    for key in ("chitchat", "query", "clarify"):
        s = scenes.get(key) or {}
        s["temperature"] = _clamp(s.get("temperature"), 0, 2, 0.3)
        s["max_tokens"] = int(_clamp(s.get("max_tokens"), 1, 4000, 800))
        scenes[key] = s
    clarify = scenes.get("clarify") or {}
    clarify["options_count"] = int(_clamp(clarify.get("options_count"), 2, 5, 4))
    clarify["max_rounds"] = int(_clamp(clarify.get("max_rounds"), 1, 5, 3))
    scenes["clarify"] = clarify
    cfg["scenes"] = scenes
    clf = cfg.get("intent_classifier") or {}
    clf["threshold"] = _clamp(clf.get("threshold"), 0, 1, 0.35)
    cfg["intent_classifier"] = clf
    retention = cfg.get("conversation_retention") or {}
    retention["max_rows"] = int(_clamp(retention.get("max_rows"), 1, 1000000, 10000))
    retention["max_days"] = int(_clamp(retention.get("max_days"), 1, 3650, 90))
    cfg["conversation_retention"] = retention
    entries = cfg.get("entries") or {}
    pos = entries.get("pos") or {}

    def _entry_pos(value):
        if isinstance(value, dict) and isinstance(value.get("x"), (int, float)) and isinstance(value.get("y"), (int, float)):
            return {
                "x": int(_clamp(value.get("x"), -4000, 4000, 0)),
                "y": int(_clamp(value.get("y"), -4000, 4000, 0)),
            }
        return {"x": 0, "y": 0}

    legacy = pos if isinstance(pos.get("x"), (int, float)) and isinstance(pos.get("y"), (int, float)) else None
    entries["pos"] = {
        "chat": _entry_pos(pos.get("chat") if isinstance(pos.get("chat"), dict) else legacy),
        "go": _entry_pos(pos.get("go") if isinstance(pos.get("go"), dict) else None),
        "video_extract": _entry_pos(pos.get("video_extract") if isinstance(pos.get("video_extract"), dict) else None),
        "stock": _entry_pos(pos.get("stock") if isinstance(pos.get("stock"), dict) else None),
        "product_guide": _entry_pos(pos.get("product_guide") if isinstance(pos.get("product_guide"), dict) else None),
        "paper_writer": _entry_pos(pos.get("paper_writer") if isinstance(pos.get("paper_writer"), dict) else None),
        "product_audit": _entry_pos(pos.get("product_audit") if isinstance(pos.get("product_audit"), dict) else None),
    }
    cfg["entries"] = entries
    from agent_prompt import validate_agent
    from go_agent_prompt import validate_go_agent
    from video_agent_prompt import validate_video_agent
    from stock_agent_prompt import validate_stock_agent
    from product_guide_prompt import validate_product_guide_agent
    from paper_writer_prompt import validate_paper_writer_agent
    from product_audit_prompt import validate_product_audit_agent
    agent = (cfg.get("agents") or {}).get("customer_service")
    ok, path = validate_agent(agent)
    if not ok:
        raise ValueError(path)
    go_agent = (cfg.get("agents") or {}).get("go")
    ok, path = validate_go_agent(go_agent)
    if not ok:
        raise ValueError(path)
    video_agent = (cfg.get("agents") or {}).get("video_extract")
    ok, path = validate_video_agent(video_agent)
    if not ok:
        raise ValueError(path)
    stock_agent = (cfg.get("agents") or {}).get("stock")
    ok, path = validate_stock_agent(stock_agent)
    if not ok:
        raise ValueError(path)
    guide_agent = (cfg.get("agents") or {}).get("product_guide")
    ok, path = validate_product_guide_agent(guide_agent)
    if not ok:
        raise ValueError(path)
    paper_agent = (cfg.get("agents") or {}).get("paper_writer")
    ok, path = validate_paper_writer_agent(paper_agent)
    if not ok:
        raise ValueError(path)
    audit_agent = (cfg.get("agents") or {}).get("product_audit")
    ok, path = validate_product_audit_agent(audit_agent)
    if not ok:
        raise ValueError(path)
    # 悬浮入口由智能体启用状态单一控制，避免两处开关冲突
    for key, value in (("chat", agent), ("go", go_agent), ("video_extract", video_agent),
                       ("stock", stock_agent), ("product_guide", guide_agent),
                       ("paper_writer", paper_agent), ("product_audit", audit_agent)):
        entries[key] = bool((value or {}).get("enabled", True))
    cfg["entries"] = entries
    return cfg


_STATUS_HEAVY_CACHE = {"key": None, "ts": 0.0, "kb": [], "ontology": 0}


def _status_heavy():
    """缓存驾驶舱快照中的重开销读取（知识库全量加载与本体计数），文件变更立即失效，最长 5 秒。"""
    key = (CONFIG_FILE.stat().st_mtime_ns if CONFIG_FILE.exists() else 0,
           Path(KB_FILE).stat().st_mtime_ns if Path(KB_FILE).exists() else 0)
    now = time.monotonic()
    cached = _STATUS_HEAVY_CACHE
    if cached["key"] == key and now - cached["ts"] < 5:
        return cached["kb"], cached["ontology"]
    kb_items = rag.load(KB_FILE)
    ontology_count = ontology_tool.count()
    cached.update({"key": key, "ts": now, "kb": kb_items, "ontology": ontology_count})
    return kb_items, ontology_count


def build_status():
    """给驾驶舱总览用的运行快照，全部只读，不需要口令。"""
    cfg = load_config()
    kb_items, ontology_count = _status_heavy()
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
        "ontology": {"count": ontology_count, "ready": ontology_count > 0},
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


def _bearer(handler):
    value = handler.headers.get("Authorization", "")
    return value[7:].strip() if value.lower().startswith("bearer ") else ""


def _body(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length) if length else b"{}"
    try:
        return json.loads(raw or b"{}")
    except Exception:
        return None


class Handler(ServiceHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/auth/me":
            token = _bearer(self)
            user = auth.get_session(token)
            self._send(200 if user else 401, user or {"error": "未登录或登录已过期"})
            return
        elif path == "/api/auth/avatar":
            token = _bearer(self)
            user = auth.get_session(token)
            if not user:
                self._send(401, {"error": "未登录或登录已过期"})
                return
            fid = user.get("avatar_file_id")
            if not fid:
                self._send(404, {"error": "尚未设置头像"})
                return
            status, headers, payload = _file_service_request("GET", "/api/file/download?id=%d" % int(fid))
            if status != 200:
                self._send(404, {"error": "头像文件不可用"})
                return
            ctype = (headers.get("Content-Type") if headers else "") or "image/jpeg"
            self._send(200, payload, ctype)
            return
        elif path == "/api/permissions/catalog":
            self._send(200, {
                "modules": auth.PERMISSION_CATALOG,
                "all_permissions": sorted(auth.ALL_PERMS),
                "view_menu_perm": auth.VIEW_MENU_PERM,
            })
            return
        elif path == "/api/roles":
            self._send(200, auth.list_roles())
            return
        elif path == "/api/users":
            items = auth.list_users()
            self._send(200, {"items": items, "total": len(items)})
            return
        elif path == "/api/config":
            cfg = load_config()
            cfg["widget_skin"] = widget_skin.effective()
            self._send(200, cfg)
        elif path == "/api/widget-skin":
            self._send(200, widget_skin.effective())
        elif path == "/api/site-config":
            self._send(200, site_config.effective())
        elif path == "/api/widget-skin/image":
            found = widget_skin.image()
            if not found:
                self._send(404, {"error": "未设置悬浮球形象"})
                return
            payload, ctype = found
            self._send(200, payload, ctype)
        elif path == "/api/changelog":
            from urllib.parse import parse_qs
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            size = qs.get("size", "")
            if not size or size == "all":
                self._send(200, changelog_service.get_all())
            else:
                self._send(200, changelog_service.get_page(qs.get("before", ""), size))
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
            tid = qs.get("id", [""])[0]
            self._send(200, visitlog.conversation_detail(tid))
        else:
            self._send(404, {"error": "not found", "service": "admin"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/auth/login":
            # 仅采信网关覆盖注入的可信真实 IP，忽略客户端伪造的 X-Forwarded-For
            client_key = (self.headers.get("X-Real-Client-IP") or self.client_address[0]).strip()
            ip_key, user_key = "ip:" + client_key, ""
            allowed, remain = auth.login_allowed(ip_key)
            data = _body(self)
            username = (data.get("username") if isinstance(data, dict) else "") or ""
            if username:
                user_key = "user:" + str(username).strip()
                u_allowed, u_remain = auth.login_allowed(user_key)
                if u_allowed is False and (not allowed or u_remain > remain):
                    allowed, remain = u_allowed, u_remain
            if not allowed:
                auth.log_login(username, client_key, "locked", "too many failures")
                self._send(429, {"error": "登录失败次数过多，请 %d 秒后重试" % remain, "retry_after": remain})
                return
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            user = auth.authenticate(data.get("username"), data.get("password"))
            if not user:
                auth.note_login_failure(ip_key)
                if user_key:
                    auth.note_login_failure(user_key)
                auth.log_login(username, client_key, "fail", "invalid credentials")
                self._send(401, {"error": "账户名或密码错误，或账号已停用"})
                return
            auth.clear_login_fails(ip_key)
            if user_key:
                auth.clear_login_fails(user_key)
            auth.log_login(user["username"], client_key, "ok", "")
            token = auth.create_session(user["id"])
            self._send(200, {"ok": True, "token": token, "user": user})
            return
        elif path == "/api/auth/logout":
            auth.delete_session(_bearer(self))
            self._send(200, {"ok": True})
            return
        elif path == "/api/auth/password":
            token = _bearer(self)
            user = auth.get_session(token)
            if not user:
                self._send(401, {"error": "未登录或登录已过期"})
                return
            client_ip = (self.headers.get("X-Real-Client-IP") or self.client_address[0]).strip()
            user_key = "user:" + user["username"]
            allowed, remain = auth.login_allowed(user_key)
            if not allowed:
                auth.log_login(user["username"], client_ip, "locked", "password change too many failures")
                self._send(429, {"error": "原密码错误次数过多，请 %d 秒后重试" % remain, "retry_after": remain})
                return
            data = _body(self)
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            try:
                auth.change_own_password(user["id"], data.get("old_password"), data.get("new_password"))
            except ValueError as e:
                if str(e) == "原密码不正确":
                    auth.note_login_failure(user_key)
                    auth.log_security_event(user["username"], client_ip, "password_change_fail",
                                            "old password incorrect")
                self._send(400, {"error": str(e)})
                return
            auth.clear_login_fails(user_key)
            auth.log_security_event(user["username"], client_ip, "password_change", "ok")
            self._send(200, {"ok": True, "relogin": True})
            return
        elif path == "/api/auth/avatar":
            token = _bearer(self)
            user = auth.get_session(token)
            if not user:
                self._send(401, {"error": "未登录或登录已过期"})
                return
            data = _body(self)
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            name = str(data.get("original_name") or "").strip()
            b64 = data.get("data") or ""
            if not name or not b64:
                self._send(400, {"error": "请选择头像图片"})
                return
            try:
                fstatus, _, fbody = _file_service_request(
                    "POST", "/api/file/upload",
                    {"biz_type": "avatar", "original_name": name, "data": b64},
                )
                fres = json.loads(fbody.decode("utf-8")) if fbody else {}
            except Exception:
                fstatus, fres = 502, {}
            if fstatus != 200 or not fres.get("ok"):
                err = fres.get("error") or "头像上传失败"
                if fstatus == 413:
                    err = "头像不能超过 2MB"
                elif err.startswith("avatar only accepts"):
                    err = "头像仅支持 jpg / png / webp 图片"
                elif err.startswith("invalid extension"):
                    err = "头像仅支持 jpg / png / webp 图片"
                self._send(400 if 400 <= fstatus < 500 else 502, {"error": err})
                return
            try:
                updated = auth.update_own_profile(user["id"], avatar_file_id=fres.get("fileId"))
            except ValueError as e:
                self._send(400, {"error": str(e)})
                return
            self._send(200, {"ok": True, "user": updated})
            return
        elif path == "/api/roles/permissions":
            data = _body(self)
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            try:
                role, affected = auth.update_role(data.get("id"), permissions=data.get("permissions"))
                self._send(200, {"ok": True, "role": role, "affected_users": affected})
            except (ValueError, TypeError) as e:
                self._send(400, {"error": str(e)})
            return
        elif path == "/api/roles":
            data = _body(self)
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            try:
                role = auth.create_role(data.get("name"), data.get("description"), data.get("permissions"))
                self._send(200, {"ok": True, "role": role, "affected_users": []})
            except ValueError as e:
                self._send(400, {"error": str(e)})
            return
        elif path == "/api/users/roles":
            data = _body(self)
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            try:
                user, affected = auth.set_user_roles(data.get("id"), data.get("role_ids"))
                self._send(200, {"ok": True, "user": user, "affected_users": affected})
            except (ValueError, TypeError) as e:
                self._send(400, {"error": str(e)})
            return
        elif path == "/api/users":
            data = _body(self)
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            try:
                user = auth.create_user(
                    data.get("username"), data.get("password"),
                    data.get("display_name"), data.get("status", 1),
                    data.get("role_ids"),
                )
                self._send(200, {"ok": True, "user": user})
            except ValueError as e:
                self._send(400, {"error": str(e)})
            return
        elif path == "/api/users/password":
            data = _body(self)
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            try:
                user = auth.update_user(data.get("id"), password=data.get("password"))
                auth.invalidate_user_sessions(user["id"])
                self._send(200, {"ok": True, "user": user})
            except (ValueError, TypeError) as e:
                self._send(400, {"error": str(e)})
            return
        if path == "/api/widget-skin":
            data = _body(self)
            if not isinstance(data, dict):
                self._send(400, {"error": "invalid json"})
                return
            try:
                skin = widget_skin.save_upload(
                    data.get("image"), data.get("name") or "",
                    self.headers.get("X-Auth-User") or "",
                )
            except ValueError as e:
                self._send(400, {"error": str(e)})
                return
            self._send(200, {"ok": True, "widget_skin": skin})
            return
        if path == "/api/site-config":
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length > site_config.MAX_VIDEO_BYTES + 4 * 1024 * 1024:
                self._send(413, {"error": "上传内容超过限制"})
                return
            raw = self.rfile.read(length) if length else b""
            ctype = self.headers.get("Content-Type", "")
            try:
                options = None
                if ctype.startswith("multipart/form-data"):
                    m = re.search(r'boundary="?([^";\s]+)"?', ctype)
                    parts = _parse_multipart(raw, m.group(1) if m else "")
                    site_name = parts.get("site_name", b"").decode("utf-8", "ignore")
                    video = parts.get("video")
                    poster = parts.get("poster")
                    opt_raw = parts.get("options", b"").decode("utf-8", "ignore").strip()
                    if opt_raw:
                        options = json.loads(opt_raw)
                else:
                    data = json.loads(raw or b"{}")
                    if not isinstance(data, dict):
                        raise ValueError("invalid json")
                    site_name = data.get("site_name", "")
                    options = data.get("options")
                    if options is None:
                        options = {k: v for k, v in data.items() if k != "site_name"}
                    video = poster = None
                cfg = site_config.save(
                    site_name=site_name, video=video, poster=poster, options=options,
                    updated_by=self.headers.get("X-Auth-User") or "",
                )
            except ValueError as e:
                self._send(400, {"error": str(e)})
                return
            except Exception as e:
                self._send(500, {"error": "保存站点配置失败：" + str(e)[:120]})
                return
            self._send(200, {"ok": True, "site_config": cfg})
            return
        if path == "/api/config":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw or b"{}")
            except Exception:
                self._send(400, {"error": "invalid json"})
                return
            try:
                cfg = validate_config(data)
            except ValueError as e:
                self._send(400, {"error": "invalid agent config", "path": str(e)})
                return
            old = load_config()
            changed = json.dumps(cfg, sort_keys=True, ensure_ascii=False) != json.dumps(old, sort_keys=True, ensure_ascii=False)
            if changed:
                save_config(cfg)
            self._send(200, {"ok": True, "changed": changed, "config": cfg})
            return
        self._send(404, {"error": "not found", "service": "admin"})

    def do_PUT(self):
        path = urlparse(self.path).path
        if path == "/api/auth/profile":
            token = _bearer(self)
            user = auth.get_session(token)
            if not user:
                self._send(401, {"error": "未登录或登录已过期"})
                return
            data = _body(self)
            if not isinstance(data, dict):
                self._send(400, {"error": "invalid json"})
                return
            kwargs = {}
            if "display_name" in data:
                kwargs["display_name"] = data.get("display_name")
            if "avatar_file_id" in data:
                kwargs["avatar_file_id"] = data.get("avatar_file_id")
            try:
                updated = auth.update_own_profile(user["id"], **kwargs)
                self._send(200, {"ok": True, "user": updated})
            except (ValueError, TypeError) as e:
                self._send(400, {"error": str(e)})
            return
        if path == "/api/users":
            data = _body(self)
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            try:
                user = auth.update_user(
                    data.get("id"),
                    display_name=data.get("display_name"),
                    status=data.get("status"),
                    password=data.get("password"),
                )
                if data.get("password") or data.get("status") == 0:
                    auth.invalidate_user_sessions(user["id"])
                self._send(200, {"ok": True, "user": user})
            except (ValueError, TypeError) as e:
                self._send(400, {"error": str(e)})
            return
        if path == "/api/roles":
            data = _body(self)
            if data is None:
                self._send(400, {"error": "invalid json"})
                return
            try:
                role, affected = auth.update_role(
                    data.get("id"),
                    name=data.get("name"),
                    description=data.get("description"),
                    permissions=data.get("permissions"),
                )
                self._send(200, {"ok": True, "role": role, "affected_users": affected})
            except (ValueError, TypeError) as e:
                self._send(400, {"error": str(e)})
            return
        self._send(404, {"error": "not found", "service": "admin"})

    def do_DELETE(self):
        from urllib.parse import parse_qs
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/widget-skin":
            self._send(200, {"ok": True, "widget_skin": widget_skin.reset()})
            return
        if path == "/api/roles":
            qs = parse_qs(parsed.query)
            rid = qs.get("id", [""])[0]
            try:
                affected = auth.delete_role(rid)
                self._send(200, {"ok": True, "affected_users": affected})
            except (ValueError, TypeError) as e:
                self._send(400, {"error": str(e)})
            return
        if path == "/api/users":
            qs = parse_qs(parsed.query)
            uid = qs.get("id", [""])[0]
            try:
                auth.delete_user(uid)
                self._send(200, {"ok": True})
            except (ValueError, TypeError) as e:
                self._send(400, {"error": str(e)})
            return
        self._send(404, {"error": "not found", "service": "admin"})


def _warmup():
    """后台预热配置与运行快照依赖，避免重启后工作台首访撞上 MySQL 冷连接。"""
    import threading
    import time
    import traceback

    def run():
        time.sleep(0.5)
        try:
            load_config()
            build_status()
        except Exception:
            traceback.print_exc()

    threading.Thread(target=run, daemon=True, name="admin-warmup").start()


if __name__ == "__main__":
    try:
        auth.init_auth()
    except Exception:
        import traceback
        traceback.print_exc()
    try:
        auth.grant_init_permissions()
    except Exception:
        import traceback
        traceback.print_exc()
    try:
        auth.enforce_session_ttl()
    except Exception:
        import traceback
        traceback.print_exc()
    _warmup()
    port = SERVICE_PORTS["admin"]
    print("admin service on 127.0.0.1:%d" % port)
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()
