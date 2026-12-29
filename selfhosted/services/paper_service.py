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
import paper_template
import paper_writer_prompt as prompt

STORE_FILE = DATA / "paper_writer.json"
FILES_DIR = DATA / "paper_files"
TEMPLATE_DRAFTS_DIR = DATA / "paper_template_drafts"
_LOCK = threading.RLock()
_MAX_CONTENT = 500 * 1024
_MAX_ATTACH = 10 * 1024 * 1024
_ALLOWED_ATTACH = {".docx", ".pdf", ".txt"}
_ALLOWED_TEMPLATE = {".docx"}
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
        "seq": {"project": 0, "chapter": 0, "attachment": 0, "version": 0, "term": 0, "log": 0, "template": 0},
        "projects": {}, "stages": {}, "chapters": {}, "attachments": {},
        "versions": {}, "terms": {}, "logs": {}, "templates": {},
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
        "extra_requirements": p.get("extra_requirements", ""),
        "template_profile_id": int(p.get("template_profile_id") or 0),
        "stage_template_ids": {
            "opening": int((p.get("stage_template_ids") or {}).get("opening") or 0),
            "task_book": int((p.get("stage_template_ids") or {}).get("task_book") or 0),
        },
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
            "extra_requirements": str(payload.get("extra_requirements") or "").strip()[:1000],
            "template_profile_id": 0,
            "stage_template_ids": {"opening": 0, "task_book": 0},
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
        if "extra_requirements" in payload:
            p["extra_requirements"] = str(payload.get("extra_requirements") or "").strip()[:1000]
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
        out = {"ok": True, "stage": _stage_info(data, p["id"], stage)}
        if stage in ("task_book", "opening"):
            out["template"] = _stage_template_brief(data, p, stage)
        return 200, out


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


def _split_long_part(part, limit):
    """长段优先在句子/词边界切分，避免把英文单词或中文句子从中间截断。"""
    out, s = [], str(part or "")
    while len(s) > limit:
        window = s[:limit]
        cut = 0
        for sep in ("\n", "。", "！", "？", ". ", "! ", "? ", "; ", "；", "，", ", ", " "):
            idx = window.rfind(sep)
            if idx >= int(limit * 0.5):
                cut = idx + (len(sep) if sep.endswith(" ") else 0)
                break
        if cut <= 0:
            cut = limit
        out.append(s[:cut])
        s = s[cut:]
    if s.strip():
        out.append(s)
    return out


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
                for piece in _split_long_part(part, limit):
                    chunks.append(piece)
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


# ---------- 论文规范档案与模板 ----------

def _deep_merge(base, over):
    """base 为通用规范，over 为学校/自定义规范；空值回落通用规范。"""
    import copy
    out = copy.deepcopy(base)
    if not isinstance(over, dict):
        return out
    for k, v in over.items():
        if isinstance(v, dict):
            out[k] = _deep_merge(out.get(k) if isinstance(out.get(k), dict) else {}, v)
        elif isinstance(v, list):
            if v:
                out[k] = copy.deepcopy(v)
        elif v not in (None, ""):
            out[k] = copy.deepcopy(v)
    return out


def _public_template(t):
    out = dict(t.get("profile") or {})
    for k in (
        "id", "builtin", "name", "source_type", "school", "college", "template_year",
        "doc_type", "description", "page", "body", "headings", "required_parts",
        "keywords", "references", "captions", "stage_requirements", "extra_requirements",
        "notes", "meta_fields", "source_file", "parse_status", "unparsed_fields",
        "created_at", "updated_at"):
        v = t.get(k)
        if v not in (None, ""):
            out[k] = v
    out["id"] = int(t.get("id") or 0)
    out["builtin"] = bool(t.get("builtin"))
    return out


def _template_record(data, template_id, user):
    try:
        tid = int(template_id or 0)
    except (TypeError, ValueError):
        return None
    if tid <= 0:
        return None
    t = (data.get("templates") or {}).get(str(tid))
    if not t or t.get("deleted") or t.get("user_name") != _user(user):
        return None
    return t


def list_templates(user):
    with _LOCK:
        data = _load()
        items = [paper_template.builtin_template()]
        rows = [t for t in (data.get("templates") or {}).values()
                if not t.get("deleted") and t.get("user_name") == _user(user)]
        rows.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        items.extend(rows)
        return 200, {"templates": [_public_template(x) for x in items]}


def parse_template_upload(user, payload):
    name = str(payload.get("filename") or payload.get("name") or "").strip()
    ext = Path(name).suffix.lower()
    if ext != ".docx":
        if ext == ".doc":
            return 400, {"error": "旧版 .doc 模板请先在 Word 中另存为 .docx 再上传"}
        return 400, {"error": "学校模板仅支持 Word(.docx) 文件"}
    raw_b64 = payload.get("data") or payload.get("content_base64") or ""
    try:
        raw = base64.b64decode(raw_b64, validate=True)
    except Exception:
        return 400, {"error": "文件内容格式不正确"}
    if not raw:
        return 400, {"error": "模板文件为空"}
    if len(raw) > _MAX_ATTACH:
        return 413, {"error": "模板文件不能超过 10MB"}
    try:
        profile = paper_template.parse_docx_template(raw, name)
    except Exception as e:
        return 400, {"error": "模板解析失败：" + str(e)[:160]}
    draft_id = uuid.uuid4().hex
    TEMPLATE_DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    (TEMPLATE_DRAFTS_DIR / (draft_id + ".docx")).write_bytes(raw)
    return 200, {
        "ok": True, "draft_id": draft_id, "filename": name,
        "profile": profile,
    }


def save_template(user, payload):
    profile_in = payload.get("profile") if isinstance(payload.get("profile"), dict) else {}
    with _LOCK:
        data = _load()
        tid = payload.get("id")
        existing = None
        if tid:
            existing = _template_record(data, tid, user)
            if not existing:
                return 404, {"error": "规范档案不存在"}
        if existing:
            profile = dict(existing.get("profile") or {})
            for k, v in profile_in.items():
                profile[k] = v
            name = str(payload.get("name") or profile.get("name") or existing.get("name") or "我的论文规范").strip()[:80]
            profile["name"] = name
            for k in ("school", "college", "template_year", "description", "doc_type"):
                if k in payload:
                    profile[k] = str(payload.get(k) or "").strip()[:120]
            existing["name"] = name
            existing["profile"] = profile
            existing["school"] = profile.get("school", "")
            existing["template_year"] = profile.get("template_year", "")
            existing["updated_at"] = _now()
            _save(data)
            return 200, {"ok": True, "template": _public_template(existing)}
        draft_id = str(payload.get("draft_id") or "").strip()
        raw = None
        if draft_id:
            draft_path = TEMPLATE_DRAFTS_DIR / (draft_id + ".docx")
            if not draft_path.exists():
                return 404, {"error": "模板解析草稿已失效，请重新上传"}
            raw = draft_path.read_bytes()
        if profile_in:
            base = paper_template.builtin_template()
            base.pop("builtin", None)
            base["id"] = None
            profile = _deep_merge(base, profile_in)
            profile["source_type"] = profile_in.get("source_type") or "custom"
        else:
            if raw is None:
                return 400, {"error": "请先上传并解析模板"}
            profile = paper_template.parse_docx_template(raw, payload.get("filename") or "模板.docx")
            profile["source_type"] = "school"
        name = str(payload.get("name") or profile.get("name") or "我的论文规范").strip()[:80]
        profile["name"] = name
        for k in ("school", "college", "template_year", "description", "doc_type"):
            if k in payload and str(payload.get(k) or "").strip():
                profile[k] = str(payload.get(k) or "").strip()[:120]
        # 清理不可编辑字段
        for k in ("id", "builtin", "created_at", "updated_at"):
            profile.pop(k, None)
        nid = _next_id(data, "template")
        now = _now()
        rel_path = ""
        if raw is not None:
            sub = FILES_DIR / "templates"
            sub.mkdir(parents=True, exist_ok=True)
            rel_path = "templates/%d_%s.docx" % (nid, uuid.uuid4().hex[:10])
            (FILES_DIR / rel_path).write_bytes(raw)
            try:
                (TEMPLATE_DRAFTS_DIR / (draft_id + ".docx")).unlink()
            except Exception:
                pass
        t = {
            "id": nid, "user_name": _user(user), "name": name,
            "source_type": profile.get("source_type") or "custom",
            "builtin": False, "school": profile.get("school", ""),
            "template_year": profile.get("template_year", ""),
            "doc_type": profile.get("doc_type", "论文正文"),
            "rel_path": rel_path, "source_file": profile.get("source_file") or payload.get("filename") or "",
            "profile": profile, "deleted": False, "created_at": now, "updated_at": now,
        }
        data.setdefault("templates", {})[str(nid)] = t
        _save(data)
        return 200, {"ok": True, "template": _public_template(t)}


def delete_template(user, template_id):
    with _LOCK:
        data = _load()
        t = _template_record(data, template_id, user)
        if not t:
            return 404, {"error": "规范档案不存在"}
        t["deleted"] = True
        t["updated_at"] = _now()
        for p in (data.get("projects") or {}).values():
            if p.get("user_name") == _user(user):
                changed = False
                if int(p.get("template_profile_id") or 0) == int(t["id"]):
                    p["template_profile_id"] = 0
                    changed = True
                st = p.get("stage_template_ids") or {}
                for sk in ("opening", "task_book"):
                    if int(st.get(sk) or 0) == int(t["id"]):
                        st[sk] = 0
                        changed = True
                if changed:
                    p["stage_template_ids"] = st
                    p["updated_at"] = _now()
        try:
            if t.get("rel_path"):
                fp = FILES_DIR / str(t["rel_path"])
                if fp.exists():
                    fp.unlink()
        except Exception:
            pass
        _save(data)
        return 200, {"ok": True}


def bind_project_template(user, payload):
    """绑定主规范（论文正文/总规范）及可选阶段模板（task_book/opening）。"""
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id") or payload.get("id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        stage = str(payload.get("stage") or "").strip()
        if stage in ("opening", "task_book"):
            try:
                tid = int(payload.get("template_id") or 0)
            except (TypeError, ValueError):
                return 400, {"error": "规范档案不正确"}
            if tid > 0 and not _template_record(data, tid, user):
                return 404, {"error": "规范档案不存在"}
            st = p.get("stage_template_ids") or {}
            st[stage] = tid
            p["stage_template_ids"] = st
        else:
            if "template_profile_id" in payload or "template_id" in payload:
                try:
                    tid = int(payload.get("template_profile_id", payload.get("template_id")) or 0)
                except (TypeError, ValueError):
                    return 400, {"error": "规范档案不正确"}
                if tid > 0 and not _template_record(data, tid, user):
                    return 404, {"error": "规范档案不存在"}
                p["template_profile_id"] = tid
            if isinstance(payload.get("stage_template_ids"), dict):
                st = p.get("stage_template_ids") or {}
                for sk in ("opening", "task_book"):
                    if sk in payload["stage_template_ids"]:
                        try:
                            tid = int(payload["stage_template_ids"].get(sk) or 0)
                        except (TypeError, ValueError):
                            continue
                        if tid > 0 and not _template_record(data, tid, user):
                            return 404, {"error": "阶段规范档案不存在"}
                        st[sk] = tid
                p["stage_template_ids"] = st
        p["updated_at"] = _now()
        _save(data)
        return 200, {"ok": True, "project": _project_dict(p)}


def _template_for_slot(data, p, slot="thesis"):
    if slot in ("opening", "task_book"):
        tid = int((p.get("stage_template_ids") or {}).get(slot) or 0)
    else:
        tid = int(p.get("template_profile_id") or 0)
    if tid <= 0:
        return None
    t = (data.get("templates") or {}).get(str(tid))
    if not t or t.get("deleted") or t.get("user_name") != p.get("user_name"):
        return None
    return t


def _profile_for_stage(data, p, stage="thesis"):
    """合并通用规范 + 主规范 + 阶段模板，返回 (生效规范, 主模板记录, 阶段模板记录)。"""
    builtin = paper_template.builtin_template()
    main_t = _template_for_slot(data, p, "thesis")
    main_raw = (main_t.get("profile") or {}) if main_t else {}
    stage_t = _template_for_slot(data, p, stage) if stage in ("opening", "task_book") else None
    stage_raw = (stage_t.get("profile") or {}) if stage_t else {}
    combined_raw = _deep_merge(main_raw, stage_raw)
    merged = _deep_merge(builtin, combined_raw)
    merged["id"] = int((stage_t or main_t or {}).get("id") or 0)
    merged["builtin"] = not (main_t or stage_t)
    merged["name"] = (stage_t or main_t or {}).get("name") or builtin.get("name") or "通用规范"
    merged["source_type"] = (stage_t or main_t or {}).get("source_type") or "general"
    merged["rule_source"] = merged["name"]
    merged["rule_source_fallback"] = (main_t or {}).get("name") or "通用规范"
    merged["_profile"] = combined_raw
    merged["_profile_main"] = main_raw
    merged["_profile_stage"] = stage_raw
    merged["_stage_source"] = (stage_t or {}).get("name") or ""
    merged["_main_source"] = (main_t or {}).get("name") or ""
    # 导师/项目补充要求：解析明确的数量要求，覆盖到生效规范
    extra = str(p.get("extra_requirements") or "").strip()
    if extra:
        m = re.search(r"参考文献[^。；\n]{0,20}?(\d+)\s*篇", extra) or re.search(r"(\d+)\s*篇以上", extra)
        if m:
            merged.setdefault("references", {})["min_count"] = int(m.group(1))
            merged["references"]["_source"] = "导师/项目补充"
        m = re.search(r"至少\s*(\d+)\s*篇外文", extra) or re.search(r"外文[^。；\n]{0,10}?(\d+)\s*篇", extra)
        if m:
            merged.setdefault("references", {})["foreign_min"] = int(m.group(1))
            merged["references"]["_source"] = "导师/项目补充"
        m = re.search(r"(\d+)\s*字起", extra) or re.search(r"不少于\s*(\d+)\s*字", extra)
        if m:
            merged.setdefault("stage_requirements", {}).setdefault("thesis", {})["min_words"] = int(m.group(1))
        m = re.search(r"页码\s*(\d+)\s*\+", extra) or re.search(r"(\d+)\s*页以上", extra)
        if m:
            merged.setdefault("stage_requirements", {}).setdefault("thesis", {})["min_pages"] = int(m.group(1))
        merged["_extra_requirements"] = extra
    return merged, main_t, stage_t


def _ref_source(profile, path_values):
    """判断规范字段来自阶段模板、主模板还是通用规范回落。"""
    def has(obj, path):
        cur = obj
        for part in path:
            if not isinstance(cur, dict):
                return False
            cur = cur.get(part)
        if isinstance(cur, list):
            return bool(cur)
        return cur not in (None, "")
    if any(has(profile.get("_profile_stage") or {}, p) for p in path_values):
        return profile.get("_stage_source") or profile.get("name") or "模板"
    if any(has(profile.get("_profile_main") or {}, p) for p in path_values):
        return profile.get("_main_source") or profile.get("name") or "模板"
    return profile.get("rule_source_fallback") or "通用规范"


