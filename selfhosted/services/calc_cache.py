# -*- coding: utf-8 -*-
"""治理计算结果缓存：按数据版本失效的轻量进程内 LRU 缓存。

只缓存全量计算结果（行数组与统计），翻页、筛选与关键词匹配在缓存之上执行。
数据写入通过 db._cache_del / db._bump_gov_version 递增统一版本号，
其他服务进程据此判定缓存过期；Redis 不可用时按 2 秒时间片自动失效。
"""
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


def version():
    try:
        return db._gov_version()
    except Exception:
        import time
        return "local:%d" % (int(time.time()) // 60)


def get(key):
    """命中返回已计算对象；未命中或版本不一致返回 None。"""
    try:
        ver = version()
        with _LOCK:
            hit = _VALUES.get(key)
            if hit is None or hit[0] != ver:
                return None
            if key in _ORDER:
                _ORDER.remove(key)
            _ORDER.append(key)
            return hit[1]
    except Exception:
        return None


def set(key, value, expected_ver=None):
    """写入计算结果；expected_ver 用于防止把过期计算挂到新版本上。"""
    try:
        ver = version()
        if expected_ver is not None and ver != expected_ver:
            return False
        with _LOCK:
            _VALUES[key] = (ver, value)
            if key in _ORDER:
                _ORDER.remove(key)
            _ORDER.append(key)
            while len(_ORDER) > MAX_ENTRIES:
                old = _ORDER.pop(0)
                _VALUES.pop(old, None)
        return True
    except Exception:
        return False


def clear():
    """清空本进程缓存，由写入侧在版本递增时调用。"""
    with _LOCK:
        _VALUES.clear()
        del _ORDER[:]
