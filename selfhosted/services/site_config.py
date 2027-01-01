# -*- coding: utf-8 -*-
"""全局站点配置：首页名称与首页视频/封面。

站点名称与视频元数据存运行态 data/site_config.json；视频与封面直接落到
前端静态目录（Caddy 原生 file_server 支持 Range 与静态缓存，不经 Python 转发）。
上传视频时由前端从同一视频抽取第一帧作为封面一并提交，保证首帧与视频严格对应。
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


def _atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(content)
    os.replace(str(tmp), str(path))
    return int(time.time() * 1000)


def effective():
    meta = load_meta()
    dist = _public_dist()
    video = dist / VIDEO_NAME
    poster = dist / POSTER_NAME
    version = str(meta.get("version") or "")
    if not version:
        version = str(int(video.stat().st_mtime * 1000)) if video.is_file() else "0"
    # 首次运行把线上已有视频与封面纳入配置管理；site_name 统一为 wuhuanjun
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
    name = str(meta.get("site_name") or DEFAULT_SITE_NAME)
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


def save(site_name="", video=None, poster=None, updated_by=""):
    """保存站点名称与首页视频/封面；video/poster 同时提交以确保首帧对应。"""
    name = str(site_name or "").strip()
    if not name:
        name = DEFAULT_SITE_NAME
    if not NAME_RE.match(name):
        raise ValueError("站点名称仅支持 1~40 位中英文、数字、点、连字符与空格")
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
        # 清理另一种视频格式的历史文件，避免入口指纹漂移
        other = ".webm" if ext == ".mp4" else ".mp4"
        old = dist / ("hero" + other)
        if old.exists():
            try:
                old.unlink()
            except OSError:
                pass
    meta = {
        "site_name": name,
        "version": version,
        "video_name": ("hero" + ext) if video else (load_meta().get("video_name") or VIDEO_NAME),
        "video_size": len(video) if video else (dist / VIDEO_NAME).stat().st_size if (dist / VIDEO_NAME).is_file() else 0,
        "poster_size": len(poster) if poster else (dist / POSTER_NAME).stat().st_size if (dist / POSTER_NAME).is_file() else 0,
        "updated_at": _now(),
        "updated_by": str(updated_by or "")[:64],
    }
    _write_meta(meta)
    return effective()
