# -*- coding: utf-8 -*-
"""全局站点配置：品牌、首页呈现、工作台默认布局与运行参数。

站点元数据存运行态 data/site_config.json；视频与封面直接落到
前端静态目录（Caddy 原生 file_server 支持 Range 与静态缓存，不经 Python 转发）。
上传视频时由前端从同一视频抽取第一帧作为封面一并提交，保证首帧与视频严格对应。
安全红线（验签、HSTS、敏感路径拦截、权限目录）不开放为可配置项。
"""
import datetime
import json
import os
import re
import time
from pathlib import Path

from common import DATA

DEFAULT_SITE_NAME = "wuhuanjun"
DIST_DIR = Path(os.environ.get("SITE_DIST_DIR", "") or str(DATA.parent / "web" / "dist"))
META_FILE = DATA / "site_config.json"
VIDEO_NAME = "hero.mp4"
POSTER_NAME = "hero-poster.jpg"
MAX_VIDEO_BYTES = 80 * 1024 * 1024
MAX_POSTER_BYTES = 4 * 1024 * 1024
NAME_RE = re.compile(r"^[\w\u4e00-\u9fff.\- ]{1,40}$", re.U)
TEXT_RE = re.compile(r"^[\w\u4e00-\u9fff.\-·（）()《》/ ]{0,80}$", re.U)

DEFAULT_OPTIONS = {
    "site_name": DEFAULT_SITE_NAME,
    "icp_no": "粤ICP备2026218807号",
    "footer_text": "wuhuanjun",
    "hero_autoplay": True,
    "hero_defer_load": True,
    "default_layout": "classic",
    "login_rate_limit": 30,
    "audit_rate_limit": 10,
    "max_body_mb": 80,
    "cache_compress_kb": 256,
    "session_ttl_hours": 6,
    "doc_preview_rows": 120,
    "doc_chunk_limit": 2000,
}
RANGES = {
    "login_rate_limit": (10, 120),
    "audit_rate_limit": (2, 60),
    "max_body_mb": (20, 200),
    "cache_compress_kb": (64, 1024),
    "session_ttl_hours": (1, 72),
    "doc_preview_rows": (30, 300),
    "doc_chunk_limit": (200, 5000),
}
BOOL_OPTIONS = ("hero_autoplay", "hero_defer_load")
_RUNTIME_CACHE = {"ts": 0, "meta": {}}
_RUNTIME_TTL = 30


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _public_dist():
    """兼容本机/单测：未配置挂载目录时用仓库 frontend/public。"""
    if DIST_DIR.is_dir():
        return DIST_DIR
    alt = DATA.parent.parent / "frontend" / "public"
    return alt if alt.is_dir() else DIST_DIR


def load_meta():
    try:
        if META_FILE.is_file():
            raw = json.loads(META_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
    except Exception:
        pass
    return {}


def _write_meta(meta):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = DATA / "site_config.json.tmp"
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(META_FILE))
    _RUNTIME_CACHE["ts"] = 0


def _atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(content)
    os.replace(str(tmp), str(path))
    return int(time.time() * 1000)


def runtime(key, default=None):
    """供各服务轻量读取的运行时配置，30 秒进程内 TTL；写入侧立即失效。"""
    now = time.time()
    if now - _RUNTIME_CACHE["ts"] > _RUNTIME_TTL:
        _RUNTIME_CACHE["meta"] = load_meta()
        _RUNTIME_CACHE["ts"] = now
    meta = _RUNTIME_CACHE["meta"]
    val = meta.get(key, DEFAULT_OPTIONS.get(key, default))
    return DEFAULT_OPTIONS.get(key, default) if val is None else val


def _options(meta):
    out = dict(DEFAULT_OPTIONS)
    for k, v in meta.items():
        if k in out:
            out[k] = v
    return out


def effective():
    meta = load_meta()
    dist = _public_dist()
    video = dist / VIDEO_NAME
    poster = dist / POSTER_NAME
    version = str(meta.get("version") or "")
    if not version:
        version = str(int(video.stat().st_mtime * 1000)) if video.is_file() else "0"
    if not meta or "site_name" not in meta:
        meta = {
            "site_name": DEFAULT_SITE_NAME,
            "version": version,
            "video_name": VIDEO_NAME,
            "video_size": video.stat().st_size if video.is_file() else 0,
            "poster_size": poster.stat().st_size if poster.is_file() else 0,
            "updated_at": _now(),
            "updated_by": "system",
        }
        _write_meta(meta)
    opts = _options(meta)
    name = str(opts["site_name"] or DEFAULT_SITE_NAME)
    return {
        "site_name": name,
        "hero_video": "/" + VIDEO_NAME + "?v=" + version,
        "hero_poster": "/" + POSTER_NAME + "?v=" + version,
        "version": version,
        "video_name": str(meta.get("video_name") or VIDEO_NAME),
        "video_size": int(meta.get("video_size") or 0),
        "poster_size": int(meta.get("poster_size") or 0),
        "updated_at": str(meta.get("updated_at") or ""),
        "updated_by": str(meta.get("updated_by") or ""),
        **opts,
    }


