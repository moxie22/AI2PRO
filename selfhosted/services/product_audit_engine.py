# -*- coding: utf-8 -*-
"""商品审核智能体规则引擎：按 SOP 八个步骤把规则类审核与语义类审核拆成可独立调用的 tools。

工具清单：
- tool_field_check                 步骤1 字段核验（规则）
- tool_category_check              步骤2 类目核验（规则）
- tool_unsellable_category_rule    步骤3-1 不可售品类精确命中（规则）
- tool_unsellable_category_semantic 步骤3-2 不可售品类语义相似（AI语义 + 规则候选）
- tool_attribute_check             步骤4 商品属性核验（规则）
- tool_brand_check                 步骤5 品牌核验（规则）
- tool_unit_check                  步骤6 单位核验（规则）
- tool_banned_word_check           步骤7 违禁词精确命中与白名单放行（规则）
- tool_summary                     步骤8 结论汇总（规则）

所有结论模板、依据原文、放行保护词、待治理与修改要求均按 SOP 原文生成，不自行增设规则。
"""
import re
from product_audit_data import aliases, get_book, norm, norm_compact

REQUIRED_FIELDS = ("类目名称", "类目完整路径", "标题", "品牌", "销售单位", "属性值", "价格", "图片")
_NUM_RE = re.compile(r"([-+]?\d+(?:\.\d+)?)\s*([a-zA-Z℃%°㎡²³/·\-]*|\S{0,6})")
_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[–\-~～至]\s*(\d+(?:\.\d+)?)")
_UNIT_RANGE_RE = re.compile(r"(?:区间|范围)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*[–\-~～至]\s*(\d+(?:\.\d+)?)\s*([^\s;；,，。)]*)")
_ENUM_SPLIT = re.compile(r"[;；|]")

TOOL_CATALOG = [
    {"name": "tool_field_check", "step": 1, "kind": "rule", "name_cn": "字段核验",
     "description": "逐项核验类目名称、路径、标题、品牌、销售单位、属性值、价格、图片是否有值且价格合法。"},
    {"name": "tool_category_check", "step": 2, "kind": "rule", "name_cn": "类目核验",
     "description": "核验类目编码是否在系统类目池存在、一级至四级名称与类目完整路径是否一致。"},
    {"name": "tool_unsellable_category_rule", "step": "3-1", "kind": "rule", "name_cn": "不可售品类规则核验",
     "description": "精确检查商品类目是否命中不可售品类清单并引用判断依据原文。"},
    {"name": "tool_unsellable_category_semantic", "step": "3-2", "kind": "ai_semantic",
     "name_cn": "不可售品类语义核验",
     "description": "按SOP三条判据对不可售品类候选做语义相似判断，输出疑似命中与原文依据；由规则召回候选、模型裁决。"},
    {"name": "tool_attribute_check", "step": 4, "kind": "rule", "name_cn": "商品属性核验",
     "description": "按类目挂载属性模板核验属性名命中与属性值类型/值域，输出待治理项。"},
    {"name": "tool_brand_check", "step": 5, "kind": "rule", "name_cn": "品牌核验",
     "description": "核验不可售品牌清单与系统品牌库（代码、中文名、别名）。"},
    {"name": "tool_unit_check", "step": 6, "kind": "rule", "name_cn": "单位核验",
     "description": "核验销售单位是否命中系统单位库（中文名、映射库）。"},
    {"name": "tool_banned_word_check", "step": 7, "kind": "rule", "name_cn": "违禁词核验",
     "description": "按影响场景对类目名与商品标题做违禁词词级精确命中，并核对放行白名单保护词。"},
    {"name": "tool_summary", "step": 8, "kind": "rule", "name_cn": "结论汇总",
     "description": "按步骤8合并不通过、待复核，输出最终结论、说明与修改要求。"},
]


def _field(product, *names):
    for n in names:
        v = product.get(n)
        if v is not None and str(v).strip():
            return str(v).strip()
    return ""


