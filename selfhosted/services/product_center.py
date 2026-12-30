# -*- coding: utf-8 -*-
"""商品中台核心模块（重做版）。

职责：
  - 商品存储：运行态 data/products.json，缺失时回退 data/products.example.json
  - 列表 / 详情 / 检索
  - Excel 标准模板生成与导入（xlsx）
  - 商品治理：本体类目推荐、属性按本体标准提取（规则为主 + 大模型兜底）、类目重挂与属性回填
  - 对外只读检索（供编排工具与外部 API 调用）

只用 Python 标准库 + openpyxl；不依赖 HTTP 层，便于命令行自测。
"""
import base64
import copy
import io
import json
import os
import re
import ssl
import time
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

try:
    import certifi
except Exception:  # pragma: no cover
    certifi = None

import calc_cache
import ontology_tool


def _ssl_context():
    """使用 certifi 根证书，避免 Windows 容器内 Python 不信任系统证书导致模型调用 SSL 失败。"""
    if certifi is not None:
        return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()


# 《[261211]商品标准化项目制度方案(内审v0.1)》第二章 1.2.7.3/1.2.7.5 属性值规范化
ATTR_VALUE_SYNONYMS = {
    "颜色": {"大红": "红色", "中国红": "红色"},
    "尺码": {"FREE SIZE": "均码", "F码": "均码"},
    "产地": {"中国广东": "广东", "广东省广州市": "广东"},
    "材质": {"纯棉": "棉100%", "全棉": "棉100%", "100%棉": "棉100%"},
    "适用人群": {"男女老少都能用": "成人通用"},
}
UNIT_ALIASES = (
    ("千克", "kg"), ("公斤", "kg"), ("毫升", "ml"), ("厘米", "cm"), ("毫米", "mm"),
    ("千瓦", "kW"), ("分钟", "min"), ("小时", "h"), ("克", "g"), ("米", "m"),
    ("升", "L"), ("瓦", "W"), ("秒", "s"),
)


def standardize_attr_value(spec, value):
    """第二章属性填写规范：同义词归一、单位统一、去模糊词、多值顿号分隔。"""
    spec = spec if isinstance(spec, dict) else {}
    name = str(spec.get("name") or "").strip()
    val = str(value or "").strip()
    if not val:
        return ""
    # 1) 典型不规范写法 → 标准写法（1.2.7.5）
    for k, std in (ATTR_VALUE_SYNONYMS.get(name) or {}).items():
        if val.lower() == k.lower():
            val = std
            break
    # 2) 去掉数值前后模糊词（1.2.7.3 禁止“左右/大概/约”）
    val = re.sub(r"^(大约|大概|约)\s*", "", val)
    val = re.sub(r"\s*(左右|上下|大约|大概|约)$", "", val).strip()
    # 3) 数值 + 中文单位 → 平台单位池常用英文符号（1.2.7.8）
    def _unit_sub(m):
        num, unit = m.group(1), m.group(2)
        for alias, std in UNIT_ALIASES:
            if unit == alias:
                unit = std
                break
        return num + unit
    if re.match(r"^\d+(?:\.\d+)?\s*[\u4e00-\u9fa5a-zA-Z%]+$", val):
        val = re.sub(r"^(\d+(?:\.\d+)?)\s*([\u4e00-\u9fa5a-zA-Z%]+)$", _unit_sub, val)
    # 多值统一顿号
    atype = str(spec.get("type") or "").lower()
    if "multi" in atype or "多选" in atype:
        parts = [p.strip() for p in re.split(r"[,，;；]+", val) if p.strip()]
        val = "、".join(parts)
    # 归一后仍带模糊词则拒收，不使用猜测值硬填
    if re.search(r"(左右|大概|大约)", val) or re.match(r"^(约|大约|大概)", val):
        return ""
    return val

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
LIVE_FILE = DATA / "products.json"
EXAMPLE_FILE = DATA / "products.example.json"

PAGE_SIZES = (5, 8, 10, 20, 50)
MAX_IMPORT_ROWS = 5000
MAX_GOVERNANCE_BATCH = 50

EXCEL_HEADERS = ["商品编码", "商品名称", "品牌", "类目", "标题", "商品图片", "属性"]

# 表头别名，兼容人工改过的列名
_HEADER_ALIASES = {
    "id": ("商品编码", "商品id", "商品ID", "id", "sku", "SKU"),
    "name": ("商品名称", "商品品名", "名称", "品名", "name"),
    "brand": ("品牌", "brand"),
    "category": ("类目", "原类目", "类目名称", "category"),
    "title": ("标题", "商品标题", "title"),
    "image": ("图片链接", "主图", "图片", "image"),
    "attrs": ("属性", "动态属性", "attrs"),
}


# ---------- 基础读写 ----------

def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _read_json(path, default):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _load_doc():
    """读取商品文档：MySQL 开启时读 MySQL；未开启时仅回退示例文件供本地演示读取。"""
    try:
        import db
        if db.mysql_enabled():
            res = db.load_products()
            items = list(res.get("items") or [])
            return {"count": len(items), "items": items, "images": res.get("images") or {}}
    except Exception:
        # 需要真实数据的接口由调用方统一返回 503；模板等不依赖商品数据的路径仍可用
        raise
    for fp in (LIVE_FILE, EXAMPLE_FILE):
        doc = _read_json(fp, None)
        if isinstance(doc, dict) and isinstance(doc.get("items"), list):
            return doc
    return {"count": 0, "items": [], "images": {}}


