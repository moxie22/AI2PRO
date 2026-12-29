# -*- coding: utf-8 -*-
"""商品治理任务中心：治理批次与类目/属性/标题治理。

治理批次、明细、样本、快照、日志在 MySQL 五张治理表中持久化；本地无 MySQL 时
回退到 data/governance_tasks.json，方便离线开发调试。
"""
import json
import math
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

try:
    import certifi
except Exception:  # pragma: no cover
    certifi = None

import calc_cache
import db
import product_center as pc

DATA = pc.DATA
TASKS_FILE = DATA / "governance_tasks.json"
REVIEWS_FILE = DATA / "governance_reviews.json"

DIMENSIONS = ("category", "attribute", "title")
DIM_LABEL = {"category": "类目", "attribute": "属性", "title": "标题"}
MARKETING_WORDS = [
    "轻巧便携", "随身携带", "智能升级", "体验出众", "官方正品", "品质保障",
    "工厂直供", "高性价比", "高端大气", "性价比之王", "火爆热销", "热销", "爆款",
    "超值", "包邮", "正品保证", "限时抢购", "值得拥有", "好用不贵", "强烈推荐",
    "官方", "正品", "特价", "限时", "秒杀", "清仓", "亏本", "抢购", "新品上市",
    "销量第一", "全网第一", "行业第一", "排名第一", "第一品牌", "最好", "最强",
    "最低价", "最便宜", "全网最低", "全网最低价", "顶级", "极致", "京东同款", "淘宝同款",
    "拼多多同款", "京东价", "淘宝价",
    # 第二章 1.2.9.2/1.2.9.5：绝对化、医疗功效、诱导性用语
    "第一", "最佳", "治疗", "消炎", "降三高", "点击有惊喜", "今日必抢",
]
# 第二章 1.2.9.2：长度 30-60 字符（15-30 个汉字，汉字按 2 个字符宽计算）
TITLE_MAX_LEN = 60
TITLE_MIN_LEN = 30
ATTR_PRIORITY_HINTS = ("型号", "规格", "材质", "容量", "功率", "尺寸", "颜色", "重量",
                       "内存", "存储", "电压", "电流", "屏幕", "分辨率", "适用", "包装")
# 第二章 1.2.9.3 分品类标题模板：一级类目 → 参数优先级
TITLE_LEVEL1_HINTS = {
    "办公用品": ("型号", "规格", "核心", "分辨率", "黑白", "彩色", "双面", "功能", "尺寸", "颜色"),
    "制冷暖通": ("规格", "型号", "匹", "功率", "能效", "变频", "功能", "容量", "尺寸"),
    "工具五金": ("规格", "型号", "材质", "尺寸", "长度", "额定", "扭矩"),
    "泵阀管路": ("型号", "流量", "扬程", "额定", "功率", "口径", "材质"),
    "个人防护": ("型号", "指标", "防护", "规格", "适用", "材质", "场景"),
}
CONF_AUTO = float(os.environ.get("GOV_CONF_AUTO", "0.85"))
CONF_PENDING = float(os.environ.get("GOV_CONF_PENDING", "0.5"))
GOV_AI_MAX_PRODUCTS = max(1, int(os.environ.get("GOV_AI_MAX_PRODUCTS", "20") or 20))
MEASURABLE_HINTS = ("尺寸", "容量", "重量", "功率", "电压", "电流", "内存", "分辨率",
                    "时长", "温度", "压力", "浓度", "净含量", "焦距", "像素", "转速")


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _ssl_context():
    """使用 certifi 根证书，修复 Windows 容器内模型 HTTPS 报自签证书链失败的问题。"""
    if certifi is not None:
        return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()


_BUDGET_LOCK = threading.Lock()


def _record_llm_result(budget, ok, err=""):
    if isinstance(budget, dict):
        with _BUDGET_LOCK:
            if ok:
                budget["success"] = int(budget.get("success") or 0) + 1
            elif err:
                budget.setdefault("errors", []).append(str(err)[:160])


def _read_json(path, default):
    try:
        if Path(path).exists():
            obj = json.loads(Path(path).read_text(encoding="utf-8"))
            return obj if isinstance(obj, dict) else default
    except Exception:
        pass
    return default


