# -*- coding: utf-8 -*-
"""对话编排核心：从 server.py 的 _handle_chat 原样抽取为纯函数。

业务逻辑不改，只把依赖注入为参数，方便对话服务独立调用：
- send(status, body) 由服务的响应方法提供
- load_config / call_model / tools / rag / kb 路径由 common 与本模块提供
"""
import json
import re
import time
import urllib.error
import urllib.parse

from common import (
    KB_FILE, DEEPSEEK_KEY, MAX_TOOL_ROUNDS,
    SEMANTIC_SEARCH, FILE_SERVICE, load_config, call_model,
)
import tools
import rag
import visitlog
import intent_router
import agent_prompt
import skill_center


def extract_options(text, max_count=4):
    """从模型回复末尾解析「选项：标签」行，返回 (去掉选项行的正文, [{label,value}])。
    选项数受配置上限约束，模型只给 1 个或 0 个时不再补齐。"""
    lines = str(text or "").split("\n")
    opts = []
    cut = len(lines)
    while cut > 0:
        m = re.match(r"^\s*选项\s*[:：]\s*(.+?)\s*$", lines[cut - 1])
        if not m or not m.group(1):
            break
        label = m.group(1).strip()
        if label not in [o["label"] for o in opts]:
            opts.append({"label": label, "value": label})
        cut -= 1
    try:
        limit = max(0, min(5, int(max_count)))
    except (TypeError, ValueError):
        limit = 4
    opts.reverse()
    opts = opts[:limit]
    if not opts:
        return str(text or ""), []
    body = "\n".join(lines[:cut]).rstrip()
    return body, opts


_PHANTOM_CARD_RE = re.compile(
    r"(商品卡片|下方卡片|已为您找到|已找到符合|已找到该商品|已找到.*?商品)"
)


def strip_phantom_card_claims(text):
    """没有商品卡片产出时，移除声称已找到商品或指向卡片的句子。"""
    text = str(text or "")
    if not text or not _PHANTOM_CARD_RE.search(text):
        return text
    kept = [line for line in text.splitlines()
            if not _PHANTOM_CARD_RE.search(line)]
    return "\n".join(kept).strip()


PRODUCT_RECOMMEND_LIMIT = 3

_PRODUCT_SYNONYMS = {
    "排插": ("接线板", "插线板", "插座总控", "电源插座"),
    "插座": ("排插", "接线板", "插线板", "插座总控"),
    "接线板": ("排插", "插线板", "插座总控", "插座"),
    "插线板": ("排插", "接线板", "插座总控", "插座"),
}

_STOP_PHRASES = (
    "我想买一个", "我想买个", "我想买", "我要买一个", "我要买个", "我要买",
    "帮我推荐", "帮我找", "帮我查", "推荐一下", "推荐几个", "推荐",
    "请问一下", "请问", "有没有", "有吗", "买一个", "买个", "买",
    "一下", "一个", "哪些", "什么", "怎么", "如何", "可以", "能",
    "吗", "呢", "啊", "呀", "吧", "的", "了", "最", "合适", "合理",
)


def _question_terms(text):
    """从用户问题提取用于商品相关性打分的词项：(词, 是否同义词)。"""
    s = str(text or "").lower()
    for phrase in _STOP_PHRASES:
        s = s.replace(phrase, " ")
    raw = re.findall(r"[a-z0-9][a-z0-9\-_/]*|[\u4e00-\u9fff]+", s, re.U)
    terms = []
    seen = set()

    def add(word, synonym=False):
        w = str(word or "").strip().lower()
        if len(w) < 2 or w in seen:
            return
        seen.add(w)
        terms.append((w, synonym))

    for part in raw:
        if re.search(r"\d", part) or re.match(r"^[a-z]+$", part):
            add(part, False)
            continue
        add(part, False)
        for n in range(2, min(len(part), 6) + 1):
            for i in range(len(part) - n + 1):
                add(part[i:i + n], False)
    for word, _ in list(terms):
        for key, syns in _PRODUCT_SYNONYMS.items():
            if key in word:
                for syn in syns:
                    add(syn, True)
    return terms


