# -*- coding: utf-8 -*-
"""访客会话、对话日志落库与看板聚合（规格 025）。

只服务统计看板，不参与对话应答。所有写操作失败时静默降级，
不中断客服链路；读聚合失败时返回空值，由前端显示 `—`。
"""
import datetime
import json
import os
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


def log_chat(session_id, visitor_id, question, hit, hit_source, total_ms, tool_calls,
             scene="", intent=""):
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
                "`hit`, `hit_source`, `total_ms`, `tool_calls`, `scene`, `intent`, `created_at`) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (session_id, visitor_id, now, (question or "")[:4000],
                 1 if hit else 0, (hit_source or "")[:32], int(total_ms or 0),
                 tools_json, (scene or "")[:24], (intent or "")[:48], now))
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _json(value, default="[]"):
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return default


def _retention(cfg):
    r = (cfg or {}).get("conversation_retention") or {}
    try:
        max_rows = max(1, int(r.get("max_rows", 10000)))
    except Exception:
        max_rows = 10000
    try:
        max_days = max(1, int(r.get("max_days", 90)))
    except Exception:
        max_days = 90
    return max_rows, max_days


def cleanup_traces(cfg):
    """按条数与天数清理最旧的 chat_trace。失败静默忽略。"""
    if not db.mysql_enabled():
        return
    max_rows, max_days = _retention(cfg)
    conn = None
    try:
        conn = db._connect()
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM chat_trace WHERE `created_at`<DATE_SUB(NOW(), INTERVAL %s DAY)",
                (max_days,))
            cur.execute(
                "DELETE FROM chat_trace WHERE `id` NOT IN "
                "(SELECT `id` FROM (SELECT `id` FROM chat_trace "
                "ORDER BY `id` DESC LIMIT %s) t)", (max_rows,))
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def log_trace(session_id, visitor_id, raw_input, normalized_input, input_source,
              intent, intent_confidence, entities, ner, route_scene, route_reason,
              scene_params, rag_hits, tool_calls, reply, options, selected_option,
              trace, total_ms, preprocessor_rules=None, cfg=None, attachments=None):
    """写一条完整链路记录。写入前按留存策略清理，失败静默不影响应答。"""
    if not db.mysql_enabled():
        return
    cleanup_traces(cfg)
    now = _now()
    trace_blob = dict(trace or {})
    if attachments:
        trace_blob["attachments"] = attachments
    conn = None
    try:
        conn = db._connect()
        with conn.cursor() as cur:
            turn = _scalar(cur, "SELECT COUNT(*) FROM chat_trace WHERE `session_id`=%s",
                           (session_id or "",)) or 0
            cur.execute(
                "INSERT INTO chat_trace ("
                "`session_id`, `visitor_id`, `turn_index`, `raw_input`, `normalized_input`, "
                "`input_source`, `intent`, `intent_confidence`, `entities_json`, `ner_json`, "
                "`route_scene`, `route_reason`, `scene_params_json`, `rag_hits_json`, "
                "`tool_calls_json`, `reply`, `options_json`, `selected_option`, "
                "`trace_json`, `total_ms`, `created_at`) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (session_id or "", (visitor_id or PLACEHOLDER_VISITOR)[:64], turn,
                 (raw_input or "")[:4000], (normalized_input or "")[:4000],
                 (input_source or "text")[:16], (intent or "")[:48],
                 float(intent_confidence or 0),
                 _json(_chain(entities, preprocessor_rules)),
                 _json(ner or []),
                 (route_scene or "")[:24], (route_reason or "")[:255],
                 _json(scene_params or {}, "{}"), _json(rag_hits or []),
                 _json(tool_calls or []), (reply or "")[:8000],
                 _json(options or []), (selected_option or "")[:255],
                 _json(trace_blob, "{}"), int(total_ms or 0), now))
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _chain(entities, preprocessor_rules=None):
    """链路详情的识别节点：把预处理明细并入实体结果外层，由前端展开显示。"""
    return {"entities": entities or [], "preprocessor": preprocessor_rules or []}