def _write_json(path, obj):
    DATA.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def _load_reviews():
    d = _read_json(REVIEWS_FILE, {})
    for k in ("category", "anomaly"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    return d


def _save_reviews(d):
    _write_json(REVIEWS_FILE, d)
    db._bump_gov_version()


def _load_tasks_doc():
    try:
        d = db.load_governance_tasks()
    except Exception:
        d = None
        if db.mysql_enabled():
            raise
    if d is None:
        d = _read_json(TASKS_FILE, {})
    if not isinstance(d.get("tasks"), list):
        d = {"seq": 0, "tasks": []}
    d["seq"] = pc._to_int(d.get("seq"), 0)
    return d


def _save_tasks_doc(d):
    try:
        saved = db.save_governance_tasks(d)
    except Exception:
        if db.mysql_enabled():
            raise
        saved = False
    if not saved:
        _write_json(TASKS_FILE, d)
    db._bump_gov_version()


def _public_raw(raw, images, expand_image=True):
    it = pc._normalize(raw)
    if expand_image:
        it["image"] = pc._image_url(it["image"], images)
    return it


def _expand_page_images(items, images):
    """全量缓存只保留图片键，仅对当前页展开图片内容，避免 24MB base64 进入缓存与计算。"""
    if not images:
        return items
    out = []
    for row in items:
        key = str(row.get("image") or "")
        if key and not key.startswith(("data:", "http://", "https://", "/")):
            row = dict(row)
            row["image"] = pc._image_url(key, images)
        out.append(row)
    return out


def _paginate(rows, page, size):
    page = max(1, pc._to_int(page, 1))
    size = max(1, min(100, pc._to_int(size, 10)))
    total = len(rows)
    start = (page - 1) * size
    return rows[start:start + size], {"page": page, "size": size, "total": total,
                                      "pages": max(1, math.ceil(total / size)) if total else 1}


def _onto_map():
    return {str(it.get("categoryCode", "")).strip(): it for it in pc.ontology_items()
            if str(it.get("categoryCode", "")).strip()}


def _bucket_of(conf):
    if conf >= CONF_AUTO:
        return "auto"
    if conf >= CONF_PENDING:
        return "pending"
    return "suspected"


# ==================== 类目治理（规则 → 置信度 → 模型兜底） ====================

_CAT_SEP_RE = re.compile(r"\s*[>＞/／\\→、|｜]\s*")


def _norm_cat_path(text):
    s = _CAT_SEP_RE.sub(">", str(text or "").strip())
    return re.sub(r"\s+", "", s).lower()


def _cat_leaf(text):
    s = _CAT_SEP_RE.sub(">", str(text or "").strip())
    parts = [p.strip() for p in s.split(">") if p.strip()]
    return parts[-1] if parts else ""


def _cat_segments(text):
    s = _CAT_SEP_RE.sub(">", str(text or "").strip())
    return [p.strip() for p in s.split(">") if p.strip()]


def _build_category_ctx(onto_items):
    """预建本地类目库索引，避免每个商品全量扫描 6000+ 叶子。"""
    items = [it for it in (onto_items or []) if isinstance(it, dict)
             and str(it.get("categoryCode") or "").strip()]
    term_index = {}
    path_index = {}
    gram_index = {}
    name_index = {}
    code_index = {}
    fallback_index = {}
    for idx, it in enumerate(items):
        name = str(it.get("name") or "").strip()
        code = str(it.get("categoryCode") or "").strip()
        path = str(it.get("categoryPath") or "").strip()
        syns = [str(x).strip() for x in (it.get("synonyms") or []) if str(x).strip()]
        terms = [str(x).strip() for x in (it.get("terms") or []) if str(x).strip()]
        all_terms = [t for t in dict.fromkeys([name] + syns + terms) if t]
        if code:
            code_index[code] = idx
        path_index.setdefault(_norm_cat_path(path), []).append(idx)
        if name:
            name_index.setdefault(name.lower(), []).append(idx)
        segs = _cat_segments(path)
        if len(segs) >= 4 and name.startswith("其他"):
            # 第二章 1.2.6.1：无匹配四级叶时优先挂“其他+三级名”兜底类目
            fallback_index.setdefault(">".join(s.lower() for s in segs[:3]), []).append(idx)
        for term in all_terms:
            low = term.lower()
            term_index.setdefault(low, []).append(idx)
            for gram in pc._tokens(term + " " + path):
                if len(gram) >= 1:
                    gram_index.setdefault(gram, set()).add(idx)
        # 路径各级也进索引，三级同名兜底用
        for seg in segs:
            term_index.setdefault(seg.lower(), []).append(idx)
        # 类目编码层级（同分优先更深层级）
        it["_govDepth"] = code.count(".")
    return {"items": items, "term_index": term_index, "path_index": path_index,
            "gram_index": gram_index, "name_index": name_index, "code_index": code_index,
            "fallback_index": fallback_index}


def _cat_entry_from_item(it, conf, layer, reason, hits=None, bucket=None, decision=""):
    conf = round(max(0.0, min(1.0, float(conf or 0))), 2)
    b = bucket or _bucket_of(conf)
    if not decision:
        decision = {"auto": "自动采纳", "pending": "建议确认", "suspected": "建议确认（低置信）"}.get(b, "建议确认")
    return {
        "code": str(it.get("categoryCode") or ""),
        "name": str(it.get("name") or ""),
        "path": str(it.get("categoryPath") or it.get("name") or ""),
        "confidence": conf,
        "bucket": b,
        "decision": decision,
        "sourceLayer": layer,
        "reason": reason,
        "hits": hits or [],
        "needsReview": b != "auto",
    }


def _category_rule_match(prod, ctx):
    """规则层：路径/叶子同名 → 同义词/别名 → 三级同名。"""
    items = ctx["items"]
    raw_cat = str(prod.get("category") or "").strip()
    raw_path = raw_cat or str(prod.get("categoryPath") or "").strip()
    if raw_path:
        pn = _norm_cat_path(raw_path)
        hit_ids = ctx["path_index"].get(pn) or []
        if len(hit_ids) == 1:
            it = items[hit_ids[0]]
            return _cat_entry_from_item(it, 0.98, "rule", "命中本地类目完整路径", ["完整路径"])
        if len(hit_ids) > 1:
            it = items[hit_ids[0]]
            return _cat_entry_from_item(it, 0.6, "rule", "本地类目路径同名多个，需人工确认",
                                        ["路径同名"], bucket="pending", decision="歧义人工定")
    segs = _cat_segments(raw_cat)
    # 从叶子往上逐级匹配：叶子同名优先，其次三级同名/叫法变体
    for pos, seg in enumerate(reversed(segs)):
        low = seg.lower()
        hit_ids = ctx["name_index"].get(low) or []
        if len(hit_ids) == 1:
            it = items[hit_ids[0]]
            reason = "叶子与本地四级类目同名" if pos == 0 else "三级类目同名关联到本地叶子"
            return _cat_entry_from_item(it, 0.95 if pos == 0 else 0.9, "rule", reason,
                                        [seg], bucket="auto")
        if len(hit_ids) > 1:
            # 同名叶跨树重复，强制人工确认，不自动挂载
            it = items[hit_ids[0]]
            return _cat_entry_from_item(it, 0.6, "rule", "本地类目同名多个（可能跨树重复），需人工确认",
                                        [seg], bucket="pending", decision="歧义人工定")
        alias_ids = []
        for tid in ctx["term_index"].get(low, []):
            if tid not in alias_ids:
                alias_ids.append(tid)
        if len(alias_ids) == 1:
            it = items[alias_ids[0]]
            return _cat_entry_from_item(it, 0.92 if pos == 0 else 0.88, "rule",
                                        "命中本地类目同义词/别名：" + seg, [seg], bucket="auto")
        if len(alias_ids) > 1:
            # 若多个候选中只有一个四级叶子名完全一致，优先它；否则待人工
            exact = [i for i in alias_ids if str(items[i].get("name") or "").strip().lower() == low]
            if len(exact) == 1 and pos == 0:
                it = items[exact[0]]
                return _cat_entry_from_item(it, 0.95, "rule", "叫法变体命中叶子同名", [seg], bucket="auto")
            it = items[alias_ids[0]]
            return _cat_entry_from_item(it, 0.6, "rule", "命中多个同义类目，需人工确认",
                                        [seg], bucket="pending", decision="歧义人工定")
    return None


def _category_support(prod, ctx, code):
    """商品名称/品牌/原标题/属性是否支持该本地类目，防止原类目挂错时盲信叶子同名。"""
    idx = ctx.get("code_index", {}).get(code)
    if idx is None:
        return 0.0, []
    item = ctx["items"][idx]
    text = " ".join([str(prod.get("name") or ""), str(prod.get("title") or ""),
                     str(prod.get("brand") or "")] +
                    [str(a.get("value") or "") for a in (prod.get("attrs") or [])
                     if isinstance(a, dict)]).strip()
    if not text:
        return 0.0, []
    sc, hits = pc._score_category(text.lower(), pc._tokens(text), item)
    return float(sc), hits[:4]


def _category_confidence_match(prod, ctx):
    """置信度层：用名称/品牌/原标题/属性与本地类目名称、同义词、路径打分。

    不使用原类目字段，避免原类目挂错时把错误节点再次匹配成高分。
    """
    text = " ".join([str(prod.get("name") or ""), str(prod.get("title") or ""),
                     str(prod.get("brand") or "")] +
                    [str(a.get("value") or "") for a in (prod.get("attrs") or [])
                     if isinstance(a, dict)])
    if not text.strip():
        return None, []
    toks = pc._tokens(text)
    cand_ids = set()
    for t in toks:
        cand_ids.update(ctx["gram_index"].get(t) or ())
    if not cand_ids:
        return None, []
    ranked = []
    for idx in cand_ids:
        it = ctx["items"][idx]
        sc, hits = pc._score_category(text.lower(), toks, it)
        if sc <= 0:
            continue
        ranked.append((sc, int(it.get("_govDepth") or 0), -idx, hits, it))
    if not ranked:
        return None, []
    ranked.sort(key=lambda x: (-x[0], -x[1], -x[2]))
    top = []
    for sc, _depth, _neg, hits, it in ranked[:15]:
        top.append((sc, hits, it))
    sc, hits, it = top[0]
    conf = min(0.95, 0.2 + sc / 7.5)
    reason = ("置信度匹配，命中：" + "、".join(hits)) if hits else "置信度匹配：类目路径词元相近"
    entry = _cat_entry_from_item(it, conf, "confidence", reason, hits[:4])
    return entry, top


def _category_model_match(prod, ctx, candidates, ai_first=False, budget=None):
    """模型选类目：只能从本地候选类目里选，结果标来源并进入待人工确认。"""
    if not candidates:
        return None
    brief = []
    code_set = {}
    for sc, hits, it in candidates[:15]:
        code = str(it.get("categoryCode") or "").strip()
        if not code or code in code_set:
            continue
        code_set[code] = it
        brief.append({"categoryCode": code, "name": it.get("name", ""),
                      "path": it.get("categoryPath", ""), "score": round(sc, 2)})
    if not brief:
        return None
    sys_prompt = (
        "你是商品类目匹配助手。只能从给定本地候选类目中选择最匹配的一个四级叶子类目，"
        "不能编造候选之外的编码；无法判断时返回空字符串。只输出 JSON：{\"categoryCode\":\"...\"}"
    )
    obj, _err = _llm_json_call(sys_prompt, {
        "商品": {"名称": prod.get("name", ""), "品牌": prod.get("brand", ""),
                "原类目": prod.get("category", ""), "原标题": prod.get("title", ""),
                "已有属性": prod.get("attrs", [])},
        "本地候选类目": brief,
    }, max_tokens=200)
    if not obj:
        _record_llm_result(budget, False, _err or "模型未返回有效类目结果")
        return None
    code = str(obj.get("categoryCode") or "").strip()
    it = code_set.get(code)
    if not it:
        _record_llm_result(budget, False, "模型类目结果不在候选内：" + code)
        return None
    _record_llm_result(budget, True)
    if ai_first:
        return _cat_entry_from_item(it, 0.7, "model", "AI治理：大模型从本地候选中选择",
                                    ["AI治理"], bucket="pending", decision="建议确认")
    return _cat_entry_from_item(it, 0.6, "model", "模型兜底：从前两层未解决的本地候选中选择",
                                ["模型兜底"], bucket="pending", decision="建议确认")


def _category_govern(raw, ctx, budget=None, ai_first=False):
    """单个商品的类目治理；ai_first=True 为 AI 治理，只调用大模型选类目，不回落规则层。"""
    prod = pc._normalize(raw)
    if ai_first:
        _entry0, top0 = _category_confidence_match(prod, ctx)
        if not top0:
            text = " ".join([prod.get("name", ""), prod.get("title", ""), prod.get("brand", "")])
            toks = pc._tokens(text)
            cand_ids = set()
            for t in toks:
                cand_ids.update(ctx["gram_index"].get(t) or ())
            if cand_ids:
                ranked = []
                for idx in cand_ids:
                    it = ctx["items"][idx]
                    sc, hits = pc._score_category(text.lower(), toks, it)
                    if sc > 0:
                        ranked.append((sc, int(it.get("_govDepth") or 0), -idx, hits, it))
                ranked.sort(key=lambda x: (-x[0], -x[1], -x[2]))
                top0 = [(sc, hits, it) for sc, _d, _n, hits, it in ranked[:15]]
        if top0 and _take_model_budget(budget, "category"):
            ai_entry = _category_model_match(prod, ctx, top0, ai_first=True, budget=budget)
            if ai_entry:
                return ai_entry
        # AI 治理只走大模型，模型失败/未返回时不回落规则或置信度候选
        return None
    rule = _category_rule_match(prod, ctx)
    fallback_rule = None
    if rule:
        support, hits = _category_support(prod, ctx, rule["code"])
        if support >= 1.5 and (hits or support >= 2.0):
            if hits:
                rule["hits"] = list(dict.fromkeys((rule.get("hits") or []) + hits[:2]))
            rule["reason"] = str(rule.get("reason") or "") + "；商品名称/属性支持"
            return rule
        # 原类目可能与商品明显不匹配：不直接自动采纳，降为待人工确认，并尝试按商品信息重新匹配
        fallback_rule = dict(rule)
        fallback_rule.update({
            "confidence": round(min(float(rule.get("confidence") or 0), 0.6), 2),
            "bucket": "pending",
            "decision": "建议确认",
            "reason": str(rule.get("reason") or "") + "；但商品名称/属性关联弱，需人工确认",
            "needsReview": True,
        })
    entry, top = _category_confidence_match(prod, ctx)
    if entry and float(entry.get("confidence") or 0) >= CONF_PENDING:
        return entry
    # 低置信或无结果 → 模型兜底；无候选时把置信度前 15 名交给模型
    if not top:
        # 用商品名和类目词的 2-gram 找低分候选，避免模型无候选可选
        text = " ".join([prod.get("name", ""), prod.get("title", ""), prod.get("brand", "")])
        toks = pc._tokens(text)
        cand_ids = set()
        for t in toks:
            cand_ids.update(ctx["gram_index"].get(t) or ())
        if cand_ids:
            ranked = []
            for idx in cand_ids:
                it = ctx["items"][idx]
                sc, hits = pc._score_category(text.lower(), toks, it)
                if sc > 0:
                    ranked.append((sc, int(it.get("_govDepth") or 0), -idx, hits, it))
            ranked.sort(key=lambda x: (-x[0], -x[1], -x[2]))
            top = [(sc, hits, it) for sc, _d, _n, hits, it in ranked[:15]]
    model_entry = None
    if top and _take_model_budget(budget, "category"):
        model_entry = _category_model_match(prod, ctx, top)
    if model_entry:
        return model_entry
    if fallback_rule:
        return fallback_rule
    # 第二章 1.2.6.1：无匹配四级叶时按完整路径挂对应“其他+三级名”兜底叶，不强行挂相近类目
    segs = _cat_segments(str(prod.get("category") or prod.get("categoryPath") or ""))
    if len(segs) >= 3:
        fb_ids = ctx.get("fallback_index", {}).get(">".join(s.lower() for s in segs[:3])) or []
        if fb_ids:
            return _cat_entry_from_item(
                ctx["items"][fb_ids[0]], 0.55, "rule",
                "无匹配四级叶，按规则建议挂入「其他+三级名」兜底类目，需人工确认",
                ["兜底类目"], bucket="pending", decision="建议确认")
    # 原类目编码已在本地库但商品信息无法匹配：保留编码待人工确认，不自动落库
    code = str(prod.get("categoryCode") or "").strip()
    if code:
        idx = ctx.get("code_index", {}).get(code)
        if idx is not None:
            cur_it = ctx["items"][idx]
            return _cat_entry_from_item(cur_it, 0.5, "rule", "原类目编码已在本地库，但商品信息关联弱，待人工确认",
                                        ["已挂本地类目"], bucket="pending", decision="建议确认")
    return None


# ==================== 商品标题治理 ====================

def _has_marketing(text):
    s = str(text or "")
    return [w for w in MARKETING_WORDS if w in s]


_TITLE_SPLIT_RE = re.compile(r"[·•|｜/\\]+")
_TITLE_PUNCT_RE = re.compile(r"[【】\[\]()（）<>《》\"'“”‘’※★☆✦✧◆◇■□●○▲△▼▽]+")
_TITLE_WORD_RE = re.compile(r"[a-z]+|\d+(?:\.\d+)?", re.I)


def _title_width(text):
    """标题字符宽度：汉字/全角按 2 个字符，英文数字按 1 个字符（第二章 30-60 字符口径）。"""
    w = 0
    for ch in str(text or ""):
        w += 2 if ord(ch) > 127 else 1
    return w


def _title_signature(text):
    """只保留中英文和数字并排序，用于判断标题是否只是改了符号/空格/词序。"""
    s = str(text or "").lower()
    s = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", s)
    return "".join(sorted(s))


def _clean_title_text(text):
    """去营销词、促销词、极限词、特殊符号和无意义分隔符，供标题拼装前清洗。"""
    s = str(text or "")
    s = _TITLE_SPLIT_RE.sub(" ", s)
    s = _TITLE_PUNCT_RE.sub(" ", s)
    for w in sorted(MARKETING_WORDS, key=len, reverse=True):
        s = s.replace(w, " ")
    s = s.replace("——", " ").replace("—", " ").replace("_", " ")
    s = re.sub(r"\s+", " ", s).strip(" -—,，。;；:：")
    return s


def _title_tokens(text):
    return [t for t in re.split(r"\s+", str(text or "").strip()) if t]


def _title_outside_tokens(candidate, allowed_text):
    allowed = {t.lower() for t in _TITLE_WORD_RE.findall(str(allowed_text or ""))}
    out = []
    for tok in _TITLE_WORD_RE.findall(str(candidate or "")):
        if tok.lower() not in allowed and tok not in out:
            out.append(tok)
    return out[:5]


def _normalize_brand(brand):
    b = str(brand or "").strip()
    if not b:
        return ""
    # 英文品牌统一大写；纯中文品牌保持原样
    return b.upper() if re.search(r"[a-z]", b, re.I) else b


def _attr_priority(name, level1=""):
    n = str(name or "")
    hints = TITLE_LEVEL1_HINTS.get(str(level1 or "").strip())
    if hints:
        for i, h in enumerate(hints):
            if h in n:
                return i
        return len(hints)
    for i, h in enumerate(ATTR_PRIORITY_HINTS):
        if h in n:
            return i
    return len(ATTR_PRIORITY_HINTS)


def build_title_candidate(raw):
    """规则层标题拼装：品牌 + 清洗后的核心名称 + 2~4 个关键特征属性。

    只使用品牌、名称、属性值里的词；原标题不参与拼装，不新增未验证规格。
    第二章 1.2.9：无品牌标“其他”，长度 30-60 字符，禁止特殊符号和绝对化/功效/诱导词。
    """
    prod = pc._normalize(raw)
    name_raw = prod["name"]
    brand_raw = _normalize_brand(prod["brand"])
    brand = _clean_title_text(brand_raw) or brand_raw
    if not brand:
        brand = "其他"
    attrs = [a for a in prod["attrs"] if str(a.get("value") or "").strip()]
    if not name_raw and not brand_raw and not attrs:
        return {"status": "待属性补齐", "candidate": "", "evidence": [],
                "reason": "品牌、名称与属性均缺失，无可用标题要素", "selfCheck": "拦截",
                "detailCandidate": "", "sourceLayer": "rule", "confidence": 0}
    cat_path = str(prod.get("categoryPath") or prod.get("category") or "")
    level1 = _cat_segments(cat_path)[0] if _cat_segments(cat_path) else ""
    base = _clean_title_text(name_raw)
    if brand:
        brand_low = brand.lower()
        if base.lower().startswith(brand_low):
            # 名称已带品牌：统一为品牌库/规范化后的写法（英文大写）
            base = brand + base[len(brand):]
        else:
            # 名称中已有品牌但不在开头时去重，再统一前置
            base = re.sub(r"\b%s\b" % re.escape(brand), " ", base, flags=re.I).strip()
            base = (brand + " " + base).strip() if base else brand
    if not base:
        base = brand
    # 关键特征属性优先选 2~4 个，但输出按标准属性模板顺序，避免打乱原模板顺序
    eligible = []
    seen_vals = set()
    for pos, a in enumerate(attrs):
        n = str(a.get("name") or "").strip()
        v = _clean_title_text(a.get("value") or "")
        if not v or len(v) > 18 or v in seen_vals:
            continue
        if _has_marketing(v):
            continue
        if v.lower() in base.lower():
            continue
        eligible.append((pos, n, v))
        seen_vals.add(v)
    # 选关键属性：按一级类目标题模板的优先级取前 4，再还原模板顺序
    main_specs = sorted(sorted(eligible, key=lambda x: (_attr_priority(x[1], level1), x[0]))[:4],
                        key=lambda x: x[0])
    detail_specs = eligible[:6]
    spec_vals = [(n, v) for _p, n, v in main_specs]
    main_vals = []
    truncated = False
    for n, v in spec_vals:
        trial = re.sub(r"\s+", " ", (base + (" " + " ".join(main_vals + [v]))).strip())
        if _title_width(trial) > TITLE_MAX_LEN:
            truncated = True
            continue
        main_vals.append(v)
    candidate = re.sub(r"\s+", " ", (base + (" " + " ".join(main_vals) if main_vals else "")).strip())
    detail_vals = []
    for _pos, n, v in detail_specs:
        trial = re.sub(r"\s+", " ", (base + " " + " ".join(detail_vals + [v])).strip())
        if _title_width(trial) > TITLE_MAX_LEN:
            truncated = True
            break
        detail_vals.append(v)
    detail_candidate = re.sub(r"\s+", " ", (base + (" " + " ".join(detail_vals) if detail_vals else "")).strip())
    # 去重：重复 token 只保留第一次出现（防止名称和属性重复带入）
    def dedupe(text):
        seen, out = set(), []
        for tok in _title_tokens(text):
            key = tok.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(tok)
        return " ".join(out)
    candidate = dedupe(candidate)
    detail_candidate = dedupe(detail_candidate)

    corpus = " ".join([brand, name_raw] + [str(a.get("name") or "") + " " + str(a.get("value") or "")
                                          for a in attrs])
    bad = _has_marketing(candidate)
    if bad:
        return {"status": "待属性补齐", "candidate": "", "evidence": [],
                "reason": "自检拦截：候选含营销/违禁词 " + "、".join(bad), "selfCheck": "拦截",
                "detailCandidate": "", "sourceLayer": "rule", "confidence": 0}
    outside = _title_outside_tokens(candidate, corpus)
    if outside:
        return {"status": "待属性补齐", "candidate": "", "evidence": [],
                "reason": "自检拦截：出现属性表外英文/数字词 " + "、".join(outside),
                "selfCheck": "拦截", "detailCandidate": "", "sourceLayer": "rule", "confidence": 0}
    # 仅去符号/空格、核心信息未变化的，不算治理结果（避免 1444 条伪变更）
    if _title_signature(candidate) == _title_signature(prod.get("title") or name_raw):
        return {"status": "无需治理", "candidate": "", "evidence": [],
                "reason": "规则清洗后与原标题等价，仅符号/空格差异，不产生标题变更",
                "selfCheck": "通过", "detailCandidate": "", "sourceLayer": "rule", "confidence": 0}
    if _title_width(candidate) < TITLE_MIN_LEN:
        return {"status": "待属性补齐", "candidate": candidate, "evidence": [],
                "reason": "自检拦截：候选少于 %d 字符（约 15 个汉字），信息不足，需补属性或进入模型兜底" % TITLE_MIN_LEN,
                "selfCheck": "拦截", "detailCandidate": detail_candidate,
                "sourceLayer": "rule", "confidence": 0}
    reason = "由品牌/核心名称与关键特征属性拼装，已清洗营销词并去除重复词"
    if truncated:
        reason += "（超长已截断末尾属性，最长 %d 字符）" % TITLE_MAX_LEN
    if not main_vals:
        reason += "；当前无可拼装的属性值"
    return {"status": "候选", "candidate": candidate,
            "detailCandidate": detail_candidate,
            "evidence": [f"{n}={v}" for n, v in spec_vals[:4]],
            "reason": reason, "selfCheck": "通过",
            "sourceLayer": "rule", "confidence": 0.95 if main_vals else 0.8}


def _llm_json_call(system_prompt, user_payload, max_tokens=600):
    key = os.environ.get("DEEPSEEK_KEY", "").strip()
    if not key:
        return None, "未配置 DEEPSEEK_KEY"
    payload = {
        "model": "deepseek-chat",
        "messages": [{"role": "system", "content": system_prompt},
                     {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)}],
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "stream": False,
    }
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30, context=_ssl_context()) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"].get("content") or ""
        m = re.search(r"\{[\s\S]*\}", content)
        obj = json.loads(m.group(0) if m else content)
        return (obj if isinstance(obj, dict) else None), ""
    except urllib.error.HTTPError as e:
        return None, "模型接口 HTTP %s" % e.code
    except Exception as e:
        return None, str(e)[:160]