def parse_attrs(raw):
    """把「属性名=属性值;属性名=属性值」或 JSON 数组解析为 [(名称, 值)]。"""
    s = str(raw or "").strip()
    if not s:
        return []
    if s.startswith("["):
        import json
        try:
            arr = json.loads(s)
            return [(str(x.get("name", "")).strip(), str(x.get("value", "")).strip())
                    for x in arr if isinstance(x, dict) and str(x.get("name", "")).strip()]
        except Exception:
            pass
    out = []
    for seg in re.split(r"[;；\n]+", s):
        seg = seg.strip()
        if not seg:
            continue
        if "=" in seg:
            k, v = seg.split("=", 1)
        elif "：" in seg:
            k, v = seg.split("：", 1)
        else:
            continue
        k, v = k.strip(), v.strip()
        if k:
            out.append((k, v))
    return out


def _result(status, note, governance=None, hits=None, releases=None, detail=None):
    return {
        "status": status, "note": note or "",
        "governance": list(governance or []),
        "hits": list(hits or []), "releases": list(releases or []),
        "detail": detail or {},
    }


def tool_field_check(product, book=None):
    """步骤1：字段核验。任一缺项标字段缺失，但步骤结论仍为通过，并继续步骤2。"""
    book = book or get_book()
    mapping = {
        "类目名称": _field(product, "类目名称", "categoryName"),
        "类目完整路径": _field(product, "类目完整路径", "categoryPath"),
        "标题": _field(product, "商品标题", "标题", "title", "name"),
        "品牌": _field(product, "品牌", "brand"),
        "销售单位": _field(product, "销售单位", "单位", "unit"),
        "属性值": _field(product, "属性值", "attrs", "属性名与属性值"),
        "价格": _field(product, "价格", "price"),
        "图片": _field(product, "图片", "image", "img"),
    }
    missing, reasons = [], {}
    for label, val in mapping.items():
        if not val or val.lower() in ("none", "null"):
            missing.append(label)
            reasons[label] = "无值"
        elif label == "价格":
            try:
                float(val)
            except ValueError:
                missing.append(label)
                reasons[label] = "非数值：" + val
    note = "字段缺失：" + "、".join(missing) + "；" if missing else ""
    return _result("通过", note, detail={"missing": missing, "reasons": reasons, "values": mapping})


def tool_category_check(product, book=None):
    """步骤2：类目编码在库 + 一级至四级名称与类目完整路径一致。"""
    book = book or get_book()
    code = _field(product, "类目编码", "categoryCode", "ontologyId")
    path = _field(product, "类目完整路径", "categoryPath", "category")
    cname = _field(product, "类目名称", "categoryName")
    lv = book.category_of(code)
    path_parts = [x.strip() for x in path.split(">") if x.strip()]
    code_ok = bool(lv)
    path_ok = False
    if lv and path_parts:
        path_ok = len(path_parts) == 4 and [norm(x) for x in path_parts] == [norm(x) for x in lv[:4]]
        if cname and norm(cname) != norm(lv[3]):
            path_ok = False
    elif lv and not path_parts and cname:
        path_ok = norm(cname) == norm(lv[3])
    ok = code_ok and path_ok
    note = "" if ok else ("类目不符：%s与%s在系统类目中不存在或类目完整路径不一致；审核不通过" % (code or "空", path or "空"))
    return _result("通过" if ok else "不通过", note,
                   detail={"code": code, "path": path, "catalog_levels": lv[:4] if lv else [],
                           "code_ok": code_ok, "path_ok": path_ok, "matched": ok})