def _save_doc(doc):
    """整份写回商品文档：MySQL 开启时同步写 MySQL，不再写入运行态 JSON。"""
    doc = dict(doc)
    if not isinstance(doc.get("images"), dict):
        doc["images"] = {}
    doc["items"] = list(doc.get("items") or [])
    doc["count"] = len(doc["items"])
    try:
        import db
        if db.mysql_enabled():
            db.save_products_doc(doc)
            return
    except Exception:
        raise
    raise RuntimeError("MySQL 不可用，商品数据必须保存到 MySQL")


def _clean_attrs(attrs):
    out = []
    if not isinstance(attrs, list):
        return out
    for a in attrs:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name", "")).strip()
        value = str(a.get("value", "")).strip()
        if not name:
            continue
        item = {"name": name, "value": value}
        src = str(a.get("source", "")).strip()
        if src:
            item["source"] = src
        out.append(item)
    return out


def _normalize(raw):
    raw = raw if isinstance(raw, dict) else {}
    return {
        "id": str(raw.get("id", "")).strip(),
        "name": str(raw.get("name", "")).strip(),
        "brand": str(raw.get("brand", "")).strip(),
        "category": str(raw.get("category", "")).strip(),
        "title": str(raw.get("title", "")).strip(),
        "image": str(raw.get("image", "")).strip(),
        "attrs": _clean_attrs(raw.get("attrs", [])),
        "categoryCode": str(raw.get("categoryCode", "")).strip(),
        "categoryName": str(raw.get("categoryName", "")).strip(),
        "categoryPath": str(raw.get("categoryPath", "")).strip(),
        "updatedAt": str(raw.get("updatedAt", "")).strip(),
        "createdAt": str(raw.get("createdAt", "")).strip(),
        "stdTitle": str(raw.get("stdTitle", "")).strip(),
        "titleStatus": str(raw.get("titleStatus", "")).strip(),
        "titleVersion": _to_int(raw.get("titleVersion"), 0),
        "systemSpu": str(raw.get("systemSpu", "")).strip(),
        "sourceProductId": str(raw.get("sourceProductId", "")).strip(),
        "source": str(raw.get("source", "")).strip(),
        "supplier": str(raw.get("supplier", "")).strip(),
        "supplierSku": str(raw.get("supplierSku", "")).strip(),
        "upstreamSpu": str(raw.get("upstreamSpu", "")).strip(),
        "upstreamSku": str(raw.get("upstreamSku", "")).strip(),
    }


def _image_url(key, images):
    key = str(key or "").strip()
    if not key:
        return ""
    if key.startswith(("data:", "http://", "https://", "/")):
        return key
    return str((images or {}).get(key, ""))


def _to_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ---------- 本体数据 ----------

def ontology_items():
    try:
        return ontology_tool.load() or []
    except Exception:
        return []


def _normalized_products(doc=None):
    hit = calc_cache.get("pc:normalized_products_v1")
    if hit is not None:
        return hit
    if doc is None:
        doc = _load_doc()
    items = [_normalize(x) for x in doc.get("items", [])]
    calc_cache.set("pc:normalized_products_v1", items)
    return items


def _ontology_by_code():
    hit = calc_cache.get("pc:ontology_by_code_v1")
    if hit is not None:
        return hit
    out = {}
    for it in ontology_items():
        code = str(it.get("categoryCode", "")).strip()
        if code:
            out[code] = it
    calc_cache.set("pc:ontology_by_code_v1", out)
    return out


def _ontology_public(it):
    if not it:
        return None
    return {
        "ontologyId": str(it.get("ontologyId", "")),
        "name": str(it.get("name", "")),
        "categoryCode": str(it.get("categoryCode", "")),
        "categoryPath": str(it.get("categoryPath", "")),
        "synonyms": list(it.get("synonyms") or []),
        "attrs": list(it.get("attrs") or []),
    }


def _category_options():
    hit = calc_cache.get("pc:category_options")
    if hit is not None:
        return hit
    out = []
    for it in ontology_items():
        fields = [str(it.get("name", "")), str(it.get("categoryCode", "")),
                  str(it.get("categoryPath", ""))]
        fields += [str(x) for x in (list(it.get("synonyms") or []) + list(it.get("terms") or []))]
        out.append({"fields": fields, "item": {
            "ontologyId": str(it.get("ontologyId", "")),
            "name": str(it.get("name", "")),
            "categoryCode": str(it.get("categoryCode", "")),
            "categoryPath": str(it.get("categoryPath", "")),
            "attrsCount": len(it.get("attrs") or []),
        }})
    calc_cache.set("pc:category_options", out)
    return out


def categories(q="", limit=100):
    """给前端类目选择器用的本体类目列表。"""
    kw = str(q or "").strip().lower()
    lim = max(1, min(500, _to_int(limit, 100)))
    out = []
    for entry in _category_options():
        if kw and not any(kw in f.lower() for f in entry["fields"]):
            continue
        out.append(entry["item"])
        if len(out) >= lim:
            break
    return {"total": len(out), "items": out}