def _call_llm_title(raw, onto=None, budget=None):
    prod = pc._normalize(raw)
    brand = _normalize_brand(prod["brand"])
    allowed_text = " ".join([brand, prod["name"], prod["title"]] +
                            [str(a.get("name") or "") + " " + str(a.get("value") or "")
                             for a in prod["attrs"]])
    sys_prompt = (
        "你是商品标题规范化助手。只能使用给定商品字段里已有的品牌、名称、型号、数字和属性值，"
        "不能新增任何品牌、规格、型号或卖点。删除营销词、促销词、极限词、特殊符号、重复词和平台同款词；"
        "英文品牌大写，无品牌时品牌位写“其他”；标题按“品牌 + 核心名称/品类词 + 规格/型号 + 2~4 个关键特征属性”拼装，"
        "总长度 30~60 字符（约 15~30 个汉字），少于 30 字符时返回空字符串。只输出 JSON：{\"title\":\"...\"}"
    )
    obj, _err = _llm_json_call(sys_prompt, {
        "品牌": brand, "商品名称": prod["name"], "原标题": prod["title"],
        "原类目": prod["category"], "标准类目": (onto or {}).get("name", ""),
        "已有属性": prod["attrs"], "禁用词": MARKETING_WORDS,
    }, max_tokens=300)
    if not obj:
        _record_llm_result(budget, False, _err or "模型未返回标题结果")
        return None
    cand = _clean_title_text(str(obj.get("title") or ""))
    if not cand or _title_width(cand) > TITLE_MAX_LEN or _title_width(cand) < TITLE_MIN_LEN:
        return None
    if _has_marketing(cand):
        return None
    # 去重后自检
    seen, toks = set(), []
    for tok in _title_tokens(cand):
        if tok.lower() not in seen:
            seen.add(tok.lower())
            toks.append(tok)
    cand = " ".join(toks)
    if _title_outside_tokens(cand, allowed_text):
        _record_llm_result(budget, False, "模型标题含表外信息")
        return None
    _record_llm_result(budget, True)
    return {"status": "候选", "candidate": cand, "detailCandidate": cand,
            "evidence": ["模型兜底重写"], "reason": "规则层未产出合格标题，由模型在给定字段内重写",
            "selfCheck": "通过", "sourceLayer": "model", "confidence": 0.65, "needsReview": True}


def title_candidate_for_product(raw, onto=None, budget=None, ai_first=False):
    """标题治理：规则优先走三级链路；AI治理模式只调用大模型，不回落规则。"""
    if ai_first:
        if not _take_model_budget(budget, "title"):
            return {"status": "待属性补齐", "candidate": "", "evidence": [],
                    "reason": "AI治理：模型调用预算不足", "selfCheck": "拦截",
                    "detailCandidate": "", "sourceLayer": "model", "confidence": 0}
        model = _call_llm_title(raw, onto, budget=budget)
        if model:
            model["evidence"] = ["AI治理"]
            model["reason"] = "AI治理：仅通过大模型优化标题"
            return model
        return {"status": "待属性补齐", "candidate": "", "evidence": [],
                "reason": "AI治理：大模型未产出合格标题", "selfCheck": "拦截",
                "detailCandidate": "", "sourceLayer": "model", "confidence": 0}
    built = build_title_candidate(raw)
    if built.get("selfCheck") == "通过" and built.get("candidate"):
        return built
    if not _take_model_budget(budget, "title"):
        return built
    model = _call_llm_title(raw, onto, budget=budget)
    if model:
        return model
    return built


# ==================== 属性补全（只补缺失：规则 → 置信度 → 模型兜底） ====================

def _take_model_budget(budget, key):
    if not isinstance(budget, dict):
        return True
    if key not in budget:
        return True
    with _BUDGET_LOCK:
        if int(budget.get(key) or 0) <= 0:
            budget[key + "Skipped"] = int(budget.get(key + "Skipped") or 0) + 1
            return False
        budget[key] = int(budget[key]) - 1
        budget[key + "Used"] = int(budget.get(key + "Used") or 0) + 1
        return True


def _existing_attr_map(product):
    out = {}
    for a in product.get("attrs") or []:
        if not isinstance(a, dict):
            continue
        n = str(a.get("name") or "").strip()
        v = str(a.get("value") or "").strip()
        if n and v:
            out[n] = v
    return out


def _validate_attr_value(spec, value):
    spec = spec if isinstance(spec, dict) else {}
    val = pc.standardize_attr_value(spec, value)
    if not val or len(val) > 80:
        return ""
    if _has_marketing(val):
        return ""
    atype = str(spec.get("type") or "").strip().lower()
    unit = str(spec.get("unit") or "").strip()
    values = [str(v).strip() for v in (spec.get("values") or []) if str(v).strip()]
    if values:
        if "multi" in atype or "多选" in atype:
            parts = [p.strip() for p in re.split(r"[、,，;；/]", val) if p.strip()]
            canon = []
            for p in parts:
                hit = next((v for v in values if v.lower() == p.lower() or v == p), None)
                if not hit:
                    # 多选也可能整个值就是其中一个枚举
                    hit = next((v for v in values if p.lower() in v.lower()), None)
                if not hit:
                    return ""
                if hit not in canon:
                    canon.append(hit)
            return "、".join(canon) if canon else ""
        hit = next((v for v in values if v.lower() == val.lower() or v == val), None)
        if not hit:
            hit = next((v for v in values if len(v) >= 2 and v.lower() in val.lower()), None)
        if not hit:
            return ""
        return hit
    if "num" in atype or "number" in atype or "数字" in atype or "数值" in atype:
        m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(.*)$", val)
        if not m:
            return ""
        num, tail = m.group(1), m.group(2).strip()
        if unit and not tail:
            return num + unit
        return (num + (tail[:16] if tail else "")).strip()
    if unit and re.match(r"^\d+(?:\.\d+)?$", val):
        return val + unit
    return val


def _extract_missing_attr_rule(product, spec, used_values=None):
    """规则层/置信度层：针对单个缺失属性，从名称、原标题、已有属性中提取。"""
    an = str(spec.get("name") or "").strip()
    atype = str(spec.get("type") or "").strip().lower()
    unit = str(spec.get("unit") or "").strip()
    values = [str(v).strip() for v in (spec.get("values") or []) if str(v).strip()]
    examples = [str(v).strip() for v in (spec.get("examples") or []) if str(v).strip()]
    ref = str(spec.get("ref") or "").strip()
    if ref:
        if "品牌" in ref:
            brand = str(product.get("brand") or "").strip()
            if brand:
                return {"attrName": an, "rawValue": brand, "standardValue": brand,
                        "route": "直采", "source": "规则", "sourceLayer": "rule",
                        "confidence": 0.98, "reason": "商品品牌字段直采",
                        "bucket": "auto", "needsReview": False}
        # 对象引用（销售单位等）不从标题文本硬猜
        return None
    text_raw = " ".join([str(product.get("name") or ""), str(product.get("title") or "")]).strip()
    text_low = text_raw.lower()
    existing = _existing_attr_map(product)
    used_values = used_values if isinstance(used_values, set) else set()
    candidates = []

    def add(val, conf, layer, reason):
        canon = _validate_attr_value(spec, val)
        if canon and canon not in used_values:
            candidates.append((conf, layer, canon, reason))

    for k, v in existing.items():
        if k != an and (an in k or k in an):
            add(v, 0.85, "rule", "已有相近属性名取值：" + k)
            break
    if values:
        matched = []
        for v in sorted(values, key=len, reverse=True):
            if v.lower() in text_low and v not in matched and v not in used_values:
                matched.append(v)
        if matched:
            val = "、".join(matched[:6]) if ("multi" in atype or "多选" in atype) else matched[0]
            add(val, 0.9, "rule", "枚举值命中：" + matched[0])
    if examples:
        for ex in sorted(examples, key=len, reverse=True):
            if ex.lower() in text_low:
                add(ex, 0.8, "confidence", "属性示例命中：" + ex)
                break
    units = []
    for u in [unit] + list(spec.get("unitAliases") or []):
        u = str(u or "").strip()
        if u and u not in units:
            units.append(u)
    if units:
        pat = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%s)" % "|".join(
            re.escape(u) for u in sorted(units, key=len, reverse=True)), re.I)
        matches = [m for m in pat.finditer(text_raw)
                   if _validate_attr_value(spec, m.group(0).replace(" ", "")) not in used_values]
        if matches:
            pick = matches[0]
            # 同单位属性（如运行内存/存储容量都用 GB）优先按属性名关键词就近取值
            hints = []
            if any(h in an for h in ("内存", "运行")):
                hints = ["内存", "运行", "RAM", "ram"]
            elif any(h in an for h in ("存储", "容量", "硬盘")):
                hints = ["存储", "容量", "硬盘", "ROM", "rom"]
            if len(matches) > 1 and hints:
                best = None
                for m in matches:
                    around = text_raw[max(0, m.start() - 8): m.end() + 8]
                    if any(h in around for h in hints):
                        best = m
                        break
                if best is not None:
                    pick = best
            add(pick.group(0).replace(" ", ""), 0.9, "rule",
                "单位/数值正则命中：" + pick.group(0))
    if not candidates:
        m = re.search(r"%s\s*[:：=]?\s*([^,，;；/|\s]+)" % re.escape(an), text_raw)
        if m:
            add(m.group(1).strip(), 0.72, "confidence", "属性名就近取值")
    if not candidates:
        return None
    candidates.sort(key=lambda x: -x[0])
    top = candidates[0]
    distinct = {c[2] for c in candidates if c[0] >= top[0] - 0.05}
    if len(distinct) > 1:
        # 有多个不同值候选，降为置信度待复核
        top = (0.6, "confidence", top[2], "多候选值需复核：" + "、".join(sorted(distinct)[:3]))
    conf, layer, val, reason = top
    return {"attrName": an, "rawValue": existing.get(an, "—"), "standardValue": val,
            "route": "归一", "source": "规则", "sourceLayer": layer,
            "confidence": round(conf, 2), "reason": reason,
            "bucket": _bucket_of(conf), "needsReview": conf < 0.8}


def govern_attributes_for_product(product, onto, budget=None, ai_first=False):
    """按标准类目属性模板只补缺失属性；ai_first=True 为 AI 治理，只调用大模型补属性，不回落规则。"""
    if not onto:
        return []
    existing = _existing_attr_map(product)
    specs = [s for s in (onto.get("attrs") or []) if isinstance(s, dict)
             and str(s.get("name") or "").strip()]
    missing_specs = []
    for spec in specs:
        name = str(spec.get("name") or "").strip()
        if name in existing:
            continue
        missing_specs.append(spec)
    if not missing_specs:
        return []
    if ai_first:
        items = []
        ref_names = {str(s.get("name") or "").strip() for s in missing_specs
                     if str(s.get("ref") or "").strip()}
        found = {}
        if any(not str(s.get("ref") or "").strip() for s in missing_specs) and _take_model_budget(budget, "attribute"):
            found, info = pc._call_llm_extract(product, onto, set(existing.keys()) | ref_names)
            if info.get("used"):
                _record_llm_result(budget, bool(info.get("ok")), info.get("error") or "模型属性抽取失败")
        for spec in missing_specs:
            name = str(spec.get("name") or "").strip()
            if str(spec.get("ref") or "").strip():
                continue
            val = found.get(name)
            if not val:
                continue
            canon = _validate_attr_value(spec, val)
            if not canon:
                continue
            items.append({
                "attrName": name, "rawValue": existing.get(name, "—"),
                "standardValue": canon, "route": "AI治理", "source": "AI预填",
                "sourceLayer": "model", "confidence": 0.7,
                "reason": "AI治理：大模型在标准属性模板内补全",
                "bucket": "pending", "needsReview": True,
            })
        # AI 治理只采用大模型结果，不回落规则提取
        return items
    items = []
    remaining = []
    used_values = set()
    for spec in missing_specs:
        name = str(spec.get("name") or "").strip()
        got = _extract_missing_attr_rule(product, spec, used_values)
        if got:
            items.append(got)
            used_values.add(got["standardValue"])
        elif not str(spec.get("ref") or "").strip():
            # 对象引用属性（销售单位等）不交给模型猜测
            remaining.append(spec)
    if remaining and _take_model_budget(budget, "attribute"):
        exclude_names = set(existing.keys()) | {it["attrName"] for it in items}
        found, _info = pc._call_llm_extract(product, onto, exclude_names)
        for spec in remaining:
            name = str(spec.get("name") or "").strip()
            val = found.get(name)
            if not val:
                continue
            canon = _validate_attr_value(spec, val)
            if not canon:
                continue
            items.append({
                "attrName": name, "rawValue": existing.get(name, "—"),
                "standardValue": canon, "route": "AI兜底", "source": "AI预填",
                "sourceLayer": "model", "confidence": 0.6,
                "reason": "模型兜底：在标准属性模板与允许值内补全",
                "bucket": "pending", "needsReview": True,
            })
    return items