def tool_unsellable_category_rule(product, book=None):
    """步骤3-1：精确命中不可售品类清单。"""
    book = book or get_book()
    path = _field(product, "类目完整路径", "categoryPath")
    cname = _field(product, "类目名称", "categoryName")
    levels = [norm_compact(x) for x in (path.split(">") + [cname]) if x and x.strip()]
    for name, has_cat, active, basis in book.unsellable_categories:
        n = norm_compact(name)
        if n and n in levels:
            hit = {"rule": "不可售品类清单", "word": name, "field": "类目名称/类目完整路径", "basis": basis}
            note = "命中不可售品类清单：%s；判断依据原文：%s；禁售品类，审核不通过" % (name, basis)
            return _result("不通过", note, hits=[hit], detail={"matched": name})
    return _result("通过", "", detail={"matched": ""})


def tool_unsellable_category_semantic(product, candidates=None, adjudication=None, book=None):
    """步骤3-2：AI语义判断。规则先召回候选并给出三条判据证据，模型裁决是否成立。"""
    book = book or get_book()
    cands = candidates if candidates is not None else book.semantic_candidates(product)
    if not cands:
        return _result("通过", "", detail={"candidates": [], "adjudicated_by": "rule"})
    accepted = []
    for c in cands:
        if adjudication is not None:
            ok = bool(adjudication(c, product))
        else:
            # 无模型时的确定性口径：任一判据成立即按 SOP 判据待复核
            ok = bool(c.get("reasons"))
        if ok:
            accepted.append(c)
    if not accepted:
        return _result("通过", "", detail={"candidates": cands[:5], "adjudicated_by": "model" if adjudication else "rule"})
    c = accepted[0]
    hit = {"rule": "不可售品类语义", "word": c["category"], "field": "类目路径/标题/详情/属性值",
           "basis": c["basis"], "reasons": c["reasons"]}
    note = "疑似命中不可售品类：%s；判断依据原文：%s，待复核" % (c["category"], c["basis"])
    return _result("待复核", note, hits=[hit],
                   detail={"candidates": cands[:5], "accepted": accepted[:3],
                           "adjudicated_by": "model" if adjudication else "rule"})


_GUIDANCE_WORDS = ("按实际内容填写", "填写", "示例", "单位", "区间", "对象引用", "参考",
                   "格式", "说明", "以", "参见", "按模板", "按标称", "按规范")


def _enum_values(spec, master):
    """从模板属性值和属性主数据全量枚举值中提取枚举集合；自由文本填写说明不算枚举。"""
    out = []
    for raw in (spec, master[6] if len(master) > 6 else ""):
        s = str(raw or "")
        if any(w in s for w in _GUIDANCE_WORDS):
            continue
        for tok in _ENUM_SPLIT.split(s):
            t = tok.strip()
            if t and len(t) <= 40 and not any(ch in t for ch in ("；", "，", "。", "单位", "示例", "参考")):
                out.append(t)
    return out


def _check_attr_value(attr_name, value, spec, master):
    """返回 (是否合规, 要求说明)。"""
    sval = str(value or "").strip()
    if not sval:
        return False, "按模板填写属性值"
    typ = master[1] if len(master) > 1 else ""
    spec_s = str(spec or "")
    ref = master[4] if len(master) > 4 else ""
    desc = master[5] if len(master) > 5 else ""
    if "对象引用" in spec_s or "对象引用" in ref:
        return True, ""
    # 数值区间校验（如 温度范围 200 ℃ 落在 50–650 ℃）
    mr = _UNIT_RANGE_RE.search(spec_s) or _RANGE_RE.search(spec_s)
    if mr and ("数值" in typ or "区间" in spec_s or "范围" in spec_s):
        lo, hi = float(mr.group(1)), float(mr.group(2))
        num = _NUM_RE.search(sval)
        if num:
            v = float(num.group(1))
            if lo <= v <= hi:
                return True, ""
            return False, "按模板区间 %s–%s 填写数值" % (mr.group(1), mr.group(2))
        return False, "按模板区间 %s–%s 填写数值" % (mr.group(1), mr.group(2))
    # 枚举校验
    enums = _enum_values(spec_s, master)
    if enums and ("单选" in typ or "枚举" in desc or len(enums) >= 2):
        nv = norm_compact(sval)
        if any(nv == norm_compact(e) for e in enums):
            return True, ""
        return False, "按模板枚举值之一填写（如 %s）" % enums[0]
    if typ == "数值":
        return (True, "") if _NUM_RE.search(sval) else (False, "按模板填写数值")
    return True, ""