def _scalar(cur, sql, args=()):
    try:
        cur.execute(sql, args)
        r = cur.fetchone()
        return r[0] if r else None
    except Exception:
        return None


def _mysql_available():
    """MySQL 是否可用：参数齐全且能连上。用于对话管理页降级提示。"""
    if not db.mysql_enabled():
        return False
    conn = None
    try:
        conn = db._connect()
        return True
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def list_conversations(params=None):
    """对话链路列表：筛选 + 分页。不要求口令。MySQL 不可用时返回 available=False。"""
    out = {"available": False, "items": [], "total": 0,
           "page": 1, "size": 10, "pages": 0}
    if not db.mysql_enabled():
        return out
    params = params or {}
    try:
        page = max(1, int(params.get("page", 1)))
        size = max(1, min(50, int(params.get("size", 10))))
    except Exception:
        page, size = 1, 10
    out["page"], out["size"] = page, size
    where = []
    args = []
    for key, col in (("visitor_id", "visitor_id"), ("session_id", "session_id"),
                     ("scene", "route_scene"), ("intent", "intent")):
        val = str(params.get(key, "") or "").strip()
        if val:
            where.append("`%s`=%%s" % col)
            args.append(val)
    if str(params.get("start", "") or "").strip():
        where.append("`created_at`>=%s")
        args.append(str(params["start"])[:32])
    if str(params.get("end", "") or "").strip():
        where.append("`created_at`<=%s")
        args.append(str(params["end"])[:32])
    q = str(params.get("q", "") or "").strip()
    if q:
        where.append("(`raw_input` LIKE %s OR `normalized_input` LIKE %s OR `reply` LIKE %s)")
        args.extend(["%" + q + "%"] * 3)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    conn = None
    try:
        conn = db._connect()
        out["available"] = True
        with conn.cursor() as cur:
            total = _scalar(cur, "SELECT COUNT(*) FROM chat_trace" + clause, tuple(args))
            out["total"] = int(total or 0)
            out["pages"] = (out["total"] + size - 1) // size
            cur.execute(
                "SELECT `id`, `session_id`, `visitor_id`, `turn_index`, `raw_input`, "
                "`reply`, `intent`, `intent_confidence`, `route_scene`, `input_source`, "
                "`total_ms`, `created_at`, `rag_hits_json`, `tool_calls_json`, `trace_json` "
                "FROM chat_trace" + clause +
                " ORDER BY `id` DESC LIMIT %s OFFSET %s",
                tuple(args) + (size, (page - 1) * size))
            cols = [d[0] for d in cur.description]
            def _loads(val, default):
                try:
                    return json.loads(val or "")
                except Exception:
                    return default
            items = []
            for row in cur.fetchall():
                r = {k: (v.strftime("%Y-%m-%d %H:%M:%S") if hasattr(v, "strftime") else v)
                     for k, v in zip(cols, row)}
                hits = _loads(r.pop("rag_hits_json", ""), [])
                calls = _loads(r.pop("tool_calls_json", ""), [])
                tr = _loads(r.pop("trace_json", ""), {})
                if not isinstance(hits, list):
                    hits = []
                if not isinstance(calls, list):
                    calls = []
                sources = []
                for h in hits:
                    src = str(h.get("source") or "") if isinstance(h, dict) else ""
                    if src and src not in sources:
                        sources.append(src)
                tool_names = []
                for c in calls:
                    nm = str(c.get("name") or c.get("tool") or "") if isinstance(c, dict) else ""
                    if nm and nm not in tool_names:
                        tool_names.append(nm)
                err = str(tr.get("error") or "") if isinstance(tr, dict) else ""
                r["hit_source"] = ",".join(sources) if sources else ("error" if err else "无")
                r["kb_hit_count"] = len(hits)
                r["tool_names"] = tool_names
                r["error"] = err
                items.append(r)
            out["items"] = items
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return out