# ==================== 商品标题治理 ====================


def _title_row(raw, images, expand_image=True):
    prod = _public_raw(raw, images, expand_image)
    built = build_title_candidate(raw)
    std = str(raw.get("stdTitle", "")).strip()
    saved_status = str(raw.get("titleStatus", "")).strip()
    if std:
        status = "生效中"
        current = std
    elif saved_status == "已回退":
        status = "已回退"
        current = ""
    else:
        status = built["status"]
        current = ""
    return {
        "id": prod["id"], "name": prod["name"], "brand": prod["brand"], "image": prod["image"],
        "category": prod["category"], "categoryName": prod["categoryName"],
        "originalTitle": prod["title"],
        "candidate": built["candidate"],
        "detailCandidate": built.get("detailCandidate", ""),
        "currentTitle": current,
        "titleStatus": status,
        "version": pc._to_int(raw.get("titleVersion"), 0),
        "selfCheck": built["selfCheck"],
        "reason": built["reason"],
        "evidence": built["evidence"],
        "history": raw.get("titleHistory") if isinstance(raw.get("titleHistory"), list) else [],
        "updatedAt": str(raw.get("titleUpdatedAt", "")),
    }


def _title_dataset():
    hit = calc_cache.get("gov:title_dataset")
    if hit is not None:
        return hit
    doc = pc._load_doc()
    images = doc.get("images") or {}
    rows = []
    stats = {"candidate": 0, "active": 0, "pendingAttr": 0, "rolledBack": 0, "blocked": 0}
    for raw in doc.get("items", []):
        row = _title_row(raw, images, False)
        st = row["titleStatus"]
        if st == "候选":
            stats["candidate"] += 1
        elif st == "生效中":
            stats["active"] += 1
        elif st == "待属性补齐":
            stats["pendingAttr"] += 1
        elif st == "已回退":
            stats["rolledBack"] += 1
        if row["selfCheck"] == "拦截":
            stats["blocked"] += 1
        rows.append(row)
    out = {"rows": rows, "stats": stats, "images": images}
    calc_cache.set("gov:title_dataset", out)
    return out


def title_list(q="", status="all", page=1, size=10):
    ds = _title_dataset()
    kw = str(q or "").strip().lower()
    rows = []
    for row in ds["rows"]:
        st = row["titleStatus"]
        if status and status != "all" and st != status:
            continue
        if kw:
            hay = " ".join([row["id"], row["name"], row["originalTitle"], row["candidate"],
                            row["category"]]).lower()
            if kw not in hay:
                continue
        rows.append(row)
    items, meta = _paginate(rows, page, size)
    return {"items": _expand_page_images(items, ds.get("images")),
            "page": meta, "stats": ds["stats"], "status": status}


def title_generate(ids=None):
    """批量生成候选（候选实时派生，本接口只做统计与返回预览，不直接生效）。"""
    doc = pc._load_doc()
    images = doc.get("images") or {}
    id_set = set(str(x) for x in (ids or []) if str(x).strip())
    rows = []
    blocked = 0
    for raw in doc.get("items", []):
        if id_set and str(raw.get("id", "")) not in id_set:
            continue
        row = _title_row(raw, images)
        if row["selfCheck"] == "拦截":
            blocked += 1
        rows.append(row)
    return {"ok": True, "generated": len(rows) - blocked, "blocked": blocked,
            "total": len(rows), "items": rows[:20]}


def title_adopt(pid, custom_title=""):
    pid = str(pid or "").strip()
    doc = pc._load_doc()
    raw_items = list(doc.get("items") or [])
    idx = next((i for i, r in enumerate(raw_items) if str((r or {}).get("id", "")).strip() == pid), None)
    if idx is None:
        return {"ok": False, "error": "商品不存在"}
    raw = dict(raw_items[idx] or {})
    custom = str(custom_title or "").strip()
    if custom:
        if len(custom) > 60:
            return {"ok": False, "error": "标题长度不超过 60 字符"}
        bad = _has_marketing(custom)
        if bad:
            return {"ok": False, "error": "自检拦截：候选含营销词 " + "、".join(bad)}
        # 自检：标题中的连续英文/数字词需能在属性或名称中找到
        corpus = " ".join([str(raw.get("brand", "")), str(raw.get("name", ""))] +
                          [str(a.get("value", "")) for a in (raw.get("attrs") or [])
                           if isinstance(a, dict)]).lower()
        tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9\.\-]*", custom)
        unknown = [t for t in tokens if t.lower() not in corpus]
        if unknown:
            return {"ok": False, "error": "自检拦截：标题含属性表外词 " + "、".join(unknown[:3])}
        title = custom
    else:
        built = build_title_candidate(raw)
        if built["status"] != "候选" or not built["candidate"]:
            return {"ok": False, "error": built["reason"] or "无法生成候选标题"}
        title = built["candidate"]
    now = _now()
    old_std = str(raw.get("stdTitle", "")).strip()
    history = raw.get("titleHistory") if isinstance(raw.get("titleHistory"), list) else []
    history = list(history)
    if old_std and old_std != title:
        history.append({"title": old_std, "version": pc._to_int(raw.get("titleVersion"), 0),
                        "at": raw.get("titleUpdatedAt", "")})
    version = pc._to_int(raw.get("titleVersion"), 0) + 1
    raw["stdTitle"] = title
    raw["titleStatus"] = "生效中"
    raw["titleVersion"] = version
    raw["titleUpdatedAt"] = now
    raw["titleHistory"] = history[-10:]
    raw["updatedAt"] = now
    raw_items[idx] = raw
    doc = dict(doc)
    doc["items"] = raw_items
    pc._save_doc(doc)
    return {"ok": True, "id": pid, "title": title, "version": version, "updatedAt": now,
            "row": _title_row(raw, doc.get("images") or {})}


def title_rollback(pid):
    pid = str(pid or "").strip()
    doc = pc._load_doc()
    raw_items = list(doc.get("items") or [])
    idx = next((i for i, r in enumerate(raw_items) if str((r or {}).get("id", "")).strip() == pid), None)
    if idx is None:
        return {"ok": False, "error": "商品不存在"}
    raw = dict(raw_items[idx] or {})
    history = raw.get("titleHistory") if isinstance(raw.get("titleHistory"), list) else []
    history = list(history)
    now = _now()
    if history:
        prev = history.pop()
        raw["stdTitle"] = str(prev.get("title", "")).strip()
        raw["titleVersion"] = pc._to_int(prev.get("version"), 0)
        raw["titleStatus"] = "生效中" if raw["stdTitle"] else "已回退"
    else:
        raw["stdTitle"] = ""
        raw["titleVersion"] = 0
        raw["titleStatus"] = "已回退"
    raw["titleHistory"] = history[-10:]
    raw["titleUpdatedAt"] = now
    raw["updatedAt"] = now
    raw_items[idx] = raw
    doc = dict(doc)
    doc["items"] = raw_items
    pc._save_doc(doc)
    return {"ok": True, "id": pid, "row": _title_row(raw, doc.get("images") or {})}


# ==================== 类目专项治理 ====================

def _category_derived(raw, onto_items):
    prod = pc._normalize(raw)
    sugg = pc.suggest_categories(prod, onto_items, top_k=3)
    if not sugg:
        return None
    return sugg[0], sugg


def _category_dataset():
    hit = calc_cache.get("gov:category_dataset")
    if hit is not None:
        return hit
    ver0 = calc_cache.version()
    doc = pc._load_doc()
    images = doc.get("images") or {}
    onto_items = pc.ontology_items()
    reviews = _load_reviews().get("category", {})
    rows = []
    hays = []
    stats = {"total": 0, "auto": 0, "pending": 0, "suspected": 0,
             "accepted": 0, "rejected": 0, "committed": 0, "unreviewed": 0}
    for raw in doc.get("items", []):
        derived = _category_derived(raw, onto_items)
        if not derived:
            continue
        top, sugg = derived
        prod = _public_raw(raw, images, False)
        b = _bucket_of(float(top.get("confidence") or 0))
        dec = reviews.get(prod["id"]) if isinstance(reviews.get(prod["id"]), dict) else None
        decision = str(dec.get("decision", "")) if dec else ""
        target = {
            "categoryCode": top["categoryCode"], "name": top["name"],
            "categoryPath": top["categoryPath"],
        }
        if decision == "override" and dec:
            target = {"categoryCode": dec.get("targetCode", ""), "name": dec.get("targetName", ""),
                      "categoryPath": dec.get("targetPath", "")}
        committed = bool(dec.get("committed")) if dec else False
        status = "待确认"
        if decision == "rejected":
            status = "已驳回"
        elif decision in ("accepted", "override"):
            status = "已提交" if committed else "待提交"
        elif b == "auto":
            status = "自动采纳"
        stats["total"] += 1
        stats[b] += 1
        if decision == "accepted" or decision == "override":
            stats["accepted"] += 1
        if decision == "rejected":
            stats["rejected"] += 1
        if committed:
            stats["committed"] += 1
        if not decision and b != "auto":
            stats["unreviewed"] += 1
        rows.append({
            "id": prod["id"], "name": prod["name"], "image": prod["image"],
            "currentCategory": prod["category"],
            "currentPath": prod["categoryPath"] or prod["category"],
            "targetCode": target["categoryCode"], "targetName": target["name"],
            "targetPath": target["categoryPath"] or target["name"],
            "confidence": round(float(top.get("confidence") or 0), 2),
            "score": top.get("score", 0),
            "reason": top.get("reason", ""),
            "bucket": b, "bucketLabel": {"auto": "自动采纳", "pending": "待确认", "suspected": "疑似错挂"}[b],
            "decision": decision or "",
            "status": status, "committed": committed,
            "reviewedAt": dec.get("at", "") if dec else "",
            "suggestions": sugg,
        })
        hays.append(" ".join([prod["id"], prod["name"], prod["category"], top["name"],
                              target.get("name", "")]).lower())
    out = {"rows": rows, "hays": hays, "stats": stats,
           "ontologyCount": len(onto_items), "images": images}
    calc_cache.set("gov:category_dataset", out, ver0)
    return out


def category_list(q="", bucket="all", review="all", page=1, size=10):
    ds = _category_dataset()
    kw = str(q or "").strip().lower()
    rows = []
    for row, hay in zip(ds["rows"], ds["hays"]):
        b = row["bucket"]
        decision = row["decision"]
        committed = row["committed"]
        if bucket and bucket != "all" and b != bucket:
            continue
        if review == "unreviewed" and (decision or b == "auto"):
            continue
        if review == "pending_commit" and not (decision in ("accepted", "override") and not committed):
            continue
        if review == "rejected" and decision != "rejected":
            continue
        if review == "committed" and not committed:
            continue
        if kw and kw not in hay:
            continue
        rows.append(row)
    items, meta = _paginate(rows, page, size)
    return {"items": _expand_page_images(items, ds.get("images")),
            "page": meta, "stats": ds["stats"],
            "ontologyCount": ds["ontologyCount"]}


def category_review(pid, decision, category_code=""):
    pid = str(pid or "").strip()
    decision = str(decision or "").strip()
    doc = pc._load_doc()
    raw = next((r for r in doc.get("items", []) if str((r or {}).get("id", "")).strip() == pid), None)
    if not raw:
        return {"ok": False, "error": "商品不存在"}
    onto_map = _onto_map()
    reviews = _load_reviews()
    cat_reviews = reviews["category"]
    if decision == "reset":
        cat_reviews.pop(pid, None)
        _save_reviews(reviews)
        return {"ok": True, "id": pid, "decision": ""}
    if decision == "rejected":
        derived = _category_derived(raw, pc.ontology_items())
        target = derived[0] if derived else {}
        cat_reviews[pid] = {
            "decision": "rejected", "targetCode": target.get("categoryCode", ""),
            "targetName": target.get("name", ""), "targetPath": target.get("categoryPath", ""),
            "at": _now(), "committed": False,
        }
    else:
        if decision == "override":
            code = str(category_code or "").strip()
            onto = onto_map.get(code)
            if not onto:
                return {"ok": False, "error": "改判目标本体类目不存在"}
            target = {"categoryCode": code, "name": str(onto.get("name", "")),
                      "categoryPath": str(onto.get("categoryPath", ""))}
        elif decision == "accepted":
            derived = _category_derived(raw, pc.ontology_items())
            if not derived:
                return {"ok": False, "error": "当前商品没有类目推荐可采纳"}
            target = derived[0]
        else:
            return {"ok": False, "error": "未知判定类型"}
        cat_reviews[pid] = {
            "decision": decision, "targetCode": target["categoryCode"],
            "targetName": target["name"], "targetPath": target["categoryPath"],
            "at": _now(), "committed": False,
        }
    _save_reviews(reviews)
    return {"ok": True, "id": pid, "decision": decision, "target": cat_reviews[pid]}