# ---------- 列表 / 详情 ----------

def _missing_required(product, onto):
    """已挂类目下，必填属性中尚未有值的属性名列表。"""
    if not onto:
        return []
    have = {str(a.get("name", "")).strip() for a in product.get("attrs", []) if str(a.get("value", "")).strip()}
    miss = []
    for spec in onto.get("attrs") or []:
        if not isinstance(spec, dict):
            continue
        name = str(spec.get("name", "")).strip()
        if name and spec.get("required") and name not in have:
            miss.append(name)
    return miss


def _gov_status(item, onto_map):
    code = item.get("categoryCode", "")
    if not code:
        return "unbound"
    onto = onto_map.get(code)
    if onto and _missing_required(item, onto):
        return "partial"
    return "done"


def list_products(page=1, size=20, q="", bound="all", status="all", allowed_ids=None):
    """商品列表：支持关键词、是否挂类目、治理状态筛选（含 ungoverned 待治理）。"""
    doc = _load_doc()
    images = doc.get("images") or {}
    items = list(_normalized_products(doc))
    kw = str(q or "").strip().lower()
    if kw:
        def match(it):
            hay = " ".join([it["id"], it["name"], it["brand"], it["category"],
                            it["categoryName"], it["categoryPath"], it["title"]])
            hay += " " + " ".join("%s %s" % (a["name"], a["value"]) for a in it["attrs"])
            return kw in hay.lower()
        items = [it for it in items if match(it)]

    if bound == "bound":
        items = [it for it in items if it["categoryCode"]]
    elif bound == "unbound":
        items = [it for it in items if not it["categoryCode"]]

    onto_map = _ontology_by_code()
    if status == "ungoverned":
        items = [it for it in items if _gov_status(it, onto_map) != "done"]
    elif status != "all":
        items = [it for it in items if _gov_status(it, onto_map) == status]

    if allowed_ids is not None:
        allowed = set(str(x) for x in allowed_ids)
        items = [it for it in items if it["id"] in allowed]

    size = _to_int(size, 20)
    if size not in PAGE_SIZES:
        size = 20
    total = len(items)
    pages = max(1, (total + size - 1) // size)
    page = max(1, min(_to_int(page, 1), pages))
    start = (page - 1) * size
    rows = []
    for it in items[start:start + size]:
        onto = onto_map.get(it["categoryCode"]) if it["categoryCode"] else None
        required_count = sum(
            1 for a in ((onto or {}).get("attrs") or [])
            if isinstance(a, dict) and a.get("required")
        )
        row = {
            "id": it["id"], "name": it["name"], "brand": it["brand"],
            "category": it["category"], "title": it["title"],
            "image": _image_url(it["image"], images),
            "attrCount": len(it["attrs"]),
            "filledAttrCount": sum(1 for a in it["attrs"] if str(a.get("value", "")).strip()),
            "attrs": it["attrs"],
            "categoryCode": it["categoryCode"],
            "categoryName": it["categoryName"],
            "categoryPath": it["categoryPath"],
            "stdTitle": it["stdTitle"],
            "titleStatus": it["titleStatus"],
            "updatedAt": it["updatedAt"],
        }
        if onto_map:
            row["missingRequired"] = _missing_required(it, onto_map.get(it["categoryCode"]))
            row["govStatus"] = _gov_status(it, onto_map)
            row["requiredCount"] = required_count
        rows.append(row)
    return {"items": rows, "total": total, "page": page, "size": size, "pages": pages}


def governance_stats(q=""):
    """商品治理概览：按关键词范围统计待挂类目、待补属性、已治理数量。"""
    ck = "pc:governance_stats:" + str(q or "").strip().lower()
    hit = calc_cache.get(ck)
    if hit is not None:
        return hit
    doc = _load_doc()
    items = list(_normalized_products(doc))
    kw = str(q or "").strip().lower()
    if kw:
        def match(it):
            hay = " ".join([it["id"], it["name"], it["brand"], it["category"],
                            it["categoryName"], it["categoryPath"], it["title"]]).lower()
            return kw in hay
        items = [it for it in items if match(it)]
    onto_map = _ontology_by_code()
    counts = {"unbound": 0, "partial": 0, "done": 0}
    for it in items:
        counts[_gov_status(it, onto_map)] += 1
    out = {"total": len(items), **counts}
    calc_cache.set(ck, out)
    return out


def detail_payload(product_id=""):
    pid = str(product_id or "").strip()
    doc = _load_doc()
    images = doc.get("images") or {}
    for raw in doc.get("items", []):
        it = _normalize(raw)
        if it["id"] == pid:
            it["image"] = _image_url(it["image"], images)
            onto = _ontology_by_code().get(it["categoryCode"]) if it["categoryCode"] else None
            it["ontology"] = _ontology_public(onto)
            it["missingRequired"] = _missing_required(it, onto) if onto else []
            return {"found": True, "item": it}
    return {"found": False, "item": None}


# ---------- Excel 模板与导入 ----------

def _load_xlsx():
    try:
        import openpyxl
        return openpyxl
    except Exception:
        return None


def build_template_xlsx():
    """生成标准导入模板：固定商品列 + 示例属性列，第二张表填写说明。"""
    ox = _load_xlsx()
    if ox is None:
        raise RuntimeError("缺少 openpyxl，请先执行 pip install -r requirements.txt")
    from product_import import TEMPLATE_VERSION, BASE_HEADERS, SOURCE_HEADERS
    wb = ox.Workbook()
    ws = wb.active
    ws.title = "商品导入"
    template_headers = list(BASE_HEADERS) + list(SOURCE_HEADERS) + ["型号", "材质", "颜色"]
    ws.append(template_headers)
    widths = ([16, 24, 16, 18, 42, 34] + [14, 24, 14, 22, 24, 14, 16] + [16, 16, 16])
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[ox.utils.get_column_letter(i)].width = w
    ws.freeze_panes = "A2"

    ws2 = wb.create_sheet("填写说明")
    notes = [
        ["填写说明", "请使用第 1 张表“商品导入”填写，固定列名称不要修改或删除。"],
        ["属性填写", "商品有哪些属性，就在来源保留列后面新增对应的列：列名填属性名称，本行商品对应的属性值填在单元格里。模板里的“型号、材质、颜色”是示例属性列，可修改列名或增删；没有的属性留空即可。"],
        ["文件要求", "仅支持 Excel 文件（.xlsx），单个文件不超过 10MB，最多 5000 条商品。"],
        ["固定列", "商品编码、商品名称、品牌、类目、标题、商品图片。"],
        ["来源字段", "系统SPU、商品ID、商品来源、供应商、供应商SKU、上游SPU、上游SKU 为选填字段。"],
        ["商品编码", "必填，不能重复。"],
        ["商品名称", "新增商品时必填。"],
        ["品牌", "选填。"],
        ["类目", "选填，填写原始类目。"],
        ["标题", "选填。"],
        ["商品图片", "选填。"],
        ["空行", "空行会自动跳过。"],
        ["模板版本", TEMPLATE_VERSION],
    ]
    for row in notes:
        ws2.append(row)
    ws2.column_dimensions["A"].width = 18
    ws2.column_dimensions["B"].width = 90
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cell_text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _parse_attr_cell(text):
    """解析属性列（兼容分号、换行、逗号、顿号、竖线和空格分隔）。"""
    s = str(text or "").strip()
    if not s:
        return []
    tokens = re.split(r"([;；\r\n,，、|]+)", s)
    pieces = []
    buf = ""
    pending = ""
    for i, tok in enumerate(tokens):
        if i % 2 == 1:
            pending = tok
            continue
        piece = tok.strip()
        if not piece:
            pending = ""
            continue
        if not buf:
            buf = piece
        elif re.search(r"[:：=]", piece):
            pieces.append(buf)
            buf = piece
        else:
            buf += (pending.replace("\r", "").replace("\n", " ") if pending else " ") + piece
        pending = ""
    if buf:
        pieces.append(buf)
    attrs = []
    for seg in pieces:
        for part in re.split(r"(?<=\S)\s+(?=[^\s:：=]{1,40}\s*[:：=])", seg):
            part = part.strip()
            if not part:
                continue
            m = re.match(r"^(.+?)\s*[:：=]\s*(.*)$", part)
            if not m:
                continue
            name = m.group(1).strip()
            value = m.group(2).strip()
            if name:
                attrs.append({"name": name, "value": value, "source": "import"})
    return attrs


def _map_headers(header_row):
    """把表头行映射成字段名→列下标；识别不到商品编码列时返回 None。"""
    mapping = {}
    for idx, cell in enumerate(header_row):
        h = _cell_text(cell)
        if not h:
            continue
        low = h.lower()
        for field, aliases in _HEADER_ALIASES.items():
            if field in mapping:
                continue
            if any(low == a.lower() for a in aliases):
                mapping[field] = idx
                break
    if "id" not in mapping:
        return None
    return mapping


def import_excel(content_base64, filename="", mode="upsert"):
    """导入 xlsx：按商品编码 upsert。

    content_base64 支持纯 base64 或 data:xxx;base64,xxx。返回导入统计与逐行错误。
    """
    ox = _load_xlsx()
    if ox is None:
        return {"ok": False, "error": "缺少 openpyxl，请先执行 pip install -r requirements.txt"}
    raw = str(content_base64 or "").strip()
    if "," in raw and raw.lower().startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        blob = base64.b64decode(raw, validate=False)
    except Exception:
        return {"ok": False, "error": "文件内容不是有效的 base64"}
    try:
        wb = ox.load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
    except Exception as e:
        return {"ok": False, "error": "Excel 解析失败：" + str(e)[:120]}
    ws = wb[wb.sheetnames[0]] if wb.sheetnames else None
    if ws is None:
        return {"ok": False, "error": "Excel 没有工作表"}
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return {"ok": False, "error": "Excel 是空的"}
    mapping = _map_headers(rows[0])
    if not mapping:
        try:
            wb.close()
        except Exception:
            pass
        return {"ok": False, "error": "表头无法识别：至少需要“商品编码”列，建议直接下载模板填写"}

    doc = _load_doc()
    images = doc.get("images")
    if not isinstance(images, dict):
        images = {}
    items = list(doc.get("items") or [])
    index = {}
    for i, raw_item in enumerate(items):
        pid = str((raw_item or {}).get("id", "")).strip()
        if pid:
            index[pid] = i

    created = updated = failed = 0
    errors = []
    seen_in_file = set()
    data_rows = rows[1:1 + MAX_IMPORT_ROWS + 1]
    for offset, row in enumerate(data_rows, start=2):
        if row is None or all(_cell_text(c) == "" for c in row):
            continue
        def get(field):
            idx = mapping.get(field)
            if idx is None or idx >= len(row):
                return ""
            return _cell_text(row[idx])
        pid = get("id")
        if not pid:
            failed += 1
            errors.append({"row": offset, "msg": "商品编码为空"})
            continue
        if pid in seen_in_file:
            failed += 1
            errors.append({"row": offset, "msg": "商品编码在文件内重复：" + pid})
            continue
        seen_in_file.add(pid)
        attrs_cell = get("attrs")
        attrs = _parse_attr_cell(attrs_cell) if attrs_cell else None
        image_val = get("image")
        now = _now()
        if pid in index:
            old_raw = items[index[pid]]
            old = _normalize(old_raw)
            new_raw = dict(old_raw) if isinstance(old_raw, dict) else {}
            for field in ("name", "brand", "category", "title"):
                val = get(field)
                if val != "":
                    new_raw[field] = val
            if image_val != "":
                new_raw["image"] = image_val
            if attrs is not None:
                new_raw["attrs"] = attrs
            new_raw["updatedAt"] = now
            items[index[pid]] = new_raw
            updated += 1
        else:
            item = {
                "id": pid,
                "name": get("name"),
                "brand": get("brand"),
                "category": get("category"),
                "title": get("title"),
                "image": image_val,
                "attrs": attrs or [],
                "categoryCode": "", "categoryName": "", "categoryPath": "",
                "updatedAt": now,
            }
            index[pid] = len(items)
            items.append(item)
            created += 1

    if created or updated:
        doc = dict(doc)
        doc["items"] = items
        doc["images"] = images
        _save_doc(doc)
    if len(rows) - 1 > MAX_IMPORT_ROWS:
        errors.append({"row": 0, "msg": "超过单次导入上限 %d 行，仅导入前 %d 行" % (MAX_IMPORT_ROWS, MAX_IMPORT_ROWS)})
    try:
        wb.close()
    except Exception:
        pass
    return {
        "ok": True,
        "filename": filename,
        "total": len(seen_in_file) + failed,
        "created": created,
        "updated": updated,
        "failed": failed,
        "errors": errors[:50],
    }


# ---------- 治理：类目推荐 ----------

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]", re.I)
_ZH_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")


