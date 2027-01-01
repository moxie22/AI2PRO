# -*- coding: utf-8 -*-
"""更新日志数据读取与缓存。

初始化数据取自 GitHub 仓库提交记录，落盘为同目录 changelog_data.json。
L1 进程内缓存按文件 mtime 失效，L2 复用 db._redis() 共享缓存，
Redis 不可用时静默退化为 L1。全量数据一次性返回，前端按天折叠。
"""
import json
import os
import re

try:
    import db
except ImportError:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import db

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "changelog_data.json")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REDIS_KEY = "cs:changelog:blob"
REDIS_TTL = 3600
_cache = None
_cache_mtime = None


def _ensure_redis(mtime, data):
    """确保 Redis 中存在当前版本缓存；文件已更新或缓存缺失时自愈覆盖。"""
    try:
        client = db._redis()
        if client is None:
            return
        raw = client.get(REDIS_KEY)
        if raw:
            try:
                old = json.loads(raw)
                if isinstance(old, dict) and old.get("mtime") == mtime and isinstance(old.get("data"), dict):
                    return
            except Exception:
                pass
        blob = json.dumps({"mtime": mtime, "data": data}, ensure_ascii=False)
        if len(blob.encode("utf-8")) <= 4 * 1024 * 1024:
            client.set(REDIS_KEY, blob, ex=REDIS_TTL)
    except Exception:
        pass


def load_all():
    """返回全量更新日志数据，优先 L1，其次 Redis，最后读文件并回填。"""
    global _cache, _cache_mtime
    mtime = os.path.getmtime(DATA_FILE)
    if _cache is not None and mtime == _cache_mtime:
        _ensure_redis(mtime, _cache)
        return _cache

    try:
        client = db._redis()
        if client is not None:
            raw = client.get(REDIS_KEY)
            if raw:
                blob = json.loads(raw)
                if blob.get("mtime") == mtime and isinstance(blob.get("data"), dict):
                    _cache = blob["data"]
                    _cache_mtime = mtime
                    return _cache
    except Exception:
        pass

    with open(DATA_FILE, encoding="utf-8") as f:
        _cache = json.load(f)
    _cache_mtime = mtime
    _ensure_redis(mtime, _cache)
    return _cache


def get_all():
    """一次性返回全部按日日志，供前端按天折叠展示。"""
    data = load_all()
    days = data.get("days") or []
    return {
        "days": days,
        "has_more": False,
        "next_cursor": "",
        "total_days": data.get("total_days", len(days)),
        "total_commits": data.get("total_commits", 0),
        "source": data.get("source", ""),
    }


def get_page(before="", size=2):
    """按日游标分页，兼容旧调用。"""
    data = load_all()
    try:
        size = int(size)
    except (TypeError, ValueError):
        size = 2
    size = max(1, min(10, size))
    before = str(before or "").strip()
    if before and not DATE_RE.match(before):
        before = ""

    days = data.get("days") or []
    if before:
        days = [d for d in days if d.get("date", "") < before]
    page = days[:size]
    return {
        "days": page,
        "has_more": len(days) > size,
        "next_cursor": page[-1]["date"] if page else before,
        "total_days": data.get("total_days", len(data.get("days") or [])),
        "total_commits": data.get("total_commits", 0),
        "source": data.get("source", ""),
    }
