# -*- coding: utf-8 -*-
"""商品导购智能体：只读商品库检索候选，再交给大模型生成推荐与对比。

代码负责查库、过滤和拼装真实商品字段；模型只能基于本轮候选回答。
不写商品库、治理数据或本体数据。
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

import product_center as pc
from common import tls_context
import product_guide_prompt as guide_prompt

MAX_CANDIDATES = 8
MAX_HISTORY = 8
MAX_HISTORY_CHARS = 1500
MODEL_URL = "https://api.deepseek.com/chat/completions"
MODEL_NAME = "deepseek-chat"

_GENERIC_TERMS = {
    "推荐", "商品", "产品", "一款", "几款", "一下", "适合", "合适", "需要", "想要",
    "找", "有没有", "哪个", "什么", "怎么", "请", "帮我", "用于", "可以", "比较",
    "一点", "以及", "或者", "还是", "有哪些", "要求", "支持", "使用", "哪个好",
    "好一点", "便宜", "这个", "那个", "这些", "那些", "我们", "你们", "他们",
    "的话", "一个", "一些", "有点", "一点", "东西", "看看", "查看", "了解",
    "以及", "并且", "而且", "但是", "如果", "因为", "所以", "然后", "还有",
    "工程", "工业", "专业", "专用", "设备", "用品", "配件", "系列", "型号", "规格",
}
_ANY_RE = re.compile(r"(随便|不限|都行|都可以|任意|没要求|无所谓|你看着|你决定|帮我挑|看着推荐)")
_PRICE_RE = re.compile(r"(多少钱|价格|价位|报价|便宜|贵不贵|预算|优惠)")
_STOCK_RE = re.compile(r"(库存|现货|有货吗|缺货|销量|卖得怎么样)")
_GENERIC_STRIP = sorted({
    "随便推荐", "帮我推荐", "推荐几款", "推荐一些", "推荐点", "推荐一下", "随便",
    "不限", "都行", "都可以", "任意", "没要求", "无所谓", "你看着", "你决定", "帮我挑",
    "几款", "一款", "一些", "一下", "商品", "产品", "看看", "推荐", "帮我", "需要",
    "想要", "有没有", "什么", "哪个", "怎么", "可以", "适合", "合适", "使用", "用于",
    "工程", "工业", "专业", "专用", "设备", "用品", "配件", "系列", "型号", "规格",
    "的", "了", "吧", "吗", "呢", "和", "与", "或", "有", "啊",
}, key=len, reverse=True)


def _has_substantive_terms(message):
    """去掉“随便推荐几款”等泛化说法后，是否还有具体品类/品牌/用途条件。"""
    s = re.sub(r"[^\u4e00-\u9fa5a-z0-9]+", "", str(message or "").lower())
    for w in _GENERIC_STRIP:
        s = s.replace(w, "")
    return len(s) >= 2


def _safe_text(value, limit=600):
    s = re.sub(r"\s+", " ", str(value or "")).strip()
    return s[:limit]


def _clean_history(history):
    out = []
    if not isinstance(history, list):
        return out
    for item in history[-MAX_HISTORY:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip().lower()
        if role not in ("user", "assistant"):
            continue
        content = _safe_text(item.get("content"), MAX_HISTORY_CHARS)
        if content:
            out.append({"role": role, "content": content})
    return out


def _clean_id_list(values, limit=10):
    out = []
    if not isinstance(values, list):
        return out
    for v in values:
        s = str(v or "").strip()
        if s and s not in out:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def _load_catalog():
    """读取商品中心当前商品库（只读），统一归一化为标准字段。"""
    doc = pc._load_doc() or {}
    items = doc.get("items") or []
    out = []
    for raw in items:
        try:
            it = pc._normalize(raw)
        except Exception:
            continue
        if it.get("id"):
            out.append(it)
    return out


def _attr_list(item):
    attrs = []
    for a in item.get("attrs") or []:
        if not isinstance(a, dict):
            continue
        name = _safe_text(a.get("name"), 60)
        value = _safe_text(a.get("value"), 160)
        if name and value:
            attrs.append({"name": name, "value": value})
    return attrs


def _category_label(item):
    return _safe_text(item.get("categoryPath") or item.get("categoryName") or item.get("category"), 160)


def _title_label(item):
    return _safe_text(item.get("stdTitle") or item.get("title") or item.get("name"), 240)


def _product_view(item):
    return {
        "id": item.get("id", ""),
        "name": item.get("name", ""),
        "brand": item.get("brand", ""),
        "category": _category_label(item),
        "title": _title_label(item),
        "attrs": _attr_list(item),
        "governed": bool(item.get("categoryCode") or item.get("stdTitle")),
    }


def _haystack(item):
    parts = [
        item.get("id", ""), item.get("name", ""), item.get("brand", ""),
        item.get("category", ""), item.get("categoryName", ""), item.get("categoryPath", ""),
        item.get("title", ""), item.get("stdTitle", ""),
    ]
    for a in _attr_list(item):
        parts.extend([a["name"], a["value"]])
    return " ".join(str(x or "") for x in parts).lower()


def _ontology_terms():
    terms = []
    try:
        for it in pc.ontology_items() or []:
            if not isinstance(it, dict):
                continue
            for key in ("name", "categoryPath"):
                val = str(it.get(key) or "").strip()
                if val:
                    terms.append(val)
            for syn in it.get("synonyms") or []:
                syn = str(syn or "").strip()
                if syn:
                    terms.append(syn)
    except Exception:
        pass
    return terms


def _split_categories(catalog):
    out = []
    for it in catalog:
        for key in ("categoryPath", "categoryName", "category"):
            val = str(it.get(key) or "").strip()
            if not val:
                continue
            out.append(val)
            for piece in re.split(r"[>/、,，|｜\-]+", val):
                piece = piece.strip()
                if piece:
                    out.append(piece)
    for val in _ontology_terms():
        out.append(val)
        for piece in re.split(r"[>/、,，|｜\-]+", val):
            piece = piece.strip()
            if piece:
                out.append(piece)
    # 去重并只保留有意义的词
    seen, res = set(), []
    for t in out:
        t = t.lower()
        if len(t) >= 2 and t not in _GENERIC_TERMS and t not in seen:
            seen.add(t)
            res.append(t)
    return sorted(res, key=len, reverse=True)


def _query_tokens(message):
    msg = str(message or "").lower()
    tokens = []
    # 英文/数字型号、电压、防护等级等关键词优先
    for t in re.findall(r"[a-z0-9][a-z0-9._\-/]*", msg):
        if len(t) >= 1 and t not in ("a", "an", "the"):
            tokens.append(t)
    # 中文连续片段拆 2~4 字 n-gram，覆盖没有分词器的场景
    for chunk in re.findall(r"[\u4e00-\u9fa5]+", msg):
        if len(chunk) <= 8 and chunk not in _GENERIC_TERMS:
            tokens.append(chunk)
        for n in (2, 3, 4):
            if len(chunk) < n:
                continue
            for i in range(len(chunk) - n + 1):
                piece = chunk[i:i + n]
                if piece in _GENERIC_TERMS:
                    continue
                tokens.append(piece)
    # 去重，优先长词
    seen, out = set(), []
    for t in sorted(tokens, key=len, reverse=True):
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out[:60]


def _match_score(item, msg_lower, query_tokens, brands_hit, category_terms_hit):
    hay = _haystack(item)
    score = 0.0
    brand = str(item.get("brand") or "").strip().lower()
    if brands_hit and brand in brands_hit:
        score += 8
    for term in category_terms_hit:
        if term in hay:
            score += 5
    for t in query_tokens:
        if t in hay:
            score += 3 if len(t) >= 3 else 2
    # 属性值直接出现给予更高权重
    for a in _attr_list(item):
        val = a["value"].lower()
        if len(val) >= 2 and val in msg_lower:
            score += 4
    if score <= 0:
        return 0
    if item.get("categoryCode") or item.get("stdTitle"):
        score += 0.5
    return score


def _retrieve(message, context_ids=None):
    catalog = _load_catalog()
    msg_lower = str(message or "").lower()
    context_ids = _clean_id_list(context_ids)
    if not catalog:
        return [], catalog

    by_id = {it["id"]: it for it in catalog}
    context_items = [by_id[pid] for pid in context_ids if pid in by_id]

    brands_hit = set()
    for it in catalog:
        brand = str(it.get("brand") or "").strip().lower()
        if len(brand) >= 2 and brand in msg_lower:
            brands_hit.add(brand)

    category_terms = _split_categories(catalog)
    category_terms_hit = [t for t in category_terms if t in msg_lower][:8]
    query_tokens = _query_tokens(message)

    scored = []
    for it in catalog:
        if brands_hit:
            brand = str(it.get("brand") or "").strip().lower()
            if brand not in brands_hit:
                continue
        score = _match_score(it, msg_lower, query_tokens, brands_hit, category_terms_hit)
        if score > 0:
            scored.append((score, it))
    scored.sort(key=lambda x: (-x[0], -int(bool(x[1].get("categoryCode") or x[1].get("stdTitle"))),
                               x[1].get("id", "")))

    any_match = bool(_ANY_RE.search(str(message or "")))
    # 只有“随便推荐几款”这类没有具体条件的请求，才允许给通用候选
    if (not scored and any_match and not brands_hit and not category_terms_hit
            and not _has_substantive_terms(message)):
        scored = [(0.1, it) for it in catalog]
        scored.sort(key=lambda x: (-int(bool(x[1].get("categoryCode") or x[1].get("stdTitle"))),
                                   -int(bool(x[1].get("brand"))), x[1].get("id", "")))

    result = list(context_items)
    for _, it in scored:
        if len(result) >= MAX_CANDIDATES:
            break
        if all(x["id"] != it["id"] for x in result):
            result.append(it)
    return result[:MAX_CANDIDATES], catalog


def _candidate_block(candidates):
    lines = ["【本轮商品库候选（最多 %d 件，只能引用这些商品）】" % MAX_CANDIDATES]
    if not candidates:
        lines.append("本轮没有检索到匹配商品。请如实说明未找到，并建议用户放宽或调整品类、品牌、关键条件。")
    else:
        for idx, item in enumerate(candidates, 1):
            attrs = "；".join("%s=%s" % (a["name"], a["value"]) for a in _attr_list(item)[:10])
            lines.append(
                "%d. 商品ID：%s｜品牌：%s｜商品名称：%s｜标准类目：%s｜标题：%s｜关键属性：%s" % (
                    idx, item.get("id", ""), item.get("brand") or "未标注", item.get("name", ""),
                    _category_label(item) or "未标注", _title_label(item) or "未标注",
                    _safe_text(attrs, 520) or "暂无",
                )
            )
    lines.append("【数据口径】商品库暂无价格、库存、销量、评价、优惠、交易信息；"
                 "已治理商品优先展示标准类目、标准标题和标准属性；未治理商品展示原始信息。")
    return "\n".join(lines)


def _llm_chat(system_prompt, messages, cfg):
    """调用 DeepSeek，返回 (content, error)。"""
    key = os.environ.get("DEEPSEEK_KEY", "").strip()
    if not key:
        return None, "未配置 DEEPSEEK_KEY"
    payload = {
        "model": MODEL_NAME,
        "messages": [{"role": "system", "content": system_prompt}] + messages,
        "temperature": float(cfg.get("temperature", 0.3)),
        "max_tokens": int(cfg.get("max_tokens", 1200)),
        "stream": False,
    }
    req = urllib.request.Request(
        MODEL_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60, context=tls_context()) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        if not content:
            return None, "模型返回空内容"
        return content, ""
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            detail = ""
        return None, "模型调用失败：HTTP %s %s" % (e.code, detail)
    except Exception as e:
        return None, "模型调用失败：" + str(e)[:160]


def _fallback_reply(message, candidates, catalog):
    if not candidates:
        return (
            "商品库中暂未找到与「%s」匹配的商品。建议放宽条件，比如减少属性限制、"
            "换一个同义品类词，或明确品类/品牌后再试。" % _safe_text(message, 80)
        )
    lines = []
    if _PRICE_RE.search(str(message or "")) or _STOCK_RE.search(str(message or "")):
        lines.append("商品库暂无价格、库存、销量、评价数据，以下仅按商品名称、类目和现有属性匹配。")
    elif len(candidates) < 3:
        lines.append("商品库本轮检索到 %d 款匹配商品（不足 3 款，按实际数量展示）。" % len(candidates))
    lines.append("根据商品库现有信息，为您找到以下匹配商品：")
    for idx, item in enumerate(candidates[:5], 1):
        attrs = _attr_list(item)
        key_attrs = "；".join("%s=%s" % (a["name"], a["value"]) for a in attrs[:4]) or "暂无属性"
        names = [a["name"] for a in attrs[:2]]
        fit = ("适合关注%s的用户。" % "、".join(names)) if names else "适合按商品名称和类目进一步确认需求的场景。"
        lines.append(
            "%d. %s %s\n"
            "   - 标准类目：%s\n"
            "   - 关键属性：%s\n"
            "   - 推荐理由：商品库信息与您的需求条件匹配，以上属性来自商品库真实记录。\n"
            "   - 适合场景：%s\n"
            "   - 注意事项：商品库暂无价格、库存、销量及评价数据，请结合业务需要进一步确认。"
            % (idx, item.get("brand") or "未标注品牌", item.get("name", ""),
               _category_label(item) or "未标注", key_attrs, fit)
        )
    return "\n".join(lines)


def _ensure_data_gap_note(message, reply):
    text = str(reply or "").strip()
    if _PRICE_RE.search(str(message or "")) and "暂无" not in text and "没有价格" not in text:
        text = "商品库暂无价格数据。" + text
    if _STOCK_RE.search(str(message or "")) and "暂无" not in text and "没有库存" not in text:
        text = "商品库暂无库存、销量数据。" + text
    return text


def _agent_config():
    try:
        from common import load_config
        cfg = load_config() or {}
        saved = ((cfg.get("agents") or {}).get("product_guide"))
        return guide_prompt.default_product_guide_agent(saved)
    except Exception:
        return guide_prompt.default_product_guide_agent()


def _log_guide(visitor_id, message, reply, candidates, model_used, elapsed_ms, error=""):
    try:
        import visitlog
        visitor = str(visitor_id or "").strip() or "v-guide-anon"
        session_id = visitlog.ensure_session(visitor, "product_guide")
        tool_calls = [{"name": "query_products", "count": len(candidates), "ok": True}]
        visitlog.log_chat(
            session_id, visitor, message, bool(candidates), "商品中心商品库",
            elapsed_ms, tool_calls, scene="product_guide", intent="product_guide",
        )
        visitlog.log_trace(
            session_id=session_id, visitor_id=visitor,
            raw_input=message, normalized_input=_safe_text(message, 4000),
            input_source="text", intent="product_guide", intent_confidence=1,
            entities=[{"type": "product_id", "value": c.get("id", "")} for c in candidates],
            ner=[], route_scene="product_guide", route_reason="商品导购智能体只读检索",
            scene_params={"candidate_count": len(candidates)},
            rag_hits=[], tool_calls=tool_calls, reply=reply, options=[],
            selected_option="", trace={"scene": "product_guide", "model_used": model_used,
                                       "error": error[:200]},
            total_ms=elapsed_ms,
        )
    except Exception:
        pass


def chat(data):
    """导购对话入口：只读商品库，返回推荐/追问/对比文本与真实候选商品。"""
    data = data if isinstance(data, dict) else {}
    message = _safe_text(data.get("message"), 2000)
    if not message:
        raise ValueError("请输入导购需求")

    started = time.time()
    agent_cfg = _agent_config()
    history = _clean_history(data.get("history"))
    context_ids = _clean_id_list(data.get("context_ids"))
    candidates, catalog = _retrieve(message, context_ids)

    base_system, _ = guide_prompt.build_system_prompt(agent_cfg)
    system_prompt = base_system + "\n\n" + _candidate_block(candidates)
    messages = list(history) + [{"role": "user", "content": message}]

    reply, model_error = _llm_chat(system_prompt, messages, agent_cfg)
    model_used = bool(reply)
    if not reply:
        reply = _fallback_reply(message, candidates, catalog)
    reply = _ensure_data_gap_note(message, reply)

    products = [_product_view(c) for c in candidates]
    result = {
        "ok": True,
        "reply": reply,
        "products": products,
        "context_ids": [c.get("id", "") for c in candidates],
        "model_used": model_used,
        "source": "商品中心商品库",
    }
    if model_error and not model_used:
        result["model_note"] = "模型暂不可用，已返回商品库检索汇总"

    elapsed_ms = int((time.time() - started) * 1000)
    _log_guide(data.get("visitor_id"), message, reply, candidates, model_used,
               elapsed_ms, model_error)
    return result