def _tokens(text):
    s = (text or "").lower()
    toks = set(_TOKEN_RE.findall(s))
    for run in _ZH_RUN_RE.findall(s):
        for i in range(len(run) - 1):
            toks.add(run[i:i + 2])
    return toks


_PREPARED_ONTO = {}


def _prepared_ontologies(onto_items):
    """预计算本体评分词元与倒排索引，避免每个商品对全量本体重复分词和比对。"""
    key = id(onto_items)
    cached = _PREPARED_ONTO.get(key)
    if cached is not None and cached[0] is onto_items:
        return cached[1]
    prepared = []
    inverted = {}
    fallback = set()
    for idx, it in enumerate(onto_items):
        name = str(it.get("name", "")).strip()
        terms = [name] + [str(x).strip() for x in (it.get("synonyms") or [])]
        terms += [str(x).strip() for x in (it.get("terms") or [])]
        terms = [t for t in dict.fromkeys(terms) if len(t) >= 2]
        body = _tokens(" ".join(terms + [str(it.get("categoryPath", ""))]))
        prepared.append((name, terms, body))
        # 仅由单字词元构成的品类词无法通过长度≥2 的词元召回，放入兜底候选
        for term in terms:
            tt = _tokens(term.lower())
            if tt and all(len(x) < 2 for x in tt):
                fallback.add(idx)
                break
        for tok in _tokens(" ".join(terms)) | body:
            if len(tok) < 2:
                continue
            bucket = inverted.get(tok)
            if bucket is None:
                inverted[tok] = {idx}
            else:
                bucket.add(idx)
    _PREPARED_ONTO.clear()
    _PREPARED_ONTO[key] = (onto_items, (prepared, inverted, fallback))
    return prepared, inverted, fallback


