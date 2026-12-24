# -*- coding: utf-8 -*-
"""商品中台对外只读 API（规格 028）。

只暴露稳定的商品读取字段，不包含导入、治理、任务等后台写能力。
所有查询都基于商品中台当前数据；返回值使用统一信封：
    {"code": 0, "message": "success", "data": ...}
"""
import re
import urllib.parse
from datetime import datetime

import product_center

API_VERSION = "v1"


class ApiError(Exception):
    """对外 API 可预期的业务错误，由服务层转换为对应 HTTP 状态码。"""

    def __init__(self, status, message):
        self.status = int(status)
        self.message = str(message)
        super().__init__(self.message)


def meta_payload():
    """返回对外 API 的基本信息与接口清单。"""
    return {
        "service": "商品中台对外只读 API",
        "apiVersion": API_VERSION,
        "readOnly": True,
        "endpoints": [
            {"method": "GET", "path": "/api/products/open/products",
             "description": "分页查询商品，支持关键词、品牌、类目、治理状态与更新时间筛选"},
            {"method": "GET", "path": "/api/products/open/products/detail",
             "description": "按商品编码查询单个商品详情，包含完整属性"},
            {"method": "GET", "path": "/api/products/open/products/batch",
             "description": "按商品编码批量查询商品，最多 100 个"},
        ],
    }


def _first(params, key, default=""):
    value = (params or {}).get(key, default)
    if isinstance(value, (list, tuple)):
        value = value[0] if value else default
    if value is None:
        return str(default).strip()
    return str(value).strip()


def _as_int(value, default):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _as_bool(value, default=False):
    text = str(value if value is not None else "").strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off", ""):
        return default if text == "" else False
    return default


_TIME_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?$"
)


def _parse_time_bound(value, end=False):
    """把日期或日期时间统一成 YYYY-MM-DD HH:MM:SS，空值返回空字符串。"""
    text = str(value or "").strip()
    if not text:
        return ""
    match = _TIME_RE.match(text)
    if not match:
        raise ApiError(400, "时间格式错误，应为 YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS")
    year, month, day = match.group(1), match.group(2), match.group(3)
    hour, minute, second = match.group(4), match.group(5), match.group(6)
    if hour is None:
        if end:
            hour, minute, second = "23", "59", "59"
        else:
            hour, minute, second = "00", "00", "00"
    elif second is None:
        second = "00"
    try:
        parsed = datetime(
            int(year), int(month), int(day),
            int(hour), int(minute), int(second),
        )
    except ValueError:
        raise ApiError(400, "时间格式错误，应为有效日期时间")
    return parsed.strftime("%Y-%m-%d %H:%M:%S")


def _item_time(value):
    text = str(value or "").strip().replace("T", " ")
    if len(text) >= 19:
        return text[:19]
    if len(text) == 10:
        return text + " 00:00:00"
    return text


def _image_url(key, images, base_url=""):
    url = product_center._image_url(key, images)
    if url.startswith("/") and base_url:
        return str(base_url).rstrip("/") + url
    return url


def _public_item(item, images, base_url="", include_attrs=False):
    """转换对外商品结构；attrs 仅在详情、批量或 includeAttrs=1 时返回。"""
    result = {
        "id": item["id"],
        "name": item["name"],
        "brand": item["brand"],
        "category": item["category"],
        "categoryCode": item["categoryCode"],
        "categoryName": item["categoryName"],
        "categoryPath": item["categoryPath"],
        "title": item["title"],
        "stdTitle": item["stdTitle"],
        "image": _image_url(item["image"], images, base_url),
        "createdAt": item["createdAt"],
        "updatedAt": item["updatedAt"],
    }
    if include_attrs:
        result["attrs"] = [
            {"name": attr.get("name", ""), "value": attr.get("value", "")}
            for attr in item["attrs"]
        ]
    else:
        result["attrCount"] = len(item["attrs"])
    return result