_DEFAULT_TASK_SECTIONS = [
    {"key": "title", "title": "论文/设计题目", "keywords": ["论文/设计题目", "题目", "课题名称"], "min_words": 0, "require_figure": False},
    {"key": "goal", "title": "任务目标", "keywords": ["任务目标", "研究目标", "目标"], "min_words": 0, "require_figure": False},
    {"key": "deliverables", "title": "主要任务与交付物", "keywords": ["主要任务与交付物", "主要任务", "交付物"], "min_words": 0, "require_figure": False},
    {"key": "schedule", "title": "时间节点/阶段安排", "keywords": ["时间节点/阶段安排", "时间节点", "阶段安排", "进度安排"], "min_words": 0, "require_figure": False},
    {"key": "outcomes", "title": "成果与考核要求", "keywords": ["成果与考核要求", "成果要求", "考核要求"], "min_words": 0, "require_figure": False},
    {"key": "constraints", "title": "约束与注意事项", "keywords": ["约束与注意事项", "约束", "注意事项"], "min_words": 0, "require_figure": False},
    {"key": "steps", "title": "建议推进步骤", "keywords": ["建议推进步骤", "推进步骤", "推进清单"], "min_words": 0, "require_figure": False},
]

_DEFAULT_OPENING_SECTIONS = [
    {"key": "background", "title": "选题背景与研究意义", "keywords": ["选题背景", "研究意义"], "min_words": 0, "require_figure": False},
    {"key": "status", "title": "国内外研究现状", "keywords": ["国内外研究现状", "研究现状", "研究动态"], "min_words": 0, "require_figure": False},
    {"key": "content", "title": "研究内容与目标", "keywords": ["研究内容与目标", "研究内容", "研究目标"], "min_words": 0, "require_figure": False},
    {"key": "methods", "title": "研究方法与技术路线", "keywords": ["研究方法与技术路线", "研究方法", "技术路线"], "min_words": 0, "require_figure": False},
    {"key": "innovation", "title": "创新点与难点", "keywords": ["创新点与难点", "创新点", "难点"], "min_words": 0, "require_figure": False},
    {"key": "schedule", "title": "进度安排", "keywords": ["进度安排", "进度计划"], "min_words": 0, "require_figure": False},
    {"key": "outcomes", "title": "预期成果", "keywords": ["预期成果", "预期结果"], "min_words": 0, "require_figure": False},
    {"key": "references", "title": "参考文献", "keywords": ["参考文献"], "min_words": 0, "require_figure": False},
]

_DEFAULT_GUIDANCE_SECTIONS = [
    {"key": "minutes", "title": "指导纪要", "keywords": ["指导纪要"], "min_words": 0, "require_figure": False},
    {"key": "issues", "title": "问题清单", "keywords": ["问题清单"], "min_words": 0, "require_figure": False},
    {"key": "todos", "title": "修改待办", "keywords": ["修改待办"], "min_words": 0, "require_figure": False},
    {"key": "next", "title": "下次指导建议", "keywords": ["下次指导建议"], "min_words": 0, "require_figure": False},
]
_DEFAULT_INITIAL_SECTIONS = [
    {"key": "overview", "title": "检查概况", "keywords": ["检查概况"], "min_words": 0, "require_figure": False},
    {"key": "done", "title": "已完成材料", "keywords": ["已完成材料"], "min_words": 0, "require_figure": False},
    {"key": "risks", "title": "缺失/风险项", "keywords": ["缺失/风险项", "缺失风险项", "缺失项"], "min_words": 0, "require_figure": False},
    {"key": "advice", "title": "改进建议", "keywords": ["改进建议"], "min_words": 0, "require_figure": False},
    {"key": "next", "title": "下一步计划", "keywords": ["下一步计划"], "min_words": 0, "require_figure": False},
]
_DEFAULT_MIDTERM_SECTIONS = [
    {"key": "progress", "title": "当前进度", "keywords": ["当前进度"], "min_words": 0, "require_figure": False},
    {"key": "done", "title": "已完成成果", "keywords": ["已完成成果"], "min_words": 0, "require_figure": False},
    {"key": "problems", "title": "存在问题", "keywords": ["存在问题", "问题与不足"], "min_words": 0, "require_figure": False},
    {"key": "remaining", "title": "剩余工作与时间安排", "keywords": ["剩余工作与时间安排", "剩余工作"], "min_words": 0, "require_figure": False},
    {"key": "advisor", "title": "导师建议回应", "keywords": ["导师建议回应", "导师意见回应"], "min_words": 0, "require_figure": False},
]

_STAGE_AI_ACTIONS = {
    "task_book": ("task_parse", "task_outline"),
    "opening": ("opening_generate", "opening_section", "opening_diagnose"),
    "guidance": ("guidance_organize",),
    "translation": ("translate_en_zh", "translate_zh_en", "translation_polish", "translation_term_check", "translation_from_attachment"),
    "initial_check": ("initial_check_generate",),
    "midterm": ("midterm_generate",),
    "team": ("team_division", "team_minutes", "team_docs", "team_style"),
}
_STAGE_AI_LABELS = {
    "task_parse": "AI 解析任务书", "task_outline": "生成任务要点",
    "opening_generate": "生成开题报告", "opening_section": "补全缺失章节",
    "opening_diagnose": "诊断开题",
    "guidance_organize": "整理指导记录",
    "translate_en_zh": "英译中", "translate_zh_en": "中译英",
    "translation_polish": "润色译文", "translation_term_check": "术语统一检查",
    "translation_from_attachment": "从附件生成译文",
    "initial_check_generate": "生成初期检查报告",
    "midterm_generate": "生成中期检查报告",
    "team_division": "生成分工表", "team_minutes": "整理会议纪要",
    "team_docs": "生成共享文档说明", "team_style": "统一文档规范",
}
_STAGE_AI_STAGES = tuple(_STAGE_AI_ACTIONS.keys())


def _effective_stage_sections(prof, stage):
    req = (prof.get("stage_requirements") or {}).get(stage) or {}
    sections = [s for s in (req.get("sections") or []) if isinstance(s, dict)]
    default_used = False
    if not sections:
        if stage == "task_book":
            sections = [dict(x) for x in _DEFAULT_TASK_SECTIONS]
            default_used = True
        elif stage == "opening":
            sections = [dict(x) for x in _DEFAULT_OPENING_SECTIONS]
            default_used = True
        elif stage == "guidance":
            sections = [dict(x) for x in _DEFAULT_GUIDANCE_SECTIONS]
            default_used = True
        elif stage == "initial_check":
            sections = [dict(x) for x in _DEFAULT_INITIAL_SECTIONS]
            default_used = True
        elif stage == "midterm":
            sections = [dict(x) for x in _DEFAULT_MIDTERM_SECTIONS]
            default_used = True
    return req, sections, default_used


def _stage_template_brief(data, p, stage):
    prof, main_t, stage_t = _profile_for_stage(data, p, stage)
    req, sections, default_used = _effective_stage_sections(prof, stage)
    bound = bool(main_t or stage_t)
    brief = {
        "id": int((stage_t or main_t or {}).get("id") or 0),
        "name": prof.get("name") or "通用规范",
        "source_type": prof.get("source_type") or "general",
        "builtin": not bound,
        "school": str(prof.get("school") or ""),
        "template_year": str(prof.get("template_year") or ""),
        "rule_source": prof.get("rule_source") or "通用规范",
        "stage_requirements": {
            "sections": [{
                "key": s.get("key") or "", "title": s.get("title") or s.get("key") or "",
                "min_words": int(s.get("min_words") or 0),
                "require_figure": bool(s.get("require_figure")),
            } for s in sections],
            "refs_min": int(req.get("refs_min") or 0),
            "refs_foreign_min": int(req.get("refs_foreign_min") or 0),
            "default_sections_used": default_used,
        },
        "warnings": [],
    }
    if not bound:
        brief["warnings"].append("当前为通用规范，未套用学校格式")
    return brief


def _stage_template_prompt_lines(brief, stage):
    lines = []
    name = brief.get("name") or "通用规范"
    src = "，".join([x for x in [brief.get("school"), brief.get("template_year")] if x])
    lines.append("当前生效规范：%s%s" % (name, ("（%s）" % src) if src else "（通用规范）"))
    if brief.get("builtin"):
        lines.append("说明：当前为通用规范，未绑定学校模板；按通用本科要求生成，不得冒充具体学校规定。")
    req = brief.get("stage_requirements") or {}
    sections = req.get("sections") or []
    if sections:
        lines.append("必须按以下栏目及顺序组织内容（可直接保留栏目名称作为小标题）：")
        for i, s in enumerate(sections, 1):
            extra = []
            if int(s.get("min_words") or 0):
                extra.append("不少于 %d 字" % int(s.get("min_words") or 0))
            if s.get("require_figure"):
                extra.append("需附系统总体结构图说明")
            lines.append("%d. %s%s" % (i, s.get("title") or s.get("key"), ("（" + "，".join(extra) + "）") if extra else ""))
    if stage == "opening":
        rmin = int(req.get("refs_min") or 0)
        fmin = int(req.get("refs_foreign_min") or 0)
        if rmin or fmin:
            lines.append("参考文献要求：不少于 %d 篇%s。" % (rmin or 0, ("，其中外文不少于 %d 篇" % fmin) if fmin else ""))
    return lines


def _stage_material(data, p, stage, payload):
    """收集阶段 AI 使用的来源材料，返回 dict。"""
    notes = []
    errors = []
    atts = _attachments_for(data, p["id"], stage)
    chosen_att = None
    use_id = str(payload.get("use_attachment_id") or "").strip()
    if use_id:
        chosen_att = next((a for a in atts if str(a.get("id")) == use_id), None)
        if not chosen_att:
            errors.append("指定的附件不存在或不属于当前阶段")
    if not chosen_att:
        chosen_att = next((a for a in atts if str(a.get("text_content") or "").strip()), None)
    att_text = str((chosen_att or {}).get("text_content") or "").strip()
    if chosen_att:
        notes.append("已读取当前阶段附件「%s」" % chosen_att.get("filename", "附件"))
    content = str(_stage_obj(data, p["id"], stage).get("content") or "").strip()
    if content:
        notes.append("已读取%s当前正文（%d 字）" % (dict(_STAGES).get(stage, stage), _word_count(content)))
    return {"attachments": atts, "attachment": chosen_att, "att_text": att_text, "content": content, "notes": notes, "errors": errors}


def _stage_task_material(data, p, payload):
    tb = _stage_material(data, p, "task_book", payload)
    if tb["att_text"]:
        return tb["att_text"], "任务书附件「%s」" % (tb["attachment"].get("filename") or "附件"), tb["notes"], tb["errors"]
    if tb["content"]:
        return tb["content"], "任务书正文", tb["notes"], tb["errors"]
    return "", "", tb["notes"], tb["errors"]


def _stage_presence(data, project_id, stage):
    """阶段材料是否存在，返回 (是否有正文, 字数, 正文)。"""
    content = str(_stage_obj(data, project_id, stage).get("content") or "").strip()
    return bool(content), _word_count(content), content


def _project_progress(data, project_id):
    """返回服务端真实写作进度：章节数、总字数、状态统计、章节列表和写作时间线。"""
    chapters = _chapters_for(data, project_id)
    counts = {"completed": 0, "in_progress": 0, "not_started": 0}
    total_words = 0
    total_target = 0
    items = []
    for c in chapters:
        st = c.get("status") or "not_started"
        wc = int(c.get("word_count") or 0)
        tw = int(c.get("target_words") or 0)
        counts[st] = counts.get(st, 0) + 1
        total_words += wc
        total_target += tw
        items.append({
            "title": str(c.get("title") or "未命名章节"),
            "word_count": wc, "target_words": tw, "status": st,
            "updated_at": str(c.get("updated_at") or ""),
        })
    logs = [l for l in (data.get("logs") or {}).values()
            if int(l.get("project_id", 0)) == int(project_id)]
    logs.sort(key=lambda x: (str(x.get("created_at") or ""), int(x.get("id") or 0)), reverse=True)
    recent_logs = []
    for l in logs[:10]:
        recent_logs.append({
            "created_at": str(l.get("created_at") or ""),
            "chapter_title": str(l.get("chapter_title") or ""),
            "action": str(l.get("action") or ""),
            "delta_words": int(l.get("delta_words") or 0),
            "word_count": int(l.get("word_count") or 0),
        })
    summary = {
        "chapter_count": len(chapters),
        "total_words": total_words,
        "total_target_words": total_target,
        "completed": counts.get("completed", 0),
        "in_progress": counts.get("in_progress", 0),
        "not_started": counts.get("not_started", 0),
        "writing_log_count": len(logs),
    }
    return {"summary": summary, "chapters": items, "recent_logs": recent_logs}


def _progress_prompt_block(progress):
    s = progress["summary"]
    lines = []
    if not s["chapter_count"]:
        lines.append("写作章节：尚未创建章节（章节数 0，总字数 0；不得编造已完成进度）。")
        return "\n".join(lines)
    lines.append("写作章节：共 %d 章；总字数 %d 字；已完成 %d 章，进行中 %d 章，未开始 %d 章。" % (
        s["chapter_count"], s["total_words"], s["completed"], s["in_progress"], s["not_started"]))
    if s["total_target_words"]:
        lines.append("章节目标字数合计：%d 字。" % s["total_target_words"])
    lines.append("章节明细（按大纲顺序）：")
    status_label = {"completed": "已完成", "in_progress": "进行中", "not_started": "未开始"}
    for i, c in enumerate(progress["chapters"][:40], 1):
        extra = ("，目标 %d 字" % c["target_words"]) if c["target_words"] else ""
        lines.append("%d. %s：%d 字%s，%s" % (i, c["title"], c["word_count"], extra, status_label.get(c["status"], c["status"])))
    return "\n".join(lines)


def _progress_notes(progress):
    s = progress["summary"]
    if not s["chapter_count"]:
        return "尚未创建写作章节（0 章 0 字）"
    return "已读取写作进度：%d 章，共 %d 字（已完成 %d / 进行中 %d / 未开始 %d）" % (
        s["chapter_count"], s["total_words"], s["completed"], s["in_progress"], s["not_started"])


# ---------- 046 外文译文辅助 ----------

_TRANSLATION_ACTIONS = (
    "translate_en_zh", "translate_zh_en", "translation_polish",
    "translation_term_check", "translation_from_attachment",
)
_TRANSLATION_STYLES = {"academic": "学术论文", "literal": "通顺直译", "concise": "精简"}


def _normalize_translation_text(text):
    s = _squash(text)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in s.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _translation_lang(text):
    s = str(text or "")
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    letters = len(re.findall(r"[A-Za-z]", s))
    if cjk == 0:
        return "en"
    if letters == 0:
        return "zh"
    return "zh" if cjk >= letters * 0.3 else "en"