def _score_product(item, terms):
    """按用户词项与商品字段的命中强度打分，型号/编码命中权重最高。"""
    name = " ".join(str(item.get(k) or "") for k in ("name", "title", "stdTitle")).lower()
    cat = " ".join(str(item.get(k) or "") for k in ("category", "categoryName", "categoryPath")).lower()
    brand = str(item.get("brand") or "").lower()
    attrs = " ".join(
        "%s %s" % (a.get("name", ""), a.get("value", ""))
        for a in (item.get("attrs") or []) if isinstance(a, dict)
    ).lower()
    code = str(item.get("id") or item.get("code") or "").lower()
    score = 0
    for word, synonym in terms:
        w = 0.65 if synonym else 1.0
        if word in name:
            score += 12 * w
        if word in cat:
            score += 6 * w
        if word in brand:
            score += 5 * w
        if word in attrs:
            score += 4 * w
        if word in code:
            score += 10 * w
    return round(score, 2)


_CATEGORY_WORDS = frozenset(
    ["排插", "插座", "接线板", "插线板", "插座总控", "电源插座"]
)


def _product_hay(item):
    parts = [
        item.get("name"), item.get("title"), item.get("stdTitle"),
        item.get("category"), item.get("categoryName"), item.get("categoryPath"),
    ]
    parts.extend(
        "%s %s" % (a.get("name", ""), a.get("value", ""))
        for a in (item.get("attrs") or []) if isinstance(a, dict)
    )
    return " ".join(str(p or "") for p in parts).lower()


def _filter_by_category(items, terms):
    """用户明确提到品类词时，只保留命中该品类（含同义）的商品。"""
    must = [w for w, syn in terms if not syn and w in _CATEGORY_WORDS]
    if not must:
        return items
    kept = [it for it in items if any(w in _product_hay(it) for w in must)]
    return kept or items


def _product_images():
    """返回商品图片映射：{商品编码: 图片地址}，兼容内嵌 data URL 的 images 表。"""
    try:
        import product_center
        doc = product_center._load_doc()
        out = {}
        for it in (doc.get("items") or []):
            if isinstance(it, dict):
                img = it.get("image")
                if img:
                    out[str(it.get("id") or "")] = img
        for key, val in (doc.get("images") or {}).items():
            out.setdefault(str(key), val)
        return out
    except Exception:
        return {}


def _product_card_from_item(item, images=None):
    """工具未带卡片时，从商品条目兜底生成客服商品卡片。"""
    code = str(item.get("id") or item.get("code") or "")
    img = str(item.get("image") or "")
    if not img:
        img = str((images or {}).get(code) or "")
    if img.startswith("data:image/"):
        img = ""
        for key, val in (images or {}).items():
            if val == img:
                img = "/api/products/image?key=" + urllib.parse.quote(str(key))
                break
    return {
        "type": "product",
        "title": item.get("title") or item.get("stdTitle") or item.get("name") or "",
        "image": img,
        "code": item.get("id") or item.get("code") or "",
        "brand": item.get("brand") or "",
        "category": item.get("categoryName") or item.get("category") or "",
        "price": None,
    }


def rank_products_result(result, question="", limit=PRODUCT_RECOMMEND_LIMIT):
    """对商品查询结果按相关性打分，取最合理的 limit 个并补齐卡片。"""
    if not isinstance(result, dict) or result.get("ok") is not True:
        return result
    items = result.get("items") or []
    if not items:
        return result
    terms = _question_terms(question)
    candidates = _filter_by_category(items, terms)
    ranked = sorted(enumerate(candidates), key=lambda x: (-_score_product(x[1], terms), x[0]))
    top = [it for _, it in ranked[:limit]]
    out = dict(result)
    out["items"] = top
    existing = {}
    for c in (result.get("cards") or []):
        if isinstance(c, dict):
            key = c.get("code") or c.get("id") or ""
            if key:
                existing[key] = c
    top_codes = [str(it.get('id') or it.get('code') or '') for it in top]
    images = _product_images() if any(code not in existing for code in top_codes) else None
    cards = []
    for it in top:
        code = str(it.get("id") or it.get("code") or "")
        cards.append(existing.get(code) or _product_card_from_item(it, images))
    out["cards"] = cards[:limit]
    return out


