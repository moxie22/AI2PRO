# -*- coding: utf-8 -*-
"""商品中台服务：商品列表/详情、Excel 导入、商品治理、对外只读 API。

路由归属 /api/products（含子路径），由网关统一转发。
对外只读 API 在配置 PRODUCT_API_KEY 时校验 X-API-Key。
"""
import base64
import datetime
import hmac
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from http.server import ThreadingHTTPServer

# 统一使用挂载覆盖目录中的新版 db.py；在导入 common 前预载，避免旧副本抢占同名模块
_SVC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SVC_DIR in sys.path:
    sys.path.remove(_SVC_DIR)
sys.path.insert(0, _SVC_DIR)
import importlib.util as _importlib_util
_db_path = os.path.join(_SVC_DIR, "db.py")
_db_spec = _importlib_util.spec_from_file_location("db", _db_path)
db = _importlib_util.module_from_spec(_db_spec)
sys.modules["db"] = db
_db_spec.loader.exec_module(db)
from common import (
    ServiceHandler, SERVICE_PORTS, SERVICE_BIND,
    service_host, tls_context,
)
import product_center
import product_open_api
import product_guide_service
import governance_center
import product_import
import ontology_import


class _Unavailable(Exception):
    pass


class _NotFound(Exception):
    pass


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _file_service_base():
    return "http://%s:%d" % (service_host("file"), SERVICE_PORTS["file"])