def category_auto_accept(ids=None):
    """把自动采纳桶的候选批量落为“待提交”。"""
    doc = pc._load_doc()
    onto_items = pc.ontology_items()
    reviews = _load_reviews()
    cat_reviews = reviews["category"]
    wanted = set(str(x) for x in (ids or []) if str(x).strip())
    n = 0
    for raw in doc.get("items", []):
        pid = str((raw or {}).get("id", "")).strip()
        if wanted and pid not in wanted:
            continue
        if isinstance(cat_reviews.get(pid), dict):
            continue
        derived = _category_derived(raw, onto_items)
        if not derived:
            continue
        top = derived[0]
        if _bucket_of(float(top.get("confidence") or 0)) != "auto":
            continue
        cat_reviews[pid] = {
            "decision": "accepted", "targetCode": top["categoryCode"],
            "targetName": top["name"], "targetPath": top["categoryPath"],
            "at": _now(), "committed": False,
        }
        n += 1
    _save_reviews(reviews)
    return {"ok": True, "accepted": n}


def category_commit(ids=None):
    """批量提交：把已采纳/改判的商品挂到目标本体类目。"""
    reviews = _load_reviews()
    cat_reviews = reviews["category"]
    wanted = set(str(x) for x in (ids or []) if str(x).strip())
    apply_items = []
    targets = []
    for pid, dec in list(cat_reviews.items()):
        if wanted and pid not in wanted:
            continue
        if not isinstance(dec, dict) or dec.get("decision") not in ("accepted", "override"):
            continue
        if dec.get("committed"):
            continue
        code = str(dec.get("targetCode", "")).strip()
        if not code:
            continue
        apply_items.append({"id": pid, "categoryCode": code, "attrs": []})
        targets.append(pid)
    if not apply_items:
        return {"ok": True, "updated": 0, "message": "没有待提交的类目判定"}
    result = pc.governance_apply(apply_items)
    if not result.get("ok"):
        return result
    now = _now()
    for pid in targets:
        cat_reviews[pid]["committed"] = True
        cat_reviews[pid]["committedAt"] = now
    _save_reviews(reviews)
    return {"ok": True, "updated": len(targets), "errors": result.get("errors", [])}


# ==================== 属性专项治理 ====================

def _attr_records_for_raw(raw, onto, images):
    prod = _public_raw(raw, images)
    ext = pc.extract_for_product(prod, onto, use_llm=False)
    found = {a["name"]: a for a in ext.get("attrs", [])}
    raw_attrs = [a for a in (raw.get("attrs") or []) if isinstance(a, dict)]
    raw_map = {str(a.get("name", "")).strip(): a for a in raw_attrs if str(a.get("name", "")).strip()}
    specs = [s for s in (onto.get("attrs") or []) if isinstance(s, dict) and str(s.get("name", "")).strip()]
    records = []
    for spec in specs:
        name = str(spec.get("name", "")).strip()
        ex = found.get(name)
        src = str(ex.get("source", "")) if ex else ""
        std_val = str(ex.get("value", "")) if ex else ""
        conf = float(ex.get("confidence") or 0) if ex else 0.0
        raw_val = ""
        route = "未补缺"
        source = "未补缺"
        if ex and src == "existing" and name in raw_map:
            raw_val = str(raw_map[name].get("value", "")).strip()
            rsrc = str(raw_map[name].get("source", "")).strip()
            route, source = "直采", ("人工" if rsrc == "manual" else "直采")
        elif ex and src == "existing":
            # 兄弟属性名归一
            matched = ""
            for k, a in raw_map.items():
                if k != name and (name in k or k in name):
                    matched = str(a.get("value", "")).strip()
                    break
            raw_val = matched or "—"
            route, source = "归一", "归一"
        elif ex and src == "rule":
            raw_val = "—"
            route, source = "归一", "规则"
        elif ex and src == "llm":
            raw_val = "—"
            route, source = "AI兜底", "AI预填"
        elif ex:
            raw_val = "—"
            route, source = "直采", "直采"
        records.append({
            "id": prod["id"], "productId": prod["id"], "name": prod["name"], "image": prod["image"],
            "categoryName": prod["categoryName"] or onto.get("name", ""),
            "categoryPath": prod["categoryPath"] or onto.get("categoryPath", ""),
            "categoryCode": prod["categoryCode"],
            "attrName": name, "rawValue": raw_val, "standardValue": std_val,
            "route": route, "source": source,
            "confidence": round(conf, 2), "required": bool(spec.get("required")),
            "updatedAt": prod["updatedAt"],
        })
    return records


def _attr_dataset():
    hit = calc_cache.get("gov:attr_dataset")
    if hit is not None:
        return hit
    doc = pc._load_doc()
    images = doc.get("images") or {}
    onto_map = _onto_map()
    rows = []
    bound_products = 0
    for raw in doc.get("items", []):
        prod = pc._normalize(raw)
        onto = onto_map.get(prod["categoryCode"])
        if not onto:
            continue
        bound_products += 1
        rows.extend(_attr_records_for_raw(raw, onto, images))
    stats = {"records": len(rows), "filled": 0, "direct": 0, "normalized": 0,
             "ai": 0, "missing": 0, "boundProducts": bound_products}
    for r in rows:
        if r["route"] == "未补缺":
            stats["missing"] += 1
        else:
            stats["filled"] += 1
        if r["route"] == "直采":
            stats["direct"] += 1
        elif r["route"] == "归一":
            stats["normalized"] += 1
        elif r["route"] == "AI兜底":
            stats["ai"] += 1
    out = {"rows": rows, "stats": stats, "knownCategories": len(onto_map)}
    calc_cache.set("gov:attr_dataset", out)
    return out


def attr_list(q="", route="all", source="all", page=1, size=15):
    ds = _attr_dataset()
    kw = str(q or "").strip().lower()
    filtered = []
    for r in ds["rows"]:
        if route and route != "all" and r["route"] != route:
            continue
        if source and source != "all" and r["source"] != source:
            continue
        if kw:
            hay = " ".join([r["id"], r["name"], r["attrName"], r["standardValue"],
                            r["rawValue"], r["categoryPath"]]).lower()
            if kw not in hay:
                continue
        filtered.append(r)
    items, meta = _paginate(filtered, page, size)
    return {"items": items, "page": meta, "stats": ds["stats"],
            "knownCategories": ds["knownCategories"]}


def attr_fill(pid, attr_name, value):
    pid = str(pid or "").strip()
    attr_name = str(attr_name or "").strip()
    value = str(value or "").strip()
    if not pid or not attr_name:
        return {"ok": False, "error": "缺少商品编码或属性名"}
    if not value:
        return {"ok": False, "error": "补录值不能为空"}
    result = pc.governance_apply([{"id": pid, "attrs": [
        {"name": attr_name, "value": value, "source": "manual"}]}])
    if result.get("ok"):
        result["message"] = "已人工补录，来源记为人工"
    return result


def attr_rerun_ai(pid, attr_name):
    """对指定商品的缺失属性重跑大模型兜底提取；未配置 DEEPSEEK_KEY 时明确报错。"""
    pid = str(pid or "").strip()
    attr_name = str(attr_name or "").strip()
    doc = pc._load_doc()
    images = doc.get("images") or {}
    raw = next((r for r in doc.get("items", []) if str((r or {}).get("id", "")).strip() == pid), None)
    if not raw:
        return {"ok": False, "error": "商品不存在"}
    prod = _public_raw(raw, images)
    onto = _onto_map().get(prod["categoryCode"])
    if not onto:
        return {"ok": False, "error": "商品尚未挂载本体标准类目，无法按标准提取属性"}
    ext = pc.extract_for_product(prod, onto, use_llm=True)
    llm = ext.get("llm") or {}
    if not llm.get("ok"):
        return {"ok": False, "error": llm.get("error") or "模型兜底提取失败（未配置 DEEPSEEK_KEY 时自动跳过）"}
    hit = next((a for a in ext.get("attrs", []) if a.get("name") == attr_name), None)
    if not hit or not hit.get("value"):
        return {"ok": False, "error": "模型未提取到该属性值，可继续人工补录"}
    result = pc.governance_apply([{"id": pid, "attrs": [
        {"name": attr_name, "value": hit["value"], "source": "llm"}]}])
    if not result.get("ok"):
        return result
    return {"ok": True, "id": pid, "attrName": attr_name, "value": hit["value"], "message": "模型兜底提取并回填成功"}


# ==================== 属性合理性检测 ====================

def _fmt_suggestion_from_fuzzy(v):
    cleaned = re.sub(r"^(大约|大概|约)\s*", "", v.strip())
    cleaned = re.sub(r"\s*(左右|上下|大约|大概|约)$", "", cleaned).strip()
    return cleaned or "请改为标准数值+单位"


def _detect_anomalies_raw(doc, onto_items=None, expand_image=True):
    images = doc.get("images") or {}
    onto_items = onto_items if onto_items is not None else pc.ontology_items()
    out = []
    for raw in doc.get("items", []):
        prod = _public_raw(raw, images, expand_image)
        for a in prod["attrs"]:
            name = a["name"]
            v = str(a["value"] or "").strip()
            if not v:
                continue
            if re.match(r"^\s*-\d", v):
                sug = re.sub(r"^\s*-", "", v)
                out.append(_anomaly(prod, name, v, "值范围", "高", sug,
                                    "属性值为负数，超出合理值范围", "规则推导"))
                continue
            measurable = any(h in name for h in MEASURABLE_HINTS)
            if measurable and re.fullmatch(r"\d+(\.\d+)?", v):
                out.append(_anomaly(prod, name, v, "单位", "中", "请补充标准单位",
                                    "可度量属性只有数字、缺少单位（%s）" % name, "规则推导"))
                continue
            if re.search(r"(大约|大概|约)\s*\d|\d+(?:\.\d+)?\s*(?:左右|上下|约)", v):
                out.append(_anomaly(prod, name, v, "格式", "中", _fmt_suggestion_from_fuzzy(v),
                                    "属性值含模糊描述，非标准数值/枚举表达", "规则推导"))
                continue
            if len(v) > 40:
                out.append(_anomaly(prod, name, v, "格式", "低", v[:30] + "…",
                                    "属性值过长（%d 字符），疑似描述性文案" % len(v), "规则推导"))
                continue
            m = re.match(r"^(\d+(?:\.\d+)?)\s*([A-Za-z%℃°]+|[\u4e00-\u9fa5]+)$", v)
            if measurable and m:
                num = float(m.group(1))
                unit = m.group(2)
                limit = {"重量": 50000}.get(name, 100000)
                if (unit in ("°C", "℃") and (num < -50 or num > 1000)) or num > limit:
                    out.append(_anomaly(prod, name, v, "值范围", "高", str(m.group(1)) + unit,
                                        "数值异常偏大（规则阈值校验未通过）", "规则推导"))
                    continue
        # 类目错配
        sugg = pc.suggest_categories(prod, onto_items, top_k=1)
        if sugg:
            top = sugg[0]
            conf = float(top.get("confidence") or 0)
            cur_code = prod["categoryCode"]
            if conf >= 0.85 and cur_code and top["categoryCode"] != cur_code:
                item = _anomaly(prod, "标准类目", prod["categoryPath"] or prod["category"],
                                "类目错配", "高", top["categoryPath"] or top["name"],
                                "高置信度推荐类目与当前绑定类目不一致（%s）" % top["reason"],
                                "同类目统计众数", key_suffix="__category__")
                item["targetCode"] = top["categoryCode"]
                item["targetName"] = top["name"]
                item["targetPath"] = top["categoryPath"]
                out.append(item)
    return out


def _anomaly(prod, attr_name, current, atype, severity, suggestion, evidence, source, key_suffix=None):
    key = "%s|%s|%s" % (prod["id"], key_suffix or attr_name, atype)
    return {
        "key": key, "id": prod["id"], "name": prod["name"], "image": prod["image"],
        "categoryName": prod["categoryName"] or prod["category"],
        "attrName": attr_name, "currentValue": current, "suggestValue": suggestion,
        "type": atype, "severity": severity, "evidence": evidence,
        "source": source, "status": "待处理",
    }


def _anomaly_dataset():
    hit = calc_cache.get("gov:anomaly_dataset")
    if hit is not None:
        return hit
    ver0 = calc_cache.version()
    doc = pc._load_doc()
    detected = _detect_anomalies_raw(doc, expand_image=False)
    reviews = _load_reviews().get("anomaly", {})
    seen_keys = set()
    for item in detected:
        seen_keys.add(item["key"])
        dec = reviews.get(item["key"]) if isinstance(reviews.get(item["key"]), dict) else None
        if dec:
            item["status"] = "已修正" if dec.get("status") == "fixed" else "已标误报"
            item["note"] = dec.get("note", "")
            item["handledAt"] = dec.get("at", "")
    # 已修正的异常可能不再被检测出：用处理时保存的快照继续展示与统计，便于审计留痕
    for key, dec in reviews.items():
        if key in seen_keys or not isinstance(dec, dict):
            continue
        snap = dec.get("item")
        if not isinstance(snap, dict):
            continue
        item = dict(snap)
        item["key"] = key
        item["status"] = "已修正" if dec.get("status") == "fixed" else "已标误报"
        item["note"] = dec.get("note", "")
        item["handledAt"] = dec.get("at", "")
        detected.append(item)
    stats = {"pending": 0, "fixed": 0, "falsePositive": 0, "total": len(detected), "todayFixed": 0}
    today = datetime.now().strftime("%Y-%m-%d")
    today_fp = 0
    for item in detected:
        st = item.get("status", "待处理")
        if st == "待处理":
            stats["pending"] += 1
        elif st == "已修正":
            stats["fixed"] += 1
            if str(item.get("handledAt", "")).startswith(today):
                stats["todayFixed"] += 1
        else:
            stats["falsePositive"] += 1
            if st == "已标误报" and str(item.get("handledAt", "")).startswith(today):
                today_fp += 1
    decided = stats["fixed"] + stats["falsePositive"]
    stats["falsePositiveRate"] = round(stats["falsePositive"] / decided, 2) if decided else 0
    stats["adoptRate"] = round(stats["fixed"] / decided, 2) if decided else 0
    stats["todayFalsePositive"] = today_fp
    out = {"rows": detected, "stats": stats, "day": today, "images": doc.get("images") or {}}
    calc_cache.set("gov:anomaly_dataset", out, ver0)
    return out