def rank_collected_cards(cards, question="", limit=PRODUCT_RECOMMEND_LIMIT):
    """多轮工具累计的卡片去重、按用户问题统一重排，最多保留 limit 个。"""
    if not cards:
        return cards
    terms = _question_terms(question)
    seen = set()
    unique = []
    for card in cards:
        key = str(card.get("code") or card.get("id") or card.get("title") or "")
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        unique.append(card)
    candidates = _filter_by_category(unique, terms)
    ranked = sorted(enumerate(candidates), key=lambda x: (-_score_product(x[1], terms), x[0]))
    return [c for _, c in ranked[:limit]]


def execute_tool(name, params, question=""):
    """执行工具；商品查询整串未命中时按词降级重试，返回 (结果, 实际参数)。"""
    probe_params = dict(params or {})
    if name == "query_products":
        probe_params["limit"] = 20
    result = tools.execute(name, probe_params)
    if name != "query_products" or not isinstance(result, dict) or result.get("ok") is not True:
        return result, probe_params
    if (result.get("total") or 0) > 0:
        return rank_products_result(result, question), probe_params
    q = str(probe_params.get("query") or probe_params.get("q") or "").strip()
    if not q:
        return result, probe_params
    parts = re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]+", q)
    models = [p for p in parts if re.search(r"\d", p)]
    candidates = list(models)
    for n in range(len(parts) - 1, 0, -1):
        cand = " ".join(parts[:n])
        if cand not in candidates:
            candidates.append(cand)
    for part in parts:
        if part not in candidates:
            candidates.append(part)
    for cand in candidates:
        if cand == q:
            continue
        probe = dict(probe_params)
        probe["query"] = cand
        probe.pop("q", None)
        retry = tools.execute(name, probe)
        if isinstance(retry, dict) and retry.get("ok") and (retry.get("total") or 0) > 0:
            return rank_products_result(retry, question), probe
    return result, probe_params