def _term_pairs(terms):
    out = []
    for t in terms[:80]:
        term = str(t.get("term") or "").strip()
        repl = str(t.get("replacement") or "").strip()
        if term:
            out.append((term, repl or term))
    return out


def _target_term(term, repl, target):
    """按目标语言从术语表 term→replacement 中选出应使用的译法。"""
    if target == "zh":
        if repl and repl != term and _has_cjk(repl):
            return repl
        if _has_cjk(term):
            return term
        return repl or term
    if repl and repl != term and not _has_cjk(repl) and _has_cjk(term):
        return repl
    if not _has_cjk(term):
        return term
    return repl or term


def _term_in_text(text, term):
    s = str(text or "")
    t = str(term or "")
    if not t:
        return False
    if _has_cjk(t):
        return t in s
    return t.lower() in s.lower()


def _term_pairs_used(terms):
    return _term_pairs(terms)


def _translation_term_report(source, terms, target):
    """对现有译文做确定性的术语一致性核对（只核对译文中实际出现的术语）。"""
    pairs = _term_pairs(terms)
    used, missing, issues = [], [], []
    for term, repl in pairs:
        expected = _target_term(term, repl, target)
        if not expected:
            continue
        hit = _term_in_text(source, expected)
        if hit:
            used.append({"term": term, "expected": expected})
            continue
        alt = term if target == "zh" else repl
        alt_hit = False
        if alt and alt != expected:
            alt_hit = _term_in_text(source, alt)
        if not alt_hit:
            continue  # 与当前译文无关的术语不提示，避免误报
        msg = "译文使用了「%s」，术语表指定译法为「%s」，建议统一" % (alt, expected)
        missing.append({"term": term, "expected": expected, "found": alt})
        issues.append(msg)
    return {
        "target_lang": target, "terms_total": len(pairs),
        "used_count": len(used), "missing_count": len(missing),
        "used": used[:30], "missing": missing[:30], "issues": issues[:30],
    }


def _extract_formula_tokens(text):
    s = str(text or "")
    pats = []
    for pat in (r"\$\$?[^$\n]+\$\$?", r"\\[A-Za-z]+(?:\{[^{}]*\})?", r"\b[A-Za-z]\s*=\s*[A-Za-z0-9+\-*/^(). ]{2,}", r"\bO\([A-Za-z0-9\s+]+\)"):
        pats.extend(re.findall(pat, s))
    return list(dict.fromkeys([p.strip() for p in pats if str(p).strip()]))[:20]


def _translation_result_checks(source, result, terms, target, lock_terms,
                               preserve_format, preserve_citations, preserve_numbers):
    """译文结构、数字/引用/公式、术语一致性检查。"""
    warnings = []
    pairs = _term_pairs(terms)
    expected_count, matched, missing_terms = 0, 0, []
    for term, repl in (pairs if lock_terms else []):
        expected = _target_term(term, repl, target)
        source_hit = _term_in_text(source, term) or (repl and repl != term and _term_in_text(source, repl))
        if not source_hit or not expected:
            continue
        expected_count += 1
        ok = _term_in_text(result, expected)
        if ok:
            matched += 1
        else:
            missing_terms.append({"term": term, "expected": expected})
            warnings.append("术语「%s」指定译法「%s」未在译文中检测到，请核对或新增术语表" % (term, expected))
    if lock_terms and not pairs:
        warnings.append("项目术语表为空，未应用术语锁定；如有专业术语，请先在写作记录术语表新增")
    if lock_terms and pairs and target == "zh":
        allowed = set()
        for term, repl in pairs:
            allowed.add(term.lower())
            allowed.add(repl.lower())
        toks = []
        for t in re.findall(r"\b[A-Za-z][A-Za-z\-]{3,}\b", result):
            if t.lower() not in allowed and t not in toks:
                toks.append(t)
        if toks:
            warnings.append("译文仍保留英文词：%s；如属专业术语，请核对或补充到术语表" % "、".join(toks[:6]))
    nums_b, cites_b = _extract_patterns(source)
    nums_a, cites_a = _extract_patterns(result)
    missing_numbers, missing_cites = [], []
    if preserve_numbers:
        missing_numbers = list(dict.fromkeys([n for n in nums_b if nums_b.count(n) > nums_a.count(n)]))
        if missing_numbers:
            warnings.append("数字/百分比可能变化或缺失：" + "、".join(missing_numbers)[:120])
    if preserve_citations:
        missing_cites = list(dict.fromkeys([c for c in cites_b if c not in cites_a]))
        if missing_cites:
            warnings.append("引用标记可能缺失：" + "、".join(missing_cites)[:120])
    if preserve_numbers:
        fb = _extract_formula_tokens(source)
        fa = _extract_formula_tokens(result)
        missing_formulas = [f for f in fb if f not in fa]
        if missing_formulas:
            warnings.append("公式/符号可能缺失或改写：" + "、".join(missing_formulas)[:120])
    else:
        missing_formulas = []
    src_paras = [l for l in str(source).splitlines() if l.strip()]
    res_paras = [l for l in str(result).splitlines() if l.strip()]
    if preserve_format and len(src_paras) > 1 and len(res_paras) < len(src_paras):
        warnings.append("原文共 %d 个自然段/行，译文为 %d 个，段落结构可能被合并，请核对换行" % (len(src_paras), len(res_paras)))
    return {
        "warnings": warnings[:30],
        "sections": [],
        "translation": {
            "target_lang": target,
            "segments": 1,
            "paragraphs_before": len(src_paras), "paragraphs_after": len(res_paras),
            "terms_total": len(pairs), "terms_expected": expected_count, "terms_matched": matched,
            "terms_missing": missing_terms[:20],
            "numbers_missing": missing_numbers[:20], "citations_missing": missing_cites[:20],
            "formulas_missing": missing_formulas[:20],
            "lock_terms": bool(lock_terms), "preserve_format": bool(preserve_format),
            "preserve_citations": bool(preserve_citations), "preserve_numbers": bool(preserve_numbers),
        },
    }


def _ai_translation(user, payload, action):
    """046 外文译文阶段：翻译、润色、术语检查与附件译文生成。"""
    if action not in _TRANSLATION_ACTIONS:
        return 400, {"error": "当前阶段不支持该 AI 操作"}
    width = str(payload.get("translation_style") or "academic").strip()
    if width not in _TRANSLATION_STYLES:
        width = "academic"
    style_label = _TRANSLATION_STYLES[width]
    preserve_format = payload.get("preserve_format", True) is not False
    preserve_citations = payload.get("preserve_citations", True) is not False
    preserve_numbers = payload.get("preserve_numbers", True) is not False
    lock_terms = payload.get("lock_terms", True) is not False
    instruction = str(payload.get("instruction") or "").strip()[:800]
    text_in = str(payload.get("text") or "").strip()
    use_id = str(payload.get("use_attachment_id") or "").strip()

    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        title = str(p.get("title") or "").strip()
        if not title:
            return 400, {"error": "请先在「项目设置」中填写论文题目，再使用 AI 处理"}
        atts = _attachments_for(data, p["id"], "translation")
        terms = [t for t in (data.get("terms") or {}).values() if int(t.get("project_id", 0)) == int(p["id"])]
        current_text = str(_stage_obj(data, p["id"], "translation").get("content") or "").strip()
        project = {
            "title": title, "major": str(p.get("major") or ""), "advisor": str(p.get("advisor") or ""),
            "description": str(p.get("description") or ""), "extra_requirements": str(p.get("extra_requirements") or ""),
        }
        chosen = next((a for a in atts if str(a.get("id")) == use_id), None) if use_id else None
        if use_id and not chosen:
            return 400, {"error": "指定的附件不存在或不属于外文译文阶段"}
        chosen_text = str((chosen or {}).get("text_content") or "").strip()
        first_parsed = next((a for a in atts if str(a.get("text_content") or "").strip()), None)
        first_any = atts[0] if atts else None

    def _attach_error():
        if chosen is not None:
            return "该附件无法提取文本（可能是扫描件），请粘贴原文或上传可解析的 Word/PDF/TXT 文件"
        if first_any is not None:
            return "当前阶段附件均无法提取文本（可能是扫描件），请粘贴原文或上传可解析的 Word/PDF/TXT 文件"
        return "请先在外文译文阶段上传外文文档（Word/PDF/TXT），再生成译文"

    source, source_label = "", ""
    if action == "translation_from_attachment":
        if use_id:
            if not chosen:
                return 400, {"error": "指定的附件不存在或不属于外文译文阶段"}
            if not chosen_text:
                return 400, {"error": _attach_error()}
            source, source_label = chosen_text, "附件「%s」" % (chosen.get("filename") or "附件")
        elif first_parsed is not None:
            source = str(first_parsed.get("text_content") or "").strip()
            source_label = "附件「%s」" % (first_parsed.get("filename") or "附件")
        else:
            return 400, {"error": _attach_error()}
    elif action in ("translate_en_zh", "translate_zh_en"):
        if text_in:
            source, source_label = text_in, "本次输入/选中原文"
        elif use_id:
            if not chosen_text:
                return 400, {"error": _attach_error()}
            source, source_label = chosen_text, "附件「%s」" % (chosen.get("filename") or "附件")
        elif current_text:
            source, source_label = current_text, "外文译文当前正文"
        elif first_parsed is not None:
            source = str(first_parsed.get("text_content") or "").strip()
            source_label = "附件「%s」" % (first_parsed.get("filename") or "附件")
        else:
            if first_any is not None:
                return 400, {"error": _attach_error()}
            return 400, {"error": "请先粘贴原文、选中左侧段落，或上传外文附件再翻译"}
    else:  # translation_polish / translation_term_check
        if text_in:
            source, source_label = text_in, "本次输入/选中文本"
        elif use_id:
            if not chosen_text:
                return 400, {"error": _attach_error()}
            source, source_label = chosen_text, "附件「%s」" % (chosen.get("filename") or "附件")
        elif current_text:
            source, source_label = current_text, "外文译文当前正文"
        elif first_parsed is not None:
            source = str(first_parsed.get("text_content") or "").strip()
            source_label = "附件「%s」" % (first_parsed.get("filename") or "附件")
        else:
            if first_any is not None:
                return 400, {"error": _attach_error()}
            return 400, {"error": "请先填写/生成译文，或粘贴需要处理的译文文本"}

    if not source:
        return 400, {"error": "原文内容为空，请粘贴或选择需要处理的文本"}
    if len(source) > 30000:
        return 413, {"error": "单次处理文本过长（约 %d 字符，上限 30000），请分段选择后再处理" % len(source)}

    if action == "translate_en_zh":
        direction, target = "en_zh", "zh"
    elif action == "translate_zh_en":
        direction, target = "zh_en", "en"
    elif action == "translation_from_attachment":
        d = str(payload.get("direction") or "auto").strip()
        if d in ("en_zh", "zh_en"):
            direction = d
        else:
            direction = "zh_en" if _translation_lang(source) == "zh" else "en_zh"
        target = "zh" if direction == "en_zh" else "en"
    elif action == "translation_polish":
        target = _translation_lang(source)
        direction = "polish_zh" if target == "zh" else "polish_en"
    else:
        target = _translation_lang(source)
        direction = "term_check"

    pairs = _term_pairs(terms)
    notes = ["已读取项目信息：%s" % title, "已读取%s（%d 字）" % (source_label, _word_count(source))]
    if atts:
        notes.append("外文译文阶段附件 %d 个（已解析 %d 个）" % (
            len(atts), len([a for a in atts if str(a.get("text_content") or "").strip()])))
    if pairs:
        notes.append("已读取项目术语表 %d 条" % len(pairs))
    else:
        notes.append("项目术语表为空，未应用术语锁定" if lock_terms else "项目术语表为空")

    cfg = (load_config().get("agents") or {}).get("paper_writer") or prompt.default_paper_writer_agent()
    base_system, _ = prompt.build_system_prompt(cfg)
    project_block = "【论文项目】题目：%s；专业：%s；导师：%s" % (
        project["title"], project["major"] or "未填写", project["advisor"] or "未填写")
    if project["description"]:
        project_block += "\n【项目说明】" + project["description"][:1200]
    if project["extra_requirements"]:
        project_block += "\n【导师/项目补充要求】" + project["extra_requirements"][:800]

    thinkings = []
    started = time.time()
    if action == "translation_term_check":
        tc = _translation_term_report(source, terms, target)
        warnings = list(tc["issues"])
        if not pairs:
            warnings.append("项目术语表为空，无法核对指定译法；请先在写作记录术语表中新增常用术语")
        system = base_system + "\n" + "\n".join([
            "【本次任务】检查现有译文与项目术语表的一致性，输出术语检查报告，不改写全文。",
            "输出四部分并保留标题：一、检查结论；二、术语使用明细；三、问题与建议；四、需补充的术语。",
            "术语使用明细逐条说明术语表中与本译文相关的术语是否按指定译法使用；问题与建议要引用译文中的对应写法；需补充的术语仅根据译文实际出现的专业词提出，不得编造。",
            "只基于提供的译文和术语表，不编造术语、文献或原文没有的信息；只输出报告正文，不输出解释、前言、Markdown 代码块或 Markdown 竖线表格，术语明细请用编号条目列出。",
        ])
        user_lines = [project_block]
        if pairs:
            user_lines.append("【项目术语表】" + "；".join("%s→%s" % (a, b) for a, b in pairs))
        else:
            user_lines.append("【项目术语表】空（尚未维护项目术语）")
        stat_lines = ["术语表共 %d 条；已按指定译法使用 %d 条；未匹配 %d 条。" % (
            tc["terms_total"], tc["used_count"], tc["missing_count"])]
        for m in tc["missing"][:20]:
            stat_lines.append("· 术语「%s」建议译法「%s」%s" % (
                m.get("term"), m.get("expected"), ("，译文使用了「%s」" % m.get("found")) if m.get("found") else "，译文中未检测到"))
        user_lines.append("【服务端术语核对（真实统计，报告中请直接引用）】\n" + "\n".join(stat_lines))
        if instruction:
            user_lines.append("【用户补充要求】" + instruction)
        user_lines.append("【待检查译文（%s）】\n%s" % (source_label, source))
        stage_cfg = dict(cfg)
        stage_cfg["max_tokens"] = 4500
        content, reasoning, err = _call_model(system, [{"role": "user", "content": "\n\n".join(user_lines)}], stage_cfg)
        if err or not content:
            return 502, {"error": (err or "模型返回为空") + "；原文未修改，可重试"}
        result = _normalize_stage_text(content)
        if not result:
            return 502, {"error": "模型返回空内容，原文未修改，可重试"}
        if reasoning:
            thinkings.append(reasoning)
        checks = {"warnings": warnings[:30], "sections": [], "term_check": tc}
        segments_n = 1
    else:
        segments = _split_segments(source)
        segments_n = len(segments)
        is_polish = action == "translation_polish"
        task_rule = (
            "润色现有译文：在原语种内优化表达清晰度、学术语气与术语一致性；不改变原意、不增删事实或数据、不扩写原文没有的观点。"
            if is_polish else
            ("将用户提供的外文学术原文翻译为中文，忠实翻译，不扩写、不删减、不添加原文没有的观点或参考文献。"
             if target == "zh" else
             "将用户提供的中文学术原文翻译为英文，忠实翻译，不扩写、不删减、不添加原文没有的观点或参考文献。")
        )
        rules = [
            "【本次任务】" + task_rule,
            "翻译风格：" + style_label + "。",
            "只基于用户提供的原文处理，不添加解释、前言、参考文献或 Markdown 代码块，不编造原文没有的信息。",
        ]
        if preserve_format:
            rules.append("保留原文段落换行：原文有几个自然段，译文保持对应段落，不得合并段落。")
        if preserve_citations:
            rules.append("原样保留所有引用标记，如 [1]、[2-4]、(Author, 2024)，不得改动编号、遗漏或新增引用。")
        if preserve_numbers:
            rules.append("原样保留所有数字、百分比、年份、单位、公式和符号，不得四舍五入或改写数值。")
        else:
            rules.append("尽量保留原文数字、单位和公式符号。")
        if lock_terms and pairs:
            rules.append("必须优先使用项目术语表指定译法：" + "；".join("%s→%s" % (a, b) for a, b in pairs))
        elif lock_terms and not pairs:
            rules.append("项目术语表为空：遇专业术语使用规范常见译法，并在完成后提示用户将关键术语加入术语表。")
        rules.append("只输出处理后的译文正文，不输出解释、标题说明或 Markdown 代码块。")
        system = base_system + "\n" + "\n".join(rules)
        results = []
        for idx, seg in enumerate(segments):
            ul = [project_block]
            if pairs and lock_terms:
                ul.append("【项目术语表】" + "；".join("%s→%s" % (a, b) for a, b in pairs))
            if instruction:
                ul.append("【用户补充要求】" + instruction)
            if len(segments) > 1:
                ul.append("【分段】第 %d/%d 段，请只处理本段正文，保持前后术语与语气一致。" % (idx + 1, len(segments)))
                prev = results[-1] if results else ""
                if prev:
                    ul.append("【上一段译文末尾（仅用于衔接参考，不要重复翻译）】\n" + prev[-260:])
            if is_polish:
                ul.append("【译文开始】\n" + seg + "\n【译文结束】\n请润色以上译文，只输出润色后的译文正文。")
            else:
                ul.append("【原文开始】\n" + seg + "\n【原文结束】\n请翻译以上原文，只输出译文正文。")
            stage_cfg = dict(cfg)
            stage_cfg["max_tokens"] = 6000
            content, reasoning, err = _call_model(system, [{"role": "user", "content": "\n\n".join(ul)}], stage_cfg)
            if err or not content:
                prefix = ("第 %d/%d 段处理失败：" % (idx + 1, len(segments))) if len(segments) > 1 else ""
                return 502, {"error": prefix + (err or "模型返回为空") + "；原文未修改，可重试"}
            part = _normalize_translation_text(content)
            if not part:
                prefix = ("第 %d/%d 段处理失败：" % (idx + 1, len(segments))) if len(segments) > 1 else ""
                return 502, {"error": prefix + "模型返回空内容，原文未修改，可重试"}
            results.append(part)
            if reasoning:
                thinkings.append(reasoning)
        result = "\n\n".join(results)
        checks = _translation_result_checks(
            source, result, terms, target, lock_terms,
            preserve_format, preserve_citations, preserve_numbers)
        checks["translation"].update({
            "direction": direction, "style": style_label, "segments": segments_n,
            "source_chars": len(source), "result_chars": len(result),
        })
        checks["translation"]["target_lang"] = target

    thinking_ms = int((time.time() - started) * 1000)
    if action in ("translate_en_zh", "translate_zh_en", "translation_from_attachment"):
        version_action = "translation_ai"
    elif action == "translation_polish":
        version_action = "translation_polish"
    else:
        version_action = "translation_term_check"
    out = {
        "ok": True, "action": action, "stage": "translation", "result": result,
        "word_before": _word_count(source), "word_after": _word_count(result),
        "segments": segments_n, "checks": checks, "context_notes": notes[:12],
        "thinking_ms": thinking_ms, "model_name": _MODEL_NAME,
        "version_action": version_action,
    }
    if action in ("translate_en_zh", "translate_zh_en", "translation_from_attachment", "translation_polish"):
        out["translation_style"] = style_label
    thinking = _clean_thinking("\n\n".join([t for t in thinkings if t])) if thinkings else ""
    if thinking:
        out["thinking"] = thinking
    return 200, out


