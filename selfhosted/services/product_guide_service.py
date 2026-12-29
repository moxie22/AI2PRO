# -*- coding: utf-8 -*-
"""商品导购智能体：只读商品库检索候选，再交给大模型生成推荐与对比。

代码负责查库、过滤、排名和按固定格式渲染；模型只能从本轮候选中选择商品并给理由。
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

MAX_CANDIDATES = 10
MAX_RECOMMEND = 5
MIN_SCORE = 4.0
MAX_HISTORY = 8
MAX_HISTORY_CHARS = 1500
MODEL_URL = "https://api.deepseek.com/chat/completions"
MODEL_NAME = os.environ.get("DEEPSEEK_MODEL", "deepseek-reasoner").strip() or "deepseek-reasoner"

_GENERIC_TERMS = {
    "推荐", "商品", "产品", "一款", "几款", "一下", "适合", "合适", "需要", "想要",
    "找", "有没有", "哪个", "什么", "怎么", "请", "帮我", "用于", "可以", "比较",
    "一点", "以及", "或者", "还是", "有哪些", "要求", "支持", "使用", "哪个好",
    "好一点", "便宜", "这个", "那个", "这些", "那些", "我们", "你们", "他们",
    "的话", "一个", "一些", "有点", "一点", "东西", "看看", "查看", "了解",
    "并且", "而且", "但是", "如果", "因为", "所以", "然后", "还有",
    "工程", "工业", "专业", "专用", "设备", "用品", "配件", "系列", "型号", "规格",
    "区别", "差异", "对比", "第一款", "第二款", "第三款", "第四款", "第五款",
    "第一款和", "哪个更", "换一个", "简单一点", "便宜一点", "符合", "怎么样",
}
_ANY_RE = re.compile(r"(随便|不限|都行|都可以|任意|没要求|无所谓|你看着|你决定|帮我挑|看着推荐)")
_PRICE_RE = re.compile(r"(多少钱|价格|价位|报价|便宜|贵不贵|预算|优惠)")
_STOCK_RE = re.compile(r"(库存|现货|有货吗|缺货|销量|卖得怎么样)")
_FOLLOWUP_RE = re.compile(r"(第[一二三四五六七八九十0-9]+款|上面|刚才|前面|这些|它们|对比|区别|差异|哪个好|选哪个|换一个|这款|优缺点|优点|缺点|适合什么|适合哪些|适合谁|同类|替代|特点)")
_QUALIFIER_RE = re.compile(r"(不限|都可以?|都行|随便|没要求|无所谓|没有要求|不限制|你决定|你看着办)")
_QUALIFIER_WORDS = sorted({
    "预算不限", "价格不限", "价位不限", "品牌不限", "型号不限", "规格不限", "尺寸不限",
    "电压不限", "功率不限", "用途不限", "功能不限", "颜色不限", "其他不限", "其它不限",
    "不限", "都可以", "都行", "随便", "没要求", "无所谓", "没有要求", "不限制", "你决定", "你看着办",
    "预算", "价格", "价位", "品牌", "型号", "规格", "尺寸", "电压", "功率", "用途", "场景",
    "功能", "颜色", "其他", "其它", "条件", "按", "选", "筛选", "来", "给我", "一点", "吧",
    "的", "了", "吗", "呢", "好的", "那就", "就", "都", "可以", "是", "我", "想", "要", "买",
}, key=len, reverse=True)
_USER_WORDING_FIXES = (
    ("候选池中排名最高", "综合来看很合适"),
    ("候选池中排名第一", "综合来看很合适"),
    ("候选池中唯一", "其中"),
    ("候选池中", "其中"),
    ("候选池", ""),
    ("本轮候选商品", "商品"),
    ("本轮候选", ""),
    ("候选商品", "商品"),
    ("本轮商品库", "商品库"),
    ("商品ID", ""),
    ("按匹配度排序", ""),
)
_ALNUM_RE = re.compile(r"[a-z0-9][a-z0-9._\-/]*")
_GENERIC_STRIP = sorted({
    "随便推荐", "帮我推荐", "推荐几款", "推荐一些", "推荐点", "推荐一下", "随便",
    "不限", "都行", "都可以", "任意", "没要求", "无所谓", "你看着", "你决定", "帮我挑",
    "几款", "一款", "一些", "一下", "商品", "产品", "看看", "推荐", "帮我", "需要",
    "想要", "有没有", "什么", "哪个", "怎么", "可以", "适合", "合适", "使用", "用于",
    "工程", "工业", "专业", "专用", "设备", "用品", "配件", "系列", "型号", "规格",
    "的", "了", "吧", "吗", "呢", "和", "与", "或", "有", "啊",
    "我想", "想买", "我要", "买个", "买一台", "买一部", "一台", "一部", "一个", "打算", "准备",
    "是", "的是", "想", "要", "买", "请", "找", "看", "选", "按", "按照", "条件", "大概", "左右", "以内", "以下", "以上",
    "我", "你", "他", "她", "它", "我们", "你们", "咱们", "这", "那", "个", "款", "台", "部",
}, key=len, reverse=True)


def _core_cn_chunks(message):
    """去掉泛化词后的中文核心短语，用于判断是否需要更严格的中文词覆盖。"""
    out = []
    for chunk in re.findall(r"[\u4e00-\u9fa5]+", str(message or "")):
        s = chunk
        for w in _GENERIC_STRIP:
            s = s.replace(w, "")
        if len(s) >= 2 and s not in out:
            out.append(s)
    return out


def _is_qualifier_only(message):
    """是否为“不限/预算不限/都行”这类只补充条件、没有新品类信息的短回复。"""
    s = re.sub(r"[^\u4e00-\u9fa5a-z0-9]+", "", str(message or "").lower())
    if not s or not _QUALIFIER_RE.search(s):
        return False
    for w in _QUALIFIER_WORDS:
        s = s.replace(w, "")
    return not s


def _effective_query(message, history):
    """把“不限/都行”接到上一轮用户的具体需求上，避免丢掉“想买手机”等条件。"""
    if not _is_qualifier_only(message) or not history:
        return message
    last_user = ""
    for item in reversed(history):
        if isinstance(item, dict) and item.get("role") == "user":
            last_user = _safe_text(item.get("content"), 500)
            break
    if last_user and _has_substantive_terms(last_user):
        return last_user + " " + message
    return message


def _clean_user_wording(text):
    s = str(text or "")
    for old, new in _USER_WORDING_FIXES:
        s = s.replace(old, new)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r" {2,}", " ", s)
    return s.strip()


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
    """读取商品中心当前商品库（只读），统一归一化为标准字段并附带真实图片地址。"""
    doc = pc._load_doc() or {}
    items = doc.get("items") or []
    images = doc.get("images") or {}
    out = []
    for raw in items:
        try:
            it = pc._normalize(raw)
        except Exception:
            continue
        if not it.get("id"):
            continue
        try:
            it["imageUrl"] = str(pc._image_url(it.get("image"), images) or "")
        except Exception:
            it["imageUrl"] = str(it.get("image") or "")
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


def _product_view(item, rank=None, meta=None):
    image_url = str(item.get("imageUrl") or item.get("image") or "")
    view = {
        "id": item.get("id", ""),
        "name": item.get("name", ""),
        "brand": item.get("brand", ""),
        "category": _category_label(item),
        "title": _title_label(item),
        "imageUrl": image_url,
        "image": image_url,
        "attrs": _attr_list(item),
        "governed": bool(item.get("categoryCode") or item.get("stdTitle")),
    }
    if rank is not None:
        view["rank"] = rank
    if isinstance(meta, dict):
        for key in ("reason", "suitable", "note"):
            if meta.get(key):
                view[key] = meta[key]
    return view


def _haystack(item):
    parts = [
        item.get("name", ""), item.get("brand", ""),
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
    seen, res = set(), []
    for t in out:
        t = t.lower()
        if len(t) >= 2 and t not in _GENERIC_TERMS and t not in seen:
            seen.add(t)
            res.append(t)
    return sorted(res, key=len, reverse=True)


def _alnum_tokens(message):
    out = []
    for t in _ALNUM_RE.findall(str(message or "").lower()):
        if len(t) >= 2 and t not in ("a", "an", "the") and t not in out:
            out.append(t)
    return out


def _query_tokens(message):
    msg = str(message or "").lower()
    tokens = []
    tokens.extend(_alnum_tokens(msg))
    for chunk in re.findall(r"[\u4e00-\u9fa5]+", msg):
        if 2 <= len(chunk) <= 10 and chunk not in _GENERIC_TERMS:
            tokens.append(chunk)
        for n in (2, 3, 4):
            if len(chunk) < n:
                continue
            for i in range(len(chunk) - n + 1):
                piece = chunk[i:i + n]
                if piece in _GENERIC_TERMS:
                    continue
                tokens.append(piece)
    seen, out = set(), []
    for t in sorted(tokens, key=len, reverse=True):
        if t and t not in seen and t not in _GENERIC_TERMS:
            seen.add(t)
            out.append(t)
    return out[:80]


def _match_score(item, msg_lower, query_tokens, brands_hit, category_terms_hit, alnum_tokens,
                 strict_cn_core=False):
    name_text = " ".join([
        str(item.get("name") or ""), str(item.get("title") or ""),
        str(item.get("stdTitle") or ""),
    ]).lower()
    cat_text = " ".join([
        str(item.get("category") or ""), str(item.get("categoryName") or ""),
        str(item.get("categoryPath") or ""),
    ]).lower()
    cat_segments = set()
    for raw_cat in (item.get("category"), item.get("categoryName"), item.get("categoryPath")):
        for piece in re.split(r"[>/、,，|｜\-]+", str(raw_cat or "").lower()):
            piece = piece.strip()
            if piece:
                cat_segments.add(piece)
    cat_segments.add(cat_text)
    attrs = _attr_list(item)
    attr_text = " ".join("%s %s" % (a["name"], a["value"]) for a in attrs).lower()
    hay = _haystack(item)
    brand = str(item.get("brand") or "").strip().lower()

    score = 0.0
    evidence = 0
    if brands_hit and brand in brands_hit:
        score += 12
        evidence += 1

    cat_hit_count = 0
    for term in category_terms_hit:
        if strict_cn_core and len(term) < 3:
            continue
        if term in cat_segments:
            score += 10
            evidence += 1
            cat_hit_count += 1
        elif term in name_text:
            score += 8
            evidence += 1
            cat_hit_count += 1
        if cat_hit_count >= 2:
            break

    # 属性值（如 24V、IP65、防爆）直接命中；中文属性值命中可视为有效匹配证据
    attr_value_cn_hit = 0
    for a in attrs:
        val = a["value"].lower()
        if len(val) >= 2 and val in msg_lower:
            score += 8
            evidence += 1
            if re.search(r"[\u4e00-\u9fa5]", val):
                attr_value_cn_hit += 1

    # 用户给了型号/规格/电压等英文数字条件时，商品必须至少有其一命中
    if alnum_tokens:
        if not any(tok in hay for tok in alnum_tokens):
            return 0
        score += 6
        evidence += 1

    token_hits = 0
    cn_token_hits = 0
    matched_cn_tokens = set()
    for t in query_tokens:
        matched = False
        if t in name_text:
            score += 5 if len(t) >= 3 else 4
            matched = True
        elif t in cat_text:
            score += 4
            matched = True
        elif t in attr_text:
            score += 4
            matched = True
        elif t in hay:
            score += 1
            matched = True
        if matched:
            token_hits += 1
            if re.search(r"[\u4e00-\u9fa5]", t):
                cn_token_hits += 1
                matched_cn_tokens.add(t)
    if token_hits:
        evidence += 1

    # 用户明确说了中文品类/用途/属性词时，商品必须至少命中一个中文词（或品牌、类目、中文属性值），
    # 避免只靠 24V 等英文数字条件把不相关商品带进候选。
    has_cn_terms = any(re.search(r"[\u4e00-\u9fa5]", t) for t in query_tokens)
    brand_hit = bool(brands_hit and brand in brands_hit)
    if has_cn_terms and cn_token_hits == 0 and attr_value_cn_hit == 0 and not brand_hit and not cat_hit_count:
        return 0
    # 核心中文短语较长（≥3 字）时，避免只靠其中一个 2 字词边缘命中（如“防爆开关”只命中“开关”）
    if strict_cn_core and not brand_hit and not cat_hit_count and attr_value_cn_hit == 0:
        max_len = max((len(t) for t in matched_cn_tokens), default=0)
        if max_len < 3 and len(matched_cn_tokens) < 2:
            return 0

    if not evidence or score < MIN_SCORE:
        return 0
    if item.get("categoryCode") or item.get("stdTitle"):
        score += 0.5
    return score


def _retrieve(message, context_ids=None, focus_ids=None):
    catalog = _load_catalog()
    msg_lower = str(message or "").lower()
    context_ids = _clean_id_list(context_ids)
    focus_ids = _clean_id_list(focus_ids)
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
    category_terms_hit = [t for t in category_terms if t in msg_lower][:6]
    alnum_tokens = _alnum_tokens(message)
    query_tokens = _query_tokens(message)
    strict_cn_core = any(len(c) >= 3 for c in _core_cn_chunks(message))

    scored = []
    for it in catalog:
        if brands_hit:
            brand = str(it.get("brand") or "").strip().lower()
            if brand not in brands_hit:
                continue
        score = _match_score(it, msg_lower, query_tokens, brands_hit, category_terms_hit,
                             alnum_tokens, strict_cn_core=strict_cn_core)
        if score > 0:
            scored.append((score, it))
    scored.sort(key=lambda x: (-x[0], -int(bool(x[1].get("categoryCode") or x[1].get("stdTitle"))),
                               x[1].get("id", "")))

    any_match = bool(_ANY_RE.search(str(message or "")))
    # 只有“随便推荐几款”这类没有具体条件的请求，才给商品库通用候选
    if (not scored and any_match and not brands_hit and not category_terms_hit
            and not _has_substantive_terms(message)):
        scored = [(0.1, it) for it in catalog]
        scored.sort(key=lambda x: (-int(bool(x[1].get("categoryCode") or x[1].get("stdTitle"))),
                                   -int(bool(x[1].get("brand"))), x[1].get("id", "")))

    followup = bool(_FOLLOWUP_RE.search(str(message or ""))) or bool(focus_ids)
    result = []
    # 追问对比时优先保留上一轮推荐商品；新一轮独立需求不混入旧候选
    if followup or not scored:
        result.extend(context_items)
    for _, it in scored:
        if len(result) >= MAX_CANDIDATES:
            break
        if all(x["id"] != it["id"] for x in result):
            result.append(it)
    # 卡片上继续追问时，把用户当前选中的商品排到最前，模型聚焦该款
    if focus_ids:
        priority = []
        for pid in focus_ids:
            it = by_id.get(pid)
            if it and all(x["id"] != pid for x in priority):
                priority.append(it)
        if priority:
            used = {x["id"] for x in priority}
            rest = [x for x in result if x["id"] not in used]
            result = priority + rest
    return result[:MAX_CANDIDATES], catalog


def _candidate_block(candidates):
    lines = ["【本轮商品库候选（最多 %d 件；已按匹配度从高到低排名，只能引用这些商品）】" % MAX_CANDIDATES]
    if not candidates:
        lines.append("本轮没有检索到匹配商品。请使用 no_match 类型如实说明未找到，并建议用户放宽或调整品类、品牌、关键条件。")
    else:
        for idx, item in enumerate(candidates, 1):
            attrs = "；".join("%s=%s" % (a["name"], a["value"]) for a in _attr_list(item)[:10])
            lines.append(
                "排名%d｜商品ID：%s｜品牌：%s｜商品名称：%s｜标准类目：%s｜标题：%s｜关键属性：%s" % (
                    idx, item.get("id", ""), item.get("brand") or "未标注", item.get("name", ""),
                    _category_label(item) or "未标注", _title_label(item) or "未标注",
                    _safe_text(attrs, 520) or "暂无",
                )
            )
    lines.append("【数据口径】商品库暂无价格、库存、销量、评价、优惠、交易信息；"
                 "已治理商品优先展示标准类目、标准标题和标准属性；未治理商品展示原始信息。")
    return "\n".join(lines)


def _clean_thinking(text):
    """清理模型思考过程中的内部编号与系统话术，只保留可向用户展示的思考过程。"""
    s = str(text or "").strip()
    if not s:
        return ""
    s = re.sub(r"\bSKU\d+(?:[-_]\d+)?\b", "", s, flags=re.I)
    s = re.sub(r"(?:商品ID|商品\s*ID|id)\s*[：:]\s*[A-Za-z0-9_\-]+", "", s, flags=re.I)
    for old, new in (
        ("候选池", "符合条件的商品"),
        ("本轮候选商品", "符合条件的商品"),
        ("本轮候选", "符合条件的商品"),
        ("候选商品", "符合条件的商品"),
        ("系统提示词", "需求说明"),
        ("系统提示", "需求说明"),
        ("检索结果", "筛选结果"),
        ("匹配度排名", "匹配情况"),
        ("匹配度", "匹配情况"),
        ("Candidates", "符合条件的商品"),
        ("candidates", "符合条件的商品"),
        ("candidate", "商品"),
    ):
        s = s.replace(old, new)
    s = _clean_user_wording(s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    if len(s) > 2200:
        s = s[:2200].rstrip() + "…"
    return s


def _llm_chat(system_prompt, messages, cfg):
    """调用 DeepSeek 深度思考模型，返回 (content, reasoning_content, error)。"""
    key = os.environ.get("DEEPSEEK_KEY", "").strip()
    if not key:
        return None, "", "未配置 DEEPSEEK_KEY"
    payload = {
        "model": MODEL_NAME,
        "messages": [{"role": "system", "content": system_prompt}] + messages,
        "max_tokens": int(cfg.get("max_tokens", 1200)),
        "stream": False,
    }
    if "reasoner" not in MODEL_NAME:
        payload["temperature"] = float(cfg.get("temperature", 0.3))
    req = urllib.request.Request(
        MODEL_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180, context=tls_context()) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        msg = ((data.get("choices") or [{}])[0].get("message") or {})
        content = (msg.get("content") or "").strip()
        reasoning = (msg.get("reasoning_content") or "").strip()
        if not content:
            return None, reasoning, "模型返回空内容"
        return content, reasoning, ""
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            detail = ""
        return None, "", "模型调用失败：HTTP %s %s" % (e.code, detail)
    except Exception as e:
        return None, "", "模型调用失败：" + str(e)[:160]


def _parse_llm_json(content):
    s = str(content or "").strip()
    if not s:
        return None
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    try:
        data = json.loads(s)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    start, end = s.find("{"), s.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(s[start:end + 1])
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return None


def _default_reason(item):
    attrs = _attr_list(item)
    if attrs:
        sample = "、".join("%s=%s" % (a["name"], a["value"]) for a in attrs[:2])
        return "商品库真实记录与需求条件匹配（%s）。" % sample
    return "商品库真实记录与需求条件匹配。"


def _default_suitable(item):
    attrs = _attr_list(item)
    names = [a["name"] for a in attrs[:2]]
    if names:
        return "适合重点关注%s的场景。" % "、".join(names)
    return "适合按商品名称和类目进一步确认需求的场景。"


def _format_recommend(items, meta_by_id, intro=""):
    lines = []
    intro = _safe_text(intro, 240)
    if intro and "商品ID" not in intro and "排名" not in intro and "候选" not in intro and "本轮" not in intro:
        lines.append(intro)
    if len(items) < 3:
        lines.append("符合条件的有 %d 款商品，为您展示：" % len(items))
    else:
        lines.append("为您挑选了以下 %d 款商品：" % len(items))
    for idx, item in enumerate(items, 1):
        meta = meta_by_id.get(item.get("id", "")) or {}
        attrs = "；".join("%s=%s" % (a["name"], a["value"]) for a in _attr_list(item)[:6]) or "暂无属性"
        reason = _safe_text(meta.get("reason"), 260) or _default_reason(item)
        suitable = _safe_text(meta.get("suitable"), 200) or _default_suitable(item)
        note = _safe_text(meta.get("note"), 160)
        reason = _clean_user_wording(reason)
        suitable = _clean_user_wording(suitable)
        note = _clean_user_wording(note)
        lines.append("%d. %s %s" % (idx, item.get("brand") or "未标注品牌", item.get("name", "")))
        lines.append("   - 标准类目：%s" % (_category_label(item) or "未标注标准类目"))
        lines.append("   - 关键属性：%s" % attrs)
        lines.append("   - 推荐理由：%s" % reason)
        lines.append("   - 适合场景：%s" % suitable)
        if note:
            lines.append("   - 注意事项：%s" % note)
    return "\n".join(lines)


def _recommend_intro(items, intro=""):
    """推荐轮只给简短引导语，完整信息由前端按排名渲染为图文卡片，避免长文重复。"""
    intro = _safe_text(intro, 160)
    banned = ("候选池", "候选商品", "本轮", "商品ID", "匹配度", "排名", "商品库", "检索")
    if intro and not any(w in intro for w in banned):
        return intro
    n = len(items)
    if n < 3:
        return "符合条件的有 %d 款，先为您展示：" % n
    return "为您挑选了以下 %d 款，按推荐顺序供您参考：" % n


def _no_match_reply(message):
    return (
        "商品库中暂未找到与「%s」匹配的商品。建议放宽条件，比如减少属性限制、"
        "换一个同义品类词，或明确品类/品牌后再试。" % _safe_text(message, 80)
    )


def _meta_from_recommended(parsed, valid_order):
    meta_by_id = {}
    raw = parsed.get("recommended") if isinstance(parsed, dict) else None
    if not isinstance(raw, list):
        return meta_by_id
    for item in raw:
        if not isinstance(item, dict):
            continue
        pid = str(item.get("id") or "").strip()
        if pid not in valid_order or pid in meta_by_id:
            continue
        meta_by_id[pid] = {
            "reason": _clean_user_wording(_safe_text(item.get("reason"), 260)),
            "suitable": _clean_user_wording(_safe_text(item.get("suitable"), 200)),
            "note": _clean_user_wording(_safe_text(item.get("note"), 160)),
        }
    return meta_by_id


def _select_ranked(meta_by_id, candidates, limit=MAX_RECOMMEND):
    valid_order = {c.get("id", ""): i for i, c in enumerate(candidates)}
    ids = sorted(meta_by_id.keys(), key=lambda pid: valid_order.get(pid, 9999))[:limit]
    by_id = {c.get("id", ""): c for c in candidates}
    return [by_id[pid] for pid in ids if pid in by_id]


def _fallback_items(candidates, limit=MAX_RECOMMEND):
    return candidates[:min(limit, len(candidates))]


def _fallback_meta(items, message=""):
    meta = {}
    asked_gap = bool(_PRICE_RE.search(str(message or "")) or _STOCK_RE.search(str(message or "")))
    for item in items:
        meta[item.get("id", "")] = {
            "reason": _default_reason(item),
            "suitable": _default_suitable(item),
            "note": "商品库暂无价格、库存、销量及评价数据，请结合业务需要进一步确认。" if asked_gap else "",
        }
    return meta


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


def _log_guide(visitor_id, message, reply, products, candidate_count, model_used,
               elapsed_ms, error="", result_type=""):
    try:
        import visitlog
        visitor = str(visitor_id or "").strip() or "v-guide-anon"
        session_id = visitlog.ensure_session(visitor, "product_guide")
        tool_calls = [{"name": "query_products", "count": candidate_count, "ok": True}]
        visitlog.log_chat(
            session_id, visitor, message, bool(products), "商品中心商品库",
            elapsed_ms, tool_calls, scene="product_guide", intent="product_guide",
        )
        visitlog.log_trace(
            session_id=session_id, visitor_id=visitor,
            raw_input=message, normalized_input=_safe_text(message, 4000),
            input_source="text", intent="product_guide", intent_confidence=1,
            entities=[{"type": "product_id", "value": p.get("id", "")} for p in products],
            ner=[], route_scene="product_guide", route_reason="商品导购智能体只读检索",
            scene_params={"candidate_count": candidate_count, "result_type": result_type},
            rag_hits=[], tool_calls=tool_calls, reply=reply, options=[],
            selected_option="", trace={"scene": "product_guide", "model_used": model_used,
                                       "result_type": result_type, "error": error[:200]},
            total_ms=elapsed_ms,
        )
    except Exception:
        pass


def _build_result(result_type, reply, items, meta_by_id, context_ids, model_used, source="商品中心商品库"):
    products = []
    for idx, item in enumerate(items, 1):
        products.append(_product_view(item, rank=idx, meta=(meta_by_id.get(item.get("id", "")) or None)))
    return {
        "ok": True,
        "type": result_type,
        "reply": reply,
        "products": products,
        "context_ids": [p.get("id", "") for p in products] or context_ids,
        "model_used": model_used,
        "source": source,
    }


def chat(data):
    """导购对话入口：只读商品库，返回固定格式推荐/追问/对比与排名商品列表。"""
    data = data if isinstance(data, dict) else {}
    message = _safe_text(data.get("message"), 2000)
    if not message:
        raise ValueError("请输入导购需求")

    started = time.time()
    agent_cfg = _agent_config()
    history = _clean_history(data.get("history"))
    incoming_context = _clean_id_list(data.get("context_ids"))
    focus_ids = _clean_id_list(data.get("focus_ids"))
    if data.get("focus_id"):
        focus_ids = _clean_id_list([data.get("focus_id")] + list(focus_ids))
    retrieval_message = _effective_query(message, history)
    candidates, catalog = _retrieve(retrieval_message, incoming_context, focus_ids)
    valid_order = {c.get("id", ""): i for i, c in enumerate(candidates)}

    base_system, _ = guide_prompt.build_system_prompt(agent_cfg)
    system_prompt = base_system + "\n\n" + _candidate_block(candidates)
    messages = list(history) + [{"role": "user", "content": message}]

    llm_started = time.time()
    content, reasoning, model_error = _llm_chat(system_prompt, messages, agent_cfg)
    thinking_ms = int((time.time() - llm_started) * 1000)
    thinking = _clean_thinking(reasoning)
    parsed = _parse_llm_json(content) if content else None
    model_used = bool(content)
    model_note = ""
    result_type = ""
    items = []
    meta_by_id = {}
    reply = ""

    if parsed:
        raw_type = str(parsed.get("type") or "info").strip().lower()
        raw_reply = _safe_text(parsed.get("reply"), 2000)
        meta_by_id = _meta_from_recommended(parsed, valid_order)
        if raw_type not in ("recommend", "clarify", "compare", "no_match", "info"):
            raw_type = "recommend" if meta_by_id else ("info" if not candidates else "no_match")

        if raw_type == "recommend":
            items = _select_ranked(meta_by_id, candidates)
            if not items and candidates:
                items = _fallback_items(candidates)
                meta_by_id = _fallback_meta(items, message)
            if items:
                reply = _recommend_intro(items, raw_reply)
                result_type = "recommend"
            else:
                reply = raw_reply or _no_match_reply(message)
                result_type = "no_match"
                items = []
        elif raw_type == "compare":
            items = _select_ranked(meta_by_id, candidates)
            if not items:
                # 未给出 ID 时，只用上一轮推荐商品或排名最前的候选做对比
                compare_ids = _clean_id_list(list(focus_ids) + list(incoming_context))
                lookup = {c["id"]: c for c in candidates}
                compare_ids = [pid for pid in compare_ids if pid in lookup]
                if compare_ids:
                    items = [lookup[pid] for pid in compare_ids[:MAX_RECOMMEND]]
                else:
                    items = candidates[:min(3, len(candidates))]
            reply = raw_reply or (
                "请从上一轮推荐商品中选择要对比的款式，我再按属性逐项说明差异。" if not items
                else _format_recommend(items, meta_by_id)
            )
            result_type = "compare"
        elif raw_type == "clarify":
            reply = raw_reply or "还需要了解哪些关键条件？请补充品类、用途或关键属性，最多 2 项即可。"
            result_type = "clarify"
            items = []
        elif raw_type == "no_match":
            reply = raw_reply or _no_match_reply(message)
            result_type = "no_match"
            items = []
        else:
            reply = raw_reply or _no_match_reply(message)
            result_type = "info"
            items = []
    else:
        if content:
            model_note = "模型返回格式异常，已使用商品库检索结果兜底"
            model_error = model_error or "模型返回非 JSON 内容"
        if candidates:
            items = _fallback_items(candidates)
            meta_by_id = _fallback_meta(items, message)
            reply = _recommend_intro(items)
            result_type = "recommend"
        else:
            reply = _no_match_reply(message)
            result_type = "no_match"
            items = []

    reply = _clean_user_wording(_ensure_data_gap_note(message, reply))
    if result_type == "recommend":
        reply = _clean_user_wording(reply)
    keep_context = incoming_context if result_type in ("clarify", "info") else []
    result = _build_result(result_type, reply, items, meta_by_id, keep_context, model_used)
    if thinking:
        result["thinking"] = thinking
        result["thinking_ms"] = thinking_ms
        result["model_name"] = MODEL_NAME
    if model_note:
        result["model_note"] = model_note
    if model_error and not model_used:
        result["model_note"] = "模型暂不可用，已返回商品库检索结果"

    elapsed_ms = int((time.time() - started) * 1000)
    _log_guide(data.get("visitor_id"), message, reply, result.get("products") or [],
               len(candidates), model_used, elapsed_ms, model_error, result_type)
    return result