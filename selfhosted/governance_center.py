# -*- coding: utf-8 -*-
"""商品治理任务中心：治理批次、类目/属性专项治理、属性合理性检测、商品标题治理。

所有结果基于当前商品数据实时派生；人工判定、批次与标题版本落盘在 data/ 下运行态 JSON。
"""
import json
import math
import re
from datetime import datetime
from pathlib import Path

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
]
MEASURABLE_HINTS = ("尺寸", "容量", "重量", "功率", "电压", "电流", "内存", "分辨率",
                    "时长", "温度", "压力", "浓度", "净含量", "焦距", "像素", "转速")


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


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


def _load_tasks_doc():
    d = _read_json(TASKS_FILE, {})
    if not isinstance(d.get("tasks"), list):
        d = {"seq": 0, "tasks": []}
    d["seq"] = pc._to_int(d.get("seq"), 0)
    return d


def _save_tasks_doc(d):
    _write_json(TASKS_FILE, d)


def _public_raw(raw, images):
    it = pc._normalize(raw)
    it["image"] = pc._image_url(it["image"], images)
    return it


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
    if conf >= 0.85:
        return "auto"
    if conf >= 0.5:
        return "pending"
    return "suspected"


# ==================== 商品标题治理 ====================

def _has_marketing(text):
    return [w for w in MARKETING_WORDS if w in text]


def build_title_candidate(raw):
    """根据品牌、名称、属性值拼装候选标题；不引入属性表外词汇。原始标题永不参与拼装。"""
    prod = pc._normalize(raw)
    name = prod["name"]
    brand = prod["brand"]
    attrs = [a for a in prod["attrs"] if a.get("value")]
    if not name and not brand and not attrs:
        return {"status": "待属性补齐", "candidate": "", "evidence": [],
                "reason": "品牌、名称与属性均缺失，无可用标题要素", "selfCheck": "拦截"}
    base = name.strip()
    if brand and not base.lower().startswith(brand.lower()):
        base = (brand + " " + base).strip()
    if not base:
        base = brand.strip()
    spec_vals = []
    for a in attrs:
        v = a["value"].strip()
        if not v or len(v) > 18 or v in spec_vals:
            continue
        if any(w in v for w in MARKETING_WORDS):
            continue
        spec_vals.append((a["name"], v))
    vals = [v for _, v in spec_vals[:3]]
    candidate = (base + (" " + " ".join(vals) if vals else "")).strip()
    candidate = re.sub(r"\s+", " ", candidate)
    detail_vals = [v for _, v in spec_vals[:6]]
    detail_candidate = re.sub(r"\s+", " ", (base + (" " + " ".join(detail_vals) if detail_vals else "")).strip())
    if len(detail_candidate) > 60:
        detail_candidate = detail_candidate[:60].rstrip()
    truncated = False
    if len(candidate) > 40:
        candidate = candidate[:40].rstrip()
        truncated = True
    # 自检：候选词必须来自品牌/名称/属性值，且不含营销词
    corpus = " ".join([brand, name] + [a["value"] for a in attrs])
    bad = [w for w in _has_marketing(candidate) if w not in corpus]
    if bad:
        return {"status": "待属性补齐", "candidate": "", "evidence": [],
                "reason": "自检拦截：候选含营销词 " + "、".join(bad), "selfCheck": "拦截",
                "detailCandidate": ""}
    reason = "由品牌/名称与属性值拼装，未引入属性表外词汇"
    if truncated:
        reason += "（已按 40 字符截断）"
    if not vals:
        reason += "；当前无可拼装的属性值"
    return {"status": "候选", "candidate": candidate,
            "detailCandidate": detail_candidate,
            "evidence": [f"{n}={v}" for n, v in spec_vals[:3]],
            "reason": reason, "selfCheck": "通过"}


def _title_row(raw, images):
    prod = _public_raw(raw, images)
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


def title_list(q="", status="all", page=1, size=10):
    doc = pc._load_doc()
    images = doc.get("images") or {}
    rows = []
    stats = {"candidate": 0, "active": 0, "pendingAttr": 0, "rolledBack": 0, "blocked": 0}
    for raw in doc.get("items", []):
        row = _title_row(raw, images)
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
        if status and status != "all" and st != status:
            continue
        if q:
            hay = " ".join([row["id"], row["name"], row["originalTitle"], row["candidate"],
                            row["category"]]).lower()
            if q.lower() not in hay:
                continue
        rows.append(row)
    items, meta = _paginate(rows, page, size)
    return {"items": items, "page": meta, "stats": stats, "status": status}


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