# ---------- 047 团队课题文档辅助 ----------

_TEAM_ACTIONS = ("team_division", "team_minutes", "team_docs", "team_style")
_TEAM_SECTIONS = {
    "team_division": [
        {"key": "overview", "title": "团队概况", "keywords": ["团队概况"]},
        {"key": "division", "title": "成员分工表", "keywords": ["成员分工表"]},
        {"key": "collab", "title": "协作与进度机制", "keywords": ["协作与进度机制", "协作机制"]},
        {"key": "pending", "title": "待补充信息", "keywords": ["待补充信息", "待补充与确认"]},
    ],
    "team_minutes": [
        {"key": "basic", "title": "会议基本信息", "keywords": ["会议基本信息"]},
        {"key": "topics", "title": "议题与结论", "keywords": ["议题与结论"]},
        {"key": "todos", "title": "待办事项", "keywords": ["待办事项"]},
        {"key": "pending", "title": "待补充信息", "keywords": ["待补充信息", "待补充与确认"]},
    ],
    "team_docs": [
        {"key": "catalog", "title": "共享资料目录", "keywords": ["共享资料目录"]},
        {"key": "naming", "title": "命名与版本规范", "keywords": ["命名与版本规范"]},
        {"key": "submit", "title": "提交与更新要求", "keywords": ["提交与更新要求"]},
        {"key": "pending", "title": "待补充信息", "keywords": ["待补充信息", "待补充与确认"]},
    ],
    "team_style": [
        {"key": "heading", "title": "标题层级规范", "keywords": ["标题层级规范"]},
        {"key": "terms", "title": "术语与表达规范", "keywords": ["术语与表达规范"]},
        {"key": "refs", "title": "引用与参考文献格式", "keywords": ["引用与参考文献格式"]},
        {"key": "figure", "title": "图表与公式编号规范", "keywords": ["图表与公式编号规范"]},
        {"key": "checklist", "title": "团队执行检查清单", "keywords": ["团队执行检查清单"]},
    ],
}


def _team_result_checks(action, result, input_text, placeholder_used, prof, terms, minutes_source=""):
    sections = [dict(s) for s in (_TEAM_SECTIONS.get(action) or [])]
    warnings = []
    found = _extract_sections_text(result, sections)
    stats = []
    for sec in sections:
        title = sec.get("title") or sec.get("key") or ""
        sec_text = found.get(sec.get("key") or "", "")
        present = bool(str(sec_text).strip())
        wc = _word_count(sec_text) if present else 0
        if not present:
            warnings.append("缺少栏目「%s」" % title)
        stats.append({
            "key": sec.get("key") or "", "title": title, "present": present, "words": wc,
            "min_words": 0, "require_figure": False, "passed": present,
        })
    if action == "team_division" and placeholder_used:
        warnings.append("未提供真实成员名单，已使用成员A/成员B占位，请补充真实姓名（学号、联系方式仅按需补充）")
        if "成员A" not in result:
            warnings.append("结果中未检测到成员A/成员B占位，请核对是否编造了真实成员姓名")
    if action == "team_minutes":
        warnings.append("会议纪要由 AI 整理，请对照原始会议记录核对结论、负责人和截止时间，确认后再作为正式纪要")
    if action == "team_docs":
        if not input_text:
            warnings.append("未提供共享资料清单，已按项目真实章节和阶段生成目录模板，具体文件与链接请补充")
        if re.search(r"https?://", result) and not re.search(r"https?://", input_text or ""):
            warnings.append("结果中出现网址链接，原文未提供，请核对或删除，避免编造共享链接")
    if action == "team_style":
        if prof.get("builtin"):
            warnings.append("当前为通用规范，文档规范为通用建议，具体以学校/学院最新模板为准")
        if not terms:
            warnings.append("项目术语表为空，术语规范仅给出通用建议，请先补充项目术语")
    return {"warnings": warnings[:30], "sections": stats}


def _ai_team(user, payload, action):
    """047 团队课题文档阶段：分工表、会议纪要、共享文档说明、统一文档规范。"""
    if action not in _TEAM_ACTIONS:
        return 400, {"error": "当前阶段不支持该 AI 操作"}
    instruction = str(payload.get("instruction") or "").strip()[:800]
    text_in = str(payload.get("text") or "").strip()
    use_id = str(payload.get("use_attachment_id") or "").strip()

    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        title = str(p.get("title") or "").strip()
        if not title:
            return 400, {"error": "请先在「项目设置」中填写论文题目，再使用 AI 整理团队文档"}
        atts = _attachments_for(data, p["id"], "team")
        terms = [t for t in (data.get("terms") or {}).values() if int(t.get("project_id", 0)) == int(p["id"])]
        current_text = str(_stage_obj(data, p["id"], "team").get("content") or "").strip()
        progress = _project_progress(data, p["id"])
        project = {
            "title": title, "major": str(p.get("major") or ""), "advisor": str(p.get("advisor") or ""),
            "start_date": str(p.get("start_date") or ""), "end_date": str(p.get("end_date") or ""),
            "description": str(p.get("description") or ""), "extra_requirements": str(p.get("extra_requirements") or ""),
        }
        task_text = str(_stage_obj(data, p["id"], "task_book").get("content") or "").strip()
        if not task_text:
            tb_atts = _attachments_for(data, p["id"], "task_book")
            for a in tb_atts:
                t = str(a.get("text_content") or "").strip()
                if t:
                    task_text = t
                    break
        prof, _, _ = _profile_for_stage(data, p, "team")
        stage_labels = (("task_book", "任务书"), ("opening", "开题报告"), ("guidance", "指导记录"),
                        ("translation", "外文译文"), ("initial_check", "初期检查"), ("midterm", "中期检查"))
        present, missing = [], []
        for key, label in stage_labels:
            has, _, _ = _stage_presence(data, p["id"], key)
            (present if has else missing).append(label)
        if progress["summary"]["chapter_count"]:
            present.insert(0, "写作章节 %d 章" % progress["summary"]["chapter_count"])
        else:
            missing.insert(0, "写作章节")
        chosen = next((a for a in atts if str(a.get("id")) == use_id), None) if use_id else None
        if use_id and not chosen:
            return 400, {"error": "指定的附件不存在或不属于团队课题文档阶段"}
        chosen_text = str((chosen or {}).get("text_content") or "").strip()

    def _attach_parse_error():
        return "该附件无法提取文本（可能是扫描件），请粘贴原文或上传可解析的 Word/PDF/TXT 文件"

    notes = ["已读取项目信息：%s" % title]
    minutes_source, minutes_label = "", ""
    input_text, input_label = text_in, ("本次输入" if text_in else "")
    if action == "team_minutes":
        if text_in:
            minutes_source, minutes_label = text_in, "本次粘贴的会议记录"
        elif use_id:
            if not chosen_text:
                return 400, {"error": _attach_parse_error()}
            minutes_source, minutes_label = chosen_text, "附件「%s」" % (chosen.get("filename") or "附件")
        else:
            first_parsed = next((a for a in atts if str(a.get("text_content") or "").strip()), None)
            if first_parsed is not None:
                minutes_source = str(first_parsed.get("text_content") or "").strip()
                minutes_label = "附件「%s」" % (first_parsed.get("filename") or "附件")
            else:
                return 400, {"error": "请先粘贴会议记录原文（或上传会议记录附件），再整理会议纪要"}
        if len(minutes_source) > 20000:
            return 413, {"error": "会议记录过长（约 %d 字符，上限 20000），请精简或分段后再整理" % len(minutes_source)}
        notes.append("已读取%s（%d 字）" % (minutes_label, _word_count(minutes_source)))
    else:
        if not input_text and use_id:
            if not chosen_text:
                return 400, {"error": _attach_parse_error()}
            input_text, input_label = chosen_text, "附件「%s」" % (chosen.get("filename") or "附件")
        if len(input_text) > 20000:
            return 413, {"error": "输入文本过长（约 %d 字符，上限 20000），请精简或分段后重试" % len(input_text)}
        if action == "team_division":
            if input_text:
                notes.append("已读取成员名单/分工输入（%d 字）" % _word_count(input_text))
            elif instruction:
                notes.append("已读取补充要求中的团队信息（%d 字）" % _word_count(instruction))
            else:
                notes.append("未提供真实成员名单，将使用成员A/成员B占位并提示补充")
        elif action == "team_docs":
            if input_text:
                notes.append("已读取共享资料清单（%d 字）" % _word_count(input_text))
            else:
                notes.append("未提供共享资料清单，将依据项目真实阶段与章节整理模板")
        else:
            if input_text:
                notes.append("已读取团队规范补充输入（%d 字）" % _word_count(input_text))
            notes.append("当前论文规范：%s%s" % (
                prof.get("name") or "通用规范",
                "（通用规范，未绑定学校模板）" if prof.get("builtin") else "（已绑定学校模板）"))
    if terms:
        notes.append("已读取项目术语表 %d 条" % len(terms))
    else:
        notes.append("项目术语表为空")
    if current_text:
        notes.append("已读取现有团队文档作为格式/信息参考")

    placeholder_used = action == "team_division" and not (input_text or instruction)
    source_type = "minutes" if action == "team_minutes" else (
        "input" if input_text else ("instruction" if instruction else ("project" if action in ("team_docs", "team_style") else "template")))

    cfg = (load_config().get("agents") or {}).get("paper_writer") or prompt.default_paper_writer_agent()
    base_system, _ = prompt.build_system_prompt(cfg)
    common = [
        "只基于项目资料和用户输入生成，不编造真实人名、学号、联系方式、会议时间、会议结论、文件链接、学校硬性规定或参考文献。",
        "只输出团队课题文档正文，不输出解释、前言、Markdown 代码块或 Markdown 竖线表格。",
    ]
    if action == "team_division":
        rules = [
            "【本次任务】根据用户提供的真实成员名单/分工方向以及项目章节大纲，生成团队分工表与协作说明。",
            "输出四部分并保留标题：一、团队概况；二、成员分工表；三、协作与进度机制；四、待补充信息。",
            "成员分工表使用编号条目列出，每人写明：成员、角色、负责章节或任务、交付物、协作接口。",
            "若用户提供真实姓名，必须原样使用；若未提供真实姓名，只能使用「成员A」「成员B」等占位，并在团队概况和待补充信息中明确提示补充真实姓名；不得编造成员姓名、学号、联系方式或真实分工承诺。",
            "分工参考【服务端写作进度与章节大纲】中的真实章节标题和进度，不要虚构不存在的章节；未创建章节时按项目任务书和常见团队角色给出模板并标注待与导师确认。",
            "协作与进度机制可建议例会、版本记录、交叉检查、文件命名和沟通方式，但不得编造已确定的会议时间或团队约定。",
            "不明确的信息写「待补充」。",
        ]
    elif action == "team_minutes":
        rules = [
            "【本次任务】只整理用户提供的会议记录原文，生成会议纪要。",
            "输出四部分并保留标题：一、会议基本信息；二、议题与结论；三、待办事项；四、待补充信息。",
            "会议基本信息中的主题、时间、地点、参会人员等只能来自原文；原文未提及写「原文未明确」或「待补充」，不得编造。",
            "议题与结论逐条列出原文实际讨论的议题和明确结论，结论必须能在原文中找到依据；不要添加原文未说过的结论、意见或决定。",
            "待办事项逐条写明事项、负责人、截止时间；原文未明确负责人的写「待补充」，原文未明确截止时间的写「待补充」，不要臆测。",
            "现有团队课题文档仅作格式参考，不得把其中的旧内容当作本次会议结论或待办。",
            "不编造人员姓名、日期、数据或文献。",
        ]
    elif action == "team_docs":
        rules = [
            "【本次任务】根据项目真实阶段/章节和用户提供的共享资料清单，整理团队共享文档说明。",
            "输出四部分并保留标题：一、共享资料目录；二、命名与版本规范；三、提交与更新要求；四、待补充信息。",
            "共享资料目录只列项目真实存在的阶段名称、章节标题以及用户提供的资料名称；不得编造文件名、文件夹路径、网址链接、云盘地址或访问权限。",
            "命名与版本规范、提交与更新要求给出可执行建议（例如日期、版本号、责任人、提交周期），但不要声称是学校硬性规定；涉及成员姓名时，用户未提供则使用角色或「待补充」。",
            "不明确的信息写「待补充」。",
        ]
    else:  # team_style
        rules = [
            "【本次任务】结合项目真实章节、项目术语表和当前论文规范，生成团队统一文档规范。",
            "输出五部分并保留标题：一、标题层级规范；二、术语与表达规范；三、引用与参考文献格式；四、图表与公式编号规范；五、团队执行检查清单。",
            "标题层级、图表编号等为团队统一建议；若【当前论文规范】为通用规范未绑定学校模板，必须说明具体以学校/学院最新模板为准；不得编造具体学校硬性规定。",
            "术语与表达规范优先使用【项目术语表】中的指定译法；术语表为空时只给通用建议并提示补充术语，不得编造术语。",
            "引用格式建议可提及通用规范（如 GB/T 7714），但不要编造参考文献条目或具体文献。",
            "团队执行检查清单要具体可执行，覆盖标题、术语、引用、图表公式和版本命名。",
        ]
    system = base_system + "\n" + "\n".join(rules + common)

    ctx = []
    ctx.append("【论文项目】题目：%s；专业：%s；导师：%s；起止时间：%s 至 %s" % (
        project["title"], project["major"] or "未填写", project["advisor"] or "未填写",
        project["start_date"] or "未填写", project["end_date"] or "未填写"))
    if project["description"]:
        ctx.append("【项目说明】" + project["description"][:1200])
    if project["extra_requirements"]:
        ctx.append("【导师/项目补充要求】" + project["extra_requirements"][:800])
    if task_text:
        ctx.append("【任务书（来源：任务书正文或附件）】\n" + task_text[:5000])
    ctx.append("【服务端写作进度与章节大纲（真实统计，必须引用，不得编造）】\n" + _progress_prompt_block(progress))
    ctx.append("【项目已有材料（真实）】已填写：%s；尚未填写：%s" % (
        "、".join(present) if present else "暂无", "、".join(missing) if missing else "无"))
    if current_text:
        note = "（仅作格式/信息参考，不得把其中旧结论当作本次会议结论）" if action == "team_minutes" else "（仅作参考，避免丢失已有信息）"
        ctx.append("【现有团队课题文档%s】\n%s" % (note, current_text[:3000]))
    if terms:
        ctx.append("【项目术语表】" + "；".join(
            "%s→%s" % (t.get("term", ""), t.get("replacement") or t.get("term", "")) for t in terms[:50]))
    if action == "team_style":
        ctx.append("【当前论文规范】%s（%s）" % (
            prof.get("name") or "通用规范",
            "通用规范，未绑定学校模板" if prof.get("builtin") else "已绑定学校模板"))
    if action == "team_minutes":
        ctx.append("【本次会议记录原文（来源：%s，%d 字）】\n%s" % (
            minutes_label, _word_count(minutes_source), minutes_source))
    elif input_text:
        label = input_label or "本次输入"
        ctx.append("【本次输入（来源：%s，%d 字）】\n%s" % (label, _word_count(input_text), input_text))
    if instruction:
        ctx.append("【用户补充要求】" + instruction)
    ctx.append("请根据以上资料生成团队课题文档正文，只输出文档正文。")

    stage_cfg = dict(cfg)
    stage_cfg["max_tokens"] = 5200
    started = time.time()
    content, reasoning, err = _call_model(system, [{"role": "user", "content": "\n\n".join(ctx)}], stage_cfg)
    if err or not content:
        return 502, {"error": (err or "模型返回为空") + "；原文未修改，可重试"}
    result = _normalize_stage_text(content)
    if not result:
        return 502, {"error": "模型返回空内容，原文未修改，可重试"}
    thinking_ms = int((time.time() - started) * 1000)
    checks = _team_result_checks(action, result, input_text, placeholder_used, prof, terms, minutes_source)
    checks["team"] = {
        "action": action, "source_type": source_type,
        "input_words": _word_count(minutes_source if action == "team_minutes" else input_text),
        "placeholder_used": bool(placeholder_used),
        "chapters_count": progress["summary"]["chapter_count"],
    }
    if action == "team_minutes":
        before_words = _word_count(minutes_source)
    else:
        before_words = _word_count(current_text)
    out = {
        "ok": True, "action": action, "stage": "team", "result": result,
        "word_before": before_words, "word_after": _word_count(result),
        "segments": 1, "checks": checks, "context_notes": notes[:12],
        "thinking_ms": thinking_ms, "model_name": _MODEL_NAME,
        "version_action": action,
    }
    thinking = _clean_thinking(reasoning)
    if thinking:
        out["thinking"] = thinking
    return 200, out


