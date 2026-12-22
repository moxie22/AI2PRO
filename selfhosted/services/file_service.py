# -*- coding: utf-8 -*-
"""文件服务（规格 024）：上传、下载、列表、删除四类接口 + 后台文档解析任务。

文件存宿主机目录（FILE_DIR），按 products/、docs/ 分目录，文件名用内容哈希加
原扩展名，避免重名与路径穿越。元数据存 MySQL 的 file 表，文件内容不入库。
PDF / Word 由后台任务异步解析、切片、编码入 embedding 表，上传接口只落盘写
元数据后立即返回。

对外统一走网关 /api/file/* 转发；FILE_SERVICE=off 时接口返回 503，不返回堆栈。
DELETE 由后台任务异步执行；URL 下载与列表在 on 时可用。
"""
import os
import json
import hashlib
import datetime
import threading
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from http.server import ThreadingHTTPServer

from common import (
    ServiceHandler, SERVICE_PORTS, SERVICE_BIND, ADMIN_TOKEN, FILE_SERVICE,
    FILE_DIR, DOC_SCAN_INTERVAL,
)
import db
import docparse
import embedding
import migrate

ROOT = Path(FILE_DIR)
BIZ_DIRS = {"product": "products", "product_import": "product_imports", "doc": "docs"}
BIZ_TYPES = set(BIZ_DIRS)
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf", ".docx", ".xlsx"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
MAX_SIZES = {"product": 5 * 1024 * 1024, "product_import": 10 * 1024 * 1024}


def _ensure_dirs():
    for sub in BIZ_DIRS.values():
        (ROOT / sub).mkdir(parents=True, exist_ok=True)


def _safe_rel(biz_type, content_hash, ext):
    """构造相对路径，只允许固定子目录 + 哈希文件名，杜绝路径穿越。"""
    sub = BIZ_DIRS[biz_type]
    return "%s/%s%s" % (sub, content_hash, ext.lower())


def _mime(ext):
    return {
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml",
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }.get(ext.lower(), "application/octet-stream")