def anomaly_list(q="", atype="all", severity="all", status="all", page=1, size=10):
    ds = _anomaly_dataset()
    if ds.get("day") != datetime.now().strftime("%Y-%m-%d"):
        calc_cache.clear()
        ds = _anomaly_dataset()
    kw = str(q or "").strip().lower()
    rows = []
    for item in ds["rows"]:
        if atype and atype != "all" and item["type"] != atype:
            continue
        if severity and severity != "all" and item["severity"] != severity:
            continue
        if status and status != "all" and item["status"] != status:
            continue
        if kw:
            hay = " ".join([item["id"], item["name"], item["attrName"], item["currentValue"],
                            item["suggestValue"], item["categoryName"]]).lower()
            if kw not in hay:
                continue
        rows.append(item)
    items, meta = _paginate(rows, page, size)
    return {"items": _expand_page_images(items, ds.get("images")),
            "page": meta, "stats": ds["stats"]}


def anomaly_action(pid, key, action, value=""):
    pid = str(pid or "").strip()
    key = str(key or "").strip()
    action = str(action or "").strip()
    if action not in ("adopt", "fix", "false_positive"):
        return {"ok": False, "error": "未知操作"}
    doc = pc._load_doc()
    detected = _detect_anomalies_raw(doc)
    item = next((x for x in detected if x["key"] == key and x["id"] == pid), None)
    if not item:
        return {"ok": False, "error": "异常项不存在或已随数据更新消失"}
    reviews = _load_reviews()
    now = _now()
    snap_fields = ("id", "name", "image", "categoryName", "attrName", "currentValue",
                   "suggestValue", "type", "severity", "evidence", "source")
    snapshot = {k: item.get(k) for k in snap_fields}
    if item["type"] == "类目错配":
        snapshot["targetCode"] = item.get("targetCode", "")
        snapshot["targetName"] = item.get("targetName", "")
        snapshot["targetPath"] = item.get("targetPath", "")
    if action == "false_positive":
        reviews["anomaly"][key] = {"status": "false_positive", "at": now,
                                    "note": str(value or "")[:200], "item": snapshot}
        _save_reviews(reviews)
        return {"ok": True, "id": pid, "status": "已标误报"}
    if item["type"] == "类目错配":
        code = str(item.get("targetCode", "")).strip()
        if not code:
            return {"ok": False, "error": "缺少改判目标类目编码"}
        result = pc.governance_apply([{"id": pid, "categoryCode": code, "attrs": []}])
    else:
        new_val = str(value or "").strip() or item["suggestValue"]
        result = pc.governance_apply([{"id": pid, "attrs": [
            {"name": item["attrName"], "value": new_val, "source": "manual"}]}])
    if not result.get("ok"):
        return result
    reviews["anomaly"][key] = {"status": "fixed", "at": now,
                                "value": str(value or item["suggestValue"]), "item": snapshot}
    _save_reviews(reviews)
    return {"ok": True, "id": pid, "status": "已修正", "apply": result}


# ==================== 治理任务（批次） ====================

def _task_scope(task, doc):
    raw_items = list(doc.get("items") or [])
    stype = task.get("scopeType", "all")
    if stype == "ids":
        id_set = set(str(x) for x in (task.get("scopeIdsInput") or []) if str(x).strip())
        return [r for r in raw_items if str((r or {}).get("id", "")).strip() in id_set]
    if stype == "category":
        kw = str(task.get("categoryFilter", "")).strip().lower()
        if not kw:
            return raw_items
        out = []
        for r in raw_items:
            prod = pc._normalize(r)
            hay = " ".join([prod["category"], prod["categoryName"], prod["categoryPath"]]).lower()
            if kw in hay:
                out.append(r)
        return out
    if stype == "pending":
        onto_map = pc._ontology_by_code()
        return [r for r in raw_items if pc._gov_status(pc._normalize(r), onto_map) != "done"]
    return raw_items


def _busy_ids(tasks_doc, doc, exclude_id=""):
    busy = set()
    for t in tasks_doc.get("tasks", []):
        if t.get("id") == exclude_id:
            continue
        if t.get("status") in ("待执行", "执行中", "待验收"):
            for r in _task_scope(t, doc):
                pid = str((r or {}).get("id", "")).strip()
                if pid:
                    busy.add(pid)
    return busy


def create_task(payload):
    payload = payload if isinstance(payload, dict) else {}
    name = str(payload.get("name", "")).strip() or ("商品治理批次-" + datetime.now().strftime("%m%d"))
    dims = [d for d in (payload.get("dimensions") or []) if d in DIMENSIONS]
    if not dims:
        return {"ok": False, "error": "至少选择一个治理维度（类目/属性/标题）"}
    scope_type = str(payload.get("scopeType", "all")).strip()
    if scope_type not in ("all", "pending", "category", "ids"):
        return {"ok": False, "error": "未知商品范围类型"}
    category_filter = str(payload.get("categoryFilter", "")).strip()
    scope_ids_input = payload.get("ids") if isinstance(payload.get("ids"), list) else []
    if scope_type == "ids":
        scope_ids_input = [str(x).strip() for x in scope_ids_input if str(x).strip()][:1000]
    if scope_type == "category" and not category_filter:
        return {"ok": False, "error": "请填写商品类目范围"}
    try:
        sample_rate = float(payload.get("sampleRate", 5))
    except (TypeError, ValueError):
        sample_rate = 5.0
    sample_rate = max(1.0, min(100.0, sample_rate))
    rule_version = str(payload.get("ruleVersion", "")).strip() or "TPL-R41"
    window = str(payload.get("window", "")).strip() or "22:00-06:00"
    priority = str(payload.get("priority", "")).strip() or "P2"
    govern_mode = str(payload.get("governMode", "rule")).strip().lower()
    if govern_mode not in ("rule", "ai"):
        return {"ok": False, "error": "未知治理方式"}
    use_llm = payload.get("useLlm", True)
    use_llm = use_llm if isinstance(use_llm, bool) else str(use_llm).strip().lower() not in ("0", "false", "no", "off", "")
    if govern_mode == "ai":
        if not os.environ.get("DEEPSEEK_KEY", "").strip():
            return {"ok": False, "error": "未配置大模型密钥，无法使用 AI 治理"}
        use_llm = True
    docs = _load_tasks_doc()
    doc = pc._load_doc()
    draft = {"scopeType": scope_type, "categoryFilter": category_filter,
             "scopeIdsInput": scope_ids_input}
    scope = _task_scope(draft, doc)
    busy = _busy_ids(docs, doc)
    scope = [r for r in scope if str((r or {}).get("id", "")).strip() not in busy]
    if not scope:
        return {"ok": False, "error": "商品范围内没有可纳入的商品（可能均为空或已在其他未完成批次中）"}
    if govern_mode == "ai" and len(scope) > GOV_AI_MAX_PRODUCTS:
        return {"ok": False, "error": "AI治理仅调用大模型，单批最多支持 %d 件商品（当前 %d 件），请缩小商品范围或改用规则优先治理" % (GOV_AI_MAX_PRODUCTS, len(scope))}
    ids = [str((r or {}).get("id", "")).strip() for r in scope]
    seq = pc._to_int(docs.get("seq"), 0) + 1
    docs["seq"] = seq
    tid = "BAT-%s-%04d" % (datetime.now().strftime("%Y%m%d"), seq)
    if scope_type == "all":
        scope_label = "全部商品库"
    elif scope_type == "pending":
        scope_label = "全部待治理商品"
    elif scope_type == "category":
        scope_label = "类目：" + category_filter
    else:
        scope_label = "指定商品（%d 件）" % len(scope)
    now = _now()
    task = {
        "id": tid, "name": name, "dimensions": dims,
        "scopeType": scope_type, "categoryFilter": category_filter,
        "scopeIdsInput": scope_ids_input, "scopeLabel": scope_label,
        "scopeIds": ids, "total": len(scope), "processed": 0, "progress": 0,
        "ruleVersion": rule_version, "window": window, "sampleRate": sample_rate,
        "priority": priority, "useLlm": use_llm, "governMode": govern_mode, "status": "待执行",
        "createdAt": now, "executedAt": "", "acceptedAt": "", "rolledBackAt": "",
        "terminationReason": "", "rollbackReason": "",
        "results": None, "sample": [], "snapshot": [], "resultSummary": None,
        "logs": [{"at": now, "text": "创建批次，纳入 %d 件商品" % len(scope)}],
    }
    docs["tasks"].append(task)
    _save_tasks_doc(docs)
    return {"ok": True, "task": _task_summary(task)}


def _task_summary(task):
    res = task.get("results") or {}
    cat_res = res.get("category") or {"auto": [], "pending": []}
    attr_res = res.get("attribute") or {"items": []}
    title_res = res.get("title") or {"items": []}
    return {
        "id": task.get("id"), "name": task.get("name"), "dimensions": task.get("dimensions", []),
        "dimensionLabels": [DIM_LABEL.get(d, d) for d in task.get("dimensions", [])],
        "scopeType": task.get("scopeType"), "scopeLabel": task.get("scopeLabel"),
        "total": task.get("total", 0), "processed": task.get("processed", 0),
        "progress": task.get("progress", 0), "ruleVersion": task.get("ruleVersion"),
        "window": task.get("window"), "sampleRate": task.get("sampleRate"),
        "priority": task.get("priority"), "useLlm": task.get("useLlm", True), "governMode": task.get("governMode", "rule"), "status": task.get("status"),
        "createdAt": task.get("createdAt"), "executedAt": task.get("executedAt"),
        "acceptedAt": task.get("acceptedAt"), "rolledBackAt": task.get("rolledBackAt"),
        "terminationReason": task.get("terminationReason"),
        "rollbackReason": task.get("rollbackReason"),
        "resultSummary": task.get("resultSummary"),
        "proposalCounts": {
            "categoryAuto": len(cat_res.get("auto") or []),
            "categoryPending": len(cat_res.get("pending") or []),
            "attribute": len(attr_res.get("items") or []),
            "title": len(title_res.get("items") or []),
        } if task.get("results") else None,
        "sampleCount": len(task.get("sample") or []),
    }


def _task_by_id(docs, tid):
    return next((t for t in docs.get("tasks", []) if t.get("id") == tid), None)


def product_governance_map():
    """已落库治理结果按商品汇总：最近一次治理批次及前后变化，只读。"""
    docs = _load_tasks_doc()
    out = {}
    for task in docs.get("tasks", []):
        if task.get("status") != "已落库":
            continue
        accepted = str(task.get("acceptedAt") or task.get("executedAt") or "")
        results = task.get("results") or {}
        per = {}

        def ensure(pid, item):
            rec = per.get(pid)
            if rec is None:
                rec = {"id": pid, "name": item.get("name", ""), "image": item.get("image", ""),
                       "changes": [], "attrs": [], "category": None, "title": None}
                per[pid] = rec
            return rec

        for item in (results.get("category") or {}).get("auto", []):
            pid = str(item.get("id", "")).strip()
            if not pid:
                continue
            rec = ensure(pid, item)
            rec["category"] = {
                "before": item.get("fromPath") or item.get("fromCategory") or "—",
                "after": item.get("toPath") or item.get("toName") or "—",
            }
            if "category" not in rec["changes"]:
                rec["changes"].append("category")

        for item in (results.get("attribute") or {}).get("items", []):
            pid = str(item.get("id", "")).strip()
            if not pid or not str(item.get("standardValue", "")).strip():
                continue
            rec = ensure(pid, item)
            rec["attrs"].append({
                "name": item.get("attrName", ""),
                "before": item.get("rawValue") or "—",
                "after": item.get("standardValue", ""),
            })
            if "attribute" not in rec["changes"]:
                rec["changes"].append("attribute")

        for item in (results.get("title") or {}).get("items", []):
            pid = str(item.get("id", "")).strip()
            if not pid or not str(item.get("candidate", "")).strip():
                continue
            if item.get("selfCheck") != "通过":
                continue
            rec = ensure(pid, item)
            rec["title"] = {
                "before": item.get("originalTitle") or "—",
                "after": item.get("candidate") or "—",
            }
            if "title" not in rec["changes"]:
                rec["changes"].append("title")

        for pid, rec in per.items():
            prev = out.get(pid)
            if prev and str(prev.get("acceptedAt", "")) > accepted:
                continue
            rec["batchId"] = task.get("id", "")
            rec["batchName"] = task.get("name", "")
            rec["acceptedAt"] = accepted
            out[pid] = rec
    return out


