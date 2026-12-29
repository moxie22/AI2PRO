# -*- coding: utf-8 -*-
"""论文全流程写作助手：项目空间、阶段文档、章节、附件、版本、术语与 AI 改写。

数据持久化在 selfhosted/data/paper_writer.json（data 卷持久化，原子写入），
附件文件保存在 selfhosted/data/paper_files/。接口经网关 /api/paper/* 暴露，按登录用户隔离。
"""
import base64
import datetime
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from common import BASE, DATA, DEEPSEEK_KEY, load_config, tls_context
import docparse
import paper_writer_prompt as prompt

STORE_FILE = DATA / "paper_writer.json"
FILES_DIR = DATA / "paper_files"
_LOCK = threading.RLock()
_MAX_CONTENT = 500 * 1024
_MAX_ATTACH = 10 * 1024 * 1024
_ALLOWED_ATTACH = {".docx", ".pdf", ".txt"}
_STAGES = (
    ("task_book", "任务书"),
    ("opening", "开题报告"),
    ("guidance", "指导记录"),
    ("writing", "写作记录"),
    ("translation", "外文译文"),
    ("initial_check", "初期检查"),
    ("midterm", "中期检查"),
    ("team", "团队课题文档"),
)
_STAGE_KEYS = {k for k, _ in _STAGES}
_MODEL_URL = "https://api.deepseek.com/chat/completions"
_MODEL_NAME = os.environ.get("DEEPSEEK_MODEL", "deepseek-reasoner").strip() or "deepseek-reasoner"

_ACTIONS = {
    "polish": "学术润色：提升学术表达、逻辑衔接和书面语规范，不改变原意，不增删事实与引用。",
    "paraphrase": "降重式改写：通过同义替换、句式重组、语序调整、主动被动转换减少重复表达，不改变原意；只做表达优化，不承诺通过任何查重系统。",
    "concise": "精简压缩：在保留核心观点、数据、引用和术语的前提下压缩冗余表达。",
    "expand": "扩写论证：补充解释、过渡和论证层次，但不能编造数据、文献或实验结果。",
    "restructure": "逻辑重组：调整句段顺序和衔接使论证更连贯，保留数据与引用对应关系。",
    "translate": "中英互译/英文润色：中译英、英译中或英文表达润色，专业术语按术语表统一，保持学术准确。",
}


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _word_count(text):
    s = str(text or "")
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    words = len(re.findall(r"[A-Za-z0-9]+(?:[._-][A-Za-z0-9]+)*", s))
    return cjk + words


def _empty_db():
    return {
        "seq": {"project": 0, "chapter": 0, "attachment": 0, "version": 0, "term": 0, "log": 0},
        "projects": {}, "stages": {}, "chapters": {}, "attachments": {},
        "versions": {}, "terms": {}, "logs": {},
    }


