# -*- coding: utf-8 -*-
"""商品库数据读取、检索、分页与详情查询。

运行态数据只留在服务器 data/products.json，不进仓库；文件不存在时回退读取
仓库内的 data/products.example.json，保证代码同步后页面立即有示例数据。
全部为纯函数，便于在不启动服务的情况下自测。
"""

import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
LIVE_FILE = DATA / "products.json"
EXAMPLE_FILE = DATA / "products.example.json"

PAGE_SIZES = (5, 8, 10, 20, 50)


def load():
    """读取商品列表，优先运行态文件，缺失时回退示例模板。"""
    for fp in (LIVE_FILE, EXAMPLE_FILE):
        if fp.exists():
            try:
                doc = json.loads(fp.read_text(encoding="utf-8"))
                items = doc.get("items", []) if isinstance(doc, dict) else doc
                if isinstance(items, list):
                    return [_normalize(x) for x in items]
            except (OSError, ValueError):
                continue
    return []


def _normalize(raw):
    """补齐字段，保证前端拿到稳定结构，动态属性只保留名称与取值。"""
    attrs = raw.get("attrs", []) if isinstance(raw, dict) else []
    clean = []
    for a in attrs if isinstance(attrs, list) else []:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name", "")).strip()
        value = str(a.get("value", "")).strip()
        if name:
            clean.append({"name": name, "value": value})
    return {
        "id": str(raw.get("id", "")).strip(),
        "name": str(raw.get("name", "")).strip(),
        "brand": str(raw.get("brand", "")).strip(),
        "category": str(raw.get("category", "")).strip(),
        "title": str(raw.get("title", "")).strip(),
        "image": str(raw.get("image", "")).strip(),
        "attrs": clean,
    }


def search(items, q=""):
    """按商品品名、品牌、类目做关键词匹配，不区分大小写。"""
    kw = str(q or "").strip().lower()
    if not kw:
        return list(items)
    return [it for it in items
            if kw in (" ".join([it["name"], it["brand"], it["category"]])).lower()]


def _to_int(value, default):
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def paginate(items, page=1, size=20, q=""):
    """返回列表页数据，size 限定在分页档位，页码越界收敛到末页。"""
    size = _to_int(size, 20)
    if size not in PAGE_SIZES:
        size = 20
    filtered = search(items, q)
    total = len(filtered)
    pages = max(1, (total + size - 1) // size)
    page = _to_int(page, 1)
    page = max(1, min(page, pages))
    start = (page - 1) * size
    rows = []
    for it in filtered[start:start + size]:
        row = {k: it[k] for k in ("id", "name", "brand", "category", "title", "image")}
        row["attrCount"] = len(it["attrs"])
        rows.append(row)
    return {"items": rows, "total": total, "page": page, "size": size, "pages": pages}


def detail(items, product_id=""):
    """按商品编码返回完整商品，含动态属性；不存在返回 None。"""
    pid = str(product_id or "").strip()
    for it in items:
        if it["id"] == pid:
            return it
    return None


def payload(page=1, size=20, q=""):
    """首页列表接口数据。"""
    return paginate(load(), page=page, size=size, q=q)


def detail_payload(product_id=""):
    """详情接口数据，找不到时 found 为 false。"""
    item = detail(load(), product_id)
    return {"found": item is not None, "item": item}


def _self_test():
    items = load()
    assert items, "示例数据不得为空"
    first = items[0]
    for key in ("id", "name", "brand", "category", "title", "image", "attrs"):
        assert key in first, "缺少字段: " + key
    assert len({it["id"] for it in items}) == len(items), "商品编码重复"
    assert len({tuple(a["name"] for a in it["attrs"]) for it in items}) > 1, "动态属性应随类目变化"

    hits = search(items, first["brand"])
    assert hits and all(first["brand"].lower() in
                        (" ".join([x["name"], x["brand"], x["category"]])).lower() for x in hits)
    assert search(items, "") == items

    p = paginate(items, page=1, size=5)
    assert p["page"] == 1 and p["size"] == 5 and len(p["items"]) <= 5
    assert p["items"] and "attrs" not in p["items"][0] and "attrCount" in p["items"][0]
    assert paginate(items, page=0, size=8)["page"] == 1
    assert paginate(items, page=999, size=10)["page"] == paginate(items, size=10)["pages"]
    assert paginate(items, size=7)["size"] == 20, "非档位尺寸回退 20"

    d = detail(items, first["id"])
    assert d and d["id"] == first["id"] and "attrs" in d
    assert detail(items, "NOT-EXIST") is None
    assert detail_payload("NOT-EXIST")["found"] is False


if __name__ == "__main__":
    _self_test()
    print("商品数据模块（python 自测通过）")
    items = load()
    print("商品总数:", len(items))
    p = payload(page=1, size=5)
    print("首页 %d/%d，本页 %d 条" % (p["page"], p["pages"], len(p["items"])))
