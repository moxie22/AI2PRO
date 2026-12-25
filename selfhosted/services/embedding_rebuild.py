# -*- coding: utf-8 -*-
"""向量重建入口：按商品/知识库/本体重新编码并覆盖写入 embedding 表。

仅由挂载了 ONNX 模型与依赖的 chat 服务调用；模型不可用时返回明确错误，不静默写入空表。
"""
import hashlib
import struct

import db
import embedding


def _text(item):
    parts = [str(item.get("name", "")), str(item.get("brand", "")),
             str(item.get("category", "")), str(item.get("title", ""))]
    attrs = item.get("attrs", [])
    if isinstance(attrs, list):
        for a in attrs:
            if isinstance(a, dict):
                parts.append(str(a.get("name", "")))
                vals = a.get("values", [])
                if isinstance(vals, list):
                    parts.extend(str(v) for v in vals[:8])
    return " ".join(p for p in parts if p).strip()


def _load(ref_type):
    if ref_type == "product":
        items = db.load_products().get("items", [])
        return items, lambda it, i: it.get("id", i), _text
    if ref_type == "kb":
        return db.load_kb(), lambda it, i: it.get("id", i + 1), lambda it: (
            str(it.get("title", "")) + "\n" + str(it.get("content", ""))).strip()
    if ref_type == "ontology":
        import json
        return db.load_ontology(), lambda it, i: it.get("id", i + 1), lambda it: (
            json.dumps(it, ensure_ascii=False)[:2000] if isinstance(it, dict) else str(it)[:2000])
    return None, None, None


def rebuild(ref_type="product"):
    """重建一类向量，返回 {ok, ref_type, count, version}。"""
    if ref_type not in ("product", "kb", "ontology"):
        return {"ok": False, "error": "不支持的向量类型"}
    if not embedding.available():
        return {"ok": False, "error": "向量模型不可用"}
    items, id_fn, text_fn = _load(ref_type)
    if items is None:
        return {"ok": False, "error": "数据源不可用"}
    version = embedding.model_version()
    rows = []
    for i, it in enumerate(items):
        text = text_fn(it)
        if not text:
            continue
        vecs = embedding.encode([text])
        if not vecs or len(vecs[0]) != 512:
            continue
        vec = struct.pack("<512f", *vecs[0])
        digest = hashlib.md5(text.encode("utf-8")).hexdigest()
        rows.append((str(id_fn(it, i)), vec, digest))
    n = db.save_embeddings(ref_type, version, rows)
    return {"ok": True, "ref_type": ref_type, "count": n, "version": version}