def _read_body(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    return handler.rfile.read(length) if length else b""


def _authorized(handler):
    return handler.headers.get("X-Admin-Token") == ADMIN_TOKEN


def upload(payload):
    """落盘 + 写元数据 + 返回文件信息。重复内容哈希直接复用不重算。

    payload 含 biz_type / name / data(base64) / ref_id(可选)。
    返回 (status, dict)。路径穿越、非法类型、缺 MySQL 时返回明确错误。
    """
    import base64
    biz_type = str(payload.get("biz_type", "")).strip().lower()
    name = str(payload.get("original_name") or payload.get("name", "")).strip()
    ref_id = str(payload.get("ref_id", "")).strip()
    if biz_type not in BIZ_TYPES:
        return 400, {"error": "invalid biz_type", "allowed": sorted(BIZ_TYPES)}
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXT:
        return 400, {"error": "invalid extension", "allowed": sorted(ALLOWED_EXT)}
    if biz_type == "product_import" and ext != ".xlsx":
        return 400, {"error": "product_import only accepts .xlsx"}
    if biz_type == "product" and ext not in IMAGE_EXT:
        return 400, {"error": "product only accepts image files"}
    raw_b64 = payload.get("data") or payload.get("content_base64") or ""
    try:
        content = base64.b64decode(raw_b64, validate=True)
    except Exception:
        return 400, {"error": "invalid base64 data"}
    if not content:
        return 400, {"error": "empty file"}
    max_size = MAX_SIZES.get(biz_type)
    if max_size and len(content) > max_size:
        return 413, {"error": "file too large", "maxBytes": max_size}
    if not db.mysql_enabled():
        return 503, {"error": "metadata store unavailable"}
    content_hash = hashlib.sha256(content).hexdigest()
    rel = _safe_rel(biz_type, content_hash, ext)
    _ensure_dirs()
    target = ROOT / rel
    if not target.exists():
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(content)
        os.replace(str(tmp), str(target))
    existing = db.get_file_by_hash(content_hash, biz_type=biz_type)
    if existing:
        return 200, {"ok": True, "duplicated": True, "file": existing,
                     "fileId": existing["id"], "filename": existing.get("original_name", name),
                     "size": existing.get("size", len(content)),
                     "url": "/api/file/download?id=%d" % existing["id"]}
    row = {
        "biz_type": biz_type,
        "original_name": name,
        "rel_path": rel,
        "mime": _mime(ext),
        "size": len(content),
        "content_hash": content_hash,
        "ref_id": ref_id,
        "parse_status": "pending" if biz_type == "doc" and docparse.supported(name) else "none",
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    file_id = db.insert_file(row)
    if not file_id:
        return 503, {"error": "metadata write failed"}
    out = db.get_file_by_id(file_id)
    return 200, {"ok": True, "duplicated": False, "file": out,
                 "fileId": file_id, "filename": name, "size": len(content),
                 "url": "/api/file/download?id=%d" % file_id}


def parse_pending_once():
    """后台任务单次扫描：解析待处理文档，切片入库并编码向量。

    返回本次处理条数。任一文件失败只标记 failed，不阻断其余文件。
    """
    if not db.mysql_enabled() or not embedding.available():
        return 0
    done = 0
    for meta in db.pending_docs():
        file_id = meta["id"]
        db.set_parse_status(file_id, "processing")
        try:
            path = ROOT / meta["rel_path"]
            text = docparse.extract(path)
            chunks = docparse.split(text)
            if not chunks:
                raise ValueError("no text extracted")
            file_chunks = []
            vec_rows = []
            version = embedding.model_version()
            content_hash = meta["content_hash"]
            for idx, chunk_text in enumerate(chunks):
                ch = hashlib.md5(chunk_text.encode("utf-8")).hexdigest()
                file_chunks.append((idx, chunk_text, ch))
                ref_id = "%s:%d" % (content_hash, idx)
                vecs = embedding.encode([chunk_text])
                if vecs and len(vecs[0]) == 512:
                    vec_rows.append((ref_id, migrate._pack(vecs[0]), ch))
            db.save_chunks(file_id, file_chunks)
            if vec_rows:
                db.upsert_embeddings("doc", version, vec_rows)
            db.set_parse_status(file_id, "done")
            done += 1
            print("[file] parsed doc id=%d name=%s chunks=%d" %
                  (file_id, meta["original_name"], len(chunks)))
        except Exception as e:
            db.set_parse_status(file_id, "failed")
            print("[file] parse failed id=%d: %s" % (file_id, str(e)[:200]))
    return done


def _doc_worker():
    """后台解析线程：每 DOC_SCAN_INTERVAL 秒扫描一次待解析文档。"""
    while True:
        try:
            parse_pending_once()
        except Exception as e:
            print("[file] doc worker error: %s" % str(e)[:200])
        time.sleep(DOC_SCAN_INTERVAL)


class Handler(ServiceHandler):
    def do_GET(self):
        if not FILE_SERVICE:
            self._send(503, {"error": "file service disabled"})
            return
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        if path == "/api/file/list":
            biz_type = unquote(qs.get("biz_type", [""])[0])
            ref_id = unquote(qs.get("ref_id", [""])[0])
            self._send(200, {"items": db.list_files(biz_type, ref_id),
                             "total": len(db.list_files(biz_type, ref_id))})
        elif path == "/api/file/download":
            self._download(qs.get("id", [""])[0])
        elif path == "/api/file/status":
            self._send(200, {"ok": True, "service": "file",
                             "root": str(ROOT), "doc_scan_interval": DOC_SCAN_INTERVAL})
        else:
            self._send(404, {"error": "not found", "service": "file"})

    def _download(self, file_id):
        try:
            meta = db.get_file_by_id(int(file_id))
        except (ValueError, TypeError):
            meta = None
        if not meta:
            self._send(404, {"error": "file not found"})
            return
        path = ROOT / meta["rel_path"]
        # 二次校验：路径必须落在 ROOT 之内且文件存在，杜绝穿越。
        try:
            in_root = path.resolve().is_relative_to(ROOT.resolve())
        except AttributeError:
            in_root = str(path.resolve()).startswith(str(ROOT.resolve()))
        if not in_root or not path.exists():
            self._send(404, {"error": "file missing"})
            return
        self._send(200, path.read_bytes(), meta["mime"] or "application/octet-stream")

    def do_POST(self):
        if not FILE_SERVICE:
            self._send(503, {"error": "file service disabled"})
            return
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/api/file/upload", "/api/file"):
            if not _authorized(self):
                self._send(401, {"error": "unauthorized"})
                return
            try:
                data = json.loads(_read_body(self) or b"{}")
            except Exception:
                self._send(400, {"error": "invalid json"})
                return
            status, body = upload(data)
            self._send(status, body)
            return
        if path == "/api/file/reparse":
            if not _authorized(self):
                self._send(401, {"error": "unauthorized"})
                return
            try:
                data = json.loads(_read_body(self) or b"{}")
                file_id = int(data.get("id", 0))
            except Exception:
                file_id = 0
            meta = db.get_file_by_id(file_id)
            if not meta or meta["biz_type"] != "doc":
                self._send(404, {"error": "doc not found"})
                return
            db.set_parse_status(file_id, "pending")
            self._send(200, {"ok": True, "queued": file_id})
            return
        self._send(404, {"error": "not found", "service": "file"})

    def do_DELETE(self):
        if not FILE_SERVICE:
            self._send(503, {"error": "file service disabled"})
            return
        parsed = urlparse(self.path)
        if parsed.path != "/api/file":
            self._send(404, {"error": "not found", "service": "file"})
            return
        if not _authorized(self):
            self._send(401, {"error": "unauthorized"})
            return
        qs = parse_qs(parsed.query)
        try:
            file_id = int(qs.get("id", [""])[0])
        except (ValueError, TypeError):
            file_id = 0
        meta = db.get_file_by_id(file_id)
        if not meta:
            self._send(404, {"error": "file not found"})
            return
        if not db.delete_file(file_id):
            self._send(500, {"error": "delete metadata failed"})
            return
        try:
            path = ROOT / meta["rel_path"]
            if path.resolve().is_relative_to(ROOT.resolve()) and path.exists():
                path.unlink()
        except Exception:
            pass
        self._send(200, {"ok": True, "deleted": file_id})


if __name__ == "__main__":
    _ensure_dirs()
    port = SERVICE_PORTS["file"]
    print("file service on %s:%d (enabled=%s root=%s)" %
          (SERVICE_BIND, port, FILE_SERVICE, ROOT))
    if FILE_SERVICE:
        threading.Thread(target=_doc_worker, daemon=True).start()
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()
