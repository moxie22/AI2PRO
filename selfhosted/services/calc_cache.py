# -*- coding: utf-8 -*-
"""治理计算结果缓存：按数据版本失效的 L1 进程内 + Redis L2 共享缓存。

只缓存全量计算结果（行数组与统计），翻页、筛选与关键词匹配在缓存之上执行。
Redis 键带治理版本号，写入侧 db._bump_gov_version 递增版本后旧键自然失效，
多个服务进程与容器重启后的首次请求都能直接复用同一份计算结果。
Redis 不可用时退化为纯 L1，并按 60 秒时间片自动失效。
"""
import json
import sys
import threading
from pathlib import Path

try:
    import db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import db

_LOCK = threading.RLock()
_VALUES = {}
_ORDER = []
MAX_ENTRIES = 32
_REDIS_TTL = 3600
# 压缩后上限 24MB：大对象由 db._pack 做 gzip+base64，跨服务共享，不再因 4MB 门槛退化为本地重算
_MAX_REDIS_BYTES = 24 * 1024 * 1024


def version():
    try:
        return db._gov_version()
    except Exception:
        import time
        return "local:%d" % (int(time.time()) // 60)


def _put(key, ver, value):
    with _LOCK:
        _VALUES[key] = (ver, value)
        if key in _ORDER:
            _ORDER.remove(key)
        _ORDER.append(key)
        while len(_ORDER) > MAX_ENTRIES:
            old = _ORDER.pop(0)
            _VALUES.pop(old, None)


def get(key):
    """命中返回已计算对象；未命中或版本不一致返回 None。"""
    try:
        ver = version()
        with _LOCK:
            hit = _VALUES.get(key)
            if hit is not None and hit[0] == ver:
                if key in _ORDER:
                    _ORDER.remove(key)
                _ORDER.append(key)
                return hit[1]
        client = db._redis()
        if client is not None:
            raw = client.get("cs:calc:%s:%s" % (ver, key))
            if raw is not None:
                val = db._unpack(raw)
                _put(key, ver, val)
                return val
    except Exception:
        return None
    return None


def set(key, value, expected_ver=None):
    """写入计算结果；expected_ver 用于防止把过期计算挂到新版本上。"""
    try:
        ver = version()
        if expected_ver is not None and ver != expected_ver:
            return False
        _put(key, ver, value)
        client = db._redis()
        if client is not None:
            raw = db._pack(value)
            if len(raw) <= _MAX_REDIS_BYTES:
                client.set("cs:calc:%s:%s" % (ver, key), raw, ex=_REDIS_TTL)
        return True
    except Exception:
        return False


def clear():
    """清空本进程缓存，由写入侧在版本递增时调用。"""
    with _LOCK:
        _VALUES.clear()
        del _ORDER[:]
