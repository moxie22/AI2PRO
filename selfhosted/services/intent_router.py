# -*- coding: utf-8 -*-
"""规格 026 意图路由：预处理、识别、路由、澄清选项。

纯函数、确定性规则，不额外调用模型，不引入新依赖。
识别失败时返回安全降级结果，由调用方进入澄清场景。
"""
import re
import unicodedata

# 置信度计算：命中示例数越多分越高，单个示例命中按 0.5 计，两个及以上按 0.5 + 0.25*(n-1)
_HIT_BASE = 0.5
_HIT_STEP = 0.25


def preprocess(raw, cfg):
    """纠错 / 归一化 / 别名映射。返回 {normalized, rules}。"""
    text = str(raw or "")
    rules = []
    pp = cfg.get("preprocessor") or {}
    if pp.get("normalize_width", True):
        norm = unicodedata.normalize("NFKC", text)
        if norm != text:
            rules.append({"type": "width", "from": text, "to": norm})
            text = norm
    if pp.get("normalize_space", True):
        norm = " ".join(text.split())
        if norm != text:
            rules.append({"type": "space", "from": text, "to": norm})
            text = norm
    if pp.get("enabled", True):
        for item in (pp.get("corrections") or []):
            if not isinstance(item, dict):
                continue
            src = str(item.get("from") or "")
            dst = str(item.get("to") or "")
            if src and src in text:
                text = text.replace(src, dst)
                rules.append({"type": "correction", "from": src, "to": dst})
        for item in (pp.get("aliases") or []):
            if not isinstance(item, dict):
                continue
            src = str(item.get("from") or item.get("alias") or "")
            dst = str(item.get("to") or item.get("value") or "")
            if src and src in text:
                text = text.replace(src, dst)
                rules.append({"type": "alias", "from": src, "to": dst})
    return {"normalized": text, "rules": rules}


def _intent_scores(normalized, cfg):
    clf = cfg.get("intent_classifier") or {}
    if not clf.get("enabled", True):
        return []
    scores = []
    for intent in (clf.get("intents") or []):
        if not isinstance(intent, dict) or intent.get("enabled", False) is False:
            continue
        examples = [str(e) for e in (intent.get("examples") or []) if str(e).strip()]
        hits = [e for e in examples if e in normalized]
        if not hits:
            continue
        confidence = min(1.0, _HIT_BASE + _HIT_STEP * (len(hits) - 1))
        scores.append({
            "name": str(intent.get("name") or ""),
            "scene": str(intent.get("scene") or "clarify"),
            "description": str(intent.get("description") or ""),
            "priority": int(intent.get("priority") or 0),
            "examples": intent,
            "confidence": confidence,
            "hits": hits,
        })
    return scores


# 指代不明：这类短表达优先进入澄清，避免被业务示例里的泛化词抢走
_VAGUE_TOKENS = ("那个", "这个", "帮我查", "查一下", "嗯", "啥", "什么东西")

# 具体型号指代（如 PH05、SKU1001、A1）：配合商品查询词时视为明确商品咨询
_PRODUCT_MODEL_RE = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]{1,6}\d+[A-Za-z0-9-]*(?![A-Za-z0-9])"
)
_PRODUCT_QUERY_TOKENS = ("查", "资料", "参数", "规格", "这款", "型号",
                         "商品", "产品", "品牌", "价格", "多少钱", "有没有")


def classify(normalized, cfg):
    """意图分类：按 (置信度, 优先级) 排序取最高。返回 {intent, confidence, matched}。"""
    scores = _intent_scores(normalized, cfg)
    # 具体型号 + 商品查询词是明确商品咨询，优先于"帮我查"这类含糊指代
    has_model = bool(_PRODUCT_MODEL_RE.search(normalized))
    product_hint = any(t in normalized for t in _PRODUCT_QUERY_TOKENS)
    weather_hit = (any(s["name"] == "weather_query" for s in scores)
                   or any(t in normalized for t in ("天气", "气温", "下雨", "温度")))
    specific_product = has_model and product_hint and not weather_hit
    if not scores:
        if specific_product:
            return {"intent": "product_query", "confidence": _HIT_BASE, "matched": []}
        return {"intent": "clarify", "confidence": 0.0, "matched": []}
    # 含糊指代且未命中明确业务实体时，直接判澄清（spec 场景 C）
    vague = any(t in normalized for t in _VAGUE_TOKENS)
    has_business = any(s["scene"] == "query" and s["confidence"] >= _HIT_BASE
                       for s in scores)
    if vague and not has_business:
        if specific_product:
            return {"intent": "product_query", "confidence": _HIT_BASE,
                    "matched": [{"intent": s["name"], "confidence": s["confidence"],
                                 "hits": s["hits"]} for s in scores]}
        return {"intent": "clarify", "confidence": 0.4,
                "matched": [{"intent": s["name"], "confidence": s["confidence"],
                             "hits": s["hits"]} for s in scores]}
    scores.sort(key=lambda s: (s["confidence"], s["priority"]), reverse=True)
    best = scores[0]
    return {"intent": best["name"], "confidence": round(best["confidence"], 3),
            "matched": [{"intent": s["name"], "confidence": s["confidence"], "hits": s["hits"]}
                        for s in scores]}