def conversation_detail(trace_id):
    """单轮链路详情：按 spec 六节点组织。不要求口令。"""
    out = {"available": False, "found": False, "trace": None}
    if not db.mysql_enabled():
        return out
    conn = None
    try:
        conn = db._connect()
        out["available"] = True
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM chat_trace WHERE `id`=%s", (trace_id,))
            row = cur.fetchone()
            if not row:
                return out
            cols = [d[0] for d in cur.description]
            r = dict(zip(cols, row))
            try:
                entities = json.loads(r.get("entities_json") or "[]")
            except Exception:
                entities = []
            try:
                pre = entities.get("preprocessor", []) if isinstance(entities, dict) else []
                ents = entities.get("entities", []) if isinstance(entities, dict) else entities
            except Exception:
                pre, ents = [], []
            def load(key, default):
                try:
                    return json.loads(r.get(key) or json.dumps(default))
                except Exception:
                    return default
            out["trace"] = {
                "id": r.get("id"),
                "session_id": r.get("session_id"), "visitor_id": r.get("visitor_id"),
                "turn_index": r.get("turn_index"), "created_at": str(r.get("created_at") or ""),
                "input": {"raw": r.get("raw_input") or "", "normalized": r.get("normalized_input") or "",
                          "source": r.get("input_source") or "text"},
                "preprocess": pre,
                "recognize": {"intent": r.get("intent") or "",
                              "confidence": r.get("intent_confidence"),
                              "entities": ents, "ner": load("ner_json", [])},
                "route": {"scene": r.get("route_scene") or "", "reason": r.get("route_reason") or ""},
                "execution": {"scene_params": load("scene_params_json", {}),
                              "rag_hits": load("rag_hits_json", []),
                              "tool_calls": load("tool_calls_json", [])},
                "reply": {"text": r.get("reply") or "", "options": load("options_json", []),
                          "selected_option": r.get("selected_option") or "",
                          "total_ms": r.get("total_ms"), "trace": load("trace_json", {})},
            }
            out["found"] = True
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return out


_TREND_30D_CACHE = {"mtime": None, "data": []}