def _http_json(method, url, payload=None, headers=None, timeout=30):
    body = None
    hdrs = dict(headers or {})
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            try:
                return resp.status, json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                return resp.status, {"raw": raw.decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            data = {"error": raw.decode("utf-8", "replace")[:200]}
        return e.code, data


def _download_uploaded_content(file_id):
    """通过文件服务读取原始 xlsx 内容；文件服务不可用返回 503。"""
    url = "%s/api/file/download?id=%d" % (_file_service_base(), int(file_id))
    try:
        with urllib.request.urlopen(url, timeout=30, context=tls_context()) as resp:
            return resp.read(), None
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None, "原文件不存在或已被删除"
        if e.code == 503:
            raise _Unavailable("文件服务不可用（FILE_SERVICE=off 或 file 服务未启动）")
        return None, "读取原文件失败：HTTP %s" % e.code
    except Exception as e:
        raise _Unavailable("文件服务不可用：" + str(e)[:120])


def _load_import_meta(file_id):
    try:
        fid = int(file_id)
    except Exception:
        raise ValueError("fileId 无效")
    if fid <= 0:
        raise ValueError("fileId 无效")
    meta = db.get_file_by_id(fid)
    if not meta:
        raise _NotFound("文件不存在：fileId=%d" % fid)
    if str(meta.get("biz_type") or "") != "product_import":
        raise ValueError("文件业务类型不是 product_import")
    filename = str(meta.get("original_name") or "")
    if not filename.lower().endswith(".xlsx"):
        raise ValueError("原文件不是 .xlsx")
    try:
        meta_size = int(meta.get("size") or 0)
    except (TypeError, ValueError):
        meta_size = 0
    if meta_size > product_import.MAX_FILE_SIZE:
        raise ValueError("文件超过 10MB 上限")
    return fid, meta


def _load_ontology_import_meta(file_id):
    try:
        fid = int(file_id)
    except Exception:
        raise ValueError("fileId 无效")
    if fid <= 0:
        raise ValueError("fileId 无效")
    meta = db.get_file_by_id(fid)
    if not meta:
        raise _NotFound("文件不存在：fileId=%d" % fid)
    if str(meta.get("biz_type") or "") != "ontology_import":
        raise ValueError("文件业务类型不是 ontology_import")
    filename = str(meta.get("original_name") or "")
    if not filename.lower().endswith(".xlsx"):
        raise ValueError("原文件不是 .xlsx")
    try:
        meta_size = int(meta.get("size") or 0)
    except (TypeError, ValueError):
        meta_size = 0
    if meta_size > ontology_import.MAX_FILE_SIZE:
        raise ValueError("文件超过 30MB 上限")
    return fid, meta


def _ontology_preview_data(data):
    if not db.mysql_enabled():
        raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
    fid, meta = _load_ontology_import_meta(data.get("fileId"))
    content, err = _download_uploaded_content(fid)
    if err:
        return (404 if "不存在" in err else 400), {"ok": False, "error": err}
    filename = meta.get("original_name", "")
    try:
        old_items = db.load_ontology()
    except Exception as e:
        raise _Unavailable("读取当前本体失败：" + str(e)[:120])
    parsed = ontology_import.parse_workbook(content, filename, old_items)
    categories = parsed.get("categories") or []
    old_items = old_items if isinstance(old_items, list) else []
    diff = ontology_import.build_diff(categories, old_items)
    products = []
    try:
        doc = db.load_products()
        products = doc.get("items") or []
    except Exception:
        products = []
    impact = ontology_import.build_impact(categories, old_items, products)
    parse_ok = bool(parsed.get("ok"))
    can_commit = parse_ok and int(parsed.get("errorTotal") or 0) == 0 and len(categories) > 0
    return 200, {
        "ok": True, "fileId": fid, "filename": filename,
        "size": len(content), "parseOk": parse_ok, "canCommit": can_commit,
        "summary": parsed.get("summary") or {},
        "diff": diff, "impact": impact,
        "errors": parsed.get("errors") or [],
        "errorTotal": int(parsed.get("errorTotal") or 0),
        "warnings": parsed.get("warnings") or [],
        "warningTotal": int(parsed.get("warningTotal") or 0),
    }


def _ontology_commit_data(data):
    if not db.mysql_enabled():
        raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
    fid, meta = _load_ontology_import_meta(data.get("fileId"))
    content, err = _download_uploaded_content(fid)
    if err:
        return (404 if "不存在" in err else 400), {"ok": False, "error": err}
    filename = meta.get("original_name", "")
    try:
        old_items = db.load_ontology()
    except Exception as e:
        raise _Unavailable("读取当前本体失败：" + str(e)[:120])
    old_items = old_items if isinstance(old_items, list) else []
    parsed = ontology_import.parse_workbook(content, filename, old_items)
    if not parsed.get("ok") or int(parsed.get("errorTotal") or 0) > 0:
        return 400, {
            "ok": False, "error": "预检存在错误，不能更新",
            "errors": parsed.get("errors") or [],
            "errorTotal": int(parsed.get("errorTotal") or 0),
        }
    categories = parsed.get("categories") or []
    if not categories:
        return 400, {"ok": False, "error": "没有解析到任何类目"}
    categories = ontology_import.merge_old_extras(categories, old_items)
    old_categories = old_items
    diff = ontology_import.build_diff(categories, old_categories)
    products = []
    try:
        products = db.load_products().get("items") or []
    except Exception:
        products = []
    impact = ontology_import.build_impact(categories, old_categories, products)
    summary = parsed.get("summary") or {}
    meta_payload = {
        "filename": filename, "fileId": fid, "fileHash": meta.get("content_hash", ""),
        "categoryCount": summary.get("categories", len(categories)),
        "attrCount": summary.get("attrs", 0),
        "unitCount": summary.get("units", 0), "brandCount": summary.get("brands", 0),
        "added": diff.get("added", 0), "updated": diff.get("updated", 0),
        "removed": diff.get("removed", 0),
        "summary": summary, "diff": diff, "impact": impact,
    }
    res = db.commit_ontology_import(meta_payload, categories)
    if not res.get("ok"):
        return 500, {"ok": False, "error": res.get("error", "本体更新失败")}
    return 200, {
        "ok": True, "batchNo": res.get("batchNo"), "filename": filename,
        "fileId": fid, "fileUrl": "/api/file/download?id=%d" % fid,
        "categoryCount": res.get("categoryCount", 0),
        "attrCount": summary.get("attrs", 0),
        "unitCount": summary.get("units", 0), "brandCount": summary.get("brands", 0),
        "added": diff.get("added", 0), "updated": diff.get("updated", 0),
        "removed": diff.get("removed", 0), "diff": diff, "impact": impact,
        "backupCount": res.get("backupCount", 0),
    }


def _load_import_context():
    if not db.mysql_enabled():
        raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
    try:
        doc = db.load_products()
    except Exception as e:
        raise _Unavailable("MySQL 不可用：" + str(e)[:120])
    items = doc.get("items") or []
    existing_map = {}
    for it in items:
        pid = str(it.get("id") or "").strip()
        if pid:
            existing_map[pid] = it
    old_image_keys = set((doc.get("images") or {}).keys())
    return existing_map, old_image_keys


def _file_checker():
    cache = {}

    def check(fid):
        if fid not in cache:
            try:
                cache[fid] = db.get_file_by_id(int(fid)) is not None
            except Exception:
                cache[fid] = False
        return cache[fid]

    return check


def _upload_product_image(data, filename, mime):
    """确认导入时将嵌入图/data URL 图片上传文件服务（biz_type=product）。"""
    b64 = base64.b64encode(data or b"").decode("ascii")
    status, body = _http_json(
        "POST", _file_service_base() + "/api/file/upload",
        {"biz_type": "product", "original_name": filename or "image.png", "data": b64},
        timeout=60,
    )
    if status != 200 or not body.get("ok"):
        raise RuntimeError(str(body.get("error") or ("HTTP %s" % status)))
    fid = body.get("fileId") or (body.get("file") or {}).get("id")
    if not fid:
        raise RuntimeError("文件服务未返回 fileId")
    return int(fid)


def _upload_import_file(filename, blob):
    status, body = _http_json(
        "POST", _file_service_base() + "/api/file/upload",
        {"biz_type": "product_import", "original_name": filename,
         "data": base64.b64encode(blob).decode("ascii")},
        timeout=60,
    )
    if status == 200 and body.get("ok"):
        return body.get("fileId") or (body.get("file") or {}).get("id")
    if status == 503:
        raise _Unavailable("文件服务不可用（FILE_SERVICE=off 或 file 服务未启动）")
    raise ValueError(str(body.get("error") or ("上传文件失败：HTTP %s" % status)))


def _import_preview(data):
    if not db.mysql_enabled():
        raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
    fid, meta = _load_import_meta(data.get("fileId"))
    content, err = _download_uploaded_content(fid)
    if err:
        return (404 if "不存在" in err else 400), {"ok": False, "error": err}
    existing_map, old_image_keys = _load_import_context()
    ok, parsed_or_err = product_import.parse_workbook(
        content, meta.get("original_name", ""), existing_map, old_image_keys, _file_checker())
    if not ok:
        return 400, parsed_or_err
    body = product_import.build_preview_result(
        parsed_or_err, fid, meta.get("original_name", ""), len(content))
    return 200, body


def _confirm_by_file_id(file_id, bindings):
    if not db.mysql_enabled():
        raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
    fid, meta = _load_import_meta(file_id)
    content, err = _download_uploaded_content(fid)
    if err:
        return (404 if "不存在" in err else 400), {"ok": False, "error": err}
    existing_map, old_image_keys = _load_import_context()
    ok, parsed_or_err = product_import.parse_workbook(
        content, meta.get("original_name", ""), existing_map, old_image_keys, _file_checker())
    if not ok:
        return 400, parsed_or_err
    ok, payload = product_import.apply_bindings_and_upload(
        parsed_or_err, existing_map, bindings, upload_image=_upload_product_image)
    if not ok:
        return 400, payload
    batch = {
        "file_id": fid,
        "filename": meta.get("original_name", ""),
        "file_hash": meta.get("content_hash", ""),
        "mode": "upsert",
        "created_at": _now(),
    }
    ok_db, res = db.commit_product_import({
        "batch": batch, "items": payload["items"], "errors": payload["errors"],
    })
    if not ok_db:
        return 500, {"ok": False, "error": res.get("error", "导入落库失败")}
    return 200, {
        "ok": True,
        "importId": res["batch_no"],
        "fileId": fid,
        "filename": meta.get("original_name", ""),
        "fileUrl": "/api/file/download?id=%d" % fid,
        "total": res["total"],
        "created": res["created"],
        "updated": res["updated"],
        "failed": res["failed"],
        "status": res["status"],
        "errorTotal": res["errorTotal"],
        "errors": payload["errors"],
    }


def _confirm_legacy(data):
    raw = str(data.get("content") or data.get("content_base64") or "").strip()
    if not raw:
        return 400, {"ok": False, "error": "缺少文件内容"}
    if raw.lower().startswith("data:") and "," in raw:
        raw = raw.split(",", 1)[1]
    try:
        blob = base64.b64decode(raw, validate=False)
    except Exception:
        return 400, {"ok": False, "error": "文件内容不是有效的 base64"}
    if not blob:
        return 400, {"ok": False, "error": "上传文件为空"}
    filename = str(data.get("filename") or "legacy_import.xlsx").strip()
    if not filename.lower().endswith(".xlsx"):
        if "." not in Path(filename).name:
            filename += ".xlsx"
        else:
            return 400, {"ok": False, "error": "仅支持 .xlsx 文件"}
    try:
        fid = _upload_import_file(filename, blob)
    except _Unavailable:
        raise
    except ValueError as e:
        return 400, {"ok": False, "error": str(e)}
    status, body = _confirm_by_file_id(fid, [])
    if status == 200 and isinstance(body, dict):
        body["deprecated"] = True
    return status, body


def _judge(data):
    return isinstance(data, dict)


class Handler(ServiceHandler):
    def _open_authorized(self):
        """对外只读 API 鉴权：配置 PRODUCT_API_KEY 时校验，未配置时开放只读。"""
        expected = os.environ.get("PRODUCT_API_KEY", "").strip()
        if not expected:
            return True
        got = (self.headers.get("X-API-Key") or "").strip()
        if not got:
            auth = (self.headers.get("Authorization") or "").strip()
            if auth.lower().startswith("bearer "):
                got = auth[7:].strip()
        return bool(got) and hmac.compare_digest(got, expected)

    def _public_base_url(self):
        host = (self.headers.get("X-Forwarded-Host") or
                self.headers.get("Host") or "").split(",")[0].strip()
        if not host:
            return ""
        proto = (self.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip().lower()
        if proto not in ("http", "https"):
            proto = "http"
        return "%s://%s" % (proto, host)

    def _handle_open_get(self, path, qs):
        if not self._open_authorized():
            self._send(401, {"code": 401, "message": "未授权：请提供有效的 X-API-Key", "data": None})
            return
        base_url = self._public_base_url()
        try:
            if path == "/api/products/open":
                data = product_open_api.meta_payload()
            elif path == "/api/products/open/products":
                data = product_open_api.list_products(qs, base_url=base_url)
            elif path == "/api/products/open/products/detail":
                data = product_open_api.detail_payload(qs.get("id", [""])[0], base_url=base_url)
            elif path == "/api/products/open/products/batch":
                data = product_open_api.batch_payload(qs.get("ids", []), base_url=base_url)
            else:
                self._send(404, {"code": 404, "message": "接口不存在", "data": None})
                return
            self._send(200, {"code": 0, "message": "success", "data": data})
        except product_open_api.ApiError as exc:
            self._send(exc.status, {"code": exc.status, "message": exc.message, "data": None})
        except Exception:
            self._send(500, {"code": 500, "message": "服务内部错误", "data": None})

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
        if path == "/api/products/open" or path.startswith("/api/products/open/"):
            self._handle_open_get(path, qs)
            return
        if path == "/api/products":
            page = qs.get("page", ["1"])[0]
            size = qs.get("size", ["20"])[0]
            query = unquote(qs.get("q", [""])[0])
            bound = qs.get("bound", ["all"])[0]
            status = qs.get("status", ["all"])[0]
            batch_id = unquote(qs.get("batchId", [""])[0])
            change = qs.get("change", ["all"])[0]
            gmap = {}
            allowed_ids = None
            if status == "done" or batch_id or (change and change != "all"):
                try:
                    gmap = governance_center.product_governance_map()
                except Exception:
                    gmap = {}
                if batch_id or (change and change != "all"):
                    allowed_ids = []
                    for pid, info in gmap.items():
                        if batch_id and info.get("batchId") != batch_id:
                            continue
                        if change and change != "all" and change not in (info.get("changes") or []):
                            continue
                        allowed_ids.append(pid)
            data = product_center.list_products(
                page=page, size=size, q=query, bound=bound, status=status,
                allowed_ids=allowed_ids)
            if gmap:
                for row in data.get("items", []):
                    row["governance"] = gmap.get(row.get("id"))
            elif allowed_ids is not None:
                for row in data.get("items", []):
                    row["governance"] = None
            self._send(200, data)
            return
        if path == "/api/products/detail":
            pid = unquote(qs.get("id", [""])[0])
            self._send(200, product_center.detail_payload(pid))
            return
        if path == "/api/products/image":
            key = unquote(qs.get("key", [""])[0])
            doc = product_center._load_doc()
            url = product_center._image_url(key, doc.get("images") or {})
            if not url.startswith("data:image/"):
                self._send(404, {"error": "image not found"})
                return
            head, sep, b64 = url.partition(",")
            if not sep:
                self._send(404, {"error": "image invalid"})
                return
            mime = head[5:].split(";")[0] if head.startswith("data:") else "image/jpeg"
            try:
                raw = base64.b64decode(b64)
            except Exception:
                self._send(404, {"error": "image invalid"})
                return
            self._send(200, raw, mime, cache_control="public, max-age=86400")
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
        if path == "/api/products/ontology/tree":
            try:
                data = db.ontology_tree(
                    path=unquote(qs.get("path", [""])[0]),
                    q=unquote(qs.get("q", [""])[0]),
                )
                self._send(200 if data.get("ok") else 400, data)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e), "items": []})
            except Exception as e:
                self._send(500, {"ok": False, "error": "品类目录读取失败：" + str(e)[:120], "items": []})
            return
        if path == "/api/products/ontology/detail":
            try:
                code = unquote(qs.get("code", [""])[0])
                data = db.ontology_detail(code)
                self._send(200 if data.get("ok") else 404, data)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(500, {"ok": False, "error": "品类参数读取失败：" + str(e)[:120]})
            return
        if path == "/api/products/ontology/import/records":
            try:
                if not db.mysql_enabled():
                    raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
                data = db.list_ontology_import_records(
                    page=qs.get("page", ["1"])[0], size=qs.get("size", ["10"])[0])
                self._send(200, data)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(503, {"ok": False, "error": "MySQL 不可用：" + str(e)[:120]})
            return
        if path == "/api/products/ontology/import/records/detail":
            try:
                if not db.mysql_enabled():
                    raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
                batch_no = unquote(qs.get("id", [""])[0])
                detail = db.get_ontology_import_detail(batch_no)
                if not detail.get("ok"):
                    self._send(404 if "不存在" in str(detail.get("error", "")) else 400, detail)
                else:
                    self._send(200, detail)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(503, {"ok": False, "error": "MySQL 不可用：" + str(e)[:120]})
            return
        if path == "/api/products/import/records":
            try:
                if not db.mysql_enabled():
                    raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
                page = qs.get("page", ["1"])[0]
                size = qs.get("size", ["10"])[0]
                data = db.list_import_records(page=page, size=size)
                self._send(200, {"ok": True, **data})
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(503, {"ok": False, "error": "MySQL 不可用：" + str(e)[:120]})
            return
        if path == "/api/products/import/records/detail":
            try:
                if not db.mysql_enabled():
                    raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
                batch_id = unquote(qs.get("id", [""])[0])
                detail = db.get_import_record_detail(batch_id)
                if not detail.get("ok"):
                    self._send(404 if "不存在" in str(detail.get("error", "")) else 400, detail)
                else:
                    self._send(200, detail)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(503, {"ok": False, "error": "MySQL 不可用：" + str(e)[:120]})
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
        if path == "/api/products/ontology/import/preview":
            if data.get("fileId") in (None, ""):
                self._send(400, {"ok": False, "error": "缺少 fileId"})
                return
            try:
                status, body = _ontology_preview_data(data)
                self._send(status, body)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except _NotFound as e:
                self._send(404, {"ok": False, "error": str(e)})
            except ValueError as e:
                self._send(400, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(500, {"ok": False, "error": "预检失败：" + str(e)[:160]})
            return
        if path == "/api/products/ontology/import/commit":
            if data.get("fileId") in (None, ""):
                self._send(400, {"ok": False, "error": "缺少 fileId"})
                return
            try:
                status, body = _ontology_commit_data(data)
                self._send(status, body)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except _NotFound as e:
                self._send(404, {"ok": False, "error": str(e)})
            except ValueError as e:
                self._send(400, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(500, {"ok": False, "error": "更新失败：" + str(e)[:160]})
            return
        if path == "/api/products/ontology/import/rollback":
            try:
                if not db.mysql_enabled():
                    raise _Unavailable("MySQL 不可用，请先配置并启动 MySQL")
                result = db.rollback_ontology_import(data.get("batchNo"))
                self._send(200 if result.get("ok") else 400, result)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(500, {"ok": False, "error": "回滚失败：" + str(e)[:160]})
            return
        if path == "/api/products/import/preview":
            if data.get("fileId") in (None, ""):
                self._send(400, {"ok": False, "error": "缺少 fileId"})
                return
            try:
                status, body = _import_preview(data)
                self._send(status, body)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except _NotFound as e:
                self._send(404, {"ok": False, "error": str(e)})
            except ValueError as e:
                self._send(400, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(500, {"ok": False, "error": "预检失败：" + str(e)[:160]})
            return
        if path == "/api/products/import":
            mode = str(data.get("mode") or "upsert").strip().lower()
            if mode != "upsert":
                self._send(400, {"ok": False, "error": "mode 仅支持 upsert"})
                return
            try:
                if data.get("fileId") not in (None, ""):
                    bindings = data.get("imageBindings")
                    if bindings is None:
                        bindings = []
                    if not isinstance(bindings, list):
                        self._send(400, {"ok": False, "error": "imageBindings 必须是数组"})
                        return
                    status, body = _confirm_by_file_id(data.get("fileId"), bindings)
                    self._send(status, body)
                    return
                if not str(data.get("content") or data.get("content_base64") or "").strip():
                    self._send(400, {"ok": False, "error": "缺少 fileId 或文件内容"})
                    return
                status, body = _confirm_legacy(data)
                self._send(status, body)
            except _Unavailable as e:
                self._send(503, {"ok": False, "error": str(e)})
            except _NotFound as e:
                self._send(404, {"ok": False, "error": str(e)})
            except ValueError as e:
                self._send(400, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(500, {"ok": False, "error": "导入失败：" + str(e)[:160]})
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
            result = gov_post[path](data)
            self._send(200 if result.get("ok") else 400, result)
            return
        if path == "/api/products/governance/tasks/judge":
            result = governance_center.judge_sample(data.get("id"), data.get("productId"),
                                                     data.get("conclusion"), data.get("note", ""))
            self._send(200 if result.get("ok") else 400, result)
            return
        if path == "/api/products/governance/titles/generate":
            result = governance_center.title_generate(data.get("ids"))
            self._send(200, result)
            return
        if path == "/api/products/guide/chat":
            try:
                result = product_guide_service.chat(data)
                self._send(200, result)
            except ValueError as e:
                self._send(400, {"ok": False, "error": str(e)})
            except Exception as e:
                self._send(500, {"ok": False, "error": "导购服务异常：" + str(e)[:160]})
            return
        self._send(404, {"error": "not found", "service": "product"})


def _warmup_governance():
    """后台预热治理全量计算结果，避免容器重启后的首次请求撞上长计算。"""
    import time
    import traceback
    time.sleep(1.0)
    try:
        product_center._load_doc()
        product_center.ontology_items()
    except Exception:
        traceback.print_exc()
    for name in ("_title_dataset", "_category_dataset", "_attr_dataset",
                 "_anomaly_dataset", "_tasks_dataset"):
        try:
            started = time.time()
            getattr(governance_center, name)()
            print("warmup %s %.2fs" % (name, time.time() - started), flush=True)
        except Exception:
            traceback.print_exc()


if __name__ == "__main__":
    import threading
    threading.Thread(target=_warmup_governance, daemon=True, name="gov-warmup").start()
    port = SERVICE_PORTS["product"]
    print("product service on 127.0.0.1:%d" % port)
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()