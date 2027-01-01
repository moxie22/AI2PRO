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
import re
import json
import hashlib
import datetime
import threading
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote, quote
from http.server import ThreadingHTTPServer

from common import (
    ServiceHandler, SERVICE_PORTS, SERVICE_BIND, FILE_SERVICE,
    FILE_DIR, DOC_SCAN_INTERVAL,
)
import db
import docparse
import embedding
import migrate

ROOT = Path(FILE_DIR)
BIZ_DIRS = {"product": "products", "product_import": "product_imports",
            "ontology_import": "ontology_imports", "doc": "docs", "chat": "chat",
            "avatar": "avatars"}
BIZ_TYPES = set(BIZ_DIRS)
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf",
               ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
               ".txt", ".md", ".csv", ".mp4", ".webm"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
MAX_CHUNKS_PER_DOC = 2000
# 访客附件白名单：禁 svg（内嵌脚本风险），不含可执行文件与压缩包
CHAT_ALLOWED_EXT = (IMAGE_EXT - {".svg"}) | {".mp4", ".webm", ".pdf", ".docx", ".xlsx"}
CHAT_INLINE_EXT = IMAGE_EXT - {".svg"} | {".mp4", ".webm", ".pdf"}
CHAT_MAX_SIZE = 20 * 1024 * 1024
AVATAR_EXT = {".png", ".jpg", ".jpeg", ".webp"}
MAX_SIZES = {"product": 5 * 1024 * 1024, "product_import": 10 * 1024 * 1024,
             "ontology_import": 30 * 1024 * 1024, "doc": 30 * 1024 * 1024,
             "avatar": 2 * 1024 * 1024}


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
        ".mp4": "video/mp4", ".webm": "video/webm",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".doc": "application/msword",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".ppt": "application/vnd.ms-powerpoint",
        ".txt": "text/plain; charset=utf-8",
        ".md": "text/markdown; charset=utf-8",
        ".csv": "text/csv; charset=utf-8",
    }.get(ext.lower(), "application/octet-stream")


