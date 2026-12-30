# -*- coding: utf-8 -*-
"""悬浮球全局形象存储：后台有权限用户统一配置，全站用户与访客页面共享。

图片直接存运行态 data 目录（容器已挂载持久化卷），元数据写 widget_skin.json；
不把图片塞进 config.json，避免每次读取全量配置都携带大字段。
"""
import base64
import datetime
import json
import os
import re
import time
from pathlib import Path

from common import DATA

META_FILE = DATA / "widget_skin.json"
MAX_BYTES = 4 * 1024 * 1024
GIF_MAX_BYTES = 2 * 1024 * 1024
IMAGE_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
}
DATA_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,", re.I)


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _empty():
    return {"enabled": False, "url": "", "version": "", "name": "", "updated_at": "", "updated_by": ""}


def load_meta():
    try:
        if not META_FILE.is_file():
            return {}
        raw = json.loads(META_FILE.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _target(meta):
    name = Path(str(meta.get("file") or "")).name
    if not name.startswith("widget_skin."):
        return None
    ext = name.rsplit(".", 1)[-1].lower()
    if ext not in IMAGE_MIME:
        return None
    return DATA / name


def effective():
    meta = load_meta()
    fp = _target(meta) if meta.get("enabled") else None
    if not fp or not fp.is_file():
        return _empty()
    ext = fp.suffix.lower().lstrip(".")
    version = str(meta.get("version") or int(fp.stat().st_mtime * 1000))
    return {
        "enabled": True,
        "url": "/api/widget-skin/image?v=" + version,
        "version": version,
        "name": str(meta.get("name") or "自定义形象"),
        "updated_at": str(meta.get("updated_at") or ""),
        "updated_by": str(meta.get("updated_by") or ""),
    }


def save_upload(data_url, name="", updated_by=""):
    if not isinstance(data_url, str) or not data_url.strip():
        raise ValueError("缺少图片数据")
    raw_url = data_url.strip()
    m = DATA_RE.match(raw_url)
    if not m:
        raise ValueError("仅支持 PNG / JPG / WebP / GIF 图片")
    subtype = m.group(1).lower()
    ext = "jpg" if subtype in ("jpeg", "jpg") else subtype
    try:
        content = base64.b64decode(raw_url[m.end():], validate=True)
    except Exception:
        raise ValueError("图片数据格式错误")
    if not content:
        raise ValueError("图片为空")
    if len(content) > MAX_BYTES:
        raise ValueError("图片不能超过 4MB")
    if ext == "gif" and len(content) > GIF_MAX_BYTES:
        raise ValueError("GIF 请控制在 2MB 内")
    DATA.mkdir(parents=True, exist_ok=True)
    for old_ext in IMAGE_MIME:
        old_path = DATA / ("widget_skin." + old_ext)
        if old_path.exists():
            try:
                old_path.unlink()
            except OSError:
                pass
    target = DATA / ("widget_skin." + ext)
    tmp = DATA / ("widget_skin." + ext + ".tmp")
    tmp.write_bytes(content)
    os.replace(str(tmp), str(target))
    version = str(int(time.time() * 1000))
    meta = {
        "enabled": True,
        "file": target.name,
        "ext": ext,
        "name": (str(name or "").strip()[:80] or "自定义形象"),
        "version": version,
        "updated_at": _now(),
        "updated_by": str(updated_by or "")[:64],
    }
    meta_tmp = DATA / "widget_skin.json.tmp"
    meta_tmp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    os.replace(str(meta_tmp), str(META_FILE))
    return effective()


def reset():
    meta = load_meta()
    fp = _target(meta) if meta else None
    if fp and fp.exists():
        try:
            fp.unlink()
        except OSError:
            pass
    for ext in IMAGE_MIME:
        p = DATA / ("widget_skin." + ext)
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
    try:
        if META_FILE.exists():
            META_FILE.unlink()
    except OSError:
        pass
    return _empty()


def image():
    meta = load_meta()
    fp = _target(meta) if meta.get("enabled") else None
    if not fp or not fp.is_file():
        return None
    ext = fp.suffix.lower().lstrip(".")
    return fp.read_bytes(), IMAGE_MIME.get(ext, "application/octet-stream")