# -*- coding: utf-8 -*-
"""一次性迁移：把四类 JSON 数据写入 MySQL，可重复执行。

幂等策略：每张表先清空再整体写入，重复执行结果一致；JSON 源文件只读不改，
保留为回滚源。执行前必须配齐 MYSQL_* 环境变量，缺参数直接拒绝执行。
"""
import json
import os
import sys
import hashlib
from pathlib import Path

import db
import embedding

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"


def _read_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _connect():
    return db._connect()


def migrate_config(cur):
    cfg = _read_json(DATA / "config.json", {})
    cur.execute("DELETE FROM config")
    for key, value in cfg.items():
        cur.execute("INSERT INTO config (`key`, `value`) VALUES (%s, %s)",
                    (key, json.dumps(value, ensure_ascii=False)))
    return len(cfg)


def migrate_kb(cur):
    items = _read_json(DATA / "kb.json", [])
    if not isinstance(items, list):
        items = []
    cur.execute("DELETE FROM kb")
    for it in items:
        cur.execute("INSERT INTO kb (`id`, `title`, `content`) VALUES (%s, %s, %s)",
                    (it.get("id"), it.get("title", ""), it.get("content", "")))
    return len(items)


def migrate_products(cur):
    doc = _read_json(DATA / "products.json", None)
    if not isinstance(doc, dict) or not isinstance(doc.get("items"), list):
        doc = _read_json(DATA / "products.example.json", {"items": [], "images": {}})
    items = doc.get("items", [])
    images = doc.get("images", {}) or {}
    import time as _time
    now = _time.strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("DELETE FROM product_attrs")
    cur.execute("DELETE FROM products")
    for it in items:
        pid = str(it.get("id", ""))
        created = str(it.get("createdAt") or now)
        updated = str(it.get("updatedAt") or now)
        cur.execute(
            "INSERT INTO products (`id`, `name`, `category`, `title`, `image_url`, "
            "`category_code`, `category_name`, `category_path`, `std_title`, "
            "`title_status`, `title_version`, `created_at`, `updated_at`) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (pid, str(it.get("name", "")), str(it.get("category", "")),
             str(it.get("title", "")), str(it.get("image", "")),
             str(it.get("categoryCode", "")), str(it.get("categoryName", "")),
             str(it.get("categoryPath", "")), str(it.get("stdTitle", "")),
             str(it.get("titleStatus", "")), int(it.get("titleVersion") or 0),
             created, updated),
        )
        pairs = []
        attrs = it.get("attrs", [])
        if isinstance(attrs, list):
            for a in attrs:
                if not isinstance(a, dict):
                    continue
                name = str(a.get("name", "")).strip()
                if not name:
                    continue
                val = a.get("value", a.get("values", ""))
                if isinstance(val, list):
                    val = ";".join(str(v) for v in val)
                pairs.append((name, str(val or ""), str(a.get("source", "") or "import")))
        brand = str(it.get("brand", "") or "").strip()
        if brand and all(n != "品牌" for n, _, _ in pairs):
            pairs.append(("品牌", brand, "import"))
        for idx, (name, val, src) in enumerate(pairs):
            cur.execute(
                "INSERT INTO product_attrs (`product_id`, `attr_name`, `attr_value`, `source`, `sort_order`, `updated_at`) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (pid, name[:255], val, src[:16], idx, now),
            )
    cur.execute("DELETE FROM product_images")
    for key, data_url in images.items():
        cur.execute("INSERT INTO product_images (`key`, `data_url`) VALUES (%s, %s)",
                    (key, data_url))
    return len(items), len(images)


def migrate_ontology(cur):
    doc = _read_json(DATA / "ontology.json", {})
    items = doc.get("items", []) if isinstance(doc, dict) else []
    cur.execute("DELETE FROM ontology")
    for it in items:
        code = str(it.get("categoryCode", ""))
        cur.execute("INSERT INTO ontology (`category_code`, `payload`) VALUES (%s, %s)",
                    (code, json.dumps(it, ensure_ascii=False)))
    return len(items)


def _content_hash(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _pack(vec):
    """把 512 维 float32 向量打包成 BLOB，2048 字节。"""
    import struct
    return struct.pack("<%df" % len(vec), *vec)


def _kb_text(item):
    return (str(item.get("title", "")) + "\n" + str(item.get("content", ""))).strip()


def _product_text(item):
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


def _ontology_text(item):
    if isinstance(item, dict):
        return json.dumps(item, ensure_ascii=False)[:2000]
    return str(item)[:2000]


def migrate_embeddings(ref_type, items, text_fn, id_fn):
    """把一类数据编码成向量写入 embedding 表，返回写入条数。

    模型不可用时跳过，不报错；向量维度固定 512，维度不符的条目丢弃。
    """
    if not embedding.available():
        print("  %s: 模型不可用，跳过向量化" % ref_type)
        return 0
    version = embedding.model_version()
    rows = []
    for i, it in enumerate(items):
        text = text_fn(it)
        if not text:
            continue
        vecs = embedding.encode([text])
        if not vecs or len(vecs[0]) != 512:
            continue
        rows.append((str(id_fn(it, i)), _pack(vecs[0]), _content_hash(text)))
    n = db.save_embeddings(ref_type, version, rows)
    print("  %s: 编码 %d 条" % (ref_type, n))
    return n


def migrate_all_embeddings():
    """三类数据全量编码：知识库、商品、本体。"""
    if not db.mysql_enabled():
        print("错误：MYSQL_* 未配齐，跳过向量化。")
        return
    if not embedding.available():
        print("错误：embedding 模型不可用，跳过向量化。")
        return
    print("向量化开始，模型版本:", embedding.model_version())
    kb = db.load_kb()
    products = db.load_products()["items"]
    ontology = db.load_ontology()
    migrate_embeddings("kb", kb, _kb_text, lambda it, i: it.get("id", i + 1))
    migrate_embeddings("product", products, _product_text, lambda it, i: it.get("id", i))
    migrate_embeddings("ontology", ontology, _ontology_text, lambda it, i: it.get("id", i + 1))
    print("向量化完成，表内总行数:", db.count_embeddings())


def main():
    if not db.mysql_enabled():
        print("错误：MYSQL_* 环境变量未配齐，拒绝执行迁移。")
        print("需要:", ", ".join(db.ENV_KEYS))
        sys.exit(1)
    db.init_db()
    conn = _connect()
    try:
        with conn.cursor() as cur:
            c = migrate_config(cur)
            k = migrate_kb(cur)
            p, im = migrate_products(cur)
            o = migrate_ontology(cur)
        conn.commit()
    finally:
        conn.close()
    # 数据已重写，清掉热点缓存，避免服务读到旧快照
    for key in (db.CACHE_CONFIG, db.CACHE_PRODUCT_IMAGES, db.CACHE_ONTOLOGY):
        db._cache_del(key)
    print("迁移完成")
    print("  config: %d 条" % c)
    print("  kb: %d 条" % k)
    print("  products: %d 条，images: %d 条" % (p, im))
    print("  ontology: %d 条" % o)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "embed":
        if not db.mysql_enabled():
            print("错误：MYSQL_* 环境变量未配齐，拒绝执行向量化。")
            sys.exit(1)
        db.init_db()
        migrate_all_embeddings()
    else:
        main()
