# -*- coding: utf-8 -*-
"""访客会话、对话日志落库与看板聚合（规格 025）。

只服务统计看板，不参与对话应答。所有写操作失败时静默降级，
不中断客服链路；读聚合失败时返回空值，由前端显示 `—`。
"""
import datetime
import json
import uuid

import db

SESSION_TIMEOUT_MINUTES = 30
PLACEHOLDER_VISITOR = "anonymous"


def _now():
    return datetime.datetime.now()


def _dt(value):
    """兼容 DATETIME 与字符串两种返回。"""
    if isinstance(value, datetime.datetime):
        return value
    try:
        return datetime.datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def should_new_session(last_active, now, timeout_minutes=None):
    """会话切分纯函数：距上次活跃超过超时窗口则新建会话。

    供会话逻辑与评测共用，不依赖数据库。last_active 为 datetime 或字符串。
    """
    minutes = SESSION_TIMEOUT_MINUTES if timeout_minutes is None else timeout_minutes
    last = _dt(last_active)
    if last is None:
        return True
    return (now - last).total_seconds() > minutes * 60


def ensure_session(visitor_id, entry=""):
    """查访客最近会话，间隔超 30 分钟则新建，否则复用并更新活跃时间。

    返回 session_id；MySQL 不可用或异常时返回 None。
    """
    if not db.mysql_enabled():
        return None
    visitor_id = (visitor_id or PLACEHOLDER_VISITOR).strip() or PLACEHOLDER_VISITOR
    entry = (entry or "").strip()[:32]
    now = _now()
    conn = None
    try:
        conn = db._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `session_id`, `last_active_at` FROM visitor_session "
                "WHERE `visitor_id`=%s ORDER BY `last_active_at` DESC LIMIT 1",
                (visitor_id,))
            row = cur.fetchone()
            if row and not should_new_session(row[1], now):
                cur.execute(
                    "UPDATE visitor_session SET `last_active_at`=%s, "
                    "`request_count`=`request_count`+1 WHERE `session_id`=%s",
                    (now, row[0]))
                return row[0]
            sid = uuid.uuid4().hex
            cur.execute(
                "INSERT INTO visitor_session (`session_id`, `visitor_id`, `entry`, "
                "`started_at`, `last_active_at`, `request_count`) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (sid, visitor_id, entry, now, now, 1))
            return sid
    except Exception:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def log_chat(session_id, visitor_id, question, hit, hit_source, total_ms, tool_calls):
    """写一条对话日志。失败静默忽略，不影响应答。"""
    if not db.mysql_enabled():
        return
    session_id = session_id or ""
    visitor_id = (visitor_id or PLACEHOLDER_VISITOR).strip() or PLACEHOLDER_VISITOR
    now = _now()
    try:
        tools_json = json.dumps(tool_calls or [], ensure_ascii=False)
    except Exception:
        tools_json = "[]"
    conn = None
    try:
        conn = db._connect()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO chat_log (`session_id`, `visitor_id`, `asked_at`, `question`, "
                "`hit`, `hit_source`, `total_ms`, `tool_calls`, `created_at`) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (session_id, visitor_id, now, (question or "")[:4000],
                 1 if hit else 0, (hit_source or "")[:32], int(total_ms or 0),
                 tools_json, now))
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _scalar(cur, sql, args=()):
    try:
        cur.execute(sql, args)
        r = cur.fetchone()
        return r[0] if r else None
    except Exception:
        return None