def _make_sample(task, results, scope_raws):
    """从产生治理建议的商品中按抽样比例抽取验收样本；初始判定必须是待判定，由人工复核。"""
    ids_with_proposal = []
    cat = results.get("category") or {}
    for bucket in ("auto", "pending"):
        for it in (cat.get(bucket) or []):
            pid = str(it.get("id") or "").strip()
            if pid and pid not in ids_with_proposal:
                ids_with_proposal.append(pid)
    for it in (results.get("attribute") or {}).get("items", []):
        pid = str(it.get("id") or "").strip()
        if pid and pid not in ids_with_proposal:
            ids_with_proposal.append(pid)
    for it in (results.get("title") or {}).get("items", []):
        if it.get("selfCheck") == "通过" or it.get("candidate"):
            pid = str(it.get("id") or "").strip()
            if pid and pid not in ids_with_proposal:
                ids_with_proposal.append(pid)
    if not ids_with_proposal:
        return []
    rate = max(1.0, float(task.get("sampleRate") or 5)) / 100.0
    n = max(1, int(math.ceil(len(ids_with_proposal) * rate)))
    n = min(n, 50, len(ids_with_proposal))
    step = max(1, len(ids_with_proposal) // n)
    chosen = ids_with_proposal[::step][:n]
    raw_by_id = {str((r or {}).get("id", "")).strip(): r for r in scope_raws}
    sample = []
    for pid in chosen:
        raw = raw_by_id.get(pid) or {}
        prod = pc._normalize(raw)
        dims = []
        if any(x.get("id") == pid for x in ((cat.get("auto") or []) + (cat.get("pending") or []))):
            dims.append("类目")
        if any(x.get("id") == pid for x in (results.get("attribute") or {}).get("items", [])):
            dims.append("属性")
        if any(x.get("id") == pid for x in (results.get("title") or {}).get("items", [])):
            dims.append("标题")
        sample.append({
            "id": pid, "name": prod["name"], "category": prod["categoryPath"] or prod["category"],
            "dimensions": dims, "conclusion": "待判定", "system": "待人工复核",
            "note": "请人工复核治理前后结果后判定", "judgedAt": "",
        })
    return sample


def run_task(tid):
    tid = str(tid or "").strip()
    docs = _load_tasks_doc()
    task = _task_by_id(docs, tid)
    if not task:
        return {"ok": False, "error": "批次不存在"}
    if task.get("status") != "待执行":
        return {"ok": False, "error": "当前批次状态为「%s」，只有待执行批次可以开始执行" % task.get("status")}
    doc = pc._load_doc()
    images = doc.get("images") or {}
    onto_items = pc.ontology_items()
    onto_map = _onto_map()
    cat_ctx = _build_category_ctx(onto_items)
    scope = _task_scope(task, doc)
    busy = _busy_ids(docs, doc, exclude_id=tid)
    scope = [r for r in scope if str((r or {}).get("id", "")).strip() not in busy]
    dims = task.get("dimensions") or []
    now = _now()
    has_llm = bool(os.environ.get("DEEPSEEK_KEY", "").strip()) and (task.get("governMode") == "ai" or task.get("useLlm", True))
    ai_first = task.get("governMode") == "ai"
    budget = {}
    if ai_first:
        # AI治理：范围内每个商品每个维度都调用大模型，不使用规则预算上限
        n = len(scope)
        budget = {"category": n, "attribute": n, "title": n, "success": 0, "errors": []}
    elif has_llm:
        budget = {
            "category": int(os.environ.get("GOV_MODEL_MAX_CATEGORY", "20")),
            "attribute": int(os.environ.get("GOV_MODEL_MAX_ATTRIBUTE", "20")),
            "title": int(os.environ.get("GOV_MODEL_MAX_TITLE", "20")),
            "success": 0, "errors": [],
        }
    results = {
        "category": {"auto": [], "pending": []},
        "attribute": {"items": []},
        "title": {"items": []},
    }
    exec_scope = scope
    if ai_first:
        # AI治理：按商品并发调用模型，缩短整体等待时间（每件仍按类目→属性→标题顺序）
        from concurrent.futures import ThreadPoolExecutor
        max_workers = max(1, min(8, int(os.environ.get("GOV_AI_CONCURRENCY", "4") or 4)))

        def _ai_one(raw):
            pid = str((raw or {}).get("id", "")).strip()
            prod = _public_raw(raw, images)
            out = {"category": [], "attributes": [], "title": None}
            cand = None
            if "category" in dims:
                cand = _category_govern(raw, cat_ctx, budget, ai_first=True)
            if cand:
                cur_code = str(prod.get("categoryCode") or "").strip()
                cur_path = str(prod.get("categoryPath") or "").strip()
                same_code = bool(cur_code and cur_code == cand["code"])
                path_ok = (not cur_path or not cand.get("path")
                           or _norm_cat_path(cur_path) == _norm_cat_path(cand.get("path")))
                if not (same_code and path_ok):
                    out["category"].append({
                        "id": pid, "name": prod["name"], "image": prod["image"],
                        "fromCategory": prod["category"],
                        "fromPath": cur_path or prod["category"],
                        "fromCode": cur_code,
                        "toCode": cand["code"], "toName": cand["name"],
                        "toPath": cand["path"] or cand["name"],
                        "confidence": round(float(cand.get("confidence") or 0), 2),
                        "reason": cand.get("reason", ""),
                        "bucket": "pending",
                        "decision": "建议确认",
                        "sourceLayer": cand.get("sourceLayer", "model"),
                        "mappingBucket": cand.get("bucket", "pending"),
                        "needsReview": True,
                        "hits": cand.get("hits") or [],
                    })
            code = str((cand or {}).get("code") or "").strip() or str(prod.get("categoryCode") or "").strip()
            onto = onto_map.get(code)
            if onto and "attribute" in dims:
                items = govern_attributes_for_product(prod, onto, budget, ai_first=True)
                for a in items:
                    out["attributes"].append({
                        "id": pid, "name": prod["name"], "image": prod["image"],
                        "attrName": a["attrName"], "rawValue": a.get("rawValue", "—"),
                        "standardValue": a["standardValue"],
                        "route": a.get("route", "AI治理"), "source": a.get("source", "AI预填"),
                        "sourceLayer": a.get("sourceLayer", "model"),
                        "confidence": round(float(a.get("confidence") or 0), 2),
                        "reason": a.get("reason", ""),
                        "needsReview": bool(a.get("needsReview")),
                        "categoryCode": onto.get("categoryCode", ""),
                    })
            if "title" in dims:
                prod_t = pc._normalize(raw)
                built = title_candidate_for_product(raw, onto, budget, ai_first=True)
                cand_t = str(built.get("candidate") or "").strip()
                if (cand_t and not (built.get("status") != "候选" and built.get("selfCheck") == "通过")
                        and cand_t != str(prod_t.get("title") or "").strip()
                        and cand_t != str(prod_t.get("stdTitle") or "").strip()):
                    out["title"] = {
                        "id": pid, "name": prod_t["name"], "image": pc._image_url(prod_t["image"], images),
                        "originalTitle": prod_t["title"], "candidate": cand_t,
                        "evidence": built.get("evidence") or [], "reason": built.get("reason", ""),
                        "selfCheck": built.get("selfCheck", "拦截"),
                        "sourceLayer": built.get("sourceLayer", "model"),
                        "confidence": round(float(built.get("confidence") or 0), 2),
                        "needsReview": bool(built.get("needsReview")),
                    }
            return out

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            per = list(pool.map(_ai_one, scope))
        for out in per:
            results["category"]["pending"].extend(out["category"])
            results["attribute"]["items"].extend(out["attributes"])
            if out["title"]:
                results["title"]["items"].append(out["title"])
        exec_scope = []
    # 规则优先模式按原顺序执行；AI模式已在上方并发完成
    # 第一步：类目候选（规则 → 置信度 → 模型兜底）
    cat_auto_code = {}
    cat_suggest_code = {}
    for raw in exec_scope:
        pid = str((raw or {}).get("id", "")).strip()
        prod = _public_raw(raw, images)
        if "category" in dims:
            cand = _category_govern(raw, cat_ctx, budget, ai_first=ai_first)
            if cand:
                cat_suggest_code[pid] = cand["code"]
                cur_code = str(prod.get("categoryCode") or "").strip()
                cur_path = str(prod.get("categoryPath") or "").strip()
                same_code = bool(cur_code and cur_code == cand["code"])
                path_ok = (not cur_path or not cand.get("path")
                           or _norm_cat_path(cur_path) == _norm_cat_path(cand.get("path")))
                if not (same_code and path_ok):
                    bucket = "auto" if cand.get("bucket") == "auto" else "pending"
                    decision = cand.get("decision") or ("自动采纳" if bucket == "auto" else "建议确认")
                    entry = {
                        "id": pid, "name": prod["name"], "image": prod["image"],
                        "fromCategory": prod["category"],
                        "fromPath": cur_path or prod["category"],
                        "fromCode": cur_code,
                        "toCode": cand["code"], "toName": cand["name"],
                        "toPath": cand["path"] or cand["name"],
                        "confidence": round(float(cand.get("confidence") or 0), 2),
                        "reason": cand.get("reason", ""),
                        "bucket": bucket,
                        "decision": decision,
                        "sourceLayer": cand.get("sourceLayer", "rule"),
                        "mappingBucket": cand.get("bucket", ""),
                        "needsReview": bucket != "auto",
                        "hits": cand.get("hits") or [],
                    }
                    results["category"][bucket].append(entry)
                    if bucket == "auto":
                        cat_auto_code[pid] = cand["code"]
    # 第二步：属性补全（只补缺失；已有标准类目或本批次自动采纳类目）
    if "attribute" in dims:
        for raw in exec_scope:
            pid = str((raw or {}).get("id", "")).strip()
            prod = _public_raw(raw, images)
            code = cat_auto_code.get(pid) or (cat_suggest_code.get(pid) if ai_first else "") or str(prod.get("categoryCode") or "").strip()
            onto = onto_map.get(code)
            if not onto:
                continue
            items = govern_attributes_for_product(prod, onto, budget, ai_first=ai_first)
            for a in items:
                results["attribute"]["items"].append({
                    "id": pid, "name": prod["name"], "image": prod["image"],
                    "attrName": a["attrName"], "rawValue": a.get("rawValue", "—"),
                    "standardValue": a["standardValue"],
                    "route": a.get("route", "归一"), "source": a.get("source", "规则"),
                    "sourceLayer": a.get("sourceLayer", "rule"),
                    "confidence": round(float(a.get("confidence") or 0), 2),
                    "reason": a.get("reason", ""),
                    "needsReview": bool(a.get("needsReview")),
                    "categoryCode": onto.get("categoryCode", ""),
                })
    # 第三步：标题候选（规则清洗 → 置信度自检 → 模型兜底）
    if "title" in dims:
        for raw in exec_scope:
            pid = str((raw or {}).get("id", "")).strip()
            prod = pc._normalize(raw)
            code = cat_auto_code.get(pid) or (cat_suggest_code.get(pid) if ai_first else "") or str(prod.get("categoryCode") or "").strip()
            onto = onto_map.get(code)
            built = title_candidate_for_product(raw, onto, budget, ai_first=ai_first)
            cand = str(built.get("candidate") or "").strip()
            if not cand:
                continue
            if built.get("status") != "候选" and built.get("selfCheck") == "通过":
                continue
            if cand == str(prod.get("title") or "").strip() or cand == str(prod.get("stdTitle") or "").strip():
                continue
            results["title"]["items"].append({
                "id": pid, "name": prod["name"], "image": pc._image_url(prod["image"], images),
                "originalTitle": prod["title"], "candidate": cand,
                "evidence": built.get("evidence") or [], "reason": built.get("reason", ""),
                "selfCheck": built.get("selfCheck", "拦截"),
                "sourceLayer": built.get("sourceLayer", "rule"),
                "confidence": round(float(built.get("confidence") or 0), 2),
                "needsReview": bool(built.get("needsReview")) or built.get("selfCheck") != "通过",
            })
    sample = _make_sample(task, results, scope)
    task["processed"] = len(scope)
    task["progress"] = 100
    task["status"] = "待验收"
    task["executedAt"] = now
    task["results"] = results
    task["sample"] = sample
    task["snapshot"] = []
    task["resultSummary"] = None
    used = sum(int(budget.get(k + "Used") or 0) for k in ("category", "attribute", "title"))
    skipped = sum(int(budget.get(k + "Skipped") or 0) for k in ("category", "attribute", "title"))
    if ai_first:
        ok_calls = int(budget.get("success") or 0)
        errs = budget.get("errors") or []
        log_text = "AI治理执行完成（仅调用大模型，并发 %d）：类目建议 %d、属性 %d、标题 %d；模型调用 %d 次，成功 %d 次，失败 %d 次；抽取样本 %d 件（待人工判定）" % (
            max_workers if ai_first else 1,
            len(results["category"]["auto"]) + len(results["category"]["pending"]),
            len(results["attribute"]["items"]), len(results["title"]["items"]),
            used, ok_calls, max(0, used - ok_calls), len(sample))
        if errs:
            log_text += "；最近错误：" + str(errs[-1])[:120]
    else:
        log_text = "执行完成：类目自动采纳 %d / 待确认 %d，属性 %d，标题 %d；抽取样本 %d 件（待人工判定）" % (
            len(results["category"]["auto"]), len(results["category"]["pending"]),
            len(results["attribute"]["items"]), len(results["title"]["items"]), len(sample))
        if used or skipped:
            log_text += "；模型兜底调用 %d 次" % used
            if skipped:
                log_text += "，超出预算跳过 %d 次" % skipped
    task.setdefault("logs", []).append({"at": now, "text": log_text})
    _save_tasks_doc(docs)
    return {"ok": True, "task": _task_detail_payload(task)}


def _task_detail_payload(task):
    d = _task_summary(task)
    res = task.get("results") or {}
    d["results"] = {
        "category": res.get("category") or {"auto": [], "pending": []},
        "attribute": res.get("attribute") or {"items": []},
        "title": res.get("title") or {"items": []},
    } if task.get("results") else None
    d["sample"] = task.get("sample") or []
    d["logs"] = task.get("logs") or []
    d["snapshotCount"] = len(task.get("snapshot") or [])
    return d


def _tasks_dataset():
    hit = calc_cache.get("gov:tasks_dataset")
    if hit is not None:
        return hit
    docs = _load_tasks_doc()
    entries = []
    stats = {"total": len(docs.get("tasks", [])), "pending": 0, "running": 0, "accepting": 0,
             "done": 0, "terminated": 0, "rolledBack": 0}
    for t in docs.get("tasks", []):
        st = t.get("status", "")
        if st == "待执行":
            stats["pending"] += 1
        elif st == "执行中":
            stats["running"] += 1
        elif st == "待验收":
            stats["accepting"] += 1
        elif st == "已落库":
            stats["done"] += 1
        elif st == "已终止":
            stats["terminated"] += 1
        elif st == "已回退":
            stats["rolledBack"] += 1
        entries.append({"task": t, "summary": _task_summary(t), "hay": " ".join([
            str(t.get("id", "")), str(t.get("name", "")),
            str(t.get("scopeLabel", "")), str(t.get("ruleVersion", ""))]).lower()})
    entries.sort(key=lambda e: (str(e["summary"].get("createdAt", "")),
                                str(e["summary"].get("id", ""))), reverse=True)
    out = {"entries": entries, "stats": stats}
    calc_cache.set("gov:tasks_dataset", out)
    return out


def list_tasks(status="all", q="", page=1, size=10):
    ds = _tasks_dataset()
    kw = str(q or "").strip().lower()
    rows = []
    for entry in ds["entries"]:
        st = entry["task"].get("status", "")
        if status and status != "all" and st != status:
            continue
        if kw and kw not in entry["hay"]:
            continue
        rows.append(entry["summary"])
    items, meta = _paginate(rows, page, size)
    return {"items": items, "page": meta, "stats": ds["stats"]}


def get_task(tid):
    docs = _load_tasks_doc()
    task = _task_by_id(docs, str(tid or "").strip())
    if not task:
        return {"ok": False, "error": "批次不存在"}
    return {"ok": True, "task": _task_detail_payload(task)}


def _sample_rate_info(task):
    sample = task.get("sample") or []
    total = len(sample)
    qualified = sum(1 for s in sample if s.get("conclusion") == "合格")
    unjudged = sum(1 for s in sample if s.get("conclusion") not in ("合格", "不合格"))
    if total == 0:
        rate = 1.0
    else:
        rate = qualified / float(total)
    passable = total == 0 or (unjudged == 0 and rate >= 0.95)
    return {"total": total, "qualified": qualified, "unqualified": total - qualified - unjudged,
            "unjudged": unjudged, "passRate": round(rate, 4), "threshold": 0.95,
            "passable": passable}


def judge_sample(tid, pid, conclusion, note=""):
    tid = str(tid or "").strip()
    pid = str(pid or "").strip()
    conclusion = str(conclusion or "").strip()
    if conclusion not in ("合格", "不合格", "待判定"):
        return {"ok": False, "error": "判定结果只能为合格/不合格/待判定"}
    docs = _load_tasks_doc()
    task = _task_by_id(docs, tid)
    if not task:
        return {"ok": False, "error": "批次不存在"}
    if task.get("status") != "待验收":
        return {"ok": False, "error": "只有待验收批次可以抽样判定"}
    for s in task.get("sample") or []:
        if s.get("id") == pid:
            s["conclusion"] = conclusion
            s["note"] = str(note or "")[:200]
            s["judgedAt"] = _now()
            info = _sample_rate_info(task)
            task.setdefault("logs", []).append({"at": _now(), "text": "样本 %s 判定为%s" % (pid, conclusion)})
            _save_tasks_doc(docs)
            return {"ok": True, "task": _task_detail_payload(task), "rate": info}
    return {"ok": False, "error": "样本中不存在该商品"}


def accept_task(tid):
    tid = str(tid or "").strip()
    docs = _load_tasks_doc()
    task = _task_by_id(docs, tid)
    if not task:
        return {"ok": False, "error": "批次不存在"}
    if task.get("status") != "待验收":
        return {"ok": False, "error": "只有待验收批次可以验收落库"}
    info = _sample_rate_info(task)
    if not info["passable"]:
        return {"ok": False, "error": "抽样合格率 %.1f%% 未达到 95%%（或仍有未判定样本），请继续判定或整批回退" % (info["passRate"] * 100),
                "rate": info}
    doc = pc._load_doc()
    raw_items = list(doc.get("items") or [])
    index = {str((r or {}).get("id", "")).strip(): i for i, r in enumerate(raw_items)
             if str((r or {}).get("id", "")).strip()}
    res = task.get("results") or {}
    now = _now()
    snapshot = {}
    touched = set()
    cat_updated = attr_filled = title_updated = attr_skipped = 0

    def snap(pid, raw):
        if pid not in snapshot:
            snapshot[pid] = {
                "id": pid, "categoryCode": raw.get("categoryCode", ""),
                "categoryName": raw.get("categoryName", ""),
                "categoryPath": raw.get("categoryPath", ""),
                "attrs": [dict(a) for a in (raw.get("attrs") or []) if isinstance(a, dict)],
                "stdTitle": raw.get("stdTitle", ""),
                "titleStatus": raw.get("titleStatus", ""),
                "titleVersion": pc._to_int(raw.get("titleVersion"), 0),
                "titleHistory": [dict(h) for h in (raw.get("titleHistory") or []) if isinstance(h, dict)],
                "titleUpdatedAt": raw.get("titleUpdatedAt", ""),
            }

    # 1) 类目落库：规则优先模式只写自动采纳；AI治理模式写模型给出的待确认类目（人工已确认整批采纳）
    cat_items = list((res.get("category") or {}).get("auto") or [])
    if task.get("governMode") == "ai":
        cat_items += list((res.get("category") or {}).get("pending") or [])
    for it in cat_items:
        pid = str(it.get("id", "")).strip()
        if pid not in index:
            continue
        raw = dict(raw_items[index[pid]] or {})
        if (str(raw.get("categoryCode") or "") == str(it.get("toCode") or "")
                and _norm_cat_path(raw.get("categoryPath") or "") == _norm_cat_path(it.get("toPath") or "")):
            continue
        snap(pid, raw)
        raw["categoryCode"] = it.get("toCode", "")
        raw["categoryName"] = it.get("toName", "")
        raw["categoryPath"] = it.get("toPath", "")
        raw["updatedAt"] = now
        raw_items[index[pid]] = raw
        touched.add(pid)
        cat_updated += 1
    # 2) 属性补全：写前再次校验仍缺失，已有非空值不覆盖
    for it in (res.get("attribute") or {}).get("items", []):
        pid = str(it.get("id", "")).strip()
        if pid not in index:
            continue
        raw = dict(raw_items[index[pid]] or {})
        attrs = [dict(a) for a in (raw.get("attrs") or []) if isinstance(a, dict)]
        name = str(it.get("attrName", "")).strip()
        val = str(it.get("standardValue", "")).strip()
        if not name or not val:
            continue
        existing_idx = next((i for i, a in enumerate(attrs)
                             if str(a.get("name", "")).strip() == name), None)
        if existing_idx is not None and str(attrs[existing_idx].get("value", "")).strip():
            attr_skipped += 1
            continue
        snap(pid, raw)
        source = "llm" if (it.get("sourceLayer") == "model" or it.get("source") == "AI预填") else (
            "confidence" if it.get("sourceLayer") == "confidence" else "rule")
        entry = {"name": name, "value": val, "source": source}
        if existing_idx is not None:
            attrs[existing_idx] = entry
        else:
            attrs.append(entry)
        raw["attrs"] = attrs
        raw["updatedAt"] = now
        raw_items[index[pid]] = raw
        touched.add(pid)
        attr_filled += 1
    # 3) 标题候选生效（原始标题不变，只写 stdTitle）
    for it in (res.get("title") or {}).get("items", []):
        pid = str(it.get("id", "")).strip()
        cand = str(it.get("candidate", "")).strip()
        if pid not in index or not cand or it.get("selfCheck") != "通过":
            continue
        raw = dict(raw_items[index[pid]] or {})
        if str(raw.get("stdTitle") or "").strip() == cand:
            continue
        snap(pid, raw)
        history = [dict(h) for h in (raw.get("titleHistory") or []) if isinstance(h, dict)]
        old_std = str(raw.get("stdTitle", "")).strip()
        if old_std and old_std != cand:
            history.append({"title": old_std, "version": pc._to_int(raw.get("titleVersion"), 0),
                            "at": raw.get("titleUpdatedAt", "")})
        raw["stdTitle"] = cand
        raw["titleStatus"] = "生效中"
        raw["titleVersion"] = pc._to_int(raw.get("titleVersion"), 0) + 1
        raw["titleUpdatedAt"] = now
        raw["titleHistory"] = history[-10:]
        raw["updatedAt"] = now
        raw_items[index[pid]] = raw
        touched.add(pid)
        title_updated += 1
    # 记录落库后的值，供后续回退判断商品是否又发生导入/治理变更
    for pid in touched:
        raw = raw_items[index[pid]] or {}
        snapshot[pid]["after"] = {
            "categoryCode": raw.get("categoryCode", ""),
            "categoryName": raw.get("categoryName", ""),
            "categoryPath": raw.get("categoryPath", ""),
            "stdTitle": raw.get("stdTitle", ""),
            "titleStatus": raw.get("titleStatus", ""),
            "titleVersion": pc._to_int(raw.get("titleVersion"), 0),
            "titleUpdatedAt": raw.get("titleUpdatedAt", ""),
            "updatedAt": raw.get("updatedAt", ""),
            "attrs": [{"name": str(a.get("name", "")), "value": str(a.get("value", "")),
                       "source": str(a.get("source", ""))}
                      for a in (raw.get("attrs") or []) if isinstance(a, dict)],
            "sourceFields": {k: str(raw.get(k, "")) for k in (
                "systemSpu", "sourceProductId", "source", "supplier", "supplierSku",
                "upstreamSpu", "upstreamSku")},
        }
    if touched:
        doc = dict(doc)
        doc["items"] = raw_items
        pc._save_doc(doc)
    task["status"] = "已落库"
    task["acceptedAt"] = now
    task["snapshot"] = [snapshot[k] for k in snapshot]
    task["resultSummary"] = {
        "updatedProducts": len(touched), "categoryUpdated": cat_updated,
        "attributesFilled": attr_filled, "attributesSkipped": attr_skipped,
        "titlesUpdated": title_updated,
        "samplePassRate": info["passRate"],
    }
    log_text = "抽样验收通过（合格率 %.1f%%），落库：更新商品 %d 件（类目 %d、属性 %d、标题 %d）" % (
        info["passRate"] * 100, len(touched), cat_updated, attr_filled, title_updated)
    if attr_skipped:
        log_text += "；落库前已存在属性跳过 %d 项" % attr_skipped
    task.setdefault("logs", []).append({"at": now, "text": log_text})
    _save_tasks_doc(docs)
    return {"ok": True, "task": _task_detail_payload(task)}


def _attrs_signature(attrs):
    return sorted((str(a.get("name", "")), str(a.get("value", "")), str(a.get("source", "")))
                  for a in (attrs or []) if isinstance(a, dict))


def _snapshot_after_matches(snap, raw):
    """检查商品自本批次落库后是否又被导入/其他治理改动过。"""
    after = snap.get("after")
    if not isinstance(after, dict):
        return True
    for k in ("categoryCode", "categoryName", "categoryPath", "stdTitle", "titleStatus"):
        if str(raw.get(k, "") or "") != str(after.get(k, "") or ""):
            return False
    if pc._to_int(raw.get("titleVersion"), 0) != int(after.get("titleVersion") or 0):
        return False
    if str(raw.get("titleUpdatedAt", "") or "") != str(after.get("titleUpdatedAt", "") or ""):
        return False
    if str(raw.get("updatedAt", "") or "") != str(after.get("updatedAt", "") or ""):
        return False
    if _attrs_signature(raw.get("attrs")) != _attrs_signature(after.get("attrs")):
        return False
    sf = after.get("sourceFields") or {}
    if isinstance(sf, dict):
        for k, v in sf.items():
            if str(raw.get(k, "") or "") != str(v or ""):
                return False
    return True


def rollback_task(tid, reason=""):
    tid = str(tid or "").strip()
    docs = _load_tasks_doc()
    task = _task_by_id(docs, tid)
    if not task:
        return {"ok": False, "error": "批次不存在"}
    st = task.get("status")
    if st not in ("待验收", "已落库"):
        return {"ok": False, "error": "当前状态不可回退"}
    now = _now()
    restored = 0
    skipped = []
    snapshot = task.get("snapshot") or []
    if st == "已落库" and snapshot:
        doc = pc._load_doc()
        raw_items = list(doc.get("items") or [])
        index = {str((r or {}).get("id", "")).strip(): i for i, r in enumerate(raw_items)
                 if str((r or {}).get("id", "")).strip()}
        for s in snapshot:
            pid = str(s.get("id", "")).strip()
            if pid not in index:
                skipped.append({"id": pid, "reason": "商品已不存在"})
                continue
            raw = dict(raw_items[index[pid]] or {})
            if not _snapshot_after_matches(s, raw):
                skipped.append({"id": pid, "reason": "商品在落库后已发生重新导入或后续治理变更"})
                continue
            for k in ("categoryCode", "categoryName", "categoryPath", "attrs", "stdTitle",
                      "titleStatus", "titleVersion", "titleHistory", "titleUpdatedAt"):
                if k in s:
                    raw[k] = [dict(a) for a in s[k]] if k == "attrs" else (
                        [dict(h) for h in s[k]] if k == "titleHistory" else s[k])
            raw["updatedAt"] = now
            raw_items[index[pid]] = raw
            restored += 1
        if restored:
            doc = dict(doc)
            doc["items"] = raw_items
            pc._save_doc(doc)
    task["status"] = "已回退"
    task["rolledBackAt"] = now
    task["rollbackReason"] = str(reason or "").strip() or ("整批回退（抽样未通过）" if st == "待验收" else "人工回退")
    task["rollbackSkipped"] = skipped
    log_text = "批次回退：%s%s" % (
        task["rollbackReason"], ("，恢复 %d 件商品" % restored) if restored else "")
    if skipped:
        log_text += "；跳过 %d 件已变化商品" % len(skipped)
    task.setdefault("logs", []).append({"at": now, "text": log_text})
    _save_tasks_doc(docs)
    return {"ok": True, "task": _task_detail_payload(task), "restored": restored, "skipped": skipped}


def terminate_task(tid, reason=""):
    tid = str(tid or "").strip()
    docs = _load_tasks_doc()
    task = _task_by_id(docs, tid)
    if not task:
        return {"ok": False, "error": "批次不存在"}
    if task.get("status") not in ("待执行", "待验收"):
        return {"ok": False, "error": "当前状态不可终止"}
    now = _now()
    task["status"] = "已终止"
    task["terminationReason"] = str(reason or "").strip() or "人工终止"
    task.setdefault("logs", []).append({"at": now, "text": "批次终止：" + task["terminationReason"]})
    _save_tasks_doc(docs)
    return {"ok": True, "task": _task_detail_payload(task)}


if __name__ == "__main__":
    print("title list:", title_list(size=2)["stats"])
    print("tasks:", list_tasks()["stats"])
    print("anomalies:", anomaly_list(size=2)["stats"])
    print("category:", category_list(size=2)["stats"])
    print("attrs:", attr_list(size=2)["stats"])