def _read_body(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    return handler.rfile.read(length) if length else b""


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
    if biz_type == "ontology_import" and ext != ".xlsx":
        return 400, {"error": "ontology_import only accepts .xlsx"}
    if biz_type == "product" and ext not in IMAGE_EXT:
        return 400, {"error": "product only accepts image files"}
    if biz_type == "avatar" and ext not in AVATAR_EXT:
        return 400, {"error": "avatar only accepts jpg/png/webp"}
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


def _parse_multipart(content_type, body):
    """从 multipart/form-data 提取 file 字段与文本字段，返回 (filename, bytes, fields)。"""
    m = re.search(r'boundary=(?:"([^"]+)"|([^;\s]+))', content_type or "", re.I)
    if not m:
        return None, None, {}
    boundary = (m.group(1) or m.group(2)).encode("ascii", "ignore")
    delim = b"--" + boundary
    fields = {}
    file_name, file_data = None, None
    for part in body.split(delim):
        if not part or part.startswith(b"--"):
            continue
        part = part.lstrip(b"\r\n")
        head, sep, content = part.partition(b"\r\n\r\n")
        if not sep:
            continue
        name_m = re.search(rb'name="([^"]+)"', head, re.I)
        if not name_m:
            continue
        fname_m = re.search(rb'filename="([^"]*)"', head, re.I)
        if content.endswith(b"\r\n"):
            content = content[:-2]
        if fname_m is not None:
            if name_m.group(1) != b"file" or not fname_m.group(1):
                continue
            raw = fname_m.group(1).replace(b"\\", b"/").split(b"/")[-1]
            try:
                file_name = raw.decode("utf-8")
            except UnicodeDecodeError:
                file_name = raw.decode("latin-1", "ignore")
            file_data = content
        else:
            fields[name_m.group(1).decode("utf-8", "ignore")] = content.decode("utf-8", "ignore")
    return file_name, file_data, fields


def upload_chat(handler):
    """访客匿名上传：multipart/form-data，落盘 chat/ 并写 file 元数据。"""
    raw = _read_body(handler)
    if not raw or len(raw) > CHAT_MAX_SIZE + 65536:
        return 413, {"error": "file too large", "maxBytes": CHAT_MAX_SIZE}
    name, content, fields = _parse_multipart(handler.headers.get("Content-Type", ""), raw)
    if not name:
        return 400, {"error": "invalid multipart file field"}
    ext = Path(name).suffix.lower()
    if ext not in CHAT_ALLOWED_EXT:
        return 400, {"error": "unsupported file type", "allowed": sorted(CHAT_ALLOWED_EXT)}
    if not content:
        return 400, {"error": "empty file"}
    if len(content) > CHAT_MAX_SIZE:
        return 413, {"error": "file too large", "maxBytes": CHAT_MAX_SIZE}
    if not db.mysql_enabled():
        return 503, {"error": "metadata store unavailable"}
    content_hash = hashlib.sha256(content).hexdigest()
    rel = _safe_rel("chat", content_hash, ext)
    _ensure_dirs()
    target = ROOT / rel
    if not target.exists():
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(content)
        os.replace(str(tmp), str(target))
    existing = db.get_file_by_hash(content_hash, biz_type="chat")
    if existing:
        return 200, {"ok": True, "duplicated": True, "fileId": existing["id"],
                     "filename": existing.get("original_name", name),
                     "size": existing.get("size", len(content)),
                     "mime": existing.get("mime") or _mime(ext),
                     "url": "/api/file/download?id=%d" % existing["id"]}
    row = {
        "biz_type": "chat",
        "original_name": name[:255],
        "rel_path": rel,
        "mime": _mime(ext),
        "size": len(content),
        "content_hash": content_hash,
        "ref_id": str(fields.get("session_id") or "")[:64],
        "parse_status": "none",
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    file_id = db.insert_file(row)
    if not file_id:
        return 503, {"error": "metadata write failed"}
    return 200, {"ok": True, "duplicated": False, "fileId": file_id,
                 "filename": name, "size": len(content), "mime": row["mime"],
                 "url": "/api/file/download?id=%d" % file_id}


def parse_pending_once():
    """后台任务单次扫描：解析待处理文档并将文本切片入库。

    向量编码拆分到独立的 embed_pending_once，避免单个大文件的编码耗时
    阻塞后续文档的解析与全文检索。任一文件失败只标记 failed，不阻断其余文件。
    """
    if not db.mysql_enabled():
        return 0
    done = 0
    for meta in db.pending_docs():
        file_id = meta["id"]
        db.set_parse_status(file_id, "processing")
        try:
            path = ROOT / meta["rel_path"]
            text = docparse.extract(path)
            try:
                import site_config
                chunk_limit = int(site_config.runtime("doc_chunk_limit", MAX_CHUNKS_PER_DOC))
            except Exception:
                chunk_limit = MAX_CHUNKS_PER_DOC
            chunks = docparse.split(text)[:chunk_limit]
            if not chunks:
                raise ValueError("no text extracted")
            file_chunks = [
                (idx, chunk_text, hashlib.md5(chunk_text.encode("utf-8")).hexdigest())
                for idx, chunk_text in enumerate(chunks)
            ]
            db.save_chunks(file_id, file_chunks)
            db.set_parse_status(file_id, "done")
            done += 1
            print("[file] parsed doc id=%d name=%s chunks=%d" %
                  (file_id, meta["original_name"], len(chunks)))
        except Exception as e:
            db.set_parse_status(file_id, "failed")
            print("[file] parse failed id=%d: %s" % (file_id, str(e)[:200]))
    return done


def embed_pending_once(limit=8):
    """后台任务单次扫描：为已切片但缺向量的切片分批补齐语义向量。

    embedding.ref_id 为 VARCHAR(64)，content_hash 取 56 位再拼切片序号。
    每轮最多编码 limit 个切片，不阻塞文本解析线程与全文检索。
    """
    if not db.mysql_enabled() or not embedding.available():
        return 0
    conn = db._connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT f.content_hash, c.chunk_index, c.text, c.content_hash "
                "FROM `file` f JOIN `file_chunk` c ON f.id=c.file_id "
                "LEFT JOIN `embedding` e ON e.`ref_type`='doc' "
                "AND e.`ref_id`=CONCAT(LEFT(f.content_hash,56),':',c.chunk_index) "
                "WHERE f.`biz_type`='doc' AND f.`parse_status`='done' "
                "AND e.`ref_id` IS NULL ORDER BY f.id, c.chunk_index LIMIT %s", (limit,))
            rows = cur.fetchall()
    finally:
        conn.close()
    if not rows:
        return 0
    version = embedding.model_version()
    vec_rows = []
    for content_hash, idx, text, ch in rows:
        vecs = embedding.encode([text])
        if vecs and len(vecs[0]) == 512:
            vec_rows.append(("%s:%d" % (content_hash[:56], idx), migrate._pack(vecs[0]), ch))
    return db.upsert_embeddings("doc", version, vec_rows)


def _doc_worker():
    """后台解析线程：启动时复位僵死 processing，每 DOC_SCAN_INTERVAL 秒扫描待解析文档。"""
    try:
        n = db.recover_stale_processing()
        if n:
            print("[file] recovered %d stale processing docs" % n)
    except Exception as e:
        print("[file] recover stale failed: %s" % str(e)[:200])
    while True:
        try:
            parse_pending_once()
        except Exception as e:
            print("[file] doc worker error: %s" % str(e)[:200])
        time.sleep(DOC_SCAN_INTERVAL)


def _embed_worker():
    """后台向量线程：分批补齐文档切片向量，与解析线程解耦。"""
    while True:
        try:
            embed_pending_once()
        except Exception as e:
            print("[file] embed worker error: %s" % str(e)[:200])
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
        elif path == "/api/file/preview":
            self._preview(qs.get("id", [""])[0])
        elif path == "/api/file/status":
            self._send(200, {"ok": True, "service": "file",
                             "root": str(ROOT), "doc_scan_interval": DOC_SCAN_INTERVAL})
        else:
            self._send(404, {"error": "not found", "service": "file"})

    def _preview(self, file_id):
        """只读预览：返回图片/PDF 的下载直链或 Office/文本的安全 HTML。"""
        try:
            meta = db.get_file_by_id(int(file_id))
        except (ValueError, TypeError):
            meta = None
        if not meta:
            self._send(404, {"error": "file not found"})
            return
        path = ROOT / meta["rel_path"]
        try:
            in_root = path.resolve().is_relative_to(ROOT.resolve())
        except AttributeError:
            in_root = str(path.resolve()).startswith(str(ROOT.resolve()))
        if not in_root or not path.exists():
            self._send(404, {"error": "file missing"})
            return
        try:
            data = docparse.preview(path)
        except Exception as e:
            self._send(200, {"ok": False, "kind": "unsupported",
                             "message": "预览生成失败：" + str(e)[:160],
                             "downloadUrl": "/api/file/download?id=%s" % file_id})
            return
        data["ok"] = True
        data["downloadUrl"] = "/api/file/download?id=%s" % file_id
        self._send(200, data)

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
        data = path.read_bytes()
        ext = (meta.get("rel_path") or "").lower().rsplit(".", 1)[-1]
        ctype = meta.get("mime") or _mime("." + ext)
        disp = "inline" if ("." + ext) in CHAT_INLINE_EXT else "attachment"
        fname = quote(str(meta.get("original_name") or ("file." + ext)))
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Disposition", "%s; filename*=UTF-8''%s" % (disp, fname))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers",
                         "Content-Type, X-API-Key, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        if len(data) > 1024 * 1024:
            self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not FILE_SERVICE:
            self._send(503, {"error": "file service disabled"})
            return
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/chat/file/upload":
            status, body = upload_chat(self)
            self._send(status, body)
            return
        if path in ("/api/file/upload", "/api/file"):
            try:
                data = json.loads(_read_body(self) or b"{}")
            except Exception:
                self._send(400, {"error": "invalid json"})
                return
            status, body = upload(data)
            self._send(status, body)
            return
        if path == "/api/file/reparse":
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
        threading.Thread(target=_embed_worker, daemon=True).start()
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()