def _normalize_stage_text(text):
    s = _squash(text)
    lines = []
    for line in s.splitlines():
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = line.replace("**", "")
        if re.match(r"^\s*\|?[\s:|\-]{3,}\|?\s*$", line):
            continue  # 去掉模型偶发生成的 Markdown 表格分隔行
        lines.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _stage_result_checks(prof, stage, text, only_section=None):
    """按当前阶段生效规范检查生成结果/当前正文，返回 warnings 与结构化统计。"""
    req, sections, default_used = _effective_stage_sections(prof, stage)
    warnings = []
    section_stats = []
    single = only_section is not None
    if single:
        key_or_title = str(only_section or "").strip()
        matched = [s for s in sections if key_or_title and (
            key_or_title in (s.get("title") or "") or (s.get("title") or "") in key_or_title
            or any(k and k in key_or_title for k in (s.get("keywords") or [])))]
        sections = matched[:1]
    found = _extract_sections_text(text, sections) if sections else {}
    for sec in sections:
        key = sec.get("key") or ""
        label = sec.get("title") or key
        sec_text = found.get(key, "")
        present = bool(sec_text.strip())
        wc = _word_count(sec_text) if present else 0
        min_w = int(sec.get("min_words") or 0)
        passed = present and (not min_w or wc >= min_w)
        if not present:
            warnings.append("缺少栏目「%s」" % label)
        elif min_w and wc < min_w:
            warnings.append("「%s」约 %d 字，低于规范要求的 %d 字" % (label, wc, min_w))
        if present and sec.get("require_figure") and not re.search(r"图\s*\d+", sec_text):
            warnings.append("「%s」要求附系统总体结构图，结果未检测到图号，请确认插入并编号" % label)
        section_stats.append({
            "key": key, "title": label, "present": present, "words": wc,
            "min_words": min_w, "require_figure": bool(sec.get("require_figure")),
            "passed": passed,
        })
    ref_stats = None
    is_refs_section = bool(single and sections and ("参考文献" in (sections[0].get("title") or "") or sections[0].get("key") == "references"))
    if stage == "opening" and (not single or is_refs_section):
        refs = _refs_lines(text)
        rmin = int(req.get("refs_min") or 0)
        fmin = int(req.get("refs_foreign_min") or 0)
        foreign = _foreign_refs(refs)
        ref_stats = {"count": len(refs), "foreign": foreign, "min_count": rmin, "foreign_min": fmin}
        if rmin and len(refs) < rmin:
            warnings.append("参考文献约 %d 篇，低于规范要求的 %d 篇；请补充真实文献，不要编造" % (len(refs), rmin))
        if fmin and foreign < fmin:
            warnings.append("外文参考文献约 %d 篇（自动识别），低于要求的 %d 篇；请补充并人工核对" % (foreign, fmin))
    if default_used and stage == "opening" and not req.get("sections"):
        pass  # 通用默认结构只作生成引导，不强制判缺失
    return {"warnings": warnings[:30], "sections": section_stats, "references": ref_stats}


def _stage_ai_prompts(action, stage, brief, mat, task_text, task_source, current_text, payload):
    sections = (brief.get("stage_requirements") or {}).get("sections") or []
    section_titles = [s.get("title") or s.get("key") for s in sections if s.get("title") or s.get("key")]
    instruction = str(payload.get("instruction") or "").strip()[:800]
    section_title = str(payload.get("section_title") or "").strip()[:120]
    system_rules = []
    if action == "task_parse":
        system_rules += [
            "【本次任务】解析任务书，提炼结构化任务要点，不编造任务书未出现的信息。",
            "输出栏目（按顺序、保留栏目名称作为小标题）：" + "；".join(section_titles),
            "每个栏目用简洁条目列出；任务书未提供的信息写「需补充：…」，不得臆造时间节点、成果数量或评分标准。",
            "只输出整理后的任务书结构要点正文，不输出解释、前言或 Markdown 代码块。",
        ]
        user = []
        if task_source:
            user.append("【任务书来源：%s】\n%s" % (task_source, task_text[:12000]))
        if instruction:
            user.append("【用户补充要求】" + instruction)
        user.append("请按要求整理任务书要点。")
    elif action == "task_outline":
        system_rules += [
            "【本次任务】根据任务书/项目信息生成可执行的论文推进要点与阶段清单。",
            "输出栏目（按顺序、保留栏目名称作为小标题）：" + "；".join(section_titles),
            "每条尽量具体可执行；没有明确日期时写「待与导师确认」，不得编造起止日期或学校规定。",
            "只输出任务要点正文，不输出解释、前言或 Markdown 代码块。",
        ]
        user = []
        if task_source:
            user.append("【任务书来源：%s】\n%s" % (task_source, task_text[:10000]))
        elif str(mat.get("project_desc") or "").strip():
            user.append("【项目说明】" + str(mat.get("project_desc"))[:2000])
        if instruction:
            user.append("【用户补充要求】" + instruction)
        user.append("请生成任务要点与推进步骤。")
    elif action == "opening_generate":
        rules = [
            "【本次任务】根据项目信息、任务书和用户补充要求生成开题报告初稿，按当前规范组织栏目。",
            "必须按以下栏目及顺序组织，并保留栏目标题：",
        ]
        for i, s in enumerate(sections, 1):
            extra = []
            if int(s.get("min_words") or 0):
                extra.append("不少于 %d 字" % int(s.get("min_words") or 0))
            if s.get("require_figure"):
                extra.append("需给出系统总体结构图文字说明并标注图号，如「图1 系统总体结构图（请用实际图形替换）」")
            rules.append("%d. %s%s" % (i, s.get("title") or s.get("key"), ("（" + "；".join(extra) + "）") if extra else ""))
        rules += [
            "只使用项目信息、任务书、已填指导记录、术语表和用户补充要求中的事实；缺失信息明确写「需补充」，不得编造实验数据、进度日期或学校规定。",
            "参考文献栏目只能整理输入资料中已出现的文献条目；如果输入没有提供文献，写「[待补充] 当前未提供可引用文献，请补充真实文献」并提示规范要求，严禁虚构文献、作者、期刊、DOI。",
            "只输出开题报告正文，不输出解释、前言或 Markdown 代码块。",
        ]
        system_rules += rules
        user = []
        user.append("【任务书来源：%s】\n%s" % (task_source or "未提供", (task_text or "未提供")[:10000]))
        if current_text:
            user.append("【现有开题正文（仅作参考，可在此基础上完善）】\n" + current_text[:6000])
        if instruction:
            user.append("【用户补充要求】" + instruction)
        user.append("请生成符合当前规范的开题报告初稿。")
    elif action == "opening_section":
        matched = next((s for s in sections if section_title and (section_title in (s.get("title") or "") or any(k in section_title for k in (s.get("keywords") or [])))), None)
        rules = [
            "【本次任务】只生成/补全开题报告的指定章节「%s」，不要生成其他章节。" % (section_title or "指定章节"),
            "输出该节标题和正文，标题保留「%s」。" % (section_title or "章节标题"),
        ]
        if matched:
            if int(matched.get("min_words") or 0):
                rules.append("本节不少于 %d 字。" % int(matched.get("min_words") or 0))
            if matched.get("require_figure"):
                rules.append("本节需要系统总体结构图文字说明，并标注图号，如「图1 系统总体结构图（请用实际图形替换）」。")
        rules += [
            "只使用已有项目信息、任务书、开题正文和用户补充要求，不编造数据、文献或日期；缺失处写「需补充」。",
            "只输出这一节的正文，不输出解释或 Markdown 代码块。",
        ]
        system_rules += rules
        user = []
        if task_text:
            user.append("【任务书来源：%s】\n%s" % (task_source or "任务书", task_text[:8000]))
        if current_text:
            user.append("【现有开题正文】\n" + current_text[:8000])
        if instruction:
            user.append("【用户补充要求】" + instruction)
        user.append("请只补全章节「%s」。" % (section_title or "指定章节"))
    elif action == "opening_diagnose":
        system_rules += [
            "【本次任务】对现有开题报告做诊断，对照任务书和当前规范，不直接重写全文。",
            "输出四部分并保留标题：一、完整性检查；二、与任务书一致性检查；三、逻辑与表述问题清单；四、修改建议（按优先级）。",
            "完整性检查逐项说明模板栏目是否具备、字数是否不足；一致性问题对照题目、目标、交付物、时间安排；问题清单尽量引用原文片段。",
            "只基于提供的真实内容，不编造文献、数据或学校要求；建议要具体可执行。",
            "各栏目字数、参考文献数量和外文数量必须以【服务端规范核对】给出的实际值为准，不要自行估算字数。",
            "只输出诊断正文，不输出解释或 Markdown 代码块。",
        ]
        user = []
        user.append("【任务书来源：%s】\n%s" % (task_source or "未提供", (task_text or "未提供")[:8000]))
        user.append("【现有开题报告全文】\n" + (current_text or "")[:12000])
        if instruction:
            user.append("【用户补充要求】" + instruction)
        user.append("请诊断以上开题报告。")
    elif action == "guidance_organize":
        system_rules += [
            "【本次任务】把零散的指导记录整理成结构化指导纪要，不虚构指导意见、日期或导师姓名。",
            "输出四部分并保留标题：一、指导纪要；二、问题清单；三、修改待办；四、下次指导建议。",
            "指导纪要按主题归纳核心意见；问题清单列出当前材料或论文存在的具体问题；修改待办写明可执行的修改动作与对应位置或材料；下次指导建议给出可向导师确认的问题和准备材料。",
            "只基于提供的指导记录原文和项目资料，原文未提及的内容写「原文未明确」或「需补充」，不得编造。",
            "只输出整理后的正文，不输出解释、前言或 Markdown 代码块。",
        ]
        user = []
        if instruction:
            user.append("【用户补充要求】" + instruction)
        user.append("请按要求整理以上指导记录。")
    elif action == "initial_check_generate":
        system_rules += [
            "【本次任务】根据项目真实资料生成初期检查报告初稿，不虚构任何材料、进度或完成情况。",
            "输出五部分并保留标题：一、检查概况；二、已完成材料；三、缺失/风险项；四、改进建议；五、下一步计划。",
            "检查概况必须引用【服务端写作进度】中的真实章节数、总字数与状态；若尚未创建章节，明确写「尚未创建章节」。",
            "已完成材料只能列出输入中确实存在正文或附件的阶段；缺失的写「尚未填写/尚未上传」，不要替用户编造材料。",
            "缺失/风险项关注上游材料缺失、开题与任务书不一致、写作章节未创建或字数不足等，但必须基于已提供内容；未提供的内容写需核对。",
            "改进建议和下一步计划要具体可执行，不编造日期、学校规定或文献。",
            "只输出报告正文，不输出解释、前言或 Markdown 代码块。",
        ]
        user = []
        if instruction:
            user.append("【用户补充要求】" + instruction)
        user.append("请基于提供的项目资料和真实写作进度，生成初期检查报告初稿。")
    else:  # midterm_generate
        system_rules += [
            "【本次任务】汇总项目进度、阶段材料和写作时间线，生成中期检查报告初稿，不虚构已完成工作。",
            "输出五部分并保留标题：一、当前进度；二、已完成成果；三、存在问题；四、剩余工作与时间安排；五、导师建议回应。",
            "当前进度必须引用【服务端写作进度】中的真实章节数、总字数、状态和写作时间线；若尚未创建章节，明确写「尚未创建章节」；若写作时间线为空，说明暂无写作记录，不得编造。",
            "已完成成果只能列出输入中确实存在的阶段材料、章节或工作记录；存在问题基于真实缺失和不足。",
            "剩余工作与时间安排结合项目起止日期和现有阶段缺口，日期或节点不明确写「待与导师确认」，不得编造。",
            "导师建议回应必须对照【指导记录】逐条回应；若尚未填写指导记录，明确说明暂无导师意见可回应，不得虚构导师意见。",
            "只输出报告正文，不输出解释、前言或 Markdown 代码块。",
        ]
        user = []
        if instruction:
            user.append("【用户补充要求】" + instruction)
        user.append("请汇总提供的项目材料与真实进度，生成中期检查报告初稿。")
    return "\n".join(system_rules), user