def tool_attribute_check(product, book=None):
    """步骤4：按类目挂载属性模板核验属性名与属性值；无论结果步骤结论均通过，仅记待治理。"""
    book = book or get_book()
    code = _field(product, "类目编码", "categoryCode", "ontologyId")
    tpl = book.category_template(code)
    tpl_by_name = {norm(name): (code_a, spec) for code_a, name, _, spec in tpl if name}
    pairs = parse_attrs(_field(product, "属性值", "attrs", "属性名与属性值"))
    gov, checked = [], []
    for name, value in pairs:
        key = norm(name)
        found = tpl_by_name.get(key)
        if not found:
            gov.append("属性未命中属性模板，待治理：%s；需补该类目属性模板或确认属性名映射" % name)
            checked.append({"name": name, "value": value, "hit": False, "valid": None})
            continue
        attr_code, spec_pair = found
        master = book.attr_master.get(attr_code) or []
        spec_value, spec_desc = spec_pair
        # 模板原文：B 属性池「属性值」优先，空值时回退 E 属性主数据「全量枚举值/量纲」
        spec_text = spec_value or spec_desc or (
            (master[4] if len(master) > 4 and master[4] else "") or
            (master[6][:80] if len(master) > 6 else ""))
        ok, require = _check_attr_value(name, value, spec_text, master)
        checked.append({"name": name, "value": value, "hit": True, "valid": ok,
                        "attr_code": attr_code, "template": spec_text})
        if not ok:
            gov.append("属性值不符合属性模板，待治理：%s＝%s；按模板%s改为%s" % (
                name, value, spec_text or "模板要求", require))
    return _result("通过", "", governance=gov,
                   detail={"template_count": len(tpl), "checked": checked})


def tool_brand_check(product, book=None):
    """步骤5：不可售品牌清单 + 系统品牌库命中。"""
    book = book or get_book()
    brand = _field(product, "品牌", "brand")
    title = _field(product, "商品标题", "标题", "title", "name")
    nb = norm_compact(brand)
    released = []
    # 同名词牌消歧：不可售品牌依据含放行条件，且命中白名单保护词（中华铅笔/中华牙膏等）
    for w in book.whitelist:
        wp = norm_compact(w[0])
        if wp and wp in norm_compact(title + " " + brand):
            released.append({"word": w[0], "family": w[3], "reason": w[1], "source": w[4], "field": "品牌/标题"})
    title_norm = norm_compact(title)
    for name, scope, active, basis in book.unsellable_brands:
        variants = [norm_compact(x) for x in ([name] + aliases(name)) if norm_compact(x)]
        if any((v == nb or (len(v) >= 2 and v in nb)) for v in variants):
            cond = "放行条件" in basis
            # 依据原文写明放行条件时，按原文消歧条件核对标题/品牌（如中华铅笔/牙膏放行）
            m = re.search(r"放行条件[：:]\s*([^\n｜|]+)", basis)
            cond_ok = False
            if m:
                cond_text = re.sub(r"(放行|允许|可)$", "", m.group(1).strip())
                brand_core = norm_compact(name)
                for token in re.split(r"[/、,，;；]+", cond_text):
                    t = norm_compact(token)
                    checks = [t]
                    if brand_core and t.startswith(brand_core):
                        checks.append(t[len(brand_core):])
                    if any(len(x) >= 2 and (x in title_norm or x in nb) for x in checks):
                        cond_ok = True
                        if not any(norm_compact(r["word"]) == t for r in released):
                            released.append({"word": token.strip(), "family": "不可售品牌放行条件",
                                             "reason": m.group(1).strip(), "source": "不可售品牌清单",
                                             "field": "品牌/标题"})
                        break
            if cond and (cond_ok or released):
                return _result("通过", "", releases=released,
                               detail={"matched": "", "unsellable_hit": name, "disambiguated": True})
            hit = {"rule": "不可售品牌清单", "word": name, "field": "品牌", "basis": basis, "scope": scope}
            note = "命中不可售品牌清单：%s；判断依据原文：%s；禁售品牌，审核不通过" % (name, basis)
            return _result("不通过", note, hits=[hit], detail={"matched": name})
    rec, how = book.match_brand(brand)
    if not rec:
        gov = ["品牌未命中系统品牌库，待治理：%s；核实是否新品牌、白牌或名称填写不规范" % brand]
        return _result("通过", "", governance=gov, releases=released,
                       detail={"brand_code": "", "match_way": "", "matched": False})
    return _result("通过", "", releases=released,
                   detail={"brand_code": rec[0], "brand_zh": rec[1], "match_way": how, "matched": True})