def _search_hay(item):
    parts = [
        item["id"], item["name"], item["brand"], item["category"],
        item["categoryName"], item["categoryPath"], item["title"],
        item["stdTitle"],
    ]
    parts.extend("%s %s" % (a.get("name", ""), a.get("value", ""))
                 for a in item["attrs"])
    return " ".join(parts).lower()


def list_products(params=None, base_url=""):
    """分页查询对外商品列表。"""
    params = params or {}
    page = max(1, _as_int(_first(params, "page", "1"), 1))
    size = _as_int(_first(params, "size", "20"), 20)
    size = max(1, min(100, size))
    q = _first(params, "q", "").lower()
    brand = _first(params, "brand", "").lower()
    category = _first(params, "category", "").lower()
    category_code = _first(params, "categoryCode", "").lower()
    bound = _first(params, "bound", "all").lower() or "all"
    status = _first(params, "status", "all").lower() or "all"
    updated_since = _parse_time_bound(_first(params, "updatedSince", ""), end=False)
    updated_before = _parse_time_bound(_first(params, "updatedBefore", ""), end=True)
    include_attrs = _as_bool(_first(params, "includeAttrs", "0"))

    if bound not in ("all", "bound", "unbound"):
        raise ApiError(400, "参数错误：bound 只能是 all、bound 或 unbound")
    if status not in ("all", "unbound", "partial", "done"):
        raise ApiError(400, "参数错误：status 只能是 all、unbound、partial 或 done")

    if status == "all":
        try:
            import db
            if db.mysql_enabled():
                res = db.query_products_page(
                    page=page, size=size, q=q, bound=bound,
                    brand=brand, category=category, category_code=category_code,
                    updated_since=updated_since, updated_before=updated_before)
                if res is not None:
                    total = int(res.get("total") or 0)
                    images = res.get("images") or {}
                    rows = [
                        _public_item(product_center._normalize(it), images,
                                     base_url=base_url, include_attrs=include_attrs)
                        for it in (res.get("items") or [])
                    ]
                    return {
                        "items": rows,
                        "total": total,
                        "page": page,
                        "size": size,
                        "pages": (total + size - 1) // size,
                    }
        except ApiError:
            raise
    doc = product_center._load_doc()
    images = doc.get("images") or {}
    items = [product_center._normalize(raw) for raw in doc.get("items", [])]

    if q:
        items = [it for it in items if q in _search_hay(it)]
    if brand:
        items = [it for it in items if it["brand"].lower() == brand]
    if category:
        items = [it for it in items if it["category"].lower() == category]
    if category_code:
        items = [it for it in items if it["categoryCode"].lower() == category_code]
    if bound == "bound":
        items = [it for it in items if it["categoryCode"]]
    elif bound == "unbound":
        items = [it for it in items if not it["categoryCode"]]

    onto_map = product_center._ontology_by_code() if status != "all" else {}
    if status != "all":
        items = [it for it in items
                 if product_center._gov_status(it, onto_map) == status]

    if updated_since or updated_before:
        filtered = []
        for it in items:
            stamp = _item_time(it["updatedAt"])
            if not stamp:
                continue
            if updated_since and stamp < updated_since:
                continue
            if updated_before and stamp > updated_before:
                continue
            filtered.append(it)
        items = filtered

    total = len(items)
    pages = (total + size - 1) // size
    start = (page - 1) * size
    rows = [
        _public_item(it, images, base_url=base_url, include_attrs=include_attrs)
        for it in items[start:start + size]
    ]
    return {
        "items": rows,
        "total": total,
        "page": page,
        "size": size,
        "pages": pages,
    }


def detail_payload(product_id, base_url=""):
    """按商品编码返回单个商品详情，包含完整属性。"""
    pid = str(product_id or "").strip()
    if not pid:
        raise ApiError(400, "缺少参数：id")
    doc = product_center._load_doc()
    images = doc.get("images") or {}
    for raw in doc.get("items", []):
        item = product_center._normalize(raw)
        if item["id"] == pid:
            return _public_item(item, images, base_url=base_url, include_attrs=True)
    raise ApiError(404, "商品不存在：" + pid)


