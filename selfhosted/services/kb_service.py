# -*- coding: utf-8 -*-
"""知识检索与知识库 Wiki 服务。

- 检索接口：/api/kb、/api/kb/search、/api/doc/search、/api/ontology/search、/api/ontology/list。
- 知识库 Wiki：/api/kb/wiki/*，三级结构（主页、库、文档），含调用计数与留言讨论。
- 元数据落 /app/data/wiki.json（挂载卷），无需 MySQL 建表权限；写入加锁并原子替换。
"""
import datetime
import json
import os
import threading
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from http.server import ThreadingHTTPServer

from common import ServiceHandler, SERVICE_PORTS, SERVICE_BIND, KB_FILE, SEMANTIC_SEARCH, FILE_SERVICE
import rag
import ontology_tool
import db

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
WIKI_FILE = DATA_DIR / "wiki.json"
_LOCK = threading.Lock()

INTRO = (
    "知识库按库归集文档，以文档为单位沉淀可检索资料。"
    "主页汇总全库概况；进入库可查看、检索与上传文档；文档入库后只读，"
    "内容更新通过上传新版本完成。系统用户可在文档右侧留言讨论，"
    "每次打开或检索命中都会记录调用次数、上传者与上传时间。"
)


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _load():
    try:
        data = json.loads(WIKI_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for key in ("libraries", "docs", "comments"):
                if not isinstance(data.get(key), list):
                    data[key] = []
            return data
    except Exception:
        pass
    return {"libraries": [], "docs": [], "comments": []}


def _save(data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = WIKI_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(WIKI_FILE))


def _user(handler):
    return (handler.headers.get("X-Auth-User") or "系统").strip()[:64]


def _file_host():
    """文件服务地址：双机部署时知识库在副机，文件服务在主机内网。"""
    return os.environ.get("FILE_HOST", "172.30.32.1").strip() or "172.30.32.1"


def _file_upload(payload):
    """调用文件服务落盘并写元数据，返回 (status, dict)。"""
    url = "http://%s:%d/api/file/upload" % (_file_host(), SERVICE_PORTS["file"])
    req = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")
        except Exception:
            return e.code, {"error": "文件服务拒绝上传"}


def _delete_file_best_effort(file_id):
    """删除知识库文档时同步清理文件服务元数据与磁盘文件。"""
    if not file_id:
        return
    port = SERVICE_PORTS["file"]
    req = urllib.request.Request(
        "http://%s:%d/api/file?id=%s" % (_file_host(), port, int(file_id)), method="DELETE")
    try:
        with urllib.request.urlopen(req, timeout=8):
            pass
    except Exception:
        pass


def _record_calls(file_ids):
    """按文件 ID 累加文档调用次数，供预览与检索命中统一计数。"""
    ids = {int(x) for x in file_ids if str(x).isdigit()}
    if not ids:
        return
    with _LOCK:
        data = _load()
        ts = _now()
        changed = False
        for doc in data["docs"]:
            if int(doc.get("file_id") or 0) in ids:
                doc["call_count"] = int(doc.get("call_count") or 0) + 1
                doc["last_called_at"] = ts
                changed = True
        if changed:
            _save(data)


def _library_view(lib, data):
    out = dict(lib)
    doc_ids = {d.get("id") for d in data["docs"] if d.get("library_id") == lib.get("id")}
    out["doc_count"] = len(doc_ids)
    out["comment_count"] = sum(1 for c in data["comments"] if c.get("doc_id") in doc_ids)
    return out


def _doc_view(doc, data):
    out = dict(doc)
    lib = next((x for x in data["libraries"] if x.get("id") == doc.get("library_id")), None)
    out["library_name"] = lib.get("name", "") if lib else ""
    out["comment_count"] = sum(1 for c in data["comments"] if c.get("doc_id") == doc.get("id"))
    return out


def _wiki_get(handler, path, qs):
    if path == "/api/kb/wiki/overview":
        with _LOCK:
            data = _load()
            docs = data["docs"]
            calls = sum(int(d.get("call_count") or 0) for d in docs)
            recent = sorted(docs, key=lambda d: d.get("uploaded_at") or "", reverse=True)[:6]
            top = sorted(docs, key=lambda d: int(d.get("call_count") or 0), reverse=True)[:6]
            return 200, {
                "intro": INTRO,
                "stats": {
                    "libraries": len(data["libraries"]),
                    "docs": len(docs),
                    "comments": len(data["comments"]),
                    "calls": calls,
                },
                "recent_docs": [_doc_view(d, data) for d in recent],
                "top_docs": [_doc_view(d, data) for d in top if int(d.get("call_count") or 0) > 0],
            }
    if path == "/api/kb/wiki/libraries":
        with _LOCK:
            data = _load()
            items = [_library_view(x, data) for x in data["libraries"]]
            return 200, {"items": items, "total": len(items)}
    if path == "/api/kb/wiki/docs":
        lib_id = unquote(qs.get("library_id", [""])[0])
        q = unquote(qs.get("q", [""])[0]).strip().lower()
        with _LOCK:
            data = _load()
            items = [_doc_view(d, data) for d in data["docs"]
                     if (not lib_id or d.get("library_id") == lib_id)
                     and (not q or q in (d.get("title") or "").lower()
                          or q in (d.get("original_name") or "").lower())]
            items.sort(key=lambda d: d.get("uploaded_at") or "", reverse=True)
            return 200, {"items": items, "total": len(items)}
    if path == "/api/kb/wiki/docs/detail":
        doc_id = unquote(qs.get("id", [""])[0])
        with _LOCK:
            data = _load()
            doc = next((d for d in data["docs"] if d.get("id") == doc_id), None)
            if not doc:
                return 404, {"error": "文档不存在"}
            doc["call_count"] = int(doc.get("call_count") or 0) + 1
            doc["last_called_at"] = _now()
            _save(data)
            view = _doc_view(doc, data)
        meta = db.get_file_by_id(int(doc.get("file_id") or 0)) if str(doc.get("file_id")).isdigit() else None
        return 200, {"doc": view, "file": meta}
    if path == "/api/kb/wiki/comments":
        doc_id = unquote(qs.get("doc_id", [""])[0])
        with _LOCK:
            data = _load()
            items = [dict(c) for c in data["comments"] if c.get("doc_id") == doc_id]
            items.sort(key=lambda c: c.get("created_at") or "")
            return 200, {"items": items, "total": len(items)}
    if path == "/api/kb/wiki/search":
        q = unquote(qs.get("q", [""])[0]).strip()
        if not q:
            return 200, {"query": q, "hits": []}
        with _LOCK:
            data = _load()
            docs = data["docs"]
            by_file = {int(d["file_id"]): d for d in docs if str(d.get("file_id")).isdigit()}
        hits = []
        for doc in docs:
            s = rag.score(q, {"title": doc.get("title", ""), "content": doc.get("original_name", "")})
            if s > 0.15:
                hits.append({
                    "doc_id": doc["id"], "library_id": doc.get("library_id", ""),
                    "title": doc.get("title") or doc.get("original_name", ""),
                    "snippet": "文档 · " + (doc.get("original_name") or ""),
                    "score": round(s, 4), "file_id": doc.get("file_id"),
                })
        try:
            chunks = db.load_doc_items()
        except Exception:
            chunks = []
        for ch in chunks:
            fid = ch.get("file_id")
            doc = by_file.get(int(fid)) if fid else None
            if not doc:
                continue
            s = rag.score(q, {"title": doc.get("title") or ch.get("title", ""),
                              "content": ch.get("content", "")})
            if s >= 0.15:
                hits.append({
                    "doc_id": doc["id"], "library_id": doc.get("library_id", ""),
                    "title": doc.get("title") or doc.get("original_name", ""),
                    "snippet": str(ch.get("content") or "").strip()[:180],
                    "score": round(s, 4), "file_id": fid,
                    "chunk_index": ch.get("chunk_index"),
                })
        by_doc = {}
        for h in hits:
            key = h["doc_id"]
            if key not in by_doc or h["score"] > by_doc[key]["score"]:
                by_doc[key] = h
        out = sorted(by_doc.values(), key=lambda x: -x["score"])[:20]
        _record_calls([h["file_id"] for h in out if h.get("file_id")])
        return 200, {"query": q, "hits": out}
    return 404, {"error": "not found", "service": "kb"}


def _wiki_post(handler, path, body):
    user = _user(handler)
    ts = _now()
    if path == "/api/kb/wiki/libraries":
        name = str(body.get("name") or "").strip()[:100]
        desc = str(body.get("description") or "").strip()[:1000]
        if not name:
            return 400, {"error": "库名称不能为空"}
        with _LOCK:
            data = _load()
            lib = {"id": "lib_" + uuid.uuid4().hex[:12], "name": name, "description": desc,
                   "created_by": user, "created_at": ts, "updated_at": ts}
            data["libraries"].append(lib)
            _save(data)
            return 200, {"ok": True, "library": _library_view(lib, data)}
    if path == "/api/kb/wiki/upload":
        """单请求完成落盘与知识库登记，避免两步中断造成文件已保存但列表不可见。"""
        lib_id = str(body.get("library_id") or "").strip()
        name = str(body.get("original_name") or "").strip()[:200]
        data_b64 = str(body.get("data") or "")
        title = str(body.get("title") or "").strip()[:200] or Path(name).stem[:200]
        replace_id = str(body.get("replace_doc_id") or "").strip()
        if not name or not data_b64:
            return 400, {"error": "请选择要上传的文件"}
        if len(data_b64) > 40 * 1024 * 1024:
            return 413, {"error": "单个文档不能超过 30MB"}
        with _LOCK:
            check_data = _load()
            if not any(x.get("id") == lib_id for x in check_data["libraries"]):
                return 404, {"error": "所属库不存在"}
        status, up = _file_upload({"biz_type": "doc", "original_name": name, "data": data_b64})
        if not up.get("ok") or not up.get("fileId"):
            return status if 400 <= status < 600 else 502, {
                "error": up.get("error") or "文件服务不可用",
                "allowed": up.get("allowed"),
                "maxBytes": up.get("maxBytes"),
            }
        file_id = int(up["fileId"])
        meta = db.get_file_by_id(file_id) or up.get("file") or {}
        with _LOCK:
            data = _load()
            if not any(x.get("id") == lib_id for x in data["libraries"]):
                return 404, {"error": "所属库不存在"}
            doc = {
                "id": "doc_" + uuid.uuid4().hex[:12], "library_id": lib_id,
                "title": title, "file_id": file_id,
                "original_name": meta.get("original_name", name),
                "ext": Path(meta.get("original_name", name)).suffix.lower(),
                "size": meta.get("size", 0), "mime": meta.get("mime", ""),
                "uploaded_by": user, "uploaded_at": ts,
                "call_count": 0, "last_called_at": "",
                "parse_status": meta.get("parse_status", "none"),
            }
            old_id = None
            if replace_id:
                for old in data["docs"]:
                    if old.get("id") == replace_id:
                        old_id = int(old.get("file_id") or 0)
                        break
                if old_id:
                    data["docs"] = [d for d in data["docs"] if d.get("id") != replace_id]
            data["docs"].append(doc)
            _save(data)
            view = _doc_view(doc, data)
        if old_id and old_id != file_id:
            _delete_file_best_effort(old_id)
        return 200, {"ok": True, "doc": view, "fileId": file_id,
                     "duplicated": bool(up.get("duplicated"))}
    if path == "/api/kb/wiki/docs":
        lib_id = str(body.get("library_id") or "").strip()
        try:
            file_id = int(body.get("file_id") or 0)
        except (ValueError, TypeError):
            file_id = 0
        meta = db.get_file_by_id(file_id) if file_id else None
        if not meta:
            return 404, {"error": "文件不存在，请先上传"}
        title = str(body.get("title") or meta.get("original_name") or "").strip()[:200]
        if not title:
            return 400, {"error": "文档标题不能为空"}
        with _LOCK:
            data = _load()
            if not any(x.get("id") == lib_id for x in data["libraries"]):
                return 404, {"error": "所属库不存在"}
            doc = {
                "id": "doc_" + uuid.uuid4().hex[:12], "library_id": lib_id,
                "title": title, "file_id": file_id,
                "original_name": meta.get("original_name", ""),
                "ext": Path(meta.get("original_name", "")).suffix.lower(),
                "size": meta.get("size", 0), "mime": meta.get("mime", ""),
                "uploaded_by": user, "uploaded_at": ts,
                "call_count": 0, "last_called_at": "",
                "parse_status": meta.get("parse_status", "none"),
            }
            data["docs"].append(doc)
            _save(data)
            return 200, {"ok": True, "doc": _doc_view(doc, data)}
    if path == "/api/kb/wiki/comments":
        doc_id = str(body.get("doc_id") or "").strip()
        content = str(body.get("content") or "").strip()[:1000]
        if not content:
            return 400, {"error": "留言内容不能为空"}
        with _LOCK:
            data = _load()
            if not any(d.get("id") == doc_id for d in data["docs"]):
                return 404, {"error": "文档不存在"}
            cmt = {"id": "cmt_" + uuid.uuid4().hex[:12], "doc_id": doc_id,
                   "author": user, "content": content, "created_at": ts}
            data["comments"].append(cmt)
            _save(data)
            return 200, {"ok": True, "comment": cmt}
    return 404, {"error": "not found", "service": "kb"}


def _wiki_put(handler, path, body):
    if path == "/api/kb/wiki/libraries":
        lib_id = str(body.get("id") or "").strip()
        name = str(body.get("name") or "").strip()[:100]
        desc = str(body.get("description") or "").strip()[:1000]
        if not name:
            return 400, {"error": "库名称不能为空"}
        with _LOCK:
            data = _load()
            lib = next((x for x in data["libraries"] if x.get("id") == lib_id), None)
            if not lib:
                return 404, {"error": "库不存在"}
            lib["name"] = name
            lib["description"] = desc
            lib["updated_at"] = _now()
            _save(data)
            return 200, {"ok": True, "library": _library_view(lib, data)}
    return 404, {"error": "not found", "service": "kb"}


def _wiki_delete(handler, path, qs):
    if path == "/api/kb/wiki/libraries":
        lib_id = unquote(qs.get("id", [""])[0])
        with _LOCK:
            data = _load()
            if not any(x.get("id") == lib_id for x in data["libraries"]):
                return 404, {"error": "库不存在"}
            doc_ids = {d["id"] for d in data["docs"] if d.get("library_id") == lib_id}
            file_ids = [d.get("file_id") for d in data["docs"] if d.get("library_id") == lib_id]
            data["docs"] = [d for d in data["docs"] if d.get("library_id") != lib_id]
            data["comments"] = [c for c in data["comments"] if c.get("doc_id") not in doc_ids]
            data["libraries"] = [x for x in data["libraries"] if x.get("id") != lib_id]
            _save(data)
            for fid in set(file_ids):
                if not any(d.get("file_id") == fid for d in data["docs"]):
                    _delete_file_best_effort(fid)
        return 200, {"ok": True, "deleted_docs": len(doc_ids)}
    if path == "/api/kb/wiki/docs":
        doc_id = unquote(qs.get("id", [""])[0])
        with _LOCK:
            data = _load()
            doc = next((d for d in data["docs"] if d.get("id") == doc_id), None)
            if not doc:
                return 404, {"error": "文档不存在"}
            fid = doc.get("file_id")
            data["docs"] = [d for d in data["docs"] if d.get("id") != doc_id]
            data["comments"] = [c for c in data["comments"] if c.get("doc_id") != doc_id]
            _save(data)
            if not any(d.get("file_id") == fid for d in data["docs"]):
                _delete_file_best_effort(fid)
        return 200, {"ok": True, "deleted": doc_id}
    if path == "/api/kb/wiki/comments":
        cmt_id = unquote(qs.get("id", [""])[0])
        with _LOCK:
            data = _load()
            cmt = next((c for c in data["comments"] if c.get("id") == cmt_id), None)
            if not cmt:
                return 404, {"error": "留言不存在"}
            if cmt.get("author") != _user(handler) and _user(handler) != "moxie22":
                return 403, {"error": "只能删除本人留言"}
            data["comments"] = [c for c in data["comments"] if c.get("id") != cmt_id]
            _save(data)
        return 200, {"ok": True, "deleted": cmt_id}
    return 404, {"error": "not found", "service": "kb"}


class Handler(ServiceHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        if path.startswith("/api/kb/wiki/"):
            code, body = _wiki_get(self, path, qs)
            self._send(code, body)
            return
        if path == "/api/kb":
            items = rag.load(KB_FILE)
            self._send(200, {"items": items, "total": len(items)})
        elif path == "/api/kb/search":
            query = unquote(qs.get("q", [""])[0])
            items = rag.load(KB_FILE)
            doc_enabled = bool(SEMANTIC_SEARCH and FILE_SERVICE)
            if query.strip() and SEMANTIC_SEARCH:
                hits = rag.all_search(query, items, top_k=3, doc_enabled=doc_enabled)
            else:
                hits = rag.search(query, items, top_k=3) if query.strip() else []
            _record_calls([h.get("file_id") for h in hits])
            self._send(200, {"query": query, "hits": hits,
                             "context": rag.fmt_context(hits),
                             "semantic": bool(SEMANTIC_SEARCH), "doc": doc_enabled})
        elif path == "/api/doc/search":
            query = unquote(qs.get("q", [""])[0])
            hits = rag.doc_hybrid_search(query, top_k=3) if query.strip() else []
            _record_calls([h.get("file_id") for h in hits])
            self._send(200, {"query": query, "hits": hits,
                             "context": rag.fmt_context(hits),
                             "enabled": bool(FILE_SERVICE)})
        elif path == "/api/ontology/search":
            query = unquote(qs.get("q", [""])[0])
            self._send(200, ontology_tool.query(query) if query.strip()
                       else {"ok": False, "error": "缺少查询内容"})
        elif path == "/api/ontology/list":
            page = qs.get("page", ["1"])[0]
            size = qs.get("size", ["20"])[0]
            query = unquote(qs.get("q", [""])[0])
            self._send(200, ontology_tool.paginate(page=page, size=size, q=query))
        else:
            self._send(404, {"error": "not found", "service": "kb"})

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except Exception:
            self._send(400, {"error": "invalid json"})
            return
        if path.startswith("/api/kb/wiki/"):
            code, res = _wiki_post(self, path, body)
            self._send(code, res)
            return
        if path == "/api/kb":
            items = rag.clean_items(body.get("items", []))
            rag.save(KB_FILE, items)
            self._send(200, {"ok": True, "total": len(items), "items": items})
            return
        self._send(404, {"error": "not found", "service": "kb"})

    def do_PUT(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except Exception:
            self._send(400, {"error": "invalid json"})
            return
        if path.startswith("/api/kb/wiki/"):
            code, res = _wiki_put(self, path, body)
            self._send(code, res)
            return
        self._send(404, {"error": "not found", "service": "kb"})

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/kb/wiki/"):
            code, res = _wiki_delete(self, parsed.path, parse_qs(parsed.query))
            self._send(code, res)
            return
        self._send(404, {"error": "not found", "service": "kb"})


if __name__ == "__main__":
    port = SERVICE_PORTS["kb"]
    print("kb service on 127.0.0.1:%d" % port)
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()
