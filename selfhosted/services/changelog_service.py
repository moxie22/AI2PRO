# -*- coding: utf-8 -*-
"""更新日志数据读取与按日游标分页。

初始化数据取自 GitHub 仓库提交记录，落盘为同目录 changelog_data.json。
每次请求只返回若干天，避免一次性传输全部日志。
"""
import json
import os
import re

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "changelog_data.json")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_cache = None
_cache_mtime = None


def load_all():
    global _cache, _cache_mtime
    mtime = os.path.getmtime(DATA_FILE)
    if _cache is None or mtime != _cache_mtime:
        with open(DATA_FILE, encoding="utf-8") as f:
            _cache = json.load(f)
        _cache_mtime = mtime
    return _cache


def get_page(before="", size=2):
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
