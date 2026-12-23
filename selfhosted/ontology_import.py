# -*- coding: utf-8 -*-
"""本体 Excel 解析与差异对比（规格 035）。

只做纯解析/校验/差异，不直接访问数据库。
工作表约定：
  A 类目池：类目编码、一级~四级、类目完整路径、建模深度
  B 属性池：类目编码、属性名称、属性类型、必填档位、属性值、属性说明、属性代码
  C 单位池、D 品牌池、E 属性主数据：用于计数与标准属性补充
"""
import io
import json
import re
from collections import OrderedDict

import openpyxl

MAX_FILE_SIZE = 30 * 1024 * 1024
MAX_CATEGORIES = 10000
MAX_ATTRS = 200000
MAX_ERRORS = 200
MAX_WARNINGS = 200
MAX_SAMPLES = 20

_SHEET_SPECS = (
    ("A", "类目", ("类目编码", "四级", "类目完整路径")),
    ("B", "属性", ("类目编码", "属性名称", "属性类型", "必填档位", "属性值")),
    ("C", "单位", ("单位代码", "单位中文名", "单位映射库")),
    ("D", "品牌", ("品牌代码", "品牌中文名")),
    ("E", "属性主数据", ("属性代码", "属性名称", "属性类型", "必填档位")),
)