def category_list(q="", bucket="all", review="all", page=1, size=10):
    doc = pc._load_doc()
    images = doc.get("images") or {}
    onto_items = pc.ontology_items()
    reviews = _load_reviews().get("category", {})
    rows = []
    stats = {"total": 0, "auto": 0, "pending": 0, "suspected": 0,
             "accepted": 0, "rejected": 0, "committed": 0, "unreviewed": 0}
    for raw in doc.get("items", []):
        derived = _category_derived(raw, onto_items)
        if not derived:
            continue
        top, sugg = derived
        prod = _public_raw(raw, images)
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
        if q:
            hay = " ".join([prod["id"], prod["name"], prod["category"], top["name"],
                            target.get("name", "")]).lower()
            if q.lower() not in hay:
                continue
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
    items, meta = _paginate(rows, page, size)
    return {"items": items, "page": meta, "stats": stats,
            "ontologyCount": len(onto_items)}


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


def attr_list(q="", route="all", source="all", page=1, size=15):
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
    filtered = []
    for r in rows:
        if route and route != "all" and r["route"] != route:
            continue
        if source and source != "all" and r["source"] != source:
            continue
        if q:
            hay = " ".join([r["id"], r["name"], r["attrName"], r["standardValue"],
                            r["rawValue"], r["categoryPath"]]).lower()
            if q.lower() not in hay:
                continue
        filtered.append(r)
    items, meta = _paginate(filtered, page, size)
    return {"items": items, "page": meta, "stats": stats, "knownCategories": len(onto_map)}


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


def _detect_anomalies_raw(doc, onto_items=None):
    images = doc.get("images") or {}
    onto_items = onto_items if onto_items is not None else pc.ontology_items()
    out = []
    for raw in doc.get("items", []):
        prod = _public_raw(raw, images)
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