def _score_category(text, text_tokens, onto, prepared=None):
    if prepared is None:
        name = str(onto.get("name", "")).strip()
        terms = [name] + [str(x).strip() for x in (onto.get("synonyms") or [])]
        terms += [str(x).strip() for x in (onto.get("terms") or [])]
        terms = [t for t in dict.fromkeys(terms) if len(t) >= 2]
        body = _tokens(" ".join(terms + [str(onto.get("categoryPath", ""))]))
    else:
        name, terms, body = prepared
    hits = []
    score = 0.0
    for term in terms:
        if term.lower() in text:
            weight = 3.0 if term == name else 2.2
            score += weight
            hits.append(term)
    if text_tokens and body:
        # 只用长度≥2 的词元计算重叠，避免“品/级”等单字带来的低置信度噪声候选
        overlap = {t for t in (text_tokens & body) if len(t) >= 2}
        if overlap:
            ratio = len(overlap) / float(len(text_tokens))
            score += min(2.0, ratio * 3.0)
    return round(score, 3), hits[:4]


def suggest_categories(product, onto_items=None, top_k=3):
    """按品类名称/同义词/术语与商品名称、原类目、标题匹配，返回候选类目。"""
    onto_items = onto_items if onto_items is not None else ontology_items()
    text = " ".join([product.get("name", ""), product.get("category", ""),
                     product.get("title", ""), product.get("brand", "")]).lower()
    toks = _tokens(text)
    prepared, inverted, fallback = _prepared_ontologies(onto_items)
    cand = set(fallback)
    for tok in toks:
        if len(tok) < 2:
            continue
        idxs = inverted.get(tok)
        if idxs:
            cand.update(idxs)
    ranked = []
    # 按本体原始顺序评分，保证同分候选的稳定排序与全量计算一致
    for idx in range(len(onto_items)):
        if idx not in cand:
            continue
        sc, hits = _score_category(text, toks, onto_items[idx], prepared[idx])
        if sc > 0:
            ranked.append((sc, hits, onto_items[idx]))
    ranked.sort(key=lambda x: -x[0])
    out = []
    for sc, hits, it in ranked[:top_k]:
        reason = ("命中品类词：" + "、".join(hits)) if hits else "类目路径相近"
        out.append({
            "ontologyId": str(it.get("ontologyId", "")),
            "categoryCode": str(it.get("categoryCode", "")),
            "name": str(it.get("name", "")),
            "categoryPath": str(it.get("categoryPath", "")),
            "score": sc,
            "confidence": round(min(1.0, sc / 5.0), 2),
            "reason": reason,
        })
    return out