def batch_payload(ids, base_url=""):
    """按商品编码批量查询，保持传入顺序，最大 100 个。"""
    if isinstance(ids, str):
        ids = [ids]
    cleaned = []
    seen = set()
    for raw in ids or []:
        for part in str(raw).split(","):
            pid = part.strip()
            if pid and pid not in seen:
                seen.add(pid)
                cleaned.append(pid)
    if not cleaned:
        raise ApiError(400, "缺少参数：ids")
    if len(cleaned) > 100:
        raise ApiError(400, "一次最多查询 100 个商品编码")

    doc = product_center._load_doc()
    images = doc.get("images") or {}
    by_id = {}
    for raw in doc.get("items", []):
        item = product_center._normalize(raw)
        by_id.setdefault(item["id"], item)

    items = []
    missing = []
    for pid in cleaned:
        item = by_id.get(pid)
        if item is None:
            missing.append(pid)
        else:
            items.append(_public_item(item, images, base_url=base_url, include_attrs=True))
    return {"items": items, "missing": missing}


_TOOL_FIELDS = (
    "id", "name", "brand", "category",
    "categoryCode", "categoryName", "categoryPath",
    "title", "stdTitle",
)


def _tool_item(item, images, limit_attrs=None):
    """编排工具返回结构：不携带图片与时间字段，避免撑大模型上下文。"""
    public = _public_item(item, images, base_url="", include_attrs=True)
    out = {key: public.get(key, "") for key in _TOOL_FIELDS}
    attrs = public.get("attrs") or []
    out["attrs"] = attrs if limit_attrs is None else attrs[:limit_attrs]
    return out


def _card_image(url, images):
    """把内嵌 data URL 换成短图片接口，避免撑大对话响应。"""
    url = str(url or "")
    if url.startswith("data:image/"):
        for key, val in (images or {}).items():
            if val == url:
                return "/api/products/image?key=" + urllib.parse.quote(str(key))
        return ""
    return url


def _product_card(pub, images=None):
    """客服商品卡片：只含展示字段，价格待交易表落地，不填假值。"""
    return {
        "type": "product",
        "title": pub.get("title") or pub.get("stdTitle") or pub.get("name") or "",
        "image": _card_image(pub.get("image"), images),
        "code": pub.get("id") or "",
        "brand": pub.get("brand") or "",
        "category": pub.get("categoryName") or pub.get("category") or "",
        "price": None,
    }


MAX_CARDS = 4


def tool_query(params=None):
    """编排中心 query_products 工具：按编码、关键词、类目读取商品。"""
    params = params or {}
    pid = str(params.get("id") or params.get("product_id") or "").strip()
    if pid:
        try:
            data = detail_payload(pid)
        except ApiError as exc:
            if exc.status == 404:
                return {"ok": True, "total": 0, "items": [], "cards": [], "message": exc.message}
            raise
        out = {key: data.get(key, "") for key in _TOOL_FIELDS}
        out["attrs"] = data.get("attrs") or []
        doc = product_center._load_doc()
        return {"ok": True, "total": 1, "items": [out],
                "cards": [_product_card(data, doc.get("images") or {})]}

    q = str(params.get("query") or params.get("q") or "").strip().lower()
    cat = str(params.get("category") or "").strip().lower()
    limit = max(1, min(20, _as_int(params.get("limit"), 5)))
    doc = product_center._load_doc()
    images = doc.get("images") or {}
    out = []
    cards = []
    total = 0
    for raw in doc.get("items", []):
        item = product_center._normalize(raw)
        hay = _search_hay(item)
        if q and q not in hay:
            continue
        if cat and cat not in hay:
            continue
        total += 1
        if len(out) < limit:
            pub = _public_item(item, images, base_url="", include_attrs=True)
            out.append(_tool_item(item, images, limit_attrs=12))
            if len(cards) < MAX_CARDS:
                cards.append(_product_card(pub, images))
    return {"ok": True, "total": total, "items": out, "cards": cards}