def anomaly_list(q="", atype="all", severity="all", status="all", page=1, size=10):
    doc = pc._load_doc()
    detected = _detect_anomalies_raw(doc)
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
    rows = []
    stats = {"pending": 0, "fixed": 0, "falsePositive": 0, "total": len(detected), "todayFixed": 0}
    today = datetime.now().strftime("%Y-%m-%d")
    for item in detected:
        st = item.get("status", "待处理")
        if item["status"] == "待处理":
            stats["pending"] += 1
        elif item["status"] == "已修正":
            stats["fixed"] += 1
            if str(item.get("handledAt", "")).startswith(today):
                stats["todayFixed"] += 1
        else:
            stats["falsePositive"] += 1
        if atype and atype != "all" and item["type"] != atype:
            continue
        if severity and severity != "all" and item["severity"] != severity:
            continue
        if status and status != "all" and item["status"] != status:
            continue
        if q:
            hay = " ".join([item["id"], item["name"], item["attrName"], item["currentValue"],
                            item["suggestValue"], item["categoryName"]]).lower()
            if q.lower() not in hay:
                continue
        rows.append(item)
    decided = stats["fixed"] + stats["falsePositive"]
    stats["falsePositiveRate"] = round(stats["falsePositive"] / decided, 2) if decided else 0
    stats["adoptRate"] = round(stats["fixed"] / decided, 2) if decided else 0
    today_fp = 0
    for item in detected:
        if item["status"] == "已标误报" and str(item.get("handledAt", "")).startswith(today):
            today_fp += 1
    stats["todayFalsePositive"] = today_fp
    items, meta = _paginate(rows, page, size)
    return {"items": items, "page": meta, "stats": stats}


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
    docs = _load_tasks_doc()
    doc = pc._load_doc()
    draft = {"scopeType": scope_type, "categoryFilter": category_filter,
             "scopeIdsInput": scope_ids_input}
    scope = _task_scope(draft, doc)
    busy = _busy_ids(docs, doc)
    scope = [r for r in scope if str((r or {}).get("id", "")).strip() not in busy]
    if not scope:
        return {"ok": False, "error": "商品范围内没有可纳入的商品（可能均为空或已在其他未完成批次中）"}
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
        "priority": priority, "status": "待执行",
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
        "priority": task.get("priority"), "status": task.get("status"),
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
    """从产生候选的商品中按抽样比例抽取验收样本，初始判定为合格。"""
    ids_with_proposal = []
    for it in (results.get("category") or {}).get("auto", []):
        if it["id"] not in ids_with_proposal:
            ids_with_proposal.append(it["id"])
    for it in (results.get("attribute") or {}).get("items", []):
        if it["id"] not in ids_with_proposal:
            ids_with_proposal.append(it["id"])
    for it in (results.get("title") or {}).get("items", []):
        if it["id"] not in ids_with_proposal:
            ids_with_proposal.append(it["id"])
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
        if any(x["id"] == pid for x in (results.get("category") or {}).get("auto", [])):
            dims.append("类目")
        if any(x["id"] == pid for x in (results.get("attribute") or {}).get("items", [])):
            dims.append("属性")
        if any(x["id"] == pid for x in (results.get("title") or {}).get("items", [])):
            dims.append("标题")
        sample.append({
            "id": pid, "name": prod["name"], "category": prod["categoryPath"] or prod["category"],
            "dimensions": dims, "conclusion": "合格", "system": "通过",
            "note": "", "judgedAt": _now(),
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
    scope = _task_scope(task, doc)
    busy = _busy_ids(docs, doc, exclude_id=tid)
    scope = [r for r in scope if str((r or {}).get("id", "")).strip() not in busy]
    dims = task.get("dimensions") or []
    now = _now()
    results = {
        "category": {"auto": [], "pending": []},
        "attribute": {"items": []},
        "title": {"items": []},
    }
    # 第一步：类目候选
    cat_proposal_map = {}
    for raw in scope:
        pid = str((raw or {}).get("id", "")).strip()
        prod = _public_raw(raw, images)
        if "category" in dims:
            sugg = pc.suggest_categories(prod, onto_items, top_k=3)
            if sugg:
                top = sugg[0]
                conf = float(top.get("confidence") or 0)
                bucket = "auto" if conf >= 0.85 else "pending"
                entry = {
                    "id": pid, "name": prod["name"], "image": prod["image"],
                    "fromCategory": prod["category"],
                    "fromPath": prod["categoryPath"] or prod["category"],
                    "fromCode": prod["categoryCode"],
                    "toCode": top["categoryCode"], "toName": top["name"],
                    "toPath": top["categoryPath"] or top["name"],
                    "confidence": round(conf, 2), "reason": top.get("reason", ""),
                    "bucket": bucket,
                    "decision": "自动采纳" if bucket == "auto" else "待人工确认",
                }
                results["category"][bucket].append(entry)
                cat_proposal_map[pid] = top
    # 第二步：属性专项（已挂类目，或本批次自动采纳了类目）
    if "attribute" in dims:
        for raw in scope:
            pid = str((raw or {}).get("id", "")).strip()
            prod = _public_raw(raw, images)
            onto = onto_map.get(prod["categoryCode"])
            if not onto:
                auto = next((x for x in results["category"]["auto"] if x["id"] == pid), None)
                if auto:
                    onto = onto_map.get(auto["toCode"])
            if not onto:
                continue
            ext = pc.extract_for_product(prod, onto, use_llm=False)
            raw_map = {a["name"]: a["value"] for a in prod["attrs"]}
            for a in ext.get("attrs", []):
                if a.get("source") == "existing" and raw_map.get(a["name"]) == a["value"]:
                    continue
                results["attribute"]["items"].append({
                    "id": pid, "name": prod["name"], "image": prod["image"],
                    "attrName": a["name"], "rawValue": raw_map.get(a["name"], "—"),
                    "standardValue": a["value"],
                    "route": "AI兜底" if a.get("source") == "llm" else "归一",
                    "source": "AI预填" if a.get("source") == "llm" else "规则",
                    "confidence": round(float(a.get("confidence") or 0), 2),
                    "categoryCode": onto.get("categoryCode", ""),
                })
    # 第三步：标题候选
    if "title" in dims:
        for raw in scope:
            pid = str((raw or {}).get("id", "")).strip()
            built = build_title_candidate(raw)
            if built["status"] != "候选" or not built["candidate"]:
                continue
            prod = pc._normalize(raw)
            if built["candidate"] == prod["title"]:
                continue
            results["title"]["items"].append({
                "id": pid, "name": prod["name"], "image": pc._image_url(prod["image"], images),
                "originalTitle": prod["title"], "candidate": built["candidate"],
                "evidence": built["evidence"], "reason": built["reason"],
                "selfCheck": built["selfCheck"],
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
    task.setdefault("logs", []).append({"at": now, "text": "执行完成：类目自动采纳 %d / 待确认 %d，属性 %d，标题 %d；抽取样本 %d 件" % (
        len(results["category"]["auto"]), len(results["category"]["pending"]),
        len(results["attribute"]["items"]), len(results["title"]["items"]), len(sample))})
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


def list_tasks(status="all", q="", page=1, size=10):
    docs = _load_tasks_doc()
    rows = []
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
        if status and status != "all" and st != status:
            continue
        if q:
            hay = " ".join([str(t.get("id", "")), str(t.get("name", "")),
                            str(t.get("scopeLabel", "")), str(t.get("ruleVersion", ""))]).lower()
            if q.lower() not in hay:
                continue
        rows.append(_task_summary(t))
    rows.sort(key=lambda x: (str(x.get("createdAt", "")), str(x.get("id", ""))), reverse=True)
    items, meta = _paginate(rows, page, size)
    return {"items": items, "page": meta, "stats": stats}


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
    cat_updated = attr_filled = title_updated = 0

    def snap(pid, raw):
        if pid not in snapshot:
            snapshot[pid] = {
                "id": pid, "categoryCode": raw.get("categoryCode", ""),
                "categoryName": raw.get("categoryName", ""),
                "categoryPath": raw.get("categoryPath", ""),
                "attrs": raw.get("attrs") or [],
                "stdTitle": raw.get("stdTitle", ""),
                "titleStatus": raw.get("titleStatus", ""),
                "titleVersion": pc._to_int(raw.get("titleVersion"), 0),
                "titleHistory": raw.get("titleHistory") or [],
                "titleUpdatedAt": raw.get("titleUpdatedAt", ""),
            }

    # 1) 自动采纳类目
    for it in (res.get("category") or {}).get("auto", []):
        pid = str(it.get("id", "")).strip()
        if pid not in index:
            continue
        raw = dict(raw_items[index[pid]] or {})
        snap(pid, raw)
        raw["categoryCode"] = it.get("toCode", "")
        raw["categoryName"] = it.get("toName", "")
        raw["categoryPath"] = it.get("toPath", "")
        raw["updatedAt"] = now
        raw_items[index[pid]] = raw
        touched.add(pid)
        cat_updated += 1
    # 2) 属性补全
    for it in (res.get("attribute") or {}).get("items", []):
        pid = str(it.get("id", "")).strip()
        if pid not in index:
            continue
        raw = dict(raw_items[index[pid]] or {})
        snap(pid, raw)
        attrs = [dict(a) for a in (raw.get("attrs") or []) if isinstance(a, dict)]
        pos = {str(a.get("name", "")).strip(): i for i, a in enumerate(attrs)}
        name = str(it.get("attrName", "")).strip()
        val = str(it.get("standardValue", "")).strip()
        if not name or not val:
            continue
        entry = {"name": name, "value": val,
                 "source": "llm" if it.get("source") == "AI预填" else "rule"}
        if name in pos:
            attrs[pos[name]] = entry
        else:
            attrs.append(entry)
        raw["attrs"] = attrs
        raw["updatedAt"] = now
        raw_items[index[pid]] = raw
        touched.add(pid)
        attr_filled += 1
    # 3) 标题候选生效（原始标题不变）
    for it in (res.get("title") or {}).get("items", []):
        pid = str(it.get("id", "")).strip()
        cand = str(it.get("candidate", "")).strip()
        if pid not in index or not cand or it.get("selfCheck") != "通过":
            continue
        raw = dict(raw_items[index[pid]] or {})
        snap(pid, raw)
        history = list(raw.get("titleHistory") or [])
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
    if touched:
        doc = dict(doc)
        doc["items"] = raw_items
        pc._save_doc(doc)
    task["status"] = "已落库"
    task["acceptedAt"] = now
    task["snapshot"] = list(snapshot.values())
    task["resultSummary"] = {
        "updatedProducts": len(touched), "categoryUpdated": cat_updated,
        "attributesFilled": attr_filled, "titlesUpdated": title_updated,
        "samplePassRate": info["passRate"],
    }
    task.setdefault("logs", []).append({"at": now, "text": "抽样验收通过（合格率 %.1f%%），落库：更新商品 %d 件（类目 %d、属性 %d、标题 %d）" % (
        info["passRate"] * 100, len(touched), cat_updated, attr_filled, title_updated)})
    _save_tasks_doc(docs)
    return {"ok": True, "task": _task_detail_payload(task)}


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
    snapshot = task.get("snapshot") or []
    if st == "已落库" and snapshot:
        doc = pc._load_doc()
        raw_items = list(doc.get("items") or [])
        index = {str((r or {}).get("id", "")).strip(): i for i, r in enumerate(raw_items)
                 if str((r or {}).get("id", "")).strip()}
        for s in snapshot:
            pid = str(s.get("id", "")).strip()
            if pid not in index:
                continue
            raw = dict(raw_items[index[pid]] or {})
            for k in ("categoryCode", "categoryName", "categoryPath", "attrs", "stdTitle",
                      "titleStatus", "titleVersion", "titleHistory", "titleUpdatedAt"):
                if k in s:
                    raw[k] = s[k]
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
    task.setdefault("logs", []).append({"at": now, "text": "批次回退：%s%s" % (
        task["rollbackReason"], ("，恢复 %d 件商品" % restored) if restored else "")})
    _save_tasks_doc(docs)
    return {"ok": True, "task": _task_detail_payload(task), "restored": restored}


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