# ---------- 治理：属性提取 ----------

def _extract_by_rules(product, onto):
    """规则提取：已有属性对齐 / 枚举值命中 / 示例命中 / 单位数值 / 属性名就近取值。"""
    specs = [s for s in (onto.get("attrs") or []) if isinstance(s, dict) and str(s.get("name", "")).strip()]
    existing = {}
    for a in product.get("attrs") or []:
        n = str(a.get("name", "")).strip()
        v = str(a.get("value", "")).strip()
        if n and v:
            existing[n] = v
    text_raw = " ".join([product.get("name", ""), product.get("title", "")]).strip()
    text_low = text_raw.lower()
    results = []
    missing = []
    for spec in specs:
        an = str(spec.get("name", "")).strip()
        atype = str(spec.get("type", "")).strip().lower()
        unit = str(spec.get("unit", "")).strip()
        values = [str(v).strip() for v in (spec.get("values") or []) if str(v).strip()]
        examples = [str(v).strip() for v in (spec.get("examples") or []) if str(v).strip()]
        value = ""
        source = ""
        conf = 0.0
        if an in existing:
            value, source, conf = existing[an], "existing", 1.0
        else:
            # 已有属性名与标准属性名互相包含（例如“内存”对“运行内存”）
            for k, v in existing.items():
                if k != an and (an in k or k in an):
                    value, source, conf = v, "existing", 0.85
                    break
        if not value and values:
            # 枚举命中：优先最长匹配，支持多值
            matched = []
            for v in sorted(values, key=len, reverse=True):
                if v.lower() in text_low and v not in matched:
                    matched.append(v)
            if matched:
                if "multi" in atype:
                    value = "、".join(matched)
                else:
                    value = matched[0]
                source, conf = "rule", 0.9
        if not value and examples:
            for ex in sorted(examples, key=len, reverse=True):
                if ex.lower() in text_low:
                    value, source, conf = ex, "rule", 0.8
                    break
        if not value and unit:
            m = re.search(r"(\d+(?:\.\d+)?)\s*(?:%s)" % re.escape(unit), text_raw, re.I)
            if m:
                value, source, conf = m.group(0).replace(" ", ""), "rule", 0.7
        if not value:
            m = re.search(r"%s\s*[:：=]?\s*([^,，;；/|\s]+)" % re.escape(an), text_raw)
            if m:
                cand = m.group(1).strip()
                if cand and cand != an and len(cand) <= 30:
                    value, source, conf = cand, "rule", 0.6
        if value and source != "existing":
            value = standardize_attr_value(spec, value)
        if value:
            results.append({"name": an, "value": value, "source": source,
                            "confidence": conf, "required": bool(spec.get("required"))})
        else:
            missing.append(an)
    return results, missing