def _update_trend_30d():
    """近 30 天代码更新频率，按提交作者分为 moxie22、zkk-bot 与总线。

    更新日志数据文件按 mtime 复用解析结果，避免每次看板请求重复解析 81KB JSON。
    """
    try:
        import changelog_service
        st = os.stat(changelog_service.DATA_FILE)
        if _TREND_30D_CACHE["mtime"] == st.st_mtime_ns:
            return _TREND_30D_CACHE["data"]
        with open(changelog_service.DATA_FILE, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return _TREND_30D_CACHE["data"] or []
    days = raw.get("days") if isinstance(raw, dict) else None
    if not isinstance(days, list):
        return []
    by_date = {}
    for day in days:
        if not isinstance(day, dict):
            continue
        date = str(day.get("date") or "")
        items = day.get("items") or []
        counts = {"moxie22": 0, "zkk-bot": 0}
        for it in items:
            if not isinstance(it, dict):
                continue
            author = str(it.get("author") or "")
            if author in counts:
                counts[author] += 1
        counts["total"] = len(items)
        by_date[date] = counts
    today = datetime.date.today()
    out = []
    for i in range(29, -1, -1):
        d = (today - datetime.timedelta(days=i)).strftime("%Y-%m-%d")
        c = by_date.get(d, {"moxie22": 0, "zkk-bot": 0, "total": 0})
        out.append({"date": d, "moxie22": c["moxie22"], "zkk-bot": c["zkk-bot"], "total": c["total"]})
    _TREND_30D_CACHE["mtime"] = st.st_mtime_ns
    _TREND_30D_CACHE["data"] = out
    return out


def dashboard_stats(status=None):
    """聚合四看板数据，返回 spec 中 dashboard 对象。

    status 为可选的 build_status 结果，用于复用 tools/config/kb/ontology 数据；
    不传时自行读取。任一聚合失败返回空值，前端显示 `—`。
    """
    out = {
        "users": {"today_visitors": None, "total_visitors": None,
                  "today_sessions": None, "active_sessions": None,
                  "trend_7d": [], "trend_30d": [], "update_trend_30d": [], "entries": []},
        "service": {"today_rounds": None, "total_rounds": None,
                    "hit_rate": None, "avg_ms": None, "tool_calls": None,
                    "miss_rate": None},
        "products": {"total": None, "brands": None, "categories": None,
                     "image_rate": None, "vector_rate": None,
                     "ontology_count": None},
        "orchestration": {"tools_enabled": None, "tools_total": None,
                          "config_done": None, "config_total": None,
                          "kb_count": None, "doc_count": None,
                          "doc_parsed": None, "skill_calls": None,
                          "tool_calls": None},
    }
    out["users"]["update_trend_30d"] = _update_trend_30d()
    try:
        import skill_center
        out["orchestration"]["skill_calls"] = int(skill_center.usage_stats().get("total_calls") or 0)
    except Exception:
        pass
    try:
        out["orchestration"]["tool_calls"] = sum(int(v or 0) for v in tool_call_counts().values())
    except Exception:
        pass
    if not db.mysql_enabled():
        return out
    conn = None
    try:
        conn = db._connect()
        with conn.cursor() as cur:
            # ---- 系统运行看板 ----
            out["users"]["today_visitors"] = _scalar(
                cur, "SELECT COUNT(DISTINCT `visitor_id`) FROM visitor_session "
                     "WHERE `started_at`>=CURDATE() AND `started_at`<CURDATE()+INTERVAL 1 DAY")
            out["users"]["total_visitors"] = _scalar(
                cur, "SELECT COUNT(DISTINCT `visitor_id`) FROM visitor_session")
            out["users"]["today_sessions"] = _scalar(
                cur, "SELECT COUNT(*) FROM visitor_session WHERE `started_at`>=CURDATE() AND `started_at`<CURDATE()+INTERVAL 1 DAY")
            out["users"]["active_sessions"] = _scalar(
                cur, "SELECT COUNT(*) FROM visitor_session WHERE `last_active_at`>=DATE_SUB(NOW(), INTERVAL 30 MINUTE)")
            try:
                cur.execute(
                    "SELECT DATE_FORMAT(`started_at`,'%m-%d') AS d, "
                    "COUNT(DISTINCT `visitor_id`) AS n FROM visitor_session "
                    "WHERE `started_at`>=DATE_SUB(CURDATE(), INTERVAL 6 DAY) "
                    "GROUP BY d ORDER BY d")
                counts = {r[0]: int(r[1]) for r in cur.fetchall()}
                today = datetime.date.today()
                dates = [(today - datetime.timedelta(days=i)).strftime("%m-%d")
                         for i in range(6, -1, -1)]
                out["users"]["trend_7d"] = [
                    {"date": day, "count": counts.get(day, 0)} for day in dates]
            except Exception:
                pass
            try:
                cur.execute(
                    "SELECT DATE_FORMAT(`started_at`,'%m-%d') AS d, "
                    "COUNT(DISTINCT `visitor_id`) AS n FROM visitor_session "
                    "WHERE `started_at`>=DATE_SUB(CURDATE(), INTERVAL 29 DAY) "
                    "GROUP BY d ORDER BY d")
                counts = {r[0]: int(r[1]) for r in cur.fetchall()}
                today = datetime.date.today()
                dates = [(today - datetime.timedelta(days=i)).strftime("%m-%d")
                         for i in range(29, -1, -1)]
                out["users"]["trend_30d"] = [
                    {"date": day, "count": counts.get(day, 0)} for day in dates]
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
            # 命中率分母按 026 口径收窄：仅商品查询与业务知识查询；
            # 历史行 scene/intent 为空时按旧口径计入分母（视为业务查询）。
            denom = ("(`intent` IN ('product_query','knowledge_query')) "
                     "OR (`scene`='' AND `intent`='')")
            tot = _scalar(cur, "SELECT COUNT(*) FROM chat_log WHERE `asked_at`>=CURDATE() AND `asked_at`<CURDATE()+INTERVAL 1 DAY")
            hits = _scalar(cur, "SELECT COUNT(*) FROM chat_log WHERE `asked_at`>=CURDATE() AND `asked_at`<CURDATE()+INTERVAL 1 DAY AND `hit`=1")
            out["service"]["today_rounds"] = tot
            out["service"]["total_rounds"] = _scalar(cur, "SELECT COUNT(*) FROM chat_log")
            d_tot = _scalar(cur, "SELECT COUNT(*) FROM chat_log WHERE `asked_at`>=CURDATE() AND `asked_at`<CURDATE()+INTERVAL 1 DAY "
                                 "AND (" + denom + ")")
            d_hit = _scalar(cur, "SELECT COUNT(*) FROM chat_log WHERE `asked_at`>=CURDATE() AND `asked_at`<CURDATE()+INTERVAL 1 DAY "
                                 "AND `hit`=1 AND (" + denom + ")")
            d_tot = int(d_tot or 0)
            d_hit = int(d_hit or 0)
            out["service"]["hit_rate"] = round(d_hit / d_tot * 100, 1) if d_tot else 0
            out["service"]["miss_rate"] = round((d_tot - d_hit) / d_tot * 100, 1) if d_tot else 0
            avg = _scalar(cur, "SELECT AVG(`total_ms`) FROM chat_log WHERE `asked_at`>=CURDATE() AND `asked_at`<CURDATE()+INTERVAL 1 DAY")
            out["service"]["avg_ms"] = round(avg) if avg is not None else 0
            try:
                cur.execute("SELECT `tool_calls` FROM chat_log WHERE `asked_at`>=CURDATE() AND `asked_at`<CURDATE()+INTERVAL 1 DAY")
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
            idx = db.ensure_ontology_search_index()
            out["products"]["ontology_count"] = (len(idx) if idx is not None
                                                 else _scalar(cur, "SELECT COUNT(*) FROM ontology"))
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


TOOL_COUNT_CACHE_KEY = "cs:tool:call_counts"
TOOL_EXT_COUNTS_KEY = "cs:tool:ext_counts"
TOOL_EXT_RECORD_PREFIX = "cs:tool:ext:"
TOOL_EXT_KEEP = 200
TOOL_EXT_TTL = 30 * 86400
TOOL_COUNT_CACHE_TTL = 60
TOOL_RECORD_SCAN_LIMIT = 1000


def _ext_counts():
    """视频提取等智能体直接触发的工具调用计数，来源 Redis，不污染 chat_log。"""
    try:
        client = db._redis()
        if client is None:
            return {}
        raw = client.hgetall(TOOL_EXT_COUNTS_KEY) or {}
        return {k.decode("utf-8", "ignore") if isinstance(k, bytes) else str(k):
                int(v) for k, v in raw.items()}
    except Exception:
        return {}


def _ext_records(name, limit):
    try:
        client = db._redis()
        if client is None:
            return []
        raw = client.lrange(TOOL_EXT_RECORD_PREFIX + str(name), 0, limit - 1) or []
        out = []
        for item in raw:
            try:
                d = json.loads(item.decode("utf-8", "ignore") if isinstance(item, bytes) else item)
            except Exception:
                continue
            d.setdefault("session_id", "")
            d.setdefault("visitor_id", "")
            out.append(d)
        return out
    except Exception:
        return []


def record_tool_call(name, params=None, result=None, question="", visitor_id=""):
    """记录非对话链路直接触发的工具调用（视频提取智能体），供工具中心统计。"""
    name = str(name or "").strip()
    if not name:
        return
    ok = bool(result.get("ok")) if isinstance(result, dict) else False
    err = result.get("error", "") if isinstance(result, dict) else ""
    summary = json.dumps(result, ensure_ascii=False) if result is not None else ""
    row = {
        "id": "ext-" + uuid.uuid4().hex[:12],
        "time": _now().strftime("%Y-%m-%d %H:%M:%S"),
        "session_id": "",
        "visitor_id": str(visitor_id or "")[:64],
        "question": str(question or "")[:300],
        "params": params if isinstance(params, dict) else {},
        "ok": ok,
        "error": str(err or "")[:200],
        "result_summary": summary[:300],
    }
    try:
        client = db._redis()
        if client is None:
            return
        key = TOOL_EXT_RECORD_PREFIX + name
        client.lpush(key, json.dumps(row, ensure_ascii=False))
        client.ltrim(key, 0, TOOL_EXT_KEEP - 1)
        client.expire(key, TOOL_EXT_TTL)
        client.hincrby(TOOL_EXT_COUNTS_KEY, name, 1)
        client.expire(TOOL_EXT_COUNTS_KEY, TOOL_EXT_TTL)
        client.delete(TOOL_COUNT_CACHE_KEY)
    except Exception:
        pass


def tool_call_counts():
    """按工具汇总实际调用次数，来源 chat_log.tool_calls 与智能体直接调用，Redis 缓存 60 秒。"""
    ext = _ext_counts()
    try:
        client = db._redis()
        if client is not None:
            raw = client.get(TOOL_COUNT_CACHE_KEY)
            if raw:
                cached = json.loads(raw or "{}")
                for k, v in ext.items():
                    cached[k] = cached.get(k, 0) + v
                return cached
    except Exception:
        client = None
    counts = {}
    conn = None
    try:
        conn = db._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT `tool_calls` FROM chat_log")
            for (raw,) in cur.fetchall():
                try:
                    arr = json.loads(raw or "[]")
                except Exception:
                    continue
                for tc in arr:
                    if isinstance(tc, dict) and tc.get("name"):
                        nm = str(tc["name"])
                        counts[nm] = counts.get(nm, 0) + 1
    except Exception:
        return {}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    for k, v in ext.items():
        counts[k] = counts.get(k, 0) + v
    try:
        if client is not None:
            base_counts = {k: v for k, v in counts.items() if k not in ext}
            client.setex(TOOL_COUNT_CACHE_KEY, TOOL_COUNT_CACHE_TTL,
                         json.dumps(base_counts, ensure_ascii=False))
    except Exception:
        pass
    return counts


def tool_call_records(name, limit=50):
    """返回指定工具最近的实际调用明细，按对话轮次倒序。"""
    name = str(name or "").strip()
    if not name:
        return []
    limit = max(1, min(100, int(limit or 50)))
    ext_rows = list(_ext_records(name, limit))
    rows = []
    conn = None
    try:
        conn = db._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `id`,`session_id`,`visitor_id`,`asked_at`,`question`,`total_ms`,`tool_calls` "
                "FROM chat_log ORDER BY `asked_at` DESC, `id` DESC LIMIT %s",
                (TOOL_RECORD_SCAN_LIMIT,))
            for rid, sid, vid, asked_at, question, total_ms, raw in cur.fetchall():
                try:
                    arr = json.loads(raw or "[]")
                except Exception:
                    continue
                for tc in arr:
                    if not isinstance(tc, dict) or tc.get("name") != name:
                        continue
                    result = tc.get("result")
                    ok = bool(result.get("ok")) if isinstance(result, dict) else False
                    err = result.get("error", "") if isinstance(result, dict) else ""
                    summary = json.dumps(result, ensure_ascii=False) if result is not None else ""
                    rows.append({
                        "id": rid,
                        "time": asked_at.strftime("%Y-%m-%d %H:%M:%S") if hasattr(asked_at, "strftime") else str(asked_at),
                        "session_id": sid or "",
                        "visitor_id": vid or "",
                        "question": (question or "")[:300],
                        "params": tc.get("params") or {},
                        "ok": ok,
                        "error": str(err or "")[:200],
                        "result_summary": summary[:300],
                    })
                    if len(rows) >= limit:
                        break
                if len(rows) >= limit:
                    break
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return sorted(ext_rows + rows, key=lambda r: r.get("time", ""), reverse=True)[:limit]