def tool_unit_check(product, book=None):
    """步骤6：销售单位命中系统单位库（中文名/映射库/角色=销售单位）。"""
    book = book or get_book()
    unit = _field(product, "销售单位", "单位", "unit")
    rec = book.match_unit(unit, role="销售单位")
    if not rec:
        gov = ["单位未命中系统单位库，待治理：%s；核实是否新单位或名称填写不规范" % unit]
        return _result("通过", "", governance=gov, detail={"unit_code": "", "conversion": "", "matched": False})
    return _result("通过", "", detail={
        "unit_code": rec[0], "unit_zh": rec[1], "role": rec[2],
        "conversion": rec[4], "matched": True,
    })


def tool_banned_word_check(product, book=None):
    """步骤7：违禁词词级精确命中与放行白名单；只查类目名与商品标题，不扩大比对范围。"""
    book = book or get_book()
    cname = _field(product, "类目名称", "categoryName")
    path = _field(product, "类目完整路径", "categoryPath")
    title = _field(product, "商品标题", "标题", "title", "name")
    cat_text = " ".join(x for x in (cname, path) if x)
    hits, releases = [], []

    def scan(text, label, allow_only_cat):
        for word, kind, payload in book.word_scan(text):
            if kind == "white" and payload:
                w = payload[0]
                if not any(norm_compact(x["word"]) == norm_compact(w) for x in releases):
                    releases.append({
                        "word": w, "family": payload[3], "reason": payload[1],
                        "source": payload[4], "field": label,
                    })
            elif kind == "ban" and payload:
                scene = payload[1]
                if scene == "仅类目名" and not allow_only_cat:
                    continue
                hits.append({
                    "word": payload[0], "field": label, "scene": scene, "basis": payload[3],
                })

    # 硬约束2：仅类目名只查类目名；其余场景只查类目名与商品标题（含路径作为类目信息）
    scan(cname, "类目名", True)
    scan((cat_text + " " + title).strip(), "类目名/商品标题", False)
    # 去重（同词多条依据保留首条）
    uniq_hits, seen = [], set()
    for h in hits:
        k = (norm_compact(h["word"]), h["field"])
        if k not in seen:
            seen.add(k)
            uniq_hits.append(h)
    if not uniq_hits:
        return _result("通过", "", releases=releases,
                       detail={"hits": [], "releases": releases, "need_whitelist": []})
    # 命中词若被白名单保护词覆盖则放行；否则不通过并写明需补录的保护词（硬约束3）
    release_words = {norm_compact(r["word"]) for r in releases}
    blocked, need_wl = [], []
    for h in uniq_hits:
        if norm_compact(h["word"]) in release_words:
            continue
        blocked.append(h)
        need_wl.append(h["word"])
    if not blocked:
        return _result("通过", "", releases=releases,
                       detail={"hits": uniq_hits, "releases": releases, "need_whitelist": []})
    notes = []
    for h in blocked:
        notes.append("命中违禁词清单：%s；判断依据原文：%s；审核不通过" % (h["word"], h["basis"]))
    notes.append("需补录放行白名单保护词：" + "、".join(dict.fromkeys(need_wl)))
    return _result("不通过", "".join(notes), hits=blocked, releases=releases,
                   detail={"hits": blocked, "releases": releases, "need_whitelist": list(dict.fromkeys(need_wl))})