def recognize_entities(normalized, cfg):
    """业务实体：词典 / 别名 / 正则。重叠命中保留更长的一段，按文本顺序返回。"""
    er = cfg.get("entity_recognizer") or {}
    if not er.get("enabled", True):
        return []
    cands = []
    for item in (er.get("dict") or []):
        if not isinstance(item, dict):
            continue
        value = str(item.get("value") or "")
        aliases = [str(a) for a in (item.get("aliases") or []) if str(a)]
        for token in [value] + aliases:
            if not token:
                continue
            pos = normalized.find(token)
            if pos >= 0:
                cands.append((pos, pos + len(token), 0,
                              {"type": str(item.get("type") or "business"),
                               "value": value, "matched": token, "source": "dict"}))
                break
    for item in (er.get("regex") or []):
        if not isinstance(item, dict):
            continue
        pattern = str(item.get("pattern") or "")
        if not pattern:
            continue
        try:
            for m in re.finditer(pattern, normalized):
                cands.append((m.start(), m.end(), 1,
                              {"type": str(item.get("type") or "business"),
                               "value": m.group(0), "matched": m.group(0), "source": "regex"}))
        except re.error:
            continue
    cands.sort(key=lambda c: (-(c[1] - c[0]), c[2], c[0]))
    spans, picked = [], []
    for s, e, _, ent in cands:
        if any(s < b and e > a for a, b in spans):
            continue
        spans.append((s, e))
        picked.append((s, ent))
    return [ent for _, ent in sorted(picked, key=lambda x: x[0])]


def recognize_ner(normalized, cfg):
    """通用命名实体：类型关键词 + 数字/时间正则。返回实体列表。"""
    ner = cfg.get("ner") or {}
    if not ner.get("enabled", True):
        return []
    out = []
    for item in (ner.get("type_map") or []):
        if not isinstance(item, dict):
            continue
        etype = str(item.get("type") or "")
        for token in [str(t) for t in (item.get("keywords") or []) if str(t)]:
            if token and token in normalized:
                out.append({"type": etype, "value": token, "source": "keyword"})
                break
    types = set(ner.get("types") or [])
    if "number" in types:
        for m in re.finditer(r"\d+(?:\.\d+)?", normalized):
            out.append({"type": "number", "value": m.group(0), "source": "regex"})
    if "time" in types:
        for m in re.finditer(r"(?:今天|明天|昨天|周[一二三四五六日天]|"
                             r"\d{4}[-/年]\d{1,2}[-/月]\d{1,2}|\d{1,2}[:：]\d{2})", normalized):
            out.append({"type": "time", "value": m.group(0), "source": "regex"})
    return out


def recognize(normalized, cfg):
    """识别层汇总。返回 {intent, confidence, entities, ner, matched}。"""
    cls = classify(normalized, cfg)
    return {
        "intent": cls["intent"],
        "confidence": cls["confidence"],
        "entities": recognize_entities(normalized, cfg),
        "ner": recognize_ner(normalized, cfg),
        "matched": cls["matched"],
    }


def route(intent, confidence, entities, ner, cfg):
    """路由层：返回 {scene, reason}。"""
    clf = cfg.get("intent_classifier") or {}
    threshold = float(clf.get("threshold") or 0.35)
    if intent == "clarify":
        return {"scene": "clarify", "reason": "意图分类器判定为澄清"}
    if confidence < threshold:
        return {"scene": "clarify", "reason": "意图置信度低于阈值 %.2f" % threshold}
    for item in (clf.get("intents") or []):
        if isinstance(item, dict) and item.get("name") == intent and item.get("enabled") is not False:
            scene = str(item.get("scene") or "clarify")
            return {"scene": scene, "reason": "命中意图 %s" % intent}
    return {"scene": "clarify", "reason": "未知意图 %s" % intent}


def clarify_options(intent, cfg, matched=None):
    """澄清选项卡：优先配置候选，其次命中意图的示例；失败兜底一个选项。"""
    scene_cfg = (cfg.get("scenes") or {}).get("clarify") or {}
    count = int(scene_cfg.get("options_count") or 4)
    count = max(2, min(5, count))
    candidates = []
    for item in (matched or []):
        if not isinstance(item, dict):
            continue
        examples = ((item.get("examples") or {}) if isinstance(item.get("examples"), dict) else {})
        for e in (examples.get("examples") or []):
            if str(e).strip() and str(e) not in candidates:
                candidates.append(str(e))
    for item in ((cfg.get("intent_classifier") or {}).get("intents") or []):
        if isinstance(item, dict) and item.get("scene") in ("query", "chitchat"):
            for e in (item.get("examples") or []):
                if str(e).strip() and str(e) not in candidates:
                    candidates.append(str(e))
    if not candidates:
        candidates = ["重新描述问题"]
    options = [{"label": c, "value": c} for c in candidates[:count]]
    return options