def ai_stage(user, payload):
    stage = str(payload.get("stage") or "").strip()
    action = str(payload.get("action") or "").strip()
    if stage not in _STAGE_AI_STAGES:
        return 400, {"error": "当前阶段暂不支持阶段 AI"}
    if action not in _STAGE_AI_ACTIONS.get(stage, ()):
        return 400, {"error": "当前阶段不支持该 AI 操作"}
    if stage == "translation":
        return _ai_translation(user, payload, action)
    if stage == "team":
        return _ai_team(user, payload, action)

    is_basic = stage in ("task_book", "opening")
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        title = str(p.get("title") or "").strip()
        if not title:
            return 400, {"error": "请先在「项目设置」中填写论文题目，再使用 AI 生成"}
        brief = _stage_template_brief(data, p, stage) if is_basic else None
        prof, _, _ = _profile_for_stage(data, p, stage)
        terms = [t for t in (data.get("terms") or {}).values() if int(t.get("project_id", 0)) == int(p["id"])]
        tb_payload = payload if is_basic else {}
        task_text, task_source, task_notes, task_errors = _stage_task_material(data, p, tb_payload)
        if task_errors:
            return 400, {"error": task_errors[0]}
        cur_stage = _stage_material(data, p, stage, payload)
        if cur_stage["errors"]:
            return 400, {"error": cur_stage["errors"][0]}
        current_text = cur_stage["content"]
        opening_text = str(_stage_obj(data, p["id"], "opening").get("content") or "").strip()
        guidance_text = str(_stage_obj(data, p["id"], "guidance").get("content") or "").strip()
        initial_text = str(_stage_obj(data, p["id"], "initial_check").get("content") or "").strip()
        project = {
            "title": title, "major": str(p.get("major") or ""), "advisor": str(p.get("advisor") or ""),
            "start_date": str(p.get("start_date") or ""), "end_date": str(p.get("end_date") or ""),
            "description": str(p.get("description") or ""), "extra_requirements": str(p.get("extra_requirements") or ""),
        }
        progress = _project_progress(data, p["id"]) if stage in ("guidance", "initial_check", "midterm") else None
        temp_content = str(payload.get("content") or "").strip()
        guidance_source = ""
        guidance_source_label = ""
        if action == "guidance_organize":
            if temp_content:
                guidance_source = temp_content
                guidance_source_label = "本次粘贴的指导记录"
            elif cur_stage["att_text"]:
                guidance_source = cur_stage["att_text"]
                guidance_source_label = "指导记录附件「%s」" % ((cur_stage.get("attachment") or {}).get("filename") or "附件")
            elif current_text:
                guidance_source = current_text
                guidance_source_label = "指导记录当前正文"

    instruction = str(payload.get("instruction") or "").strip()[:800]
    section_title = str(payload.get("section_title") or "").strip()[:120]
    notes = []
    if is_basic:
        notes = list(task_notes)
        notes.insert(0, "当前生效规范：%s%s" % (
            brief.get("name") or "通用规范",
            ("（%s %s）" % (brief.get("school") or "", brief.get("template_year") or "")).strip() if (brief.get("school") or brief.get("template_year")) else ("（通用规范，未套用学校格式）" if brief.get("builtin") else "")))
    notes.append("已读取项目信息：%s" % title)

    if action == "task_parse":
        if not task_text:
            return 400, {"error": "请先上传任务书附件或粘贴任务书正文，再执行 AI 解析"}
    elif action == "task_outline":
        if not task_text and not project["description"] and not instruction:
            return 400, {"error": "请先填写任务书正文、项目说明或补充要求，再生成任务要点"}
    elif action == "opening_generate":
        if not task_text:
            return 400, {"error": "请先在「任务书」阶段填写或上传任务书，再生成开题报告初稿"}
        if current_text:
            notes.append("已将现有开题正文作为参考")
    elif action == "opening_section":
        if not section_title:
            return 400, {"error": "请填写要补全的章节标题"}
        if not task_text and not current_text and not instruction:
            return 400, {"error": "缺少可参考资料：请先填写任务书/开题正文，或输入补充要求"}
    elif action == "opening_diagnose":
        if not current_text:
            return 400, {"error": "开题报告当前为空，请先填写或生成初稿后再诊断"}
    elif action == "guidance_organize":
        if not guidance_source:
            return 400, {"error": "请先粘贴指导记录、上传附件或填写指导记录正文，再整理"}
        notes.append("已读取%s（%d 字）" % (guidance_source_label, _word_count(guidance_source)))
    elif action == "initial_check_generate":
        if not (task_text or opening_text or guidance_text or project["description"] or
                (progress and progress["summary"]["chapter_count"]) or instruction):
            return 400, {"error": "项目暂无任务书、开题、指导记录或写作内容，请先补充至少一项材料，再生成初期检查报告"}
    else:  # midterm_generate
        if not (task_text or opening_text or guidance_text or initial_text or project["description"] or
                (progress and progress["summary"]["chapter_count"]) or instruction):
            return 400, {"error": "项目暂无可汇总的材料，请先补充任务书、开题、指导记录或写作内容，再生成中期检查报告"}

    if guidance_text and action in ("opening_generate", "opening_section"):
        notes.append("已读取指导记录作为参考")

    if stage in ("initial_check", "midterm"):
        if task_text:
            notes.append("已读取任务书：%s" % (task_source or "任务书"))
        else:
            notes.append("尚未填写任务书，已跳过该部分上下文")
        if opening_text:
            notes.append("已读取开题报告（%d 字）" % _word_count(opening_text))
        else:
            notes.append("尚未填写开题报告，已跳过该部分上下文")
        if guidance_text:
            notes.append("已读取指导记录（%d 字）" % _word_count(guidance_text))
        else:
            notes.append("尚未填写指导记录，已跳过该部分上下文")
        if stage == "midterm":
            if initial_text:
                notes.append("已读取初期检查（%d 字）" % _word_count(initial_text))
            else:
                notes.append("尚未填写初期检查，已跳过该部分上下文")
        notes.append(_progress_notes(progress))

    ctx_lines = []
    ctx_lines.append("【论文项目】题目：%s；专业：%s；导师：%s；起止时间：%s 至 %s" % (
        project["title"], project["major"] or "未填写", project["advisor"] or "未填写",
        project["start_date"] or "未填写", project["end_date"] or "未填写"))
    if project["description"]:
        ctx_lines.append("【项目说明】" + project["description"][:1200])
    if project["extra_requirements"]:
        ctx_lines.append("【导师/项目补充要求】" + project["extra_requirements"][:800])
    if is_basic:
        ctx_lines.append("【当前规范】\n" + "\n".join(_stage_template_prompt_lines(brief, stage)))

    if action == "guidance_organize":
        ctx_lines.append("【本次指导记录原文（来源：%s，%d 字）】\n%s" % (
            guidance_source_label, _word_count(guidance_source), guidance_source[:10000]))
        if current_text and current_text != guidance_source:
            ctx_lines.append("【现有指导记录文档（仅作参考，避免丢失已整理信息）】\n" + current_text[:3000])
        ctx_lines.append("【项目材料与写作进度概况】\n" + _progress_prompt_block(progress))
    elif stage in ("initial_check", "midterm"):
        ctx_lines.append("【服务端当前日期】" + datetime.date.today().isoformat())
        ctx_lines.append("【服务端写作进度（真实统计，报告中必须引用，不得编造）】\n" + _progress_prompt_block(progress))
        log_labels = {"save": "保存", "create": "新建章节", "delete": "删除章节", "rewrite": "AI改写", "ai": "AI改写", "restore": "恢复版本"}
        log_lines = []
        for l in progress["recent_logs"]:
            log_lines.append("%s · %s · %s · %+d 字 · 当前共 %d 字" % (
                l["created_at"] or "时间未知", l["chapter_title"] or "未命名章节",
                log_labels.get(l["action"], l["action"] or "保存"), l["delta_words"], l["word_count"]))
        ctx_lines.append("【写作时间线（最近 %d 条）】\n%s" % (
            len(log_lines), "\n".join(log_lines) if log_lines else "暂无写作记录（尚未保存过章节内容或新建章节）"))

    if task_text:
        ctx_lines.append("【任务书来源：%s】\n%s" % (task_source or "任务书", task_text[:(10000 if is_basic else 6000)]))
    if stage == "opening" and opening_text and action in ("opening_section", "opening_diagnose", "opening_generate"):
        ctx_lines.append("【现有开题报告】\n" + opening_text[:10000])
    if stage in ("initial_check", "midterm") and opening_text:
        ctx_lines.append("【开题报告】\n" + opening_text[:6000])
    if guidance_text and action in ("opening_generate", "opening_section"):
        ctx_lines.append("【指导记录】\n" + guidance_text[:3000])
    if stage in ("initial_check", "midterm") and guidance_text:
        ctx_lines.append("【指导记录（含导师意见与修改待办）】\n" + guidance_text[:2500])
    if stage == "midterm" and initial_text:
        ctx_lines.append("【初期检查报告】\n" + initial_text[:3000])
    if action == "initial_check_generate" and current_text:
        ctx_lines.append("【现有初期检查报告（仅作参考，可在此基础上完善）】\n" + current_text[:3000])
    if action == "midterm_generate" and current_text:
        ctx_lines.append("【现有中期检查报告（仅作参考，可在此基础上完善）】\n" + current_text[:3000])
    if terms:
        ctx_lines.append("【项目术语表】" + "；".join(
            "%s→%s" % (t.get("term", ""), t.get("replacement") or t.get("term", "")) for t in terms[:40]))
        if is_basic:
            notes.append("已读取术语表 %d 条" % len(terms))

    pre_checks = None
    if action == "opening_diagnose":
        pre_checks = _stage_result_checks(prof, "opening", opening_text)
        stat_parts = []
        for s in (pre_checks.get("sections") or []):
            stat_parts.append("%s：%s，实际 %d 字%s" % (
                s.get("title"), "已检测到" if s.get("present") else "未检测到", int(s.get("words") or 0),
                ("，要求不少于 %d 字" % int(s.get("min_words") or 0)) if int(s.get("min_words") or 0) else ""))
        rs = pre_checks.get("references") or {}
        if rs:
            stat_parts.append("参考文献实际 %d 篇（要求不少于 %d 篇），外文约 %d 篇（要求不少于 %d 篇）" % (
                int(rs.get("count") or 0), int(rs.get("min_count") or 0),
                int(rs.get("foreign") or 0), int(rs.get("foreign_min") or 0)))
        if stat_parts:
            ctx_lines.append("【服务端规范核对（真实统计，诊断时请直接引用，不要自行估算）】\n" + "\n".join(stat_parts))

    mat = {"project_desc": project["description"]}
    prompt_current = opening_text if stage == "opening" else (guidance_source if action == "guidance_organize" else current_text)
    system_extra, user_lines = _stage_ai_prompts(action, stage, brief or {}, mat, task_text, task_source, prompt_current, payload)
    cfg = (load_config().get("agents") or {}).get("paper_writer") or prompt.default_paper_writer_agent()
    base_system, _ = prompt.build_system_prompt(cfg)
    system = base_system + "\n" + system_extra
    user_msg = "\n\n".join(ctx_lines + [""] + user_lines)
    stage_cfg = dict(cfg)
    if action in ("opening_generate", "initial_check_generate", "midterm_generate"):
        stage_cfg["max_tokens"] = 6000
    elif action == "guidance_organize":
        stage_cfg["max_tokens"] = 4500
    else:
        stage_cfg["max_tokens"] = 3600
    started = time.time()
    content, reasoning, err = _call_model(system, [{"role": "user", "content": user_msg}], stage_cfg)
    if err or not content:
        return 502, {"error": err or "模型返回为空，请稍后重试"}
    result = _normalize_stage_text(content)
    if not result:
        return 502, {"error": "模型返回空内容，请重试"}
    thinking_ms = int((time.time() - started) * 1000)

    # 结果检查（诊断动作检查现有开题正文，不检查诊断文本本身）
    check_prof = prof
    if action == "opening_diagnose":
        checks = pre_checks or _stage_result_checks(check_prof, "opening", opening_text)
    elif action == "opening_section":
        checks = _stage_result_checks(check_prof, stage, result, only_section=section_title)
    else:
        checks = _stage_result_checks(check_prof, stage, result)
    # task_book 阶段检查模板栏目（默认栏目仅用于生成引导，缺失给出提示）
    if stage == "task_book":
        warnings = checks["warnings"]
        if brief.get("builtin") and not task_text:
            warnings.append("未提供任务书正文/附件，任务要点仅依据项目信息生成，时间节点需自行补充")
        checks["warnings"] = warnings[:30]
    if action == "opening_diagnose":
        checks["warnings"] = (checks["warnings"] or []) + ["以上为 AI 诊断建议，请结合原文与导师意见人工核对"]
    if stage in ("initial_check", "midterm"):
        checks["progress"] = progress["summary"]
        if not progress["summary"]["chapter_count"]:
            checks["warnings"] = (checks.get("warnings") or []) + ["当前尚未创建写作章节，报告中应按 0 章 0 字说明，不得编造进度"]
    if brief:
        checks["template"] = brief
    if action == "guidance_organize":
        before_words = _word_count(guidance_source)
    elif stage == "opening":
        before_words = _word_count(opening_text)
    else:
        before_words = _word_count(current_text)
    out = {
        "ok": True, "action": action, "stage": stage, "result": result,
        "word_before": before_words,
        "word_after": _word_count(result), "segments": 1,
        "checks": checks, "context_notes": notes[:12],
        "thinking_ms": thinking_ms, "model_name": _MODEL_NAME,
    }
    thinking = _clean_thinking(reasoning)
    if thinking:
        out["thinking"] = thinking
    return 200, out