def tool_summary(steps, product=None):
    """步骤8：按步骤8合并结论；待治理不改变最终结论。"""
    statuses = [steps.get(str(i), {}).get("status", "通过") for i in range(1, 8)]
    if "不通过" in statuses:
        final = "不通过"
        note = "不通过：命中禁售或违禁规则，按步骤8判定不通过"
    elif "待复核" in statuses:
        final = "待复核"
        note = "待复核：存在疑似命中不可售品类，按步骤8判定待复核"
    else:
        final = "通过"
        note = "通过：各步骤未命中禁售规则"
    return _result(final, note, detail={"step_statuses": statuses})


def _modification(steps, result):
    """依据不通过/待复核步骤生成修改要求；通过则写无。"""
    reqs = []
    if steps["2"]["status"] == "不通过":
        reqs.append("按系统类目池修正类目编码与类目完整路径，保持一级至四级一致")
    if steps["3-1"]["status"] == "不通过" or steps["3-2"]["status"] == "待复核":
        h = (steps["3-1"]["hits"] or steps["3-2"]["hits"] or [{}])[0]
        reqs.append("调整类目或商品信息以避开不可售品类「%s」，或提交业务确认放行" % h.get("word", ""))
    if steps["5"]["status"] == "不通过":
        h = (steps["5"]["hits"] or [{}])[0]
        reqs.append("更换或退回不可售品牌「%s」商品" % h.get("word", ""))
    if steps["7"]["status"] == "不通过":
        words = "、".join(dict.fromkeys(h["word"] for h in steps["7"]["hits"]))
        reqs.append("修改类目名或商品标题中的违禁词「%s」；若属合规同族情形，先由业务补录放行白名单保护词" % words)
    if steps["1"]["detail"].get("missing"):
        reqs.append("补齐字段：" + "、".join(steps["1"]["detail"]["missing"]))
    return "；".join(reqs) if reqs else "无"


def _explain(steps):
    """说明行：步骤1、2、3、5、7 的审核结论模板原样并列写；多条并列。"""
    parts = []
    for key in ("1", "2", "3-1", "3-2", "5", "7"):
        st = steps.get(key)
        if st and st.get("note"):
            parts.append(st["note"])
    if not parts:
        parts.append("类目、品牌、销售单位匹配；未命中禁售品类、不可售品牌与违禁词规则。")
    return "".join(parts)


def _hit_line(steps):
    hits = []
    for key, label in (("3-1", "不可售品类"), ("3-2", "不可售品类语义"),
                       ("5", "不可售品牌"), ("7", "违禁词")):
        for h in steps.get(key, {}).get("hits", []):
            hits.append("%s｜%s｜%s｜%s" % (label, h.get("word", ""), h.get("field", ""), h.get("basis", "")))
    return "；".join(hits) if hits else "无"


def _release_line(steps):
    rels = []
    seen = set()
    for key in ("5", "7"):
        for r in steps.get(key, {}).get("releases", []):
            k = (r.get("word"), r.get("family"))
            if k not in seen:
                seen.add(k)
                rels.append("%s｜%s｜%s" % (r.get("word", ""), r.get("family", ""), r.get("reason", "")))
    return "；".join(rels) if rels else "无"