def _load():
    if not STORE_FILE.exists():
        return _empty_db()
    try:
        data = json.loads(STORE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return _empty_db()
    if not isinstance(data, dict):
        return _empty_db()
    out = _empty_db()
    for k in out:
        if k == "seq" and isinstance(data.get(k), dict):
            out[k].update(data[k])
        elif isinstance(data.get(k), dict):
            out[k] = data[k]
    return out


def _save(data):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = STORE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(str(tmp), str(STORE_FILE))


def _next_id(data, kind):
    seq = data.setdefault("seq", {})
    n = int(seq.get(kind, 0)) + 1
    seq[kind] = n
    return n


def _user(user):
    return str(user or "").strip()


def _project(data, project_id, user):
    try:
        pid = int(project_id)
    except (TypeError, ValueError):
        return None
    p = (data.get("projects") or {}).get(str(pid))
    if not p or p.get("deleted") or p.get("user_name") != _user(user):
        return None
    return p


def _project_dict(p):
    return {
        "id": p["id"], "title": p.get("title", ""), "major": p.get("major", ""),
        "advisor": p.get("advisor", ""), "start_date": p.get("start_date", ""),
        "end_date": p.get("end_date", ""), "description": p.get("description", ""),
        "created_at": p.get("created_at", ""), "updated_at": p.get("updated_at", ""),
    }


def _chapters_for(data, project_id):
    items = [c for c in (data.get("chapters") or {}).values() if int(c.get("project_id", 0)) == int(project_id)]
    items.sort(key=lambda x: (int(x.get("sort_order", 0)), int(x.get("id", 0))))
    out = []
    for c in items:
        c2 = dict(c)
        c2["word_count"] = _word_count(c.get("content", ""))
        c2["status"] = _chapter_status(c)
        out.append(c2)
    return out


def _chapter_status(c):
    if c.get("status") == "completed":
        return "completed"
    if str(c.get("content") or "").strip():
        return "in_progress"
    return "not_started"


def _stage_obj(data, project_id, stage):
    key = "%d:%s" % (int(project_id), stage)
    st = (data.get("stages") or {}).get(key)
    if not st:
        st = {"project_id": int(project_id), "stage_key": stage, "content": "",
              "completed": False, "updated_at": ""}
        data.setdefault("stages", {})[key] = st
    return st


def _attachments_for(data, project_id, stage=None, chapter_id=None):
    items = [a for a in (data.get("attachments") or {}).values() if int(a.get("project_id", 0)) == int(project_id)]
    if stage:
        items = [a for a in items if a.get("stage_key") == stage]
    if chapter_id:
        items = [a for a in items if int(a.get("chapter_id") or 0) == int(chapter_id)]
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return items


def _public_attachment(a, include_text=False):
    out = {k: a.get(k, "") for k in ("id", "project_id", "stage_key", "chapter_id", "filename", "mime", "size", "created_at")}
    out["has_text"] = bool(str(a.get("text_content") or "").strip())
    if include_text:
        out["text_content"] = a.get("text_content", "")
    return out


def _stage_info(data, project_id, stage):
    st = _stage_obj(data, project_id, stage)
    chapters = _chapters_for(data, project_id) if stage == "writing" else []
    atts = _attachments_for(data, project_id, stage)
    has_content = bool(str(st.get("content") or "").strip())
    if stage == "writing":
        has_content = any(str(c.get("content") or "").strip() for c in chapters)
    if st.get("completed"):
        status = "completed"
    elif has_content or atts:
        status = "in_progress"
    else:
        status = "not_started"
    return {
        "project_id": int(project_id), "stage_key": stage, "content": st.get("content", ""),
        "completed": bool(st.get("completed")), "status": status, "updated_at": st.get("updated_at", ""),
        "chapters": [{k: c.get(k) for k in ("id", "title", "sort_order", "target_words", "status", "word_count", "updated_at")} for c in chapters] if stage == "writing" else [],
        "attachments": [_public_attachment(a, include_text=True) for a in atts],
    }


def _add_version(data, project_id, stage, chapter_id, content, source="user", action="save", note=""):
    versions = data.setdefault("versions", {})
    same_scope = [v for v in versions.values()
                  if int(v.get("project_id", 0)) == int(project_id)
                  and v.get("stage_key") == stage
                  and int(v.get("chapter_id") or 0) == int(chapter_id or 0)]
    version_no = max([int(v.get("version_no", 0)) for v in same_scope] or [0]) + 1
    vid = _next_id(data, "version")
    v = {
        "id": vid, "project_id": int(project_id), "stage_key": stage,
        "chapter_id": int(chapter_id or 0), "version_no": version_no,
        "content": str(content or ""), "source": source, "action": action,
        "note": str(note or ""), "created_at": _now(),
    }
    versions[str(vid)] = v
    return v


def _add_log(data, project_id, chapter_id, chapter_title, action, delta_words, word_count, note=""):
    lid = _next_id(data, "log")
    data.setdefault("logs", {})[str(lid)] = {
        "id": lid, "project_id": int(project_id), "chapter_id": int(chapter_id or 0),
        "chapter_title": str(chapter_title or ""), "action": str(action or "save"),
        "delta_words": int(delta_words), "word_count": int(word_count),
        "note": str(note or ""), "created_at": _now(),
    }


def _version_dict(v, include_content=True):
    out = {k: v.get(k) for k in ("id", "project_id", "stage_key", "chapter_id", "version_no", "source", "action", "note", "created_at")}
    if include_content:
        out["content"] = v.get("content", "")
    return out


# ---------- 项目 ----------

def list_projects(user):
    with _LOCK:
        data = _load()
        items = [p for p in (data.get("projects") or {}).values()
                 if not p.get("deleted") and p.get("user_name") == _user(user)]
        items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        return 200, {"projects": [_project_dict(p) for p in items]}


def create_project(user, payload):
    title = str(payload.get("title") or "").strip()
    if not title:
        return 400, {"error": "请填写论文题目"}
    if len(title) > 200:
        return 400, {"error": "论文题目不超过 200 字"}
    with _LOCK:
        data = _load()
        pid = _next_id(data, "project")
        now = _now()
        p = {
            "id": pid, "user_name": _user(user), "title": title,
            "major": str(payload.get("major") or "").strip()[:100],
            "advisor": str(payload.get("advisor") or "").strip()[:80],
            "start_date": str(payload.get("start_date") or "").strip()[:32],
            "end_date": str(payload.get("end_date") or "").strip()[:32],
            "description": str(payload.get("description") or "").strip()[:1000],
            "deleted": False, "created_at": now, "updated_at": now,
        }
        data["projects"][str(pid)] = p
        for key, _ in _STAGES:
            _stage_obj(data, pid, key)
        _save(data)
        return 200, {"ok": True, "project": _project_dict(p)}


def update_project(user, payload):
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("id") or payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        title = str(payload.get("title", p.get("title", ""))).strip()
        if not title:
            return 400, {"error": "请填写论文题目"}
        p["title"] = title[:200]
        for key in ("major", "advisor", "start_date", "end_date"):
            if key in payload:
                p[key] = str(payload.get(key) or "").strip()[:100]
        if "description" in payload:
            p["description"] = str(payload.get("description") or "").strip()[:1000]
        p["updated_at"] = _now()
        _save(data)
        return 200, {"ok": True, "project": _project_dict(p)}


def delete_project(user, project_id):
    with _LOCK:
        data = _load()
        p = _project(data, project_id, user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        p["deleted"] = True
        p["updated_at"] = _now()
        _save(data)
        return 200, {"ok": True}


# ---------- 阶段文档与版本 ----------

def get_stage(user, query):
    stage = str(query.get("stage") or "").strip()
    if stage not in _STAGE_KEYS:
        return 400, {"error": "阶段不存在"}
    with _LOCK:
        data = _load()
        p = _project(data, query.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        return 200, {"ok": True, "stage": _stage_info(data, p["id"], stage)}


def save_stage(user, payload):
    stage = str(payload.get("stage") or "").strip()
    if stage not in _STAGE_KEYS:
        return 400, {"error": "阶段不存在"}
    content = str(payload.get("content") or "")
    if stage == "writing":
        with _LOCK:
            data = _load()
            p = _project(data, payload.get("project_id"), user)
            if not p:
                return 404, {"error": "论文项目不存在"}
            st = _stage_obj(data, p["id"], stage)
            if "completed" in payload:
                st["completed"] = bool(payload.get("completed"))
            st["updated_at"] = _now()
            p["updated_at"] = st["updated_at"]
            _save(data)
            return 200, {"ok": True, "stage": _stage_info(data, p["id"], stage)}
    if len(content.encode("utf-8")) > _MAX_CONTENT:
        return 413, {"error": "文档内容过大，请分段保存"}
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        st = _stage_obj(data, p["id"], stage)
        old = st.get("content", "")
        st["content"] = content
        if "completed" in payload:
            st["completed"] = bool(payload.get("completed"))
        st["updated_at"] = _now()
        p["updated_at"] = st["updated_at"]
        version = None
        if content != old or payload.get("force_version"):
            version = _add_version(data, p["id"], stage, 0, content,
                                   source=str(payload.get("source") or "user"),
                                   action=str(payload.get("action") or "save"),
                                   note=str(payload.get("note") or ""))
        _save(data)
        out = _stage_info(data, p["id"], stage)
        if version:
            out["version"] = _version_dict(version, include_content=False)
        return 200, {"ok": True, "stage": out}


def list_versions(user, query):
    with _LOCK:
        data = _load()
        p = _project(data, query.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        stage = str(query.get("stage") or "")
        cid = int(query.get("chapter_id") or 0)
        items = [v for v in (data.get("versions") or {}).values()
                 if int(v.get("project_id", 0)) == int(p["id"])
                 and (not stage or v.get("stage_key") == stage)
                 and (not cid or int(v.get("chapter_id") or 0) == cid)]
        items.sort(key=lambda x: (x.get("created_at", ""), int(x.get("version_no", 0))), reverse=True)
        return 200, {"versions": [_version_dict(v, include_content=True) for v in items]}


def save_snapshot(user, payload):
    """将任意内容另存为一个版本快照，不修改当前正文。"""
    stage = str(payload.get("stage") or "writing").strip()
    if stage not in _STAGE_KEYS:
        return 400, {"error": "阶段不存在"}
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        cid = int(payload.get("chapter_id") or 0)
        if cid:
            ch = (data.get("chapters") or {}).get(str(cid))
            if not ch or int(ch.get("project_id", 0)) != int(p["id"]):
                return 404, {"error": "章节不存在"}
        v = _add_version(data, p["id"], stage, cid, str(payload.get("content") or ""),
                         source=str(payload.get("source") or "ai"),
                         action=str(payload.get("action") or "snapshot"),
                         note=str(payload.get("note") or "另存为版本"))
        _save(data)
        return 200, {"ok": True, "version": _version_dict(v, include_content=False)}


def restore_version(user, payload):
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        try:
            vid = int(payload.get("version_id") or payload.get("id"))
        except (TypeError, ValueError):
            return 400, {"error": "缺少版本"}
        v = (data.get("versions") or {}).get(str(vid))
        if not v or int(v.get("project_id", 0)) != int(p["id"]):
            return 404, {"error": "版本不存在"}
        stage = v.get("stage_key")
        cid = int(v.get("chapter_id") or 0)
        content = v.get("content", "")
        if cid:
            ch = (data.get("chapters") or {}).get(str(cid))
            if not ch or int(ch.get("project_id", 0)) != int(p["id"]):
                return 404, {"error": "章节不存在"}
            old = ch.get("content", "")
            ch["content"] = content
            ch["status"] = "completed" if ch.get("status") == "completed" else ("in_progress" if content.strip() else "not_started")
            ch["updated_at"] = _now()
            nv = _add_version(data, p["id"], "writing", cid, content, source="restore", action="restore",
                              note="恢复历史版本 v%s" % v.get("version_no"))
            _add_log(data, p["id"], cid, ch.get("title", ""), "restore",
                     _word_count(content) - _word_count(old), _word_count(content),
                     "恢复历史版本 v%s" % v.get("version_no"))
            p["updated_at"] = ch["updated_at"]
        else:
            st = _stage_obj(data, p["id"], stage)
            st["content"] = content
            st["updated_at"] = _now()
            p["updated_at"] = st["updated_at"]
            _add_version(data, p["id"], stage, 0, content, source="restore", action="restore",
                         note="恢复历史版本 v%s" % v.get("version_no"))
        _save(data)
        return 200, {"ok": True, "stage": _stage_info(data, p["id"], stage) if stage in _STAGE_KEYS else {}}


# ---------- 章节 ----------

def list_chapters(user, query):
    with _LOCK:
        data = _load()
        p = _project(data, query.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        return 200, {"chapters": _chapters_for(data, p["id"])}


def create_chapter(user, payload):
    title = str(payload.get("title") or "").strip()
    if not title:
        return 400, {"error": "请填写章节标题"}
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        siblings = [c for c in (data.get("chapters") or {}).values()
                    if int(c.get("project_id", 0)) == int(p["id"])]
        cid = _next_id(data, "chapter")
        now = _now()
        ch = {
            "id": cid, "project_id": int(p["id"]), "title": title[:160],
            "sort_order": int(payload.get("sort_order") if payload.get("sort_order") is not None else len(siblings) + 1),
            "target_words": int(payload.get("target_words") or 0),
            "content": str(payload.get("content") or ""),
            "status": "in_progress" if str(payload.get("content") or "").strip() else "not_started",
            "created_at": now, "updated_at": now,
        }
        data["chapters"][str(cid)] = ch
        p["updated_at"] = now
        _save(data)
        out = dict(ch); out["word_count"] = _word_count(ch["content"])
        return 200, {"ok": True, "chapter": out}


def update_chapter(user, payload):
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        try:
            cid = int(payload.get("id") or payload.get("chapter_id"))
        except (TypeError, ValueError):
            return 400, {"error": "缺少章节"}
        ch = (data.get("chapters") or {}).get(str(cid))
        if not ch or int(ch.get("project_id", 0)) != int(p["id"]):
            return 404, {"error": "章节不存在"}
        old_content = str(ch.get("content") or "")
        if "title" in payload and str(payload.get("title") or "").strip():
            ch["title"] = str(payload.get("title")).strip()[:160]
        if "target_words" in payload:
            try:
                ch["target_words"] = max(0, int(payload.get("target_words") or 0))
            except (TypeError, ValueError):
                pass
        if "status" in payload and payload.get("status") in ("not_started", "in_progress", "completed"):
            ch["status"] = payload.get("status")
        if "content" in payload:
            content = str(payload.get("content") or "")
            if len(content.encode("utf-8")) > _MAX_CONTENT:
                return 413, {"error": "章节内容过大，请分段保存"}
            ch["content"] = content
            if payload.get("status") not in ("not_started", "in_progress", "completed"):
                ch["status"] = "in_progress" if content.strip() else "not_started"
        ch["updated_at"] = _now()
        p["updated_at"] = ch["updated_at"]
        version = None
        new_content = str(ch.get("content") or "")
        if new_content != old_content or payload.get("force_version"):
            action = str(payload.get("action") or "manual")
            source = str(payload.get("source") or ("ai" if action != "manual" else "user"))
            version = _add_version(data, p["id"], "writing", cid, new_content,
                                   source=source, action=action, note=str(payload.get("note") or ""))
            delta = _word_count(new_content) - _word_count(old_content)
            if delta or action != "manual":
                _add_log(data, p["id"], cid, ch.get("title", ""), action, delta,
                         _word_count(new_content), str(payload.get("note") or ""))
        _save(data)
        out = dict(ch); out["word_count"] = _word_count(ch.get("content", "")); out["status"] = _chapter_status(ch)
        if version:
            out["version"] = _version_dict(version, include_content=False)
        return 200, {"ok": True, "chapter": out}


def delete_chapter(user, payload):
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        try:
            cid = int(payload.get("id") or payload.get("chapter_id"))
        except (TypeError, ValueError):
            return 400, {"error": "缺少章节"}
        ch = (data.get("chapters") or {}).get(str(cid))
        if not ch or int(ch.get("project_id", 0)) != int(p["id"]):
            return 404, {"error": "章节不存在"}
        del data["chapters"][str(cid)]
        p["updated_at"] = _now()
        _save(data)
        return 200, {"ok": True}


def reorder_chapters(user, payload):
    ids = payload.get("ids") or []
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        for idx, cid in enumerate(ids, start=1):
            ch = (data.get("chapters") or {}).get(str(cid))
            if ch and int(ch.get("project_id", 0)) == int(p["id"]):
                ch["sort_order"] = idx
        p["updated_at"] = _now()
        _save(data)
        return 200, {"ok": True, "chapters": _chapters_for(data, p["id"])}


# ---------- 术语 ----------

def list_terms(user, query):
    with _LOCK:
        data = _load()
        p = _project(data, query.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        items = [t for t in (data.get("terms") or {}).values() if int(t.get("project_id", 0)) == int(p["id"])]
        items.sort(key=lambda x: int(x.get("id", 0)))
        return 200, {"terms": items}


def save_term(user, payload):
    term = str(payload.get("term") or "").strip()
    if not term:
        return 400, {"error": "请填写术语"}
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        tid = payload.get("id")
        if tid:
            row = (data.get("terms") or {}).get(str(tid))
            if not row or int(row.get("project_id", 0)) != int(p["id"]):
                return 404, {"error": "术语不存在"}
            row["term"] = term[:120]
            row["replacement"] = str(payload.get("replacement") or "").strip()[:120]
            row["note"] = str(payload.get("note") or "").strip()[:300]
        else:
            nid = _next_id(data, "term")
            row = {"id": nid, "project_id": int(p["id"]), "term": term[:120],
                   "replacement": str(payload.get("replacement") or "").strip()[:120],
                   "note": str(payload.get("note") or "").strip()[:300], "created_at": _now()}
            data.setdefault("terms", {})[str(nid)] = row
        _save(data)
        return 200, {"ok": True, "term": row}


def delete_term(user, payload):
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        tid = str(payload.get("id") or "")
        row = (data.get("terms") or {}).get(tid)
        if not row or int(row.get("project_id", 0)) != int(p["id"]):
            return 404, {"error": "术语不存在"}
        del data["terms"][tid]
        _save(data)
        return 200, {"ok": True}


# ---------- 写作时间线 ----------

def list_logs(user, query):
    with _LOCK:
        data = _load()
        p = _project(data, query.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        items = [x for x in (data.get("logs") or {}).values() if int(x.get("project_id", 0)) == int(p["id"])]
        items.sort(key=lambda x: (x.get("created_at", ""), int(x.get("id", 0))), reverse=True)
        return 200, {"logs": items[:200]}


# ---------- 附件 ----------

def upload_attachment(user, payload):
    project_id = payload.get("project_id")
    stage = str(payload.get("stage") or "task_book").strip()
    if stage not in _STAGE_KEYS:
        return 400, {"error": "阶段不存在"}
    name = str(payload.get("filename") or payload.get("name") or "").strip()
    ext = Path(name).suffix.lower()
    if ext not in _ALLOWED_ATTACH:
        return 400, {"error": "仅支持上传 Word(.docx)、PDF(.pdf)、TXT(.txt) 文件"}
    raw = payload.get("data") or payload.get("content_base64") or ""
    try:
        content = base64.b64decode(raw, validate=True)
    except Exception:
        return 400, {"error": "文件内容格式不正确"}
    if not content:
        return 400, {"error": "文件为空"}
    if len(content) > _MAX_ATTACH:
        return 413, {"error": "附件不能超过 10MB"}
    with _LOCK:
        data = _load()
        p = _project(data, project_id, user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        pid = int(p["id"])
        aid = _next_id(data, "attachment")
        sub = FILES_DIR / str(pid)
        sub.mkdir(parents=True, exist_ok=True)
        rel = "%d/%s%s" % (pid, uuid.uuid4().hex, ext)
        target = FILES_DIR / rel
        target.write_bytes(content)
        text = ""
        parse_error = ""
        try:
            text = docparse.extract(str(target)) or ""
        except Exception as e:
            parse_error = str(e)[:200]
        mime = {
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8",
        }.get(ext, "application/octet-stream")
        att = {
            "id": aid, "project_id": pid, "stage_key": stage,
            "chapter_id": int(payload.get("chapter_id") or 0),
            "filename": name[:255], "mime": mime, "size": len(content),
            "rel_path": rel, "text_content": text[:300000], "created_at": _now(),
        }
        data.setdefault("attachments", {})[str(aid)] = att
        st = _stage_obj(data, pid, stage)
        st["updated_at"] = _now()
        p["updated_at"] = st["updated_at"]
        _save(data)
        out = _public_attachment(att, include_text=True)
        if parse_error:
            out["parse_error"] = parse_error
        return 200, {"ok": True, "attachment": out}


def list_attachments(user, query):
    with _LOCK:
        data = _load()
        p = _project(data, query.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        stage = str(query.get("stage") or "").strip() or None
        return 200, {"attachments": [_public_attachment(a, include_text=True) for a in _attachments_for(data, p["id"], stage)]}


def delete_attachment(user, payload):
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        aid = str(payload.get("id") or "")
        att = (data.get("attachments") or {}).get(aid)
        if not att or int(att.get("project_id", 0)) != int(p["id"]):
            return 404, {"error": "附件不存在"}
        try:
            path = FILES_DIR / str(att.get("rel_path") or "")
            if path.exists() and path.is_file():
                path.unlink()
        except Exception:
            pass
        del data["attachments"][aid]
        p["updated_at"] = _now()
        _save(data)
        return 200, {"ok": True}


def get_attachment_file(user, query):
    """返回 (code, meta) 或 (200, bytes, filename, mime)。"""
    with _LOCK:
        data = _load()
        p = _project(data, query.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        aid = str(query.get("id") or "")
        att = (data.get("attachments") or {}).get(aid)
        if not att or int(att.get("project_id", 0)) != int(p["id"]):
            return 404, {"error": "附件不存在"}
        path = FILES_DIR / str(att.get("rel_path") or "")
        if not path.exists():
            return 404, {"error": "附件文件不存在"}
        return 200, path.read_bytes(), att.get("filename", "attachment"), att.get("mime", "application/octet-stream")


# ---------- 导出 ----------

def export_document(user, payload):
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        stage = str(payload.get("stage") or "task_book").strip()
        cid = int(payload.get("chapter_id") or 0)
        title = p.get("title", "论文")
        stage_name = dict(_STAGES).get(stage, stage)
        if stage == "writing":
            chapters = _chapters_for(data, p["id"])
            if cid:
                chapters = [c for c in chapters if int(c["id"]) == cid]
            blocks = []
            for c in chapters:
                blocks.append((c.get("title") or "未命名章节", c.get("content") or ""))
        else:
            st = _stage_obj(data, p["id"], stage)
            blocks = [(stage_name, st.get("content") or "")]
        filename = "%s-%s.docx" % (title[:40], stage_name)
    try:
        from docx import Document
        doc = Document()
        doc.add_heading(title, level=0)
        doc.add_heading(stage_name, level=1)
        for heading, content in blocks:
            if stage == "writing" or heading != stage_name:
                doc.add_heading(heading, level=2)
            for line in str(content or "").splitlines():
                if line.strip():
                    doc.add_paragraph(line)
        import io
        buf = io.BytesIO()
        doc.save(buf)
        return 200, buf.getvalue(), filename, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    except Exception as e:
        return 500, {"error": "Word 导出失败：" + str(e)[:120]}


# ---------- AI 改写 ----------

def _clean_thinking(text):
    s = str(text or "").strip()
    if not s:
        return ""
    s = re.sub(r"(?:项目ID|章节ID|chapter_id|project_id)\s*[：:=]\s*\S+", "", s, flags=re.I)
    for old, new in (
        ("系统提示词", "需求说明"), ("系统提示", "需求说明"),
        ("内部字段", "内部信息"), ("JSON", "结构化内容"),
        ("候选池", "内容"), ("term_replacement", "术语"),
    ):
        s = s.replace(old, new)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s[:2200].rstrip() + ("…" if len(s) > 2200 else "")


def _split_segments(text, limit=2400):
    text = str(text or "")
    if len(text) <= limit:
        return [text]
    paras = re.split(r"(\n{2,}|\n)", text)
    chunks, cur = [], ""
    for part in paras:
        if len(cur) + len(part) <= limit:
            cur += part
        else:
            if cur.strip():
                chunks.append(cur)
            if len(part) > limit:
                step = limit - 100
                for i in range(0, len(part), step):
                    chunks.append(part[i:i + step])
                cur = ""
            else:
                cur = part
    if cur.strip():
        chunks.append(cur)
    return [c for c in chunks if c.strip()] or [text]


def _call_model(system, messages, cfg):
    key = (DEEPSEEK_KEY or os.environ.get("DEEPSEEK_KEY", "")).strip()
    if not key:
        return None, "", "未配置 DEEPSEEK_KEY"
    payload = {
        "model": _MODEL_NAME,
        "messages": [{"role": "system", "content": system}] + messages,
        "max_tokens": int(cfg.get("max_tokens", 2000)),
        "stream": False,
    }
    if "reasoner" not in _MODEL_NAME:
        payload["temperature"] = float(cfg.get("temperature", 0.3))
    req = urllib.request.Request(
        _MODEL_URL, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180, context=tls_context()) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        msg = ((data.get("choices") or [{}])[0].get("message") or {})
        content = (msg.get("content") or "").strip()
        reasoning = (msg.get("reasoning_content") or "").strip()
        if not content:
            return None, reasoning, "模型返回空内容"
        return content, reasoning, ""
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", "replace")[:160]
        except Exception:
            detail = ""
        return None, "", "模型调用失败：HTTP %s %s" % (e.code, detail)
    except Exception as e:
        return None, "", "模型调用失败：" + str(e)[:160]


def _squash(s):
    s = re.sub(r"```(?:markdown|text)?\s*", "", str(s or ""), flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    return s.strip()


def _extract_patterns(text):
    nums = re.findall(r"(?<![A-Za-z])\d+(?:\.\d+)?%?", text or "")
    cites = re.findall(r"\[\d+(?:\s*[-,–]\s*\d+)*\]|\([A-Za-z\u4e00-\u9fa5][^)]{0,30}\d{4}[a-z]?\)", text or "")
    return nums, cites


def _lock_checks(text_before, text_after, terms, lock_terms=True):
    warnings = []
    if lock_terms:
        for t in terms:
            term = str(t.get("term") or "").strip()
            if term and term in text_before and term not in text_after:
                warnings.append("术语「%s」在改写后缺失" % term)
    nums_b, cites_b = _extract_patterns(text_before)
    nums_a, cites_a = _extract_patterns(text_after)
    missing_nums = [n for n in nums_b if nums_b.count(n) > nums_a.count(n)]
    missing_cites = [c for c in cites_b if c not in cites_a]
    if missing_nums:
        warnings.append("数字/百分比可能变化或缺失：" + "、".join(dict.fromkeys(missing_nums))[:120])
    if missing_cites:
        warnings.append("引用标记可能缺失：" + "、".join(dict.fromkeys(missing_cites))[:120])
    return {"warnings": warnings, "numbers_missing": list(dict.fromkeys(missing_nums))[:20],
            "citations_missing": list(dict.fromkeys(missing_cites))[:20]}


def _context_for_project(data, p, chapter_id=None):
    lines = []
    notes = []
    lines.append("【论文项目】题目：%s；专业：%s；导师：%s" % (
        p.get("title", ""), p.get("major", "") or "未填写", p.get("advisor", "") or "未填写"))
    for key, label in (("task_book", "任务书"), ("opening", "开题报告"), ("guidance", "指导记录")):
        st = _stage_obj(data, p["id"], key)
        c = str(st.get("content") or "").strip()
        if c:
            lines.append("【%s】%s" % (label, c[:900]))
        else:
            notes.append("尚未填写%s，已跳过该部分上下文" % label)
    chapters = _chapters_for(data, p["id"])
    if chapters:
        outline = "；".join("%s（%d字）" % (c.get("title", ""), c.get("word_count", 0)) for c in chapters[:20])
        lines.append("【写作大纲】" + outline[:800])
    if chapter_id:
        ch = next((c for c in chapters if int(c["id"]) == int(chapter_id)), None)
        if ch:
            content = str(ch.get("content") or "").strip()
            if content:
                lines.append("【当前章节上下文（仅作参考，不要整段改写）】%s" % content[:600])
    terms = [t for t in (data.get("terms") or {}).values() if int(t.get("project_id", 0)) == int(p["id"])]
    if terms:
        lines.append("【项目术语表】" + "；".join(
            "%s→%s" % (t.get("term", ""), t.get("replacement") or t.get("term", "")) for t in terms[:50]))
    return "\n".join(lines), notes, terms


def ai_rewrite(user, payload):
    text = str(payload.get("text") or "")
    if not text.strip():
        return 400, {"error": "请先选择需要改写的文本"}
    if len(text) > 30000:
        return 413, {"error": "单次改写文本过长，请分段选择"}
    action = str(payload.get("action") or "polish").strip()
    if action not in _ACTIONS:
        return 400, {"error": "不支持的改写类型"}
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        context, notes, terms = _context_for_project(data, p, payload.get("chapter_id"))
        chapter_title = ""
        if payload.get("chapter_id"):
            ch = (data.get("chapters") or {}).get(str(payload.get("chapter_id")))
            if ch and int(ch.get("project_id", 0)) == int(p["id"]):
                chapter_title = ch.get("title", "")
    cfg = (load_config().get("agents") or {}).get("paper_writer") or prompt.default_paper_writer_agent()
    base_system, _ = prompt.build_system_prompt(cfg)
    strength = {"light": "轻度", "medium": "中度", "deep": "深度"}.get(
        str(payload.get("strength") or "medium"), "中度")
    tone = str(payload.get("tone") or "学术严谨").strip()[:30]
    target_words = payload.get("target_words")
    discipline = str(payload.get("discipline") or "").strip()[:60]
    custom = str(payload.get("custom_requirement") or "").strip()[:300]
    lock_terms = payload.get("lock_terms", True) is not False
    rules = [
        "【本次任务】" + _ACTIONS[action],
        "改写强度：%s；语气风格：%s；学科/专业：%s" % (strength, tone, discipline or "未填写"),
    ]
    if target_words:
        rules.append("目标字数：约 %s 字（在不丢失关键信息前提下尽量接近）" % target_words)
    if custom:
        rules.append("用户补充要求：" + custom)
    if lock_terms and terms:
        rules.append("必须优先保留以下术语：" + "、".join(str(t.get("term") or "") for t in terms[:50]))
    rules.append("只输出处理后的正文；保留原意、数字、公式、图表编号和引用标记；不编造文献、数据、实验结论；不添加解释或前言。")
    system = base_system + "\n" + "\n".join(rules)
    segments = _split_segments(text)
    results, thinkings = [], []
    started = time.time()
    for idx, seg in enumerate(segments):
        user_msg = []
        if context:
            user_msg.append("【项目上下文】\n" + context[:2600])
        if len(segments) > 1:
            user_msg.append("【分段】第 %d/%d 段，请只处理本段正文，保持前后文衔接。" % (idx + 1, len(segments)))
        user_msg.append("【原文开始】\n" + seg + "\n【原文结束】\n请按要求处理以上正文，只输出处理后的正文。")
        content, reasoning, err = _call_model(system, [{"role": "user", "content": "\n\n".join(user_msg)}], cfg)
        if err or not content:
            return 502, {"error": err or "模型返回为空，原文未修改，可重试"}
        results.append(_squash(content))
        if reasoning:
            thinkings.append(_clean_thinking(reasoning))
    result = "\n\n".join(results)
    checks = _lock_checks(text, result, terms, lock_terms=lock_terms)
    thinking_ms = int((time.time() - started) * 1000)
    out = {
        "ok": True, "result": result, "action": action,
        "word_before": _word_count(text), "word_after": _word_count(result),
        "segments": len(segments), "checks": checks, "context_notes": notes[:4],
        "thinking_ms": thinking_ms, "model_name": _MODEL_NAME,
    }
    thinking = "\n".join([t for t in thinkings if t])
    if thinking:
        out["thinking"] = thinking
    return 200, out


# ---------- 路由分发 ----------

def _qs(query, key, default=""):
    v = (query or {}).get(key, default)
    if isinstance(v, list):
        return v[0] if v else default
    return v


def handle(method, path, query, data, user):
    """处理 /api/paper/* JSON 请求，返回 (status, dict)。"""
    if not _user(user):
        return 401, {"error": "未登录"}
    method = method.upper()
    data = data if isinstance(data, dict) else {}
    if path == "/api/paper/projects":
        if method == "GET":
            return list_projects(user)
        if method == "POST":
            return create_project(user, data)
        if method == "PUT":
            return update_project(user, data)
        if method == "DELETE":
            return delete_project(user, data.get("id") or _qs(query, "id"))
    if path == "/api/paper/stage":
        if method == "GET":
            return get_stage(user, query)
        if method == "POST":
            return save_stage(user, data)
    if path == "/api/paper/versions" and method == "GET":
        return list_versions(user, query)
    if path == "/api/paper/versions/restore" and method == "POST":
        return restore_version(user, data)
    if path == "/api/paper/versions/snapshot" and method == "POST":
        return save_snapshot(user, data)
    if path == "/api/paper/chapters":
        if method == "GET":
            return list_chapters(user, query)
        if method == "POST":
            return create_chapter(user, data)
        if method == "PUT":
            return update_chapter(user, data)
        if method == "DELETE":
            return delete_chapter(user, {"project_id": data.get("project_id") or _qs(query, "project_id"),
                                         "id": data.get("id") or _qs(query, "id")})
    if path == "/api/paper/chapters/reorder" and method == "POST":
        return reorder_chapters(user, data)
    if path == "/api/paper/terms":
        if method == "GET":
            return list_terms(user, query)
        if method in ("POST", "PUT"):
            return save_term(user, data)
        if method == "DELETE":
            return delete_term(user, {"project_id": data.get("project_id") or _qs(query, "project_id"),
                                      "id": data.get("id") or _qs(query, "id")})
    if path == "/api/paper/writing-log" and method == "GET":
        return list_logs(user, query)
    if path == "/api/paper/attachments":
        if method == "GET":
            return list_attachments(user, query)
        if method == "POST":
            return upload_attachment(user, data)
        if method == "DELETE":
            return delete_attachment(user, {"project_id": data.get("project_id") or _qs(query, "project_id"),
                                            "id": data.get("id") or _qs(query, "id")})
    if path == "/api/paper/ai/rewrite" and method == "POST":
        return ai_rewrite(user, data)
    return 404, {"error": "not found", "service": "paper"}