def _call_llm_extract(product, onto, existing_names):
    """大模型兜底：只补规则没提取到的缺失属性，要求返回严格 JSON。"""
    key = os.environ.get("DEEPSEEK_KEY", "").strip()
    if not key:
        return {}, {"used": False, "ok": False, "error": "未配置 DEEPSEEK_KEY"}
    specs = [s for s in (onto.get("attrs") or []) if isinstance(s, dict)]
    wanted = [str(s.get("name", "")).strip() for s in specs
              if str(s.get("name", "")).strip() and str(s.get("name", "")).strip() not in existing_names]
    if not wanted:
        return {}, {"used": False, "ok": True, "error": ""}
    spec_brief = []
    for s in specs:
        name = str(s.get("name", "")).strip()
        if name not in wanted:
            continue
        brief = {"属性名": name, "类型": s.get("type", ""), "单位": s.get("unit", "")}
        if s.get("values"):
            brief["可选值"] = list(s.get("values") or [])[:20]
        if s.get("examples"):
            brief["示例"] = list(s.get("examples") or [])[:10]
        if s.get("note"):
            brief["说明"] = str(s.get("note"))[:80]
        spec_brief.append(brief)
    sys_prompt = (
        "你是商品属性抽取助手。只根据给定的商品名称、标题和已有属性，按本体标准抽取属性值。"
        "只能抽取确有依据的值，不编造；枚举属性必须从可选值中选择。"
        "只输出 JSON 对象，键为属性名，值为抽取值字符串，没有依据的属性不要输出。"
    )
    user_prompt = json.dumps({
        "商品": {"名称": product.get("name", ""), "品牌": product.get("brand", ""),
                "原类目": product.get("category", ""), "标题": product.get("title", ""),
                "已有属性": product.get("attrs", [])},
        "本体品类": onto.get("name", ""),
        "待抽取属性": spec_brief,
    }, ensure_ascii=False)
    payload = {
        "model": "deepseek-chat",
        "messages": [{"role": "system", "content": sys_prompt},
                     {"role": "user", "content": user_prompt}],
        "temperature": 0.1,
        "max_tokens": 600,
        "stream": False,
    }
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30, context=_ssl_context()) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"].get("content") or ""
        m = re.search(r"\{[\s\S]*\}", content)
        obj = json.loads(m.group(0) if m else content)
        if not isinstance(obj, dict):
            raise ValueError("模型返回不是 JSON 对象")
        out = {}
        spec_map = {str(s.get("name", "")).strip(): s for s in specs}
        for k, v in obj.items():
            name = str(k).strip()
            val = str(v).strip() if not isinstance(v, (int, float)) else str(v)
            if name not in wanted or not val:
                continue
            spec = spec_map.get(name) or {}
            val = standardize_attr_value(spec, val)
            if not val:
                continue
            vals = [str(x).strip() for x in (spec.get("values") or [])]
            if vals and val not in vals:
                # 容忍大小写一致但写法不同的枚举值
                hit = next((x for x in vals if x.lower() == val.lower()), None)
                if not hit:
                    continue
                val = hit
            out[name] = val
        return out, {"used": True, "ok": True, "error": "",
                     "elapsed_ms": round((time.time() - started) * 1000)}
    except urllib.error.HTTPError as e:
        return {}, {"used": True, "ok": False, "error": "模型接口 HTTP %s" % e.code}
    except Exception as e:
        return {}, {"used": True, "ok": False, "error": str(e)[:160]}


def extract_for_product(product, onto, use_llm=False):
    """对单个商品按本体品类提取属性，返回 {attrs, missing, llm}。"""
    if not onto:
        return {"attrs": [], "missing": [], "llm": {"used": False, "ok": False, "error": "未选择本体类目"}}
    attrs, missing = _extract_by_rules(product, onto)
    llm_info = {"used": False, "ok": True, "error": ""}
    if use_llm and missing:
        found, info = _call_llm_extract(product, onto, {a["name"] for a in attrs})
        llm_info = info
        spec_map = {str(s.get("name", "")).strip(): s for s in (onto.get("attrs") or []) if isinstance(s, dict)}
        for name, val in found.items():
            spec = spec_map.get(name) or {}
            attrs.append({"name": name, "value": val, "source": "llm",
                          "confidence": 0.75, "required": bool(spec.get("required"))})
            if name in missing:
                missing.remove(name)
    return {"attrs": attrs, "missing": missing, "llm": llm_info}


def _product_detail_for_governance(raw, images):
    it = _normalize(raw)
    it["image"] = _image_url(it["image"], images)
    return it


def governance_preview(ids, use_llm=False):
    """批量生成治理建议：类目候选 + 按候选类目的属性提取预览。"""
    ids = [str(x).strip() for x in (ids or []) if str(x).strip()][:MAX_GOVERNANCE_BATCH]
    doc = _load_doc()
    images = doc.get("images") or {}
    by_id = {}
    for raw in doc.get("items", []):
        pid = str((raw or {}).get("id", "")).strip()
        if pid in ids and pid not in by_id:
            by_id[pid] = raw
    onto_items = ontology_items()
    onto_map = {str(it.get("categoryCode", "")).strip(): it for it in onto_items
                if str(it.get("categoryCode", "")).strip()}
    results = []
    for pid in ids:
        raw = by_id.get(pid)
        if not raw:
            results.append({"id": pid, "found": False})
            continue
        prod = _product_detail_for_governance(raw, images)
        suggestions = suggest_categories(prod, onto_items)
        # 默认选类目：已挂类目优先，其次推荐第一名
        chosen_code = prod["categoryCode"] if prod["categoryCode"] in onto_map else ""
        if not chosen_code and suggestions:
            chosen_code = suggestions[0]["categoryCode"]
        onto = onto_map.get(chosen_code)
        ext = extract_for_product(prod, onto, use_llm=use_llm) if onto else {
            "attrs": [], "missing": [], "llm": {"used": False, "ok": True, "error": ""}}
        results.append({
            "id": pid, "found": True,
            "name": prod["name"], "brand": prod["brand"], "category": prod["category"],
            "title": prod["title"], "image": prod["image"],
            "current": {"categoryCode": prod["categoryCode"], "categoryName": prod["categoryName"],
                        "categoryPath": prod["categoryPath"]},
            "suggestions": suggestions,
            "chosen": _ontology_public(onto),
            "extraction": ext,
            "govStatus": _gov_status(prod, onto_map),
        })
    return {"items": results, "ontologyCount": len(onto_items)}