def handle_chat(data, send):
    """处理一次 /api/chat 请求。send 为 (status, body) -> None 的响应回调。"""
    if not DEEPSEEK_KEY:
        send(500, {"error": "server DEEPSEEK_KEY not set"})
        return
    cfg = load_config()
    messages = data.get("messages", [])
    visitor_id = str(data.get("visitor_id", "") or "")
    entry = str(data.get("entry", "") or "")
    session_id = visitlog.ensure_session(visitor_id, entry)
    if not isinstance(messages, list) or not messages:
        send(400, {"error": "messages required"})
        return

    agent_cfg = ((cfg.get("agents") or {}).get(agent_prompt.AGENT_ID)
                 or agent_prompt.default_agent(scenes=cfg.get("scenes") or {}))
    if not agent_cfg.get("enabled", True):
        disabled_assembly = agent_prompt.assemble(cfg, "", disabled=True)
        disabled_trace = {"total_ms": 0, "rounds": [],
                          "prompt_assembly": disabled_assembly}
        disabled_body = {
            "reply": "客服智能体已停用，请稍后再试", "tool_calls": [],
            "kb_source": "无", "kb_hits": [], "trace": disabled_trace,
            "cards": [], "route": {"scene": "", "intent": "", "confidence": 0,
                                   "entities": [], "ner": [], "reason": "智能体已停用",
                                   "options": [], "selected_option": ""},
        }
        visitlog.log_trace(
            session_id=session_id, visitor_id=visitor_id,
            raw_input="", normalized_input="", input_source="text",
            intent="", intent_confidence=0, entities=[], ner=[],
            route_scene="", route_reason="智能体已停用",
            scene_params={}, rag_hits=[], tool_calls=[],
            reply=disabled_body["reply"], options=[], selected_option="",
            trace=disabled_trace, total_ms=0, preprocessor_rules=[], cfg=cfg,
            attachments=[])
        send(200, disabled_body)
        return

    enabled = set(cfg.get("tools_enabled", []))
    last_user = ""
    for m in reversed(messages):
        if isinstance(m, dict) and m.get("role") == "user":
            last_user = str(m.get("content", ""))
            break
    # 技能编排：命中启用技能后，按编排联动工具集合与提示词，未命中时沿用原应答链路
    matched_skill, skill_match = skill_center.match_skill(last_user, skill_center.get_skills(cfg))
    skill_info = None
    skill_block = ""
    if matched_skill:
        compiled = skill_center.compile_graph(matched_skill)
        skill_block = skill_center.build_prompt_block(matched_skill, compiled)
        enabled = enabled | set(compiled["tools"])
        skill_info = {
            "id": matched_skill["id"],
            "name": matched_skill["name"],
            "match_reason": skill_match.get("reason", ""),
            "tools": compiled["tools"],
            "steps": [{"order": st["order"], "name": st["name"],
                       "type": st["type"], "tool": st["tool"]}
                      for st in compiled["steps"]],
        }

    input_source = str(data.get("input_source", "text") or "text")
    selected_option = str(data.get("selected_option", "") or "")
    attachments = []
    for m in reversed(messages):
        if isinstance(m, dict) and m.get("role") == "user":
            atts = m.get("attachments")
            if isinstance(atts, list):
                attachments = [
                    {"fileId": a.get("fileId"), "name": str(a.get("name") or ""),
                     "size": a.get("size"), "mime": str(a.get("mime") or ""),
                     "url": str(a.get("url") or "")}
                    for a in atts if isinstance(a, dict)
                ][:9]
            break

    # ---- ① 预处理 → ② 识别 → ③ 路由 ----
    pre = intent_router.preprocess(last_user, cfg)
    normalized = pre["normalized"]
    rec = intent_router.recognize(normalized, cfg)
    decision = intent_router.route(rec["intent"], rec["confidence"],
                                   rec["entities"], rec["ner"], cfg)
    scene = decision["scene"]
    scene_cfg = ((cfg.get("scenes") or {}).get(
        "chitchat" if scene == "chitchat" else "clarify" if scene == "clarify" else "query") or {})
    scene_hit = dict(cfg)
    scene_hit["temperature"] = scene_cfg.get("temperature", cfg.get("temperature", 0.3))
    scene_hit["max_tokens"] = scene_cfg.get("max_tokens", cfg.get("max_tokens", 800))
    if scene == "chitchat":
        try:
            # 工具下发后高温度闲聊容易输出失稳文本，限制上限
            scene_hit["temperature"] = min(float(scene_hit["temperature"]), 0.8)
        except (TypeError, ValueError):
            scene_hit["temperature"] = 0.8
    if scene == "clarify":
        try:
            # 澄清场景原先按 400  tokens 配置；开放工具后需要留出多轮工具调用与回答空间
            scene_hit["max_tokens"] = max(int(scene_hit["max_tokens"]), 600)
        except (TypeError, ValueError):
            scene_hit["max_tokens"] = 800
    # 场景只决定回复风格与是否输出澄清选项；知识库检索与工具下发不做场景截断，
    # 由模型依据当前工具能力自主判断该查什么、是否组合多个工具。
    kb_items = rag.load(KB_FILE)
    semantic_used = False
    doc_enabled = bool(FILE_SERVICE and SEMANTIC_SEARCH)
    if scene != "chitchat" and normalized.strip():
        if SEMANTIC_SEARCH:
            hits = rag.all_search(normalized, kb_items, top_k=3, doc_enabled=doc_enabled)
            semantic_used = any(h.get("source") in ("semantic", "both") for h in hits)
        else:
            hits = rag.search(normalized, kb_items, top_k=3)
    else:
        hits = []
    kb_source = "知识库" if hits else "无"
    if SEMANTIC_SEARCH and not semantic_used:
        kb_source = "literal(fallback)"
    options = []
    schemas = tools.schemas(enabled)
    assembly = agent_prompt.assemble(
        cfg, scene, hits=hits,
        options_count=scene_cfg.get("options_count", 4),
        tool_schemas=schemas, enabled_tools=enabled,
        attachments=attachments, intent=rec["intent"],
        agent_override=agent_cfg)
    system = assembly["system"]
    if skill_block:
        system = system + "\n\n" + skill_block
    assembly["skill"] = skill_info
    full = [{"role": "system", "content": system}] + list(messages)

    calls_log = []
    collected_cards = []
    kb_log = [{"id": h.get("id"), "title": h.get("title"), "score": h.get("score"),
               "source": h.get("source"), "semantic_score": h.get("semantic_score"),
               "rrf_score": h.get("rrf_score"), "file_name": h.get("file_name"),
               "chunk_index": h.get("chunk_index")}
              for h in hits]
    trace_rounds = []
    usage_total = {"prompt": 0, "completion": 0, "total": 0}
    usage_known = False
    req_started = time.time()

    def finish(reply, status=200):
        total_ms = round((time.time() - req_started) * 1000)
        trace = {
            "total_ms": total_ms,
            "rounds": trace_rounds,
            "usage": usage_total if usage_known else
                     {"prompt": None, "completion": None, "total": None,
                      "note": "接口未提供 token 用量"},
            "prompt_assembly": {k: v for k, v in assembly.items() if k != "system"},
        }
        if attachments:
            trace["attachments"] = attachments
        collected_cards[:] = rank_collected_cards(collected_cards, last_user)
        if skill_info:
            trace["skill"] = skill_info
        # 澄清场景：只呈现模型按当前工具能力生成的「选项：xx」，解析不到就不凑选项；
        # 已经查出商品卡片时不再抛回选项，由答案本身收尾。
        if scene == "clarify":
            clean_reply, final_options = extract_options(reply, scene_cfg.get("options_count", 4))
            if collected_cards:
                final_options = []
            if final_options or collected_cards:
                reply = clean_reply
        else:
            final_options = []
        # 没有实际商品卡片时，剔除模型凭空宣称已找到商品或指向卡片的句子
        stripped = False
        if not collected_cards:
            cleaned = strip_phantom_card_claims(reply)
            stripped = cleaned != reply
            reply = cleaned
            if not reply.strip():
                reply = ("暂时没有查到匹配的具体商品，可以换个品牌、型号或类目再试。"
                         if calls_log else
                         "暂时没有查到匹配的具体商品，请补充品牌、型号或预算等条件。")
                stripped = True
        trace["output_guard"] = {"phantom_card_claim_stripped": stripped}
        # 落库只服务统计看板与对话管理，失败静默忽略，不影响应答
        visitlog.log_chat(session_id, visitor_id, last_user, bool(hits),
                          kb_source, total_ms, calls_log, scene=scene, intent=rec["intent"])
        visitlog.log_trace(
            session_id=session_id, visitor_id=visitor_id,
            raw_input=last_user, normalized_input=normalized, input_source=input_source,
            intent=rec["intent"], intent_confidence=rec["confidence"],
            entities=rec["entities"], ner=rec["ner"],
            route_scene=scene, route_reason=decision["reason"],
            scene_params=scene_cfg, rag_hits=kb_log, tool_calls=calls_log,
            reply=reply, options=final_options, selected_option=selected_option,
            trace=trace, total_ms=total_ms, preprocessor_rules=pre["rules"], cfg=cfg,
            attachments=attachments)
        route_body = {
            "scene": scene, "intent": rec["intent"], "confidence": rec["confidence"],
            "entities": rec["entities"], "ner": rec["ner"],
            "reason": decision["reason"], "options": final_options,
            "selected_option": selected_option,
        }
        body = {"reply": reply, "tool_calls": calls_log,
                "kb_source": kb_source, "kb_hits": kb_log, "trace": trace,
                "cards": collected_cards, "route": route_body}
        send(status, body)

    try:
        for round_i in range(MAX_TOOL_ROUNDS):
            round_started = time.time()
            input_snapshot = [
                {"role": m.get("role", ""), "content": m.get("content", "")}
                for m in full
            ]
            assistant, usage, model_ms = call_model(full, schemas, scene_hit)
            tool_calls = assistant.get("tool_calls") or []

            if usage.get("total") is not None:
                usage_known = True
                for k in ("prompt", "completion", "total"):
                    usage_total[k] = (usage_total[k] or 0) + (usage[k] or 0)

            tool_logs = []
            if not tool_calls:
                reply = assistant.get("content") or ""
                trace_rounds.append({
                    "round": round_i + 1,
                    "input": input_snapshot,
                    "output": reply,
                    "tool_calls": [],
                    "model_ms": model_ms,
                    "round_ms": round((time.time() - round_started) * 1000),
                })
                finish(reply)
                return

            full.append({
                "role": "assistant",
                "content": assistant.get("content") or "",
                "tool_calls": tool_calls,
            })
            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                try:
                    params = json.loads(fn.get("arguments") or "{}")
                except Exception:
                    params = {}
                tool_started = time.time()
                result, params = execute_tool(name, params, last_user)
                tool_ms = round((time.time() - tool_started) * 1000)
                if isinstance(result, dict) and result.get("ok"):
                    data = result.get("data") if isinstance(result.get("data"), dict) else {}
                    card = data.get("card") or result.get("card")
                    if isinstance(card, dict) and card.get("type") and len(collected_cards) < 6:
                        collected_cards.append(card)
                    for c in (data.get("cards") or result.get("cards") or []):
                        if isinstance(c, dict) and c.get("type") and len(collected_cards) < 6:
                            collected_cards.append(c)
                calls_log.append({"name": name, "params": params, "result": result})
                tool_logs.append({"name": name, "params": params,
                                  "result": result, "ms": tool_ms})
                print("  [tool round %d] %s %s -> %s" % (
                    round_i + 1, name, json.dumps(params, ensure_ascii=False),
                    "OK" if result.get("ok") else result.get("error")))
                full.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", ""),
                    "content": json.dumps(result, ensure_ascii=False),
                })
            trace_rounds.append({
                "round": round_i + 1,
                "input": input_snapshot,
                "output": assistant.get("content") or "",
                "tool_calls": tool_logs,
                "model_ms": model_ms,
                "round_ms": round((time.time() - round_started) * 1000),
            })
        finish("抱歉，这个问题调用工具次数过多，请换个说法再试。")
    except (urllib.error.HTTPError, Exception) as e:
        if isinstance(e, urllib.error.HTTPError):
            detail = e.read().decode("utf-8", "ignore")[:300]
            err_text = "model api error %s: %s" % (e.code, detail)
        else:
            detail = ""
            err_text = "model api failed: " + str(e)[:300]
        # 失败轮次同样留痕，便于在对话管理里追查失败原因
        fail_ms = int((time.time() - req_started) * 1000)
        fail_trace = {"error": err_text, "rounds": [], "status": 502}
        visitlog.log_chat(session_id, visitor_id, last_user, False, "error",
                          fail_ms, [], scene=scene, intent=rec["intent"])
        visitlog.log_trace(
            session_id=session_id, visitor_id=visitor_id,
            raw_input=last_user, normalized_input=normalized, input_source=input_source,
            intent=rec["intent"], intent_confidence=rec["confidence"],
            entities=rec["entities"], ner=rec["ner"],
            route_scene="error", route_reason=err_text[:255],
            scene_params=scene_cfg, rag_hits=[], tool_calls=[],
            reply=err_text, options=[], selected_option="",
            trace=fail_trace, total_ms=fail_ms, preprocessor_rules=pre["rules"], cfg=cfg,
            attachments=attachments)
        send(502, {"error": err_text if not isinstance(e, urllib.error.HTTPError)
                   else "model api error " + str(e.code), "detail": detail if isinstance(e, urllib.error.HTTPError) else ""})
