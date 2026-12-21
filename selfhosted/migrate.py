# -*- coding: utf-8 -*-
"""一次性迁移：把四类 JSON 数据写入 MySQL，可重复执行。

幂等策略：每张表先清空再整体写入，重复执行结果一致；JSON 源文件只读不改，
保留为回滚源。执行前必须配齐 MYSQL_* 环境变量，缺参数直接拒绝执行。
"""
import json
import os
import sys
from pathlib import Path

import db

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
    cur.execute("DELETE FROM products")
    for it in items:
        cur.execute(
            "INSERT INTO products (`id`, `name`, `brand`, `category`, `title`, `image`, `attrs`) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (str(it.get("id", "")), str(it.get("name", "")), str(it.get("brand", "")),
             str(it.get("category", "")), str(it.get("title", "")), str(it.get("image", "")),
             json.dumps(it.get("attrs", []), ensure_ascii=False)),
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
    main()