# ---------- 综合检查与成稿格式检查 ----------

def _has_cjk(s):
    return bool(re.search(r"[\u4e00-\u9fff]", s or ""))


def _refs_lines(text):
    out = []
    for line in str(text or "").splitlines():
        t = line.strip()
        if re.match(r"^\[\d+\]", t):
            out.append(t)
    return out


def _foreign_refs(refs):
    n = 0
    for r in refs:
        body = re.sub(r"^\[\d+\]\s*", "", r)
        cjk = len(re.findall(r"[\u4e00-\u9fff]", body))
        ascii_letters = len(re.findall(r"[A-Za-z]", body))
        if ascii_letters >= 8 and cjk <= max(2, len(body) // 10):
            n += 1
    return n


def _keywords_count(text):
    m = re.search(r"(?:关键词|关键字)\s*[：:]\s*([^\n]{1,160})", text or "")
    if not m:
        return 0
    return len([x for x in re.split(r"[;；,，、\s]+", m.group(1)) if x.strip()])


def _find_part(text, part):
    hay = str(text or "")
    for kw in (part.get("keywords") or [part.get("label") or ""]):
        if kw.lower() in hay.lower() or kw.replace(" ", "") in hay.replace(" ", ""):
            return True
    return False


def _extract_sections_text(text, sections, next_title=None):
    """按栏目标题切分阶段文档文本，返回 {key: content}。"""
    s = str(text or "")
    hits = []
    for sec in sections:
        pos = -1
        for kw in sec.get("keywords") or [sec.get("title")]:
            idx = s.find(kw)
            if idx >= 0:
                pos = idx
                break
        if pos >= 0:
            hits.append((pos, sec))
    hits.sort(key=lambda x: x[0])
    out = {}
    for i, (pos, sec) in enumerate(hits):
        end = hits[i + 1][0] if i + 1 < len(hits) else len(s)
        out[sec["key"]] = s[pos:end]
    return out


def _issue(issues, level, category, stage, chapter_id, message, current, expected, rule_source, status, suggestion):
    issues.append({
        "id": "i%d" % (len(issues) + 1), "level": level, "category": category,
        "stage": stage or "", "chapter_id": int(chapter_id or 0),
        "message": message, "current": str(current if current is not None else ""),
        "expected": str(expected if expected is not None else ""),
        "rule_source": str(rule_source or ""), "status": status or "warning",
        "suggestion": str(suggestion or ""),
    })


def _analyze_project(data, p, user, payload=None):
    payload = payload or {}
    prof, main_t, _ = _profile_for_stage(data, p, "thesis")
    issues = []
    src_default = prof.get("rule_source") or "通用规范"
    src_fallback = prof.get("rule_source_fallback") or "通用规范"

    def src_for(*paths):
        return _ref_source(prof, paths)

    # 汇总各阶段内容
    stage_text = {}
    for key, label in _STAGES:
        st = _stage_obj(data, p["id"], key)
        stage_text[key] = str(st.get("content") or "")
    chapters = _chapters_for(data, p["id"])
    chapter_text = "\n\n".join(
        ("%s\n%s" % (c.get("title", ""), c.get("content", ""))) for c in chapters if str(c.get("content") or "").strip())
    combined = "\n\n".join([v for v in stage_text.values() if v.strip()] + ([chapter_text] if chapter_text else []))
    writing_text = chapter_text or stage_text.get("writing", "")
    total_words = sum(int(c.get("word_count") or 0) for c in chapters)
    if not chapters:
        total_words = _word_count(writing_text)

    # 1. 阶段材料完整性
    completed_stages, started_stages = 0, 0
    for key, label in _STAGES:
        st = _stage_obj(data, p["id"], key)
        atts = _attachments_for(data, p["id"], key)
        content = stage_text.get(key, "")
        if key == "writing":
            content = writing_text
        has = bool(str(content).strip()) or bool(atts) or bool(st.get("completed"))
        if has:
            started_stages += 1
        if st.get("completed"):
            completed_stages += 1
        if not str(content).strip() and not atts and not st.get("completed"):
            core = key in ("task_book", "opening", "writing")
            _issue(issues, "warning" if core else "info", "material", key, 0,
                   "%s尚未填写或上传材料" % label, "无内容", "有正文或附件",
                   src_for(), "warning",
                   "在「%s」阶段补充文档或上传模板材料。" % label)
        elif st.get("completed") and not str(content).strip() and not atts:
            _issue(issues, "warning", "material", key, 0,
                   "%s已标记完成，但没有内容或附件" % label, "标记完成/无内容", "有实际材料",
                   src_for(), "warning", "补充材料或取消完成标记。")

    # 2. 论文必需部分（按当前生效规范）
    required_parts = prof.get("required_parts") or []
    for part in required_parts:
        if not _find_part(combined, part):
            _issue(issues, "warning", "required_part", "writing" if not stage_text.get("opening") else "", 0,
                   "缺少「%s」相关部分" % part.get("label"),
                   "未检测到", "包含" + part.get("label"),
                   src_for(["required_parts"]) if prof.get("_profile", {}).get("required_parts") else src_fallback,
                   "fail", "在论文或对应阶段补充「%s」；若已写在附件中，请在正文或检查 Word 成稿中核对。" % part.get("label"))

    # 3. 章节完整性
    if chapters:
        for c in chapters:
            text = str(c.get("content") or "").strip()
            if not text:
                _issue(issues, "error", "chapter", "writing", c["id"],
                       "章节「%s」正文为空" % c.get("title", "未命名章节"),
                       "0 字", "有正文", src_default, "fail", "补充该章节正文，或删除不需要的章节。")
            elif int(c.get("target_words") or 0) > 0 and int(c.get("word_count") or 0) < int(c["target_words"]) * 0.6:
                _issue(issues, "warning", "chapter", "writing", c["id"],
                       "章节「%s」字数明显低于目标" % c.get("title", "未命名章节"),
                       "%d 字" % int(c.get("word_count") or 0), "目标约 %d 字" % int(c["target_words"]),
                       "导师/项目目标" if c.get("target_words") else src_default, "warning",
                       "继续补充论证或调整目标字数。")
    elif not writing_text.strip():
        _issue(issues, "warning", "chapter", "writing", 0,
               "写作记录还没有章节", "0 章", "至少 1 章正文", src_default, "warning",
               "在「写作记录」中创建章节并填写正文。")

    # 4. 关键词与参考文献
    kw_min = int((prof.get("keywords") or {}).get("min") or 0)
    kw_max = int((prof.get("keywords") or {}).get("max") or 0)
    kw_count = _keywords_count(combined)
    if kw_count and (kw_min or kw_max):
        if (kw_min and kw_count < kw_min) or (kw_max and kw_count > kw_max):
            _issue(issues, "warning", "keywords", "writing", 0,
                   "中文关键词数量不符合规范",
                   "%d 个" % kw_count, "%d～%d 个" % (kw_min or 0, kw_max or 999),
                   src_for(["keywords"]), "fail",
                   "按规范调整关键词数量；常见为 3～5 个。")
    refs_text = writing_text if writing_text.strip() else ""
    refs_all = _refs_lines(refs_text)
    ref_cfg = prof.get("references") or {}
    refs_min = int(ref_cfg.get("min_count") or 0)
    foreign_min = int(ref_cfg.get("foreign_min") or 0)
    ref_src = ref_cfg.get("_source") or src_for(["references"])
    if refs_all and refs_min and len(refs_all) < refs_min:
        _issue(issues, "warning", "references", "writing", 0,
               "参考文献数量不足", "%d 篇" % len(refs_all), "不少于 %d 篇" % refs_min,
               ref_src, "fail", "补充真实参考文献，不能编造或凑数。")
    if refs_all and foreign_min:
        fc = _foreign_refs(refs_all)
        if fc < foreign_min:
            _issue(issues, "warning", "references", "writing", 0,
                   "外文参考文献数量可能不足", "%d 篇（自动识别，建议人工核对）" % fc,
                   "不少于 %d 篇" % foreign_min, ref_src, "warning",
                   "补充外文文献并核对语种与格式。")

    # 5. 引用标记与参考文献对应
    body_only = "\n".join(line for line in str(refs_text).splitlines() if not re.match(r"^\s*\[\d+\]", line))
    cited = set()
    for m in re.finditer(r"\[(\d+)(?:\s*[-,–]\s*(\d+))?\]", body_only):
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        for n in range(a, min(b, a + 60) + 1):
            cited.add(n)
    defined = set()
    for r in refs_all:
        m = re.match(r"^\[(\d+)\]", r)
        if m:
            defined.add(int(m.group(1)))
    if cited and defined:
        missing = sorted(cited - defined)
        if missing:
            _issue(issues, "warning", "citation", "writing", 0,
                   "正文引用编号在参考文献列表中缺失",
                   "引用 " + "、".join("[%d]" % n for n in missing[:10]),
                   "引用与文末参考文献一一对应", src_default, "fail",
                   "核对正文引用与参考文献编号，补充或修正对应条目。")

    # 6. 开题报告/任务书栏目与字数（优先使用阶段绑定模板）
    for stage_key, stage_label in (("opening", "开题报告"), ("task_book", "任务书")):
        sp, _, _ = _profile_for_stage(data, p, stage_key)
        req = (sp.get("stage_requirements") or {}).get(stage_key) or {}
        sections = req.get("sections") or []
        text = stage_text.get(stage_key, "")
        if not sections or not text.strip():
            continue

        def s_src(*paths, _sp=sp):
            return _ref_source(_sp, paths)
        found = _extract_sections_text(text, sections)
        for sec in sections:
            label = sec.get("title") or sec.get("key")
            if sec.get("key") not in found:
                _issue(issues, "error", "stage_section", stage_key, 0,
                       "%s缺少「%s」栏目" % (stage_label, label), "未检测到", "包含该栏目",
                       s_src(["stage_requirements", stage_key, "sections"]), "fail",
                       "按模板补充「%s」栏目内容。" % label)
                continue
            sec_text = found[sec["key"]]
            wc = _word_count(sec_text)
            min_w = int(sec.get("min_words") or 0)
            if min_w and wc < min_w:
                _issue(issues, "warning", "stage_word_count", stage_key, 0,
                       "%s「%s」字数不足" % (stage_label, label),
                       "%d 字" % wc, "不少于 %d 字" % min_w,
                       s_src(["stage_requirements", stage_key, "sections"]), "fail",
                       "继续补充该栏目论证内容，不要用无关内容灌水。")
            if sec.get("require_figure") and not re.search(r"图\s*\d+", sec_text):
                _issue(issues, "warning", "stage_figure", stage_key, 0,
                       "%s「%s」要求附系统总体结构图" % (stage_label, label),
                       "正文未检测到图号", "包含系统总体结构图与图题",
                       s_src(["stage_requirements", stage_key, "sections"]), "unknown",
                       "确认已插入系统结构图并按要求编号；上传/导出 Word 后可进一步核对。")
        if stage_key == "opening":
            o_refs = _refs_lines(text)
            o_min = int(req.get("refs_min") or 0)
            o_foreign = int(req.get("refs_foreign_min") or 0)
            if o_min and len(o_refs) < o_min:
                _issue(issues, "warning", "references", "opening", 0,
                       "开题报告参考文献数量不足", "%d 篇" % len(o_refs), "不少于 %d 篇" % o_min,
                       s_src(["stage_requirements", "opening", "refs_min"]), "fail",
                       "补充真实参考文献并保持与论文引用格式一致。")
            if o_foreign and _foreign_refs(o_refs) < o_foreign:
                _issue(issues, "warning", "references", "opening", 0,
                       "开题报告外文文献数量可能不足",
                       "%d 篇（自动识别）" % _foreign_refs(o_refs), "不少于 %d 篇" % o_foreign,
                       s_src(["stage_requirements", "opening", "refs_foreign_min"]), "warning",
                       "补充外文文献并人工核对。")

    # 7. 论文总字数/页码与导师补充要求
    thesis_req = (prof.get("stage_requirements") or {}).get("thesis") or {}
    min_words = int(thesis_req.get("min_words") or 0)
    extra = str(prof.get("_extra_requirements") or "").strip()
    extra_src = "导师/项目补充" if extra else src_for("stage_requirements", "thesis", "min_words")
    if min_words and total_words < min_words:
        _issue(issues, "warning", "thesis_length", "writing", 0,
               "论文总字数低于要求", "%d 字" % total_words, "不少于 %d 字" % min_words,
               extra_src, "fail", "继续补充各章节内容，优先补论证与实验分析。")
    if int(thesis_req.get("min_pages") or 0):
        _issue(issues, "info", "thesis_pages", "writing", 0,
               "页码要求无法只凭文本判断",
               "未测量", "不少于 %d 页" % int(thesis_req["min_pages"]),
               extra_src, "unknown", "导出 Word 后检查页数，或上传成稿做格式检查。")
    if extra:
        _issue(issues, "info", "extra_requirement", "", 0,
               "项目补充要求已生效", extra, "按补充要求执行", "导师/项目补充", "warning",
               "生成和检查时会按补充要求提示，请人工最终核对。")

    # 8. Word 成稿格式检查（可选：上传 .docx）
    doc_format = None
    raw = None
    fname = str(payload.get("filename") or "成稿.docx")
    if payload.get("file_data"):
        try:
            raw = base64.b64decode(payload.get("file_data"), validate=True)
        except Exception:
            _issue(issues, "error", "word_format", "", 0, "上传的 Word 成稿内容格式不正确",
                   "无法解码", "有效 .docx 文件", src_default, "fail", "重新选择 .docx 文件上传。")
            raw = None
    elif payload.get("attachment_id"):
        att = (data.get("attachments") or {}).get(str(payload.get("attachment_id")))
        if att and int(att.get("project_id", 0)) == int(p["id"]):
            fp = FILES_DIR / str(att.get("rel_path") or "")
            if fp.exists() and str(att.get("filename", "")).lower().endswith(".docx"):
                raw = fp.read_bytes()
                fname = att.get("filename", fname)
    if raw:
        if len(raw) > _MAX_ATTACH:
            _issue(issues, "error", "word_format", "", 0, "Word 成稿超过 10MB，未做格式检查",
                   "过大的文件", "10MB 以内", src_default, "unknown", "压缩图片后重新上传检查。")
        elif not fname.lower().endswith(".docx"):
            _issue(issues, "error", "word_format", "", 0, "成稿格式检查仅支持 Word(.docx)",
                   Path(fname).suffix or "未知", ".docx", src_default, "unknown", "将成稿另存为 .docx 后重试。")
        else:
            try:
                doc_format = paper_template.inspect_docx_format(raw, fname)
                _compare_docx_format(issues, prof, doc_format, src_for)
            except Exception as e:
                _issue(issues, "error", "word_format", "", 0, "Word 成稿解析失败",
                       str(e)[:120], "可正常解析的 .docx", src_default, "unknown",
                       "检查文件是否损坏或重新导出后再试。")

    errors = [x for x in issues if x["level"] == "error"]
    warnings = [x for x in issues if x["level"] == "warning"]
    infos = [x for x in issues if x["level"] == "info"]
    score = max(0, 100 - len(errors) * 12 - len(warnings) * 4 - len(infos) * 1)
    if not chapters and not writing_text.strip():
        score = min(score, 60)
    out = {
        "ok": True,
        "project": {"id": p["id"], "title": p.get("title", "")},
        "template": {
            "id": prof.get("id", 0), "name": prof.get("name", "通用规范"),
            "source_type": prof.get("source_type", "general"),
            "school": prof.get("school", ""), "template_year": prof.get("template_year", ""),
            "doc_type": prof.get("doc_type", ""), "builtin": bool(prof.get("builtin")),
            "source_file": prof.get("source_file", ""),
            "unparsed_fields": prof.get("unparsed_fields") or [],
            "stage_templates": {
                sk: {
                    "id": int((_template_for_slot(data, p, sk) or {}).get("id") or 0),
                    "name": (_template_for_slot(data, p, sk) or {}).get("name") or "跟随主规范 / 通用规范",
                }
                for sk in ("opening", "task_book")
            },
        },
        "summary": {
            "score": score, "stages_completed": completed_stages, "stages_started": started_stages,
            "stages_total": len(_STAGES), "chapters": len(chapters), "total_words": total_words,
            "error_count": len(errors), "warning_count": len(warnings), "info_count": len(infos),
            "checked_word_file": fname if doc_format else "",
        },
        "issues": issues,
        "deterministic": {
            "refs_count": len(refs_all), "foreign_refs": _foreign_refs(refs_all),
            "keywords_count": kw_count, "total_words": total_words,
            "doc_format": ({k: v for k, v in doc_format.items() if k != "text"} if doc_format else None),
            "extra_requirements": extra,
        },
        "unsupported_checks": [
            "文本编辑器内容无法精确判断分页、图片位置和实际排版，请导出/上传 .docx 做格式检查。",
            "外文文献数量为语种启发式识别，建议人工核对。",
        ],
    }
    return 200, out


def _compare_docx_format(issues, prof, fmt, src_for):
    src = src_for(["page", "body", "headings", "captions", "references"])
    page_req = prof.get("page") or {}
    page_act = fmt.get("page") or {}
    req_m = page_req.get("margins_cm") or {}
    act_m = page_act.get("margins_cm") or {}
    label_map = {"top": "上边距", "bottom": "下边距", "left": "左边距", "right": "右边距"}
    for k, cn in label_map.items():
        if req_m.get(k) is not None and act_m.get(k) is not None:
            if abs(float(req_m[k]) - float(act_m[k])) > 0.28:
                _issue(issues, "warning", "word_format", "", 0,
                       "Word 成稿%s与规范不一致" % cn,
                       "%.2f cm" % float(act_m[k]), "%.2f cm" % float(req_m[k]),
                       src, "fail", "在 Word 页面设置中调整为 %.2f cm（按模板要求核对）。" % float(req_m[k]))
    body_req = prof.get("body") or {}
    body_act = fmt.get("body") or {}
    if body_req.get("size_pt") and body_act.get("size_pt"):
        if abs(float(body_req["size_pt"]) - float(body_act["size_pt"])) > 0.6:
            _issue(issues, "warning", "word_format", "", 0,
                   "Word 成稿正文字号与规范不一致",
                   "%.1f pt" % float(body_act["size_pt"]), "%.1f pt" % float(body_req["size_pt"]),
                   src_for(["body", "size_pt"]), "fail", "将正文样式字号调整为 %.1f pt。" % float(body_req["size_pt"]))
    req_font = str(body_req.get("font_cn") or "").strip()
    act_font = str(body_act.get("font_cn") or "").strip()
    if req_font and act_font and req_font not in act_font and act_font not in req_font:
        _issue(issues, "warning", "word_format", "", 0,
               "Word 成稿正文字体与规范可能不一致",
               act_font, req_font, src_for(["body", "font_cn"]), "warning",
               "将正文字体调整为「%s」；若模板使用样式继承，请在 Word 样式面板核对。" % req_font)
    # 标题样式
    used = fmt.get("headings_used") or {}
    for h in (prof.get("headings") or {}).get("levels") or []:
        lv = str(h.get("level"))
        if lv not in used:
            continue
        act = used[lv]
        if h.get("size_pt") and act.get("size_pt"):
            if abs(float(h["size_pt"]) - float(act["size_pt"])) > 0.6:
                _issue(issues, "warning", "word_format", "", 0,
                       "%s级标题字号与规范不一致" % lv,
                       "%.1f pt" % float(act["size_pt"]), "%.1f pt" % float(h["size_pt"]),
                       src_for(["headings", "levels"]), "fail",
                       "将 %s 级标题字号调整为 %.1f pt。" % (lv, float(h["size_pt"])))
        if h.get("font_cn") and act.get("font_cn") and h["font_cn"] not in act["font_cn"]:
            _issue(issues, "warning", "word_format", "", 0,
                   "%s级标题字体与规范可能不一致" % lv,
                   act["font_cn"], h["font_cn"], src_for(["headings", "levels"]), "warning",
                   "将 %s 级标题字体调整为「%s」。" % (lv, h["font_cn"]))
    # 引用上标
    req_sup = (prof.get("references") or {}).get("citation_superscript")
    if req_sup and int(fmt.get("citation_total") or 0) > 0:
        if int(fmt.get("citation_superscript") or 0) == 0:
            _issue(issues, "warning", "word_format", "", 0,
                   "Word 成稿正文引用未使用上标",
                   "0/%d 个引用为上标" % int(fmt["citation_total"]), "正文引用编号使用上标",
                   src_for(["references", "citation_superscript"]), "fail",
                   "将正文中的 [n] 引用标记设为上标。")
    # 图表题注格式
    cap_req = prof.get("captions") or {}
    cap_act = fmt.get("captions") or {}
    for typ, cn in (("figure", "图题"), ("table", "表题")):
        r = cap_req.get(typ) or {}
        a = cap_act.get(typ) or {}
        if r.get("pattern") and a.get("pattern") and r["pattern"] != a["pattern"]:
            _issue(issues, "warning", "word_format", "", 0,
                   "Word 成稿%s编号格式与规范可能不一致" % cn,
                   a["pattern"], r["pattern"], src_for(["captions", typ]), "warning",
                   "按规范调整%s编号格式（如 %s）。" % (cn, r["pattern"]))
    # 页码格式
    pn_req = page_req.get("page_number") or {}
    pn_act = page_act.get("page_number") or {}
    if pn_req.get("front") and pn_act.get("front") and pn_req["front"].lower() != pn_act["front"].lower():
        _issue(issues, "warning", "word_format", "", 0,
               "Word 成稿前置部分页码格式与规范不一致",
               pn_act["front"], pn_req["front"], src_for(["page", "page_number"]), "warning",
               "前置部分页码使用 %s。" % pn_req["front"])


def check_analyze(user, payload):
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        return _analyze_project(data, p, user, payload)


def check_ai(user, payload):
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        if not p:
            return 404, {"error": "论文项目不存在"}
        code, result = _analyze_project(data, p, user, payload)
        if code != 200:
            return code, result
        context, notes, terms = _context_for_project(data, p)
        prof, _, _ = _profile_for_stage(data, p, "thesis")
    issue_lines = []
    for x in (result.get("issues") or [])[:35]:
        issue_lines.append("- [%s][%s] %s（当前：%s；要求：%s；来源：%s；建议：%s）" % (
            {"error": "阻塞", "warning": "建议", "info": "提示"}.get(x["level"], x["level"]),
            x["category"], x["message"], x["current"], x["expected"], x["rule_source"], x["suggestion"]))
    cfg = (load_config().get("agents") or {}).get("paper_writer") or prompt.default_paper_writer_agent()
    base_system, _ = prompt.build_system_prompt(cfg)
    rules = [
        "【本次任务】论文综合诊断：根据服务端已经算出的检查结果、当前规范和项目资料，给出结构清晰、可执行的诊断建议。",
        "只能引用给出的真实检查数据（字数、章节数、问题清单、规范名称），不得编造学校规定、文献、查重结果或检测结果。",
        "输出中文，分为：总体判断（2～4 句）、优先修正项（按优先级列 3～6 条）、下一步行动（3～5 条）。不要输出 Markdown 代码块。",
    ]
    system = base_system + "\n" + "\n".join(rules)
    user_msg = [
        "【当前规范】%s（来源：%s，学校：%s，届别：%s）" % (
            prof.get("name", "通用规范"), prof.get("source_type", ""), prof.get("school", "") or "未填写", prof.get("template_year", "") or "未填写"),
        "【检查概览】" + json.dumps(result.get("summary") or {}, ensure_ascii=False),
        "【检查问题清单】\n" + ("\n".join(issue_lines) or "无问题"),
        "【项目资料摘要】\n" + (context[:2600] if context else "暂无阶段材料"),
        "请基于以上真实检查结果输出综合诊断，不修改正文。",
    ]
    started = time.time()
    content, reasoning, err = _call_model(system, [{"role": "user", "content": "\n\n".join(user_msg)}], cfg)
    if err or not content:
        return 502, {"error": err or "模型返回为空，可重试"}
    out = {"ok": True, "diagnosis": _squash(content), "template": result.get("template"),
           "summary": result.get("summary"), "model_name": _MODEL_NAME,
           "thinking_ms": int((time.time() - started) * 1000)}
    th = _clean_thinking(reasoning)
    if th:
        out["thinking"] = th
    return 200, out


def export_check_report(user, payload):
    code, result = check_analyze(user, payload)
    if code != 200:
        return code, result
    with _LOCK:
        data = _load()
        p = _project(data, payload.get("project_id"), user)
        title = p.get("title", "论文") if p else "论文"
    try:
        from docx import Document
        doc = Document()
        doc.add_heading("论文综合检查报告", level=0)
        doc.add_paragraph("论文题目：%s" % title)
        t = result.get("template") or {}
        doc.add_paragraph("生效规范：%s（%s %s）" % (t.get("name", "通用规范"), t.get("school", ""), t.get("template_year", "")))
        s = result.get("summary") or {}
        doc.add_paragraph("检查概览：评分 %s；阶段已完成 %s/%s；章节 %s 个；总字数 %s；阻塞 %s；建议 %s；提示 %s" % (
            s.get("score", 0), s.get("stages_completed", 0), s.get("stages_total", 8),
            s.get("chapters", 0), s.get("total_words", 0),
            s.get("error_count", 0), s.get("warning_count", 0), s.get("info_count", 0)))
        if payload.get("ai_summary"):
            doc.add_heading("AI 综合诊断", level=1)
            for line in str(payload.get("ai_summary")).splitlines():
                if line.strip():
                    doc.add_paragraph(line.strip())
        doc.add_heading("问题清单", level=1)
        for x in result.get("issues") or []:
            lv = {"error": "阻塞", "warning": "建议", "info": "提示"}.get(x.get("level"), x.get("level"))
            doc.add_heading("%s｜%s" % (lv, x.get("message", "")), level=2)
            doc.add_paragraph("环节/章节：%s%s" % (dict(_STAGES).get(x.get("stage"), x.get("stage") or "全项目"),
                                                ("（章节 ID %s）" % x["chapter_id"]) if x.get("chapter_id") else ""))
            doc.add_paragraph("当前值：%s；要求值：%s；规则来源：%s；状态：%s" % (
                x.get("current", ""), x.get("expected", ""), x.get("rule_source", ""), x.get("status", "")))
            doc.add_paragraph("修改建议：" + x.get("suggestion", ""))
        if result.get("unsupported_checks"):
            doc.add_heading("检查边界", level=1)
            for line in result["unsupported_checks"]:
                doc.add_paragraph("· " + line)
        import io
        buf = io.BytesIO()
        doc.save(buf)
        filename = "%s-综合检查报告.docx" % title[:40]
        return 200, buf.getvalue(), filename, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    except Exception as e:
        return 500, {"error": "检查报告导出失败：" + str(e)[:120]}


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
    if path == "/api/paper/ai/stage" and method == "POST":
        return ai_stage(user, data)
    if path == "/api/paper/templates":
        if method == "GET":
            return list_templates(user)
        if method in ("POST", "PUT"):
            return save_template(user, data)
        if method == "DELETE":
            return delete_template(user, data.get("id") or _qs(query, "id"))
    if path == "/api/paper/templates/parse" and method == "POST":
        return parse_template_upload(user, data)
    m = re.match(r"^/api/paper/projects/(\d+)/template$", path)
    if m and method in ("PUT", "POST"):
        body = dict(data)
        body["project_id"] = int(m.group(1))
        return bind_project_template(user, body)
    if path == "/api/paper/check/analyze" and method == "POST":
        return check_analyze(user, data)
    if path == "/api/paper/check/ai" and method == "POST":
        return check_ai(user, data)
    return 404, {"error": "not found", "service": "paper"}