def _s(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _norm_header(v):
    return re.sub(r"\s+", "", _s(v)).replace("（", "(").replace("）", ")")


def _find_sheet(wb, letter, keyword):
    for ws in wb.worksheets:
        title = _s(ws.title)
        if title.upper().startswith(letter.upper()) and keyword in title:
            return ws
    return None


def _header_map(ws):
    """读取第一行表头，返回 规范化列名 -> 0-based 索引。"""
    rows = ws.iter_rows(min_row=1, max_row=1, values_only=True)
    first = next(rows, None) or ()
    out = {}
    for i, h in enumerate(first):
        key = _norm_header(h)
        if key and key not in out:
            out[key] = i
    return out


def _pick_col(hmap, *names):
    for n in names:
        key = _norm_header(n)
        if key in hmap:
            return hmap[key]
        for k, idx in hmap.items():
            if key and key in k:
                return idx
    return -1


def _cell(row, idx):
    if idx < 0 or idx >= len(row):
        return ""
    return _s(row[idx])


def _split_enum(raw):
    """枚举拆分：分号、全角分号、两侧带空格斜杠。"""
    s = _s(raw)
    if not s:
        return []
    parts = re.split(r"\s*[;；]\s*|\s+/\s+", s)
    return [p.strip() for p in parts if p.strip()]


def _extract_examples(raw):
    s = _s(raw)
    out = []
    for m in re.finditer(r"示例\s*[:：]\s*([^;；]+)", s):
        val = _s(m.group(1)).strip("，,。 ")
        if val and val not in out:
            out.append(val[:60])
    return out[:10]


def _extract_unit_code(raw):
    s = _s(raw)
    m = re.search(r"单位引用\s*C单位池\s*[“\"']?([^”\"'；;，,]+)", s)
    if m:
        return _s(m.group(1))
    m = re.search(r"单位\s*([A-Za-z]{1,8})", s)
    if m:
        return _s(m.group(1))
    return ""


class _Collector(object):
    def __init__(self):
        self.errors = []
        self.error_total = 0
        self.warnings = []
        self.warning_total = 0

    def err(self, sheet, row, field, msg):
        self.error_total += 1
        if len(self.errors) < MAX_ERRORS:
            self.errors.append({"sheet": sheet, "row": row, "field": field, "msg": msg})

    def warn(self, sheet, row, msg):
        self.warning_total += 1
        if len(self.warnings) < MAX_WARNINGS:
            self.warnings.append({"sheet": sheet, "row": row, "msg": msg})


def _load_units(ws):
    """单位池：代码/中文名 -> 别名列表。"""
    if ws is None:
        return {}, {}, 0
    hmap = _header_map(ws)
    c_code = _pick_col(hmap, "单位代码")
    c_name = _pick_col(hmap, "单位中文名")
    c_map = _pick_col(hmap, "单位映射库（包含写法）", "单位映射库", "单位映射库(包含写法)")
    by_code, by_name = {}, {}
    count = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row:
            continue
        code = _cell(row, c_code)
        name = _cell(row, c_name)
        raw = _cell(row, c_map)
        if not code and not name:
            continue
        count += 1
        aliases = [x.strip() for x in re.split(r"[、,，/]", raw) if x.strip()]
        item = {"code": code, "name": name, "aliases": aliases}
        if code:
            by_code[code] = item
        if name:
            by_name[name] = item
    return by_code, by_name, count


def _load_master(ws):
    """E 属性主数据：属性名/属性代码 -> 标准定义。"""
    by_name, by_code = {}, {}
    if ws is None:
        return by_name, by_code, 0
    hmap = _header_map(ws)
    c_code = _pick_col(hmap, "属性代码")
    c_name = _pick_col(hmap, "属性名称")
    c_type = _pick_col(hmap, "属性类型")
    c_req = _pick_col(hmap, "必填档位")
    c_unit = _pick_col(hmap, "量纲单位/对象引用")
    c_shape = _pick_col(hmap, "值域形态")
    count = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row:
            continue
        name = _cell(row, c_name)
        code = _cell(row, c_code)
        if not name and not code:
            continue
        count += 1
        item = {
            "attrCode": code, "name": name, "type": _cell(row, c_type),
            "required": _cell(row, c_req) == "必填",
            "unitOrRef": _cell(row, c_unit), "valueShape": _cell(row, c_shape),
        }
        if name and name not in by_name:
            by_name[name] = item
        if code:
            by_code[code] = item
    return by_name, by_code, count


def _load_brands(ws):
    if ws is None:
        return set()
    hmap = _header_map(ws)
    c_code = _pick_col(hmap, "品牌代码")
    codes = set()
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row:
            continue
        code = _cell(row, c_code)
        if code:
            codes.add(code)
    return codes


def _build_attr(row, hmap, master_by_name, master_by_code, unit_by_code, unit_by_name, collector, rowno):
    """把 B 属性池一行转成治理可用的属性模板条目。"""
    c_code = _pick_col(hmap, "属性代码")
    c_name = _pick_col(hmap, "属性名称")
    c_type = _pick_col(hmap, "属性类型")
    c_req = _pick_col(hmap, "必填档位")
    c_val = _pick_col(hmap, "属性值")
    c_note = _pick_col(hmap, "属性说明")
    name = _cell(row, c_name)
    attr_code = _cell(row, c_code)
    atype = _cell(row, c_type)
    req = _cell(row, c_req) == "必填"
    raw_val = _cell(row, c_val)
    note = _cell(row, c_note)

    master = master_by_name.get(name) or master_by_code.get(attr_code) or {}
    if not atype:
        atype = _s(master.get("type"))
    if atype not in ("单选", "多选", "数值", "文本"):
        if atype:
            collector.warn("B 属性池", rowno, "未识别的属性类型：%s（%s）" % (atype, name))
    if not attr_code:
        attr_code = _s(master.get("attrCode"))

    values, ref, examples, unit, unit_aliases = [], "", [], "", []
    if raw_val.startswith("对象引用"):
        ref = raw_val[len("对象引用"):].lstrip("：: ").strip()
    elif atype in ("单选", "多选"):
        vals = _split_enum(raw_val)
        # 无分隔符时，排除明显是填写说明的文本，其余当作单一枚举
        if len(vals) > 1:
            values = vals
        elif vals and not re.match(r"^(按|格式|填写|如|示例|参考|根据|由|见|无|不限|可选|自定义)", vals[0]):
            values = vals[:1]
    if atype == "数值" or raw_val.startswith("示例"):
        examples = _extract_examples(raw_val)

    # 单位：优先 E 属性主数据，其次 B 属性值里的“单位引用 C单位池/单位 xxx”
    unit_ref = _s(master.get("unitOrRef"))
    if unit_ref.startswith("对象引用"):
        unit_ref = ""
    u = None
    if unit_ref:
        u = unit_by_name.get(unit_ref) or unit_by_code.get(unit_ref)
        if u is None:
            # “毫米”“千克（公斤）”等带括号/说明的写法做包含匹配
            for k, v in unit_by_name.items():
                if k and (k in unit_ref or unit_ref in k):
                    u = v
                    break
    if u is None:
        code = _extract_unit_code(raw_val)
        if code:
            u = unit_by_code.get(code) or unit_by_name.get(code)
            if u is None:
                # “毫米”等 E 值直接按名称匹配
                for k, v in unit_by_name.items():
                    if code == k or code.lower() == _s(v.get("code")).lower():
                        u = v
                        break
    if u:
        unit = _s(u.get("name")) or _s(u.get("code"))
        unit_aliases = [a for a in (u.get("aliases") or []) if a]
        code_alias = _s(u.get("code"))
        if code_alias and code_alias not in unit_aliases:
            unit_aliases.append(code_alias)

    return {
        "name": name,
        "attrCode": attr_code,
        "type": atype or "文本",
        "required": req,
        "values": values,
        "examples": examples,
        "unit": unit,
        "unitAliases": unit_aliases,
        "ref": ref,
        "valueText": raw_val,
        "note": note,
    }


def parse_workbook(content, filename="", old_items=None):
    """解析整份本体 Excel。

    返回 {"ok": bool, "summary":..., "categories": [...], "errors": [...], "warnings":...}
    ok 为 False 表示有阻断级错误，仍会尽量返回已解析到的统计信息。
    """
    collector = _Collector()
    if not content:
        collector.err("文件", 0, "", "文件内容为空")
        return _result(False, None, collector)
    if len(content) > MAX_FILE_SIZE:
        collector.err("文件", 0, "", "文件超过 30MB 上限")
        return _result(False, None, collector)
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as e:
        collector.err("文件", 0, "", "无法打开 Excel（仅支持 .xlsx）：%s" % str(e)[:80])
        return _result(False, None, collector)

    sheets = {}
    for letter, keyword, required_cols in _SHEET_SPECS:
        ws = _find_sheet(wb, letter, keyword)
        if ws is None:
            if letter in ("A", "B"):
                collector.err("工作簿", 0, "", "缺少必须工作表：%s %s" % (letter, "类目池" if letter == "A" else "属性池"))
            sheets[letter] = None
            continue
        hmap = _header_map(ws)
        if letter in ("A", "B"):
            for col in required_cols:
                if _pick_col(hmap, col) < 0:
                    collector.err(ws.title, 1, col, "缺少必需列：%s" % col)
        sheets[letter] = (ws, hmap)

    if sheets["A"] is None or sheets["B"] is None:
        return _result(False, None, collector)

    unit_by_code, unit_by_name, unit_count = _load_units(sheets["C"][0] if sheets["C"] else None)
    master_by_name, master_by_code, master_count = _load_master(sheets["E"][0] if sheets["E"] else None)
    brands = _load_brands(sheets["D"][0] if sheets["D"] else None)

    # ---- A 类目池 ----
    ws_a, hmap_a = sheets["A"]
    c_code = _pick_col(hmap_a, "类目编码")
    c_l1 = _pick_col(hmap_a, "一级")
    c_l2 = _pick_col(hmap_a, "二级")
    c_l3 = _pick_col(hmap_a, "三级")
    c_l4 = _pick_col(hmap_a, "四级")
    c_path = _pick_col(hmap_a, "类目完整路径")
    c_depth = _pick_col(hmap_a, "建模深度")

    categories = OrderedDict()
    depth_counts = {}
    for rowno, row in enumerate(ws_a.iter_rows(min_row=2, values_only=True), start=2):
        if not row or not any(_s(v) for v in row):
            continue
        code = _cell(row, c_code)
        if not code:
            collector.err(ws_a.title, rowno, "类目编码", "类目编码为空")
            continue
        if len(code) > 64:
            collector.err(ws_a.title, rowno, "类目编码", "类目编码超过 64 字符")
            continue
        if code in categories:
            collector.err(ws_a.title, rowno, "类目编码", "类目编码重复：%s" % code)
            continue
        l4 = _cell(row, c_l4)
        path = _cell(row, c_path)
        if not path:
            parts = [_cell(row, c_l1), _cell(row, c_l2), _cell(row, c_l3), l4]
            path = ">".join([p for p in parts if p])
        name = l4 or (path.split(">")[-1].strip() if path else "")
        if not name:
            collector.err(ws_a.title, rowno, "类目名称", "四级名称为空")
            continue
        if not path:
            collector.err(ws_a.title, rowno, "类目完整路径", "类目完整路径为空")
            continue
        path = ">".join([p.strip() for p in path.split(">") if p.strip()])
        depth = _cell(row, c_depth)
        if depth:
            depth_counts[depth] = depth_counts.get(depth, 0) + 1
        categories[code] = {
            "ontologyId": code,
            "name": name,
            "categoryCode": code,
            "categoryPath": path,
            "synonyms": [],
            "terms": list(dict.fromkeys([name, l4, _cell(row, c_l3), _cell(row, c_l2)])),
            "attrs": [],
            "exclusions": [],
            "disjointWith": [],
            "source": "本体导入：%s" % (filename or "Excel"),
            "modelingDepth": depth,
        }
        if len(categories) > MAX_CATEGORIES:
            collector.err(ws_a.title, rowno, "", "类目数超过 %d 条上限" % MAX_CATEGORIES)
            break

    # ---- B 属性池 ----
    ws_b, hmap_b = sheets["B"]
    b_code = _pick_col(hmap_b, "类目编码")
    b_name = _pick_col(hmap_b, "属性名称")
    attr_total = 0
    attr_names = set()
    seen_attr = set()
    for rowno, row in enumerate(ws_b.iter_rows(min_row=2, values_only=True), start=2):
        if not row or not any(_s(v) for v in row):
            continue
        code = _cell(row, b_code)
        aname = _cell(row, b_name)
        if not code:
            collector.err(ws_b.title, rowno, "类目编码", "类目编码为空")
            continue
        if not aname:
            collector.err(ws_b.title, rowno, "属性名称", "属性名称为空")
            continue
        if code not in categories:
            collector.err(ws_b.title, rowno, "类目编码", "类目编码不存在于 A 类目池：%s" % code)
            continue
        key = (code, aname)
        if key in seen_attr:
            collector.err(ws_b.title, rowno, "属性名称", "同一类目下属性名重复：%s / %s" % (code, aname))
            continue
        seen_attr.add(key)
        attr = _build_attr(row, hmap_b, master_by_name, master_by_code,
                           unit_by_code, unit_by_name, collector, rowno)
        categories[code]["attrs"].append(attr)
        attr_total += 1
        attr_names.add(aname)
        if attr_total > MAX_ATTRS:
            collector.err(ws_b.title, rowno, "", "属性行数超过 %d 条上限" % MAX_ATTRS)
            break

    for code, cat in categories.items():
        if not cat["attrs"]:
            collector.warn("A 类目池", 0, "类目未配置属性模板：%s %s" % (code, cat["name"]))

    summary = {
        "categories": len(categories),
        "attrs": attr_total,
        "attrNames": len(attr_names),
        "units": unit_count,
        "brands": len(brands),
        "masterAttrs": master_count,
        "depths": depth_counts,
    }
    payload = {
        "ok": collector.error_total == 0,
        "filename": filename,
        "summary": summary,
        "categories": list(categories.values()),
        "errors": collector.errors,
        "errorTotal": collector.error_total,
        "warnings": collector.warnings,
        "warningTotal": collector.warning_total,
    }
    return payload


def _result(ok, summary, collector):
    return {
        "ok": ok, "summary": summary or {
            "categories": 0, "attrs": 0, "attrNames": 0, "units": 0,
            "brands": 0, "masterAttrs": 0, "depths": {},
        },
        "categories": [], "errors": collector.errors, "errorTotal": collector.error_total,
        "warnings": collector.warnings, "warningTotal": collector.warning_total,
    }


def _attr_sig(a):
    return (
        _s(a.get("name")), _s(a.get("type")), bool(a.get("required")),
        tuple(_s(v) for v in (a.get("values") or [])),
        _s(a.get("unit")), _s(a.get("ref")), _s(a.get("note")),
    )


def _cat_sig(cat):
    attrs = tuple(_attr_sig(a) for a in (cat.get("attrs") or []) if isinstance(a, dict))
    return (_s(cat.get("name")), _s(cat.get("categoryPath")), attrs)


def build_diff(new_categories, old_items):
    """对比新本体与当前线上本体，返回差异与影响摘要。"""
    old_map = {}
    for it in old_items or []:
        if not isinstance(it, dict):
            continue
        code = _s(it.get("categoryCode") or it.get("ontologyId"))
        if code and code not in old_map:
            old_map[code] = it
    new_map = {c["categoryCode"]: c for c in new_categories}
    added, updated, unchanged = [], [], 0
    for code, cat in new_map.items():
        old = old_map.get(code)
        if old is None:
            added.append({"code": code, "name": cat.get("name", "")})
            continue
        if _cat_sig(old) == _cat_sig(cat):
            unchanged += 1
            continue
        changes = []
        if _s(old.get("name")) != _s(cat.get("name")):
            changes.append("名称变化")
        if _s(old.get("categoryPath")) != _s(cat.get("categoryPath")):
            changes.append("路径变化")
        old_attrs = len(old.get("attrs") or [])
        new_attrs = len(cat.get("attrs") or [])
        if old_attrs != new_attrs:
            changes.append("属性数 %d→%d" % (old_attrs, new_attrs))
        elif _cat_sig(old)[2] != _cat_sig(cat)[2]:
            changes.append("属性模板变化")
        if not changes:
            changes.append("属性内容变化")
        updated.append({"code": code, "name": cat.get("name", ""), "changes": changes})
    removed = [{"code": code, "name": _s(cat.get("name"))}
               for code, cat in old_map.items() if code not in new_map]
    old_attr_total = sum(len(it.get("attrs") or []) for it in old_map.values())
    new_attr_total = sum(len(it.get("attrs") or []) for it in new_map.values())
    return {
        "added": len(added), "updated": len(updated), "unchanged": unchanged,
        "removed": len(removed),
        "oldCategories": len(old_map), "oldAttrs": old_attr_total,
        "newCategories": len(new_map), "newAttrs": new_attr_total,
        "attrCountDelta": new_attr_total - old_attr_total,
        "addedSamples": added[:MAX_SAMPLES],
        "updatedSamples": updated[:MAX_SAMPLES],
        "removedSamples": removed[:MAX_SAMPLES],
    }


def build_impact(new_categories, old_items, products):
    """统计当前商品挂载到被删除/变更类目的数量。"""
    new_map = {c["categoryCode"]: c for c in new_categories}
    old_map = {}
    for it in old_items or []:
        if isinstance(it, dict):
            code = _s(it.get("categoryCode") or it.get("ontologyId"))
            if code and code not in old_map:
                old_map[code] = it
    removed = {c for c in old_map if c not in new_map}
    changed = set()
    for code in old_map:
        if code in new_map and _cat_sig(old_map[code]) != _cat_sig(new_map[code]):
            changed.add(code)
    total, bound, to_removed, to_changed = 0, 0, 0, 0
    for p in products or []:
        if not isinstance(p, dict):
            continue
        total += 1
        code = _s(p.get("categoryCode") or p.get("category_code"))
        if not code:
            continue
        bound += 1
        if code in removed:
            to_removed += 1
        elif code in changed:
            to_changed += 1
    return {
        "productsTotal": total, "boundProducts": bound,
        "boundToRemoved": to_removed, "boundToChanged": to_changed,
    }


def merge_old_extras(new_categories, old_items):
    """保留旧本体同编码的 synonyms/terms/exclusions/disjointWith，避免丢失历史检索词。"""
    old_map = {}
    for it in old_items or []:
        if isinstance(it, dict):
            code = _s(it.get("categoryCode") or it.get("ontologyId"))
            if code and code not in old_map:
                old_map[code] = it
    for cat in new_categories:
        old = old_map.get(cat.get("categoryCode"))
        if not old:
            continue
        for field in ("synonyms", "exclusions", "disjointWith"):
            if old.get(field):
                cat[field] = list(old.get(field) or [])
        if old.get("terms"):
            cat["terms"] = list(dict.fromkeys(list(old.get("terms") or []) + list(cat.get("terms") or [])))
        if old.get("ontologyId") and not cat.get("ontologyId"):
            cat["ontologyId"] = old.get("ontologyId")
    return new_categories


def dump_payload(cat):
    return json.dumps(cat, ensure_ascii=False, separators=(",", ":"))