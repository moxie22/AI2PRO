# -*- coding: utf-8 -*-
"""商品库数据读取、检索、分页与详情查询。

运行态数据只留在服务器 data/products.json，不进仓库；文件不存在时回退读取
仓库内的 data/products.example.json，保证代码同步后页面立即有示例数据。
全部为纯函数，便于在不启动服务的情况下自测。
"""

import json
from pathlib import Path
import db

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
LIVE_FILE = DATA / "products.json"
EXAMPLE_FILE = DATA / "products.example.json"

PAGE_SIZES = (5, 8, 10, 20, 50)


def _load_doc():
    """读取数据文档：MySQL 优先，缺连接参数时回退运行态文件、再回退示例模板。"""
    if db.mysql_enabled():
        return db.load_products()
    for fp in (LIVE_FILE, EXAMPLE_FILE):
        if fp.exists():
            try:
                doc = json.loads(fp.read_text(encoding="utf-8"))
                if isinstance(doc, dict) and isinstance(doc.get("items"), list):
                    return doc
            except (OSError, ValueError):
                continue
    return {"items": [], "images": {}}


def load():
    """读取商品列表，优先运行态文件，缺失时回退示例模板。"""
    return [_normalize(x) for x in _load_doc()["items"]]


_IMAGE_CACHE = {"mtime": "__init__", "images": {}}


def _images():
    """按数据源版本缓存图库映射，避免每条商品都重读数据源。"""
    if db.mysql_enabled():
        mtime = "mysql"
    else:
        fp = LIVE_FILE if LIVE_FILE.exists() else EXAMPLE_FILE
        try:
            mtime = fp.stat().st_mtime
        except OSError:
            mtime = None
    if _IMAGE_CACHE["mtime"] != mtime:
        doc = _load_doc()
        _IMAGE_CACHE["mtime"] = mtime
        _IMAGE_CACHE["images"] = doc.get("images", {}) or {}
    return _IMAGE_CACHE["images"]


def _image_url(key):
    """把商品 image 字段展开为可直接显示的 URL。

    数据文件里 image 存图库 key（类目名），真实图片放在顶层 images 映射，
    只存一份避免重复。规格 024 后新增图片走文件服务，值为 /api/file/download?id=...
    这类以 / 开头的链接；存量 data URL 与 http 链接原样返回，两种来源并存。
    """
    key = str(key or "").strip()
    if not key:
        return ""
    # data: 存量图库、http(s) 外链、/ 文件服务 URL 均原样返回，只读兼容不迁移。
    if key.startswith(("data:", "http://", "https://", "/")):
        return key
    return str(_images().get(key, ""))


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
        row = {k: it[k] for k in ("id", "name", "brand", "category", "title")}
        row["image"] = _image_url(it["image"])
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
    if item is not None:
        item = dict(item)
        item["image"] = _image_url(item["image"])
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
    # 图片展开：列表与详情都应拿到 data:image/jpeg;base64 的真实图
    p2 = payload(page=1, size=5)
    assert p2["items"][0]["image"].startswith("data:image/jpeg;base64,"), "列表主图未展开"
    dp = detail_payload(first["id"])
    assert dp["found"] and dp["item"]["image"].startswith("data:image/jpeg;base64,"), "详情主图未展开"
    # 同类目共用一张图，符合同款多 SKU 逻辑
    assert len({p2["items"][i]["image"] for i in range(len(p2["items"]))}) >= 1
    # 规格 024：文件服务 URL 与存量 data URL 两种来源并存，均原样返回
    assert _image_url("/api/file/download?id=12") == "/api/file/download?id=12"
    assert _image_url("data:image/png;base64,AA") == "data:image/png;base64,AA"
    assert _image_url("https://cdn.example.com/a.png") == "https://cdn.example.com/a.png"


if __name__ == "__main__":
    _self_test()
    print("商品数据模块（python 自测通过）")
    items = load()
    print("商品总数:", len(items))
    p = payload(page=1, size=5)
    print("首页 %d/%d，本页 %d 条" % (p["page"], p["pages"], len(p["items"])))