def audit_product(product, book=None, adjudication=None, skip_duplicate=False):
    """执行完整 SOP 八步，返回结构化结果。adjudication(candidate, product)->bool 为 AI 语义裁决函数。"""
    book = book or get_book()
    steps = {}
    steps["1"] = tool_field_check(product, book)
    steps["2"] = tool_category_check(product, book)
    steps["3-1"] = tool_unsellable_category_rule(product, book)
    if steps["3-1"]["status"] == "不通过":
        steps["3-2"] = _result("通过", "", detail={"skipped": True})
    else:
        steps["3-2"] = tool_unsellable_category_semantic(product, adjudication=adjudication, book=book)
    steps["4"] = tool_attribute_check(product, book)
    steps["5"] = tool_brand_check(product, book)
    steps["6"] = tool_unit_check(product, book)
    steps["7"] = tool_banned_word_check(product, book)
    steps["8"] = tool_summary(steps, product)

    gov = []
    for key in ("4", "5", "6"):
        gov.extend(steps[key].get("governance", []))
    d1, d2, d5, d6 = (steps["1"]["detail"], steps["2"]["detail"],
                      steps["5"]["detail"], steps["6"]["detail"])
    brand = _field(product, "品牌", "brand")
    unit = _field(product, "销售单位", "单位", "unit")
    code = d2.get("code") or ""
    spu = _field(product, "SPU编码", "spu")
    title = _field(product, "商品标题", "标题", "title", "name")
    step3_status = ("不通过" if steps["3-1"]["status"] == "不通过"
                    else ("待复核" if steps["3-2"]["status"] == "待复核" else "通过"))
    step3_note = steps["3-1"]["note"] or steps["3-2"]["note"]
    all_steps = {"1": steps["1"], "2": steps["2"], "3": {"status": step3_status, "note": step3_note},
                 "4": steps["4"], "5": steps["5"], "6": steps["6"], "7": steps["7"], "8": steps["8"]}
    result = {
        "spu": spu or "无",
        "sku": _field(product, "SKU编码", "sku") or "无",
        "title": title,
        "conclusion": steps["8"]["status"],
        "steps": {str(i): all_steps[str(i)]["status"] for i in range(1, 9)},
        "step_notes": {str(i): all_steps[str(i)]["note"] for i in range(1, 9)},
        "category_match": "匹配" if d2.get("matched") else "未匹配",
        "category_code": code,
        "category_path": _field(product, "类目完整路径", "categoryPath", "category"),
        "brand_display": "%s → %s" % (brand or "无", d5.get("brand_code") or "未匹配"),
        "unit_display": "%s → %s（%s）" % (unit or "无", d6.get("unit_code") or "未匹配",
                                        d6.get("conversion") or "无"),
        "hits": _hit_line(steps),
        "releases": _release_line(steps),
        "explain": _explain(steps),
        "governance": "；".join(gov) if gov else "无",
        "modification": _modification(steps, result=None),
        "field_missing": d1.get("missing", []),
        "duplicate": bool(skip_duplicate),
        "semantic_candidates": steps["3-2"]["detail"].get("candidates", []),
        "detail": {k: v["detail"] for k, v in steps.items()},
        "steps_full": steps,
    }
    return result


def format_product_block(r):
    """按 SOP 输出模板生成单条商品文本段。"""
    steps_line = "｜".join("%d %s" % (i, r["steps"][str(i)]) for i in range(1, 9))
    return "\n".join([
        "商品：%s（SPU：%s）" % (r["title"] or "无", r["spu"]),
        "结论：" + r["conclusion"],
        "步骤结论：" + steps_line,
        "类目：%s（%s）｜编码 %s" % (r["category_path"] or "无", r["category_match"], r["category_code"] or "无"),
        "品牌：" + r["brand_display"],
        "销售单位：" + r["unit_display"],
        "命中：" + r["hits"],
        "放行：" + r["releases"],
        "说明：" + r["explain"],
        "待治理：" + r["governance"],
        "修改要求：" + r["modification"],
    ])


def summarize(results, skipped=0):
    a = sum(1 for r in results if r["conclusion"] == "通过")
    b = sum(1 for r in results if r["conclusion"] == "待复核")
    c = sum(1 for r in results if r["conclusion"] == "不通过")
    return {"total": len(results) + skipped, "audited": len(results), "duplicates": skipped,
            "pass": a, "review": b, "reject": c}