def _check_video(content):
    if not content:
        raise ValueError("首页视频不能为空")
    if len(content) > MAX_VIDEO_BYTES:
        raise ValueError("首页视频不能超过 80MB")
    if content[4:8] == b"ftyp":
        return ".mp4"
    if content[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    raise ValueError("仅支持 MP4 / WebM 视频")


def _check_poster(content):
    if not content:
        raise ValueError("封面首帧不能为空")
    if len(content) > MAX_POSTER_BYTES:
        raise ValueError("封面首帧不能超过 4MB")
    if content[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if content[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    raise ValueError("封面仅支持 JPG / PNG / WebP")


def _validate_options(raw):
    """校验可配置项，拒绝越界与非法值，安全红线不接受配置覆盖。"""
    out = {}
    if not isinstance(raw, dict):
        return out
    for key in DEFAULT_OPTIONS:
        if key not in raw:
            continue
        val = raw[key]
        if key in RANGES:
            lo, hi = RANGES[key]
            try:
                num = int(val)
            except (TypeError, ValueError):
                raise ValueError("配置项 %s 须为整数" % key)
            if not lo <= num <= hi:
                raise ValueError("配置项 %s 超出允许范围 %d~%d" % (key, lo, hi))
            out[key] = num
        elif key in BOOL_OPTIONS:
            if isinstance(val, bool):
                out[key] = val
            elif str(val).lower() in ("1", "true", "on", "yes"):
                out[key] = True
            elif str(val).lower() in ("0", "false", "off", "no"):
                out[key] = False
            else:
                raise ValueError("配置项 %s 须为开关值" % key)
        elif key == "default_layout":
            if val not in ("classic", "new"):
                raise ValueError("默认布局仅支持经典布局或新版布局")
            out[key] = val
        elif key in ("icp_no", "footer_text"):
            text = str(val if val is not None else "").strip()
            if not TEXT_RE.match(text):
                raise ValueError("配置项 %s 含非法字符" % key)
            out[key] = text
        elif key == "site_name":
            name = str(val if val is not None else "").strip()
            if not NAME_RE.match(name):
                raise ValueError("站点名称仅支持 1~40 位中英文、数字、点、连字符与空格")
            out[key] = name
    return out


def save(site_name="", video=None, poster=None, updated_by="", options=None):
    """保存站点配置；video/poster 同时提交以确保首帧对应。"""
    prev = load_meta()
    merged = dict(prev)
    merged.update(options or {})
    if site_name:
        merged["site_name"] = str(site_name).strip()
    opts = _validate_options(merged)
    name = str(opts.get("site_name") or DEFAULT_SITE_NAME)
    if bool(video) != bool(poster):
        raise ValueError("上传首页视频时必须同时提交该视频的第一帧封面")
    ext = ""
    if video:
        ext = _check_video(video)
        _check_poster(poster)
    dist = _public_dist()
    version = str(int(time.time() * 1000))
    if video:
        _atomic_write(dist / ("hero" + ext), video)
        _atomic_write(dist / POSTER_NAME, poster)
        other = ".webm" if ext == ".mp4" else ".mp4"
        old = dist / ("hero" + other)
        if old.exists():
            try:
                old.unlink()
            except OSError:
                pass
    meta = dict(opts)
    meta.update({
        "site_name": name,
        "version": version,
        "video_name": ("hero" + ext) if video else (prev.get("video_name") or VIDEO_NAME),
        "video_size": len(video) if video else (dist / VIDEO_NAME).stat().st_size if (dist / VIDEO_NAME).is_file() else 0,
        "poster_size": len(poster) if poster else (dist / POSTER_NAME).stat().st_size if (dist / POSTER_NAME).is_file() else 0,
        "updated_at": _now(),
        "updated_by": str(updated_by or "")[:64],
    })
    _write_meta(meta)
    return effective()