def governance_extract(product_id, category_code, use_llm=False):
    """指定本体类目后，重新提取单个商品的属性。"""
    pid = str(product_id or "").strip()
    code = str(category_code or "").strip()
    doc = _load_doc()
    images = doc.get("images") or {}
    prod = None
    for raw in doc.get("items", []):
        if str((raw or {}).get("id", "")).strip() == pid:
            prod = _product_detail_for_governance(raw, images)
            break
    if not prod:
        return {"found": False, "error": "商品不存在"}
    onto = _ontology_by_code().get(code)
    if not onto:
        return {"found": False, "error": "本体类目不存在"}
    ext = extract_for_product(prod, onto, use_llm=use_llm)
    return {"found": True, "id": pid, "onto": _ontology_public(onto), "extraction": ext}


def governance_apply(items):
    """确认回填：挂本体类目 + 合并回写属性。items=[{id, categoryCode, attrs:[{name,value,source}]}]"""
    if not isinstance(items, list) or not items:
        return {"ok": False, "error": "没有可回填的内容"}
    doc = _load_doc()
    raw_items = list(doc.get("items") or [])
    index = {}
    for i, raw in enumerate(raw_items):
        pid = str((raw or {}).get("id", "")).strip()
        if pid:
            index[pid] = i
    onto_map = _ontology_by_code()
    updated = 0
    errors = []
    now = _now()
    for entry in items[:MAX_GOVERNANCE_BATCH]:
        if not isinstance(entry, dict):
            continue
        pid = str(entry.get("id", "")).strip()
        if pid not in index:
            errors.append({"id": pid, "msg": "商品不存在"})
            continue
        raw = dict(raw_items[index[pid]] or {})
        current = _normalize(raw)
        code = str(entry.get("categoryCode", "")).strip() or current["categoryCode"]
        if code:
            onto = onto_map.get(code)
            if not onto:
                errors.append({"id": pid, "msg": "本体类目不存在：" + code})
                continue
            raw["categoryCode"] = code
            raw["categoryName"] = str(onto.get("name", ""))
            raw["categoryPath"] = str(onto.get("categoryPath", ""))
        merged = list(current["attrs"])
        pos = {a["name"]: i for i, a in enumerate(merged)}
        for a in _clean_attrs(entry.get("attrs", [])):
            if not a["name"]:
                continue
            if a["name"] in pos:
                if a["value"] != "":
                    merged[pos[a["name"]]] = a
            elif a["value"] != "":
                pos[a["name"]] = len(merged)
                merged.append(a)
        raw["attrs"] = merged
        raw["updatedAt"] = now
        raw_items[index[pid]] = raw
        updated += 1
    if updated:
        doc = dict(doc)
        doc["items"] = raw_items
        _save_doc(doc)
    return {"ok": True, "updated": updated, "errors": errors}


# ---------- 对外只读检索（编排工具调用） ----------

def tool_query(params):
    """编排工具入口：按编码、关键词、类目查商品，返回精简结构化结果。"""
    params = params or {}
    pid = str(params.get("id") or params.get("product_id") or "").strip()
    if pid:
        d = detail_payload(pid)
        if not d.get("found"):
            return {"ok": True, "total": 0, "items": [], "message": "未找到商品：" + pid}
        it = d["item"]
        return {"ok": True, "total": 1, "items": [{
            "id": it["id"], "name": it["name"], "brand": it["brand"],
            "category": it["category"], "categoryName": it["categoryName"],
            "categoryPath": it["categoryPath"], "title": it["title"],
            "attrs": it["attrs"],
        }]}
    q = str(params.get("query") or params.get("q") or "").strip()
    cat = str(params.get("category") or "").strip().lower()
    limit = max(1, min(20, _to_int(params.get("limit"), 5)))
    doc = _load_doc()
    out = []
    total = 0
    for raw in doc.get("items", []):
        it = _normalize(raw)
        hay = " ".join([it["id"], it["name"], it["brand"], it["category"],
                        it["categoryName"], it["categoryPath"], it["title"]]).lower()
        if q and q.lower() not in hay:
            continue
        if cat and cat not in hay:
            continue
        total += 1
        if len(out) < limit:
            out.append({
                "id": it["id"], "name": it["name"], "brand": it["brand"],
                "category": it["category"], "categoryName": it["categoryName"],
                "categoryPath": it["categoryPath"], "title": it["title"],
                "attrs": it["attrs"][:12],
            })
    return {"ok": True, "total": total, "items": out}


if __name__ == "__main__":
    items = _load_doc().get("items", [])
    print("商品总数:", len(items), "| 本体品类数:", len(ontology_items()))
    p = list_products(page=1, size=5)
    print("列表:", p["total"], "条，首页", len(p["items"]), "条")
    tpl = build_template_xlsx()
    print("模板 xlsx 字节数:", len(tpl))