def dashboard_stats(status=None):
    """聚合四看板数据，返回 spec 中 dashboard 对象。

    status 为可选的 build_status 结果，用于复用 tools/config/kb/ontology 数据；
    不传时自行读取。任一聚合失败返回空值，前端显示 `—`。
    """
    out = {
        "users": {"today_visitors": None, "total_visitors": None,
                  "today_sessions": None, "active_sessions": None,
                  "trend_7d": [], "entries": []},
        "service": {"today_rounds": None, "total_rounds": None,
                    "hit_rate": None, "avg_ms": None, "tool_calls": None,
                    "miss_rate": None},
        "products": {"total": None, "brands": None, "categories": None,
                     "image_rate": None, "vector_rate": None,
                     "ontology_count": None},
        "orchestration": {"tools_enabled": None, "tools_total": None,
                          "config_done": None, "config_total": None,
                          "kb_count": None, "doc_count": None,
                          "doc_parsed": None},
    }
    if not db.mysql_enabled():
        return out
    conn = None
    try:
        conn = db._connect()
        with conn.cursor() as cur:
            # ---- 系统用户看板 ----
            out["users"]["today_visitors"] = _scalar(
                cur, "SELECT COUNT(DISTINCT `visitor_id`) FROM visitor_session "
                     "WHERE DATE(`started_at`)=CURDATE()")
            out["users"]["total_visitors"] = _scalar(
                cur, "SELECT COUNT(DISTINCT `visitor_id`) FROM visitor_session")
            out["users"]["today_sessions"] = _scalar(
                cur, "SELECT COUNT(*) FROM visitor_session WHERE DATE(`started_at`)=CURDATE()")
            out["users"]["active_sessions"] = _scalar(
                cur, "SELECT COUNT(*) FROM visitor_session WHERE `last_active_at`>=DATE_SUB(NOW(), INTERVAL 30 MINUTE)")
            try:
                cur.execute(
                    "SELECT DATE_FORMAT(`started_at`,'%%m-%%d') AS d, "
                    "COUNT(DISTINCT `visitor_id`) AS n FROM visitor_session "
                    "WHERE `started_at`>=DATE_SUB(CURDATE(), INTERVAL 6 DAY) "
                    "GROUP BY d ORDER BY d")
                out["users"]["trend_7d"] = [
                    {"date": r[0], "count": int(r[1])} for r in cur.fetchall()]
            except Exception:
                pass
            try:
                cur.execute(
                    "SELECT `entry`, COUNT(DISTINCT `visitor_id`) AS n "
                    "FROM visitor_session GROUP BY `entry` ORDER BY n DESC")
                out["users"]["entries"] = [
                    {"entry": r[0] or "未知", "count": int(r[1])} for r in cur.fetchall()]
            except Exception:
                pass

            # ---- 客服中心看板 ----
            tot = _scalar(cur, "SELECT COUNT(*) FROM chat_log WHERE DATE(`asked_at`)=CURDATE()")
            hits = _scalar(cur, "SELECT COUNT(*) FROM chat_log WHERE DATE(`asked_at`)=CURDATE() AND `hit`=1")
            out["service"]["today_rounds"] = tot
            out["service"]["total_rounds"] = _scalar(cur, "SELECT COUNT(*) FROM chat_log")
            out["service"]["hit_rate"] = round(hits / tot * 100, 1) if tot else 0
            out["service"]["miss_rate"] = round((tot - hits) / tot * 100, 1) if tot else 0
            avg = _scalar(cur, "SELECT AVG(`total_ms`) FROM chat_log WHERE DATE(`asked_at`)=CURDATE()")
            out["service"]["avg_ms"] = round(avg) if avg is not None else 0
            try:
                cur.execute("SELECT `tool_calls` FROM chat_log WHERE DATE(`asked_at`)=CURDATE()")
                call_count = 0
                by_tool = {}
                for (raw,) in cur.fetchall():
                    try:
                        arr = json.loads(raw or "[]")
                    except Exception:
                        arr = []
                    for tc in arr:
                        name = (tc.get("name") or "未知") if isinstance(tc, dict) else "未知"
                        call_count += 1
                        by_tool[name] = by_tool.get(name, 0) + 1
                out["service"]["tool_calls"] = {"total": call_count, "by_tool": by_tool}
            except Exception:
                out["service"]["tool_calls"] = {"total": 0, "by_tool": {}}

            # ---- 商品中心看板 ----
            ptotal = _scalar(cur, "SELECT COUNT(*) FROM products")
            pwith = _scalar(cur, "SELECT COUNT(*) FROM products WHERE `image`<>''")
            out["products"]["total"] = ptotal
            out["products"]["brands"] = _scalar(cur, "SELECT COUNT(DISTINCT `brand`) FROM products WHERE `brand`<>''")
            out["products"]["categories"] = _scalar(cur, "SELECT COUNT(DISTINCT `category`) FROM products WHERE `category`<>''")
            out["products"]["image_rate"] = round(pwith / ptotal * 100, 1) if ptotal else 0
            vec = _scalar(cur, "SELECT COUNT(*) FROM embedding WHERE `ref_type`='product'")
            out["products"]["vector_rate"] = round(vec / ptotal * 100, 1) if ptotal else 0
            out["products"]["ontology_count"] = _scalar(cur, "SELECT COUNT(*) FROM ontology")
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    # ---- 编排中心看板：复用 status，避免重复读配置 ----
    try:
        s = status or {}
        if "tools" in s:
            out["orchestration"]["tools_enabled"] = s["tools"].get("enabled")
            out["orchestration"]["tools_total"] = s["tools"].get("total")
        if "config" in s:
            out["orchestration"]["config_done"] = s["config"].get("done")
            out["orchestration"]["config_total"] = s["config"].get("total")
        if "kb" in s:
            out["orchestration"]["kb_count"] = s["kb"].get("count")
        if "ontology" in s and out["products"]["ontology_count"] is None:
            out["products"]["ontology_count"] = s["ontology"].get("count")
    except Exception:
        pass
    if db.mysql_enabled():
        conn = None
        try:
            conn = db._connect()
            with conn.cursor() as cur:
                out["orchestration"]["doc_count"] = _scalar(
                    cur, "SELECT COUNT(*) FROM `file` WHERE `biz_type`='doc'")
                out["orchestration"]["doc_parsed"] = _scalar(
                    cur, "SELECT COUNT(*) FROM `file` WHERE `biz_type`='doc' AND `parse_status`='done'")
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    return out
