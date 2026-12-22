# -*- coding: utf-8 -*-
"""统一数据访问层：MySQL 存权威数据，Redis 缓存热点，缺参数回退 JSON。

四类数据（config / kb / products / ontology）的读写全部收在这里，
其它模块只调用本文件的函数，不直接碰 SQL，也不直接读数据文件。

MySQL 连接参数：MYSQL_HOST、MYSQL_PORT、MYSQL_USER、MYSQL_PASSWORD、MYSQL_DB，
五个齐全才启用 MySQL，缺任一个走 JSON 回退。
Redis 连接参数：REDIS_HOST、REDIS_PORT、REDIS_PASSWORD、REDIS_DB，密码可空；
Redis 只缓存本体、商品图库、配置三个热点，缺参数或连接失败时静默降级直读。
运行态数据（口令、库名）不进仓库，只留在服务器环境变量。
"""
import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"

CONFIG_FILE = DATA / "config.json"
KB_FILE = DATA / "kb.json"
PRODUCTS_LIVE = DATA / "products.json"
PRODUCTS_EXAMPLE = DATA / "products.example.json"
ONTOLOGY_FILE = DATA / "ontology.json"

ENV_KEYS = ("MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DB")
REDIS_KEYS = ("REDIS_HOST", "REDIS_PORT", "REDIS_DB")

# 缓存键，统一前缀，避免与同实例其它应用冲突
CACHE_PREFIX = "cs:"
CACHE_CONFIG = CACHE_PREFIX + "config"
CACHE_ONTOLOGY = CACHE_PREFIX + "ontology"
CACHE_PRODUCT_IMAGES = CACHE_PREFIX + "product_images"

_redis_client = None
_redis_checked = False


def mysql_enabled():
    """连接参数齐全才启用 MySQL，否则回退 JSON。"""
    return all(os.environ.get(k, "").strip() for k in ENV_KEYS)


def redis_enabled():
    """Redis 地址齐全才尝试缓存；密码可空。只在 MySQL 模式下有意义。"""
    return mysql_enabled() and all(os.environ.get(k, "").strip() for k in REDIS_KEYS)


def _redis():
    """惰性建立 Redis 连接，连接失败返回 None，缓存静默降级。"""
    global _redis_client, _redis_checked
    if _redis_checked:
        return _redis_client
    _redis_checked = True
    if not redis_enabled():
        return None
    try:
        import redis
        _redis_client = redis.Redis(
            host=os.environ["REDIS_HOST"],
            port=int(os.environ.get("REDIS_PORT", "6379")),
            db=int(os.environ.get("REDIS_DB", "0")),
            password=os.environ.get("REDIS_PASSWORD") or None,
            socket_connect_timeout=1,
            socket_timeout=1,
            decode_responses=True,
        )
        _redis_client.ping()
        return _redis_client
    except Exception:
        _redis_client = None
        return None


def _cache_get(key):
    """读缓存，未命中或缓存故障返回 None，由调用方回源。"""
    client = _redis()
    if client is None:
        return None
    try:
        raw = client.get(key)
        return json.loads(raw) if raw is not None else None
    except Exception:
        return None


def _cache_set(key, value):
    """写缓存，失败静默忽略。缓存是加速项，不是依赖项。"""
    client = _redis()
    if client is None:
        return
    try:
        client.set(key, json.dumps(value, ensure_ascii=False))
    except Exception:
        pass


def _cache_del(key):
    """失效缓存，失败静默忽略。"""
    client = _redis()
    if client is None:
        return
    try:
        client.delete(key)
    except Exception:
        pass


def _connect():
    import pymysql
    return pymysql.connect(
        host=os.environ["MYSQL_HOST"],
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DB"],
        charset="utf8mb4",
        autocommit=True,
    )


DDL = (
    """CREATE TABLE IF NOT EXISTS config (
        `key` VARCHAR(64) NOT NULL PRIMARY KEY,
        `value` TEXT NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS kb (
        `id` INT NOT NULL PRIMARY KEY,
        `title` VARCHAR(255) NOT NULL DEFAULT '',
        `content` TEXT NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS `file` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `biz_type` VARCHAR(32) NOT NULL DEFAULT '',
        `original_name` VARCHAR(255) NOT NULL DEFAULT '',
        `rel_path` VARCHAR(512) NOT NULL DEFAULT '',
        `mime` VARCHAR(128) NOT NULL DEFAULT '',
        `size` BIGINT NOT NULL DEFAULT 0,
        `content_hash` VARCHAR(64) NOT NULL DEFAULT '',
        `ref_id` VARCHAR(64) NOT NULL DEFAULT '',
        `parse_status` VARCHAR(16) NOT NULL DEFAULT 'none',
        `created_at` VARCHAR(32) NOT NULL DEFAULT '',
        UNIQUE KEY `uk_file_biz_hash` (`biz_type`, `content_hash`),
        KEY `idx_biz_ref` (`biz_type`, `ref_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS `file_chunk` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `file_id` INT NOT NULL,
        `chunk_index` INT NOT NULL,
        `text` TEXT NOT NULL,
        `content_hash` VARCHAR(64) NOT NULL DEFAULT '',
        UNIQUE KEY `uk_file_chunk` (`file_id`, `chunk_index`),
        KEY `idx_file_id` (`file_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS products (
        `id` VARCHAR(64) NOT NULL PRIMARY KEY,
        `name` VARCHAR(255) NOT NULL DEFAULT '',
        `category` VARCHAR(255) NOT NULL DEFAULT '',
        `title` TEXT NOT NULL,
        `image_file_id` INT NULL DEFAULT NULL,
        `image_url` VARCHAR(1024) NOT NULL DEFAULT '',
        `category_code` VARCHAR(64) NOT NULL DEFAULT '',
        `category_name` VARCHAR(255) NOT NULL DEFAULT '',
        `category_path` VARCHAR(512) NOT NULL DEFAULT '',
        `std_title` VARCHAR(1024) NOT NULL DEFAULT '',
        `title_status` VARCHAR(32) NOT NULL DEFAULT '',
        `title_version` INT NOT NULL DEFAULT 0,
        `created_at` VARCHAR(32) NOT NULL DEFAULT '',
        `updated_at` VARCHAR(32) NOT NULL DEFAULT '',
        KEY `idx_products_category_code` (`category_code`),
        KEY `idx_products_image_file` (`image_file_id`),
        CONSTRAINT `fk_products_image_file` FOREIGN KEY (`image_file_id`) REFERENCES `file` (`id`) ON DELETE SET NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS product_attrs (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `product_id` VARCHAR(64) NOT NULL,
        `attr_name` VARCHAR(255) NOT NULL,
        `attr_value` TEXT NOT NULL,
        `source` VARCHAR(16) NOT NULL DEFAULT '',
        `sort_order` INT NOT NULL DEFAULT 0,
        `updated_at` VARCHAR(32) NOT NULL DEFAULT '',
        UNIQUE KEY `uk_product_attr` (`product_id`, `attr_name`),
        KEY `idx_attr_name` (`attr_name`),
        CONSTRAINT `fk_product_attrs_product` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS product_import_batch (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `batch_no` VARCHAR(32) NOT NULL,
        `file_id` INT NULL DEFAULT NULL,
        `filename` VARCHAR(255) NOT NULL DEFAULT '',
        `file_hash` VARCHAR(64) NOT NULL DEFAULT '',
        `mode` VARCHAR(16) NOT NULL DEFAULT 'upsert',
        `total` INT NOT NULL DEFAULT 0,
        `created` INT NOT NULL DEFAULT 0,
        `updated` INT NOT NULL DEFAULT 0,
        `failed` INT NOT NULL DEFAULT 0,
        `status` VARCHAR(16) NOT NULL DEFAULT '',
        `error_total` INT NOT NULL DEFAULT 0,
        `created_at` VARCHAR(32) NOT NULL DEFAULT '',
        UNIQUE KEY `uk_import_batch_no` (`batch_no`),
        KEY `idx_import_created_at` (`created_at`),
        KEY `idx_import_file` (`file_id`),
        CONSTRAINT `fk_import_batch_file` FOREIGN KEY (`file_id`) REFERENCES `file` (`id`) ON DELETE SET NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS product_import_error (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `batch_id` BIGINT NOT NULL,
        `row_no` INT NOT NULL DEFAULT 0,
        `field` VARCHAR(64) NOT NULL DEFAULT '',
        `message` VARCHAR(500) NOT NULL DEFAULT '',
        KEY `idx_import_error_batch` (`batch_id`),
        CONSTRAINT `fk_import_error_batch` FOREIGN KEY (`batch_id`) REFERENCES `product_import_batch` (`id`) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS product_import_item (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `batch_id` BIGINT NOT NULL,
        `product_id` VARCHAR(64) NULL DEFAULT NULL,
        `action` VARCHAR(16) NOT NULL DEFAULT '',
        `row_no` INT NOT NULL DEFAULT 0,
        KEY `idx_import_item_batch` (`batch_id`),
        KEY `idx_import_item_product` (`product_id`),
        CONSTRAINT `fk_import_item_batch` FOREIGN KEY (`batch_id`) REFERENCES `product_import_batch` (`id`) ON DELETE CASCADE,
        CONSTRAINT `fk_import_item_product` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE SET NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS product_images (
        `key` VARCHAR(255) NOT NULL PRIMARY KEY,
        `data_url` LONGTEXT NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS ontology (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `category_code` VARCHAR(64) NOT NULL DEFAULT '',
        `payload` LONGTEXT NOT NULL,
        KEY `idx_category_code` (`category_code`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS embedding (
        `ref_type` VARCHAR(16) NOT NULL,
        `ref_id` VARCHAR(64) NOT NULL,
        `model_version` VARCHAR(64) NOT NULL,
        `vector` BLOB NOT NULL,
        `content_hash` VARCHAR(64) NOT NULL DEFAULT '',
        PRIMARY KEY (`ref_type`, `ref_id`),
        KEY `idx_model_version` (`model_version`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS visitor_session (
        `session_id` VARCHAR(64) NOT NULL PRIMARY KEY,
        `visitor_id` VARCHAR(64) NOT NULL DEFAULT '',
        `entry` VARCHAR(32) NOT NULL DEFAULT '',
        `started_at` DATETIME NOT NULL,
        `last_active_at` DATETIME NOT NULL,
        `request_count` INT NOT NULL DEFAULT 0,
        KEY `idx_visitor_started` (`visitor_id`, `started_at`),
        KEY `idx_last_active` (`last_active_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS chat_log (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `session_id` VARCHAR(64) NOT NULL DEFAULT '',
        `visitor_id` VARCHAR(64) NOT NULL DEFAULT '',
        `asked_at` DATETIME NOT NULL,
        `question` TEXT NOT NULL,
        `hit` TINYINT(1) NOT NULL DEFAULT 0,
        `hit_source` VARCHAR(32) NOT NULL DEFAULT '',
        `total_ms` INT NOT NULL DEFAULT 0,
        `tool_calls` TEXT NOT NULL,
        `scene` VARCHAR(24) NOT NULL DEFAULT '',
        `intent` VARCHAR(48) NOT NULL DEFAULT '',
        `created_at` DATETIME NOT NULL,
        KEY `idx_session` (`session_id`),
        KEY `idx_asked_at` (`asked_at`),
        KEY `idx_hit` (`hit`),
        KEY `idx_log_scene_intent` (`scene`, `intent`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS chat_trace (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `session_id` VARCHAR(64) NOT NULL DEFAULT '',
        `visitor_id` VARCHAR(64) NOT NULL DEFAULT '',
        `turn_index` INT NOT NULL DEFAULT 0,
        `raw_input` TEXT NOT NULL,
        `normalized_input` TEXT NOT NULL,
        `input_source` VARCHAR(16) NOT NULL DEFAULT 'text',
        `intent` VARCHAR(48) NOT NULL DEFAULT '',
        `intent_confidence` FLOAT NOT NULL DEFAULT 0,
        `entities_json` TEXT NOT NULL,
        `ner_json` TEXT NOT NULL,
        `route_scene` VARCHAR(24) NOT NULL DEFAULT '',
        `route_reason` VARCHAR(255) NOT NULL DEFAULT '',
        `scene_params_json` TEXT NOT NULL,
        `rag_hits_json` TEXT NOT NULL,
        `tool_calls_json` TEXT NOT NULL,
        `reply` TEXT NOT NULL,
        `options_json` TEXT NOT NULL,
        `selected_option` VARCHAR(255) NOT NULL DEFAULT '',
        `trace_json` LONGTEXT NOT NULL,
        `total_ms` INT NOT NULL DEFAULT 0,
        `created_at` DATETIME NOT NULL,
        KEY `idx_trace_session` (`session_id`, `turn_index`),
        KEY `idx_trace_visitor` (`visitor_id`),
        KEY `idx_trace_created` (`created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
)

# 规格 026：旧库已有的 chat_log 没有 scene/intent，init_db 里幂等补列。
_MIGRATIONS = (
    "ALTER TABLE chat_log ADD COLUMN `scene` VARCHAR(24) NOT NULL DEFAULT ''",
    "ALTER TABLE chat_log ADD COLUMN `intent` VARCHAR(48) NOT NULL DEFAULT ''",
    "ALTER TABLE chat_log ADD INDEX `idx_log_scene_intent` (`scene`, `intent`)",
)


def _column_exists(cur, table, column):
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME=%s",
        (table, column),
    )
    return int(cur.fetchone()[0]) > 0


def _index_exists(cur, table, index_name):
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND INDEX_NAME=%s",
        (table, index_name),
    )
    return int(cur.fetchone()[0]) > 0


def _constraint_exists(cur, table, name):
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME=%s AND CONSTRAINT_NAME=%s",
        (table, name),
    )
    return int(cur.fetchone()[0]) > 0


def _migrate_product_center_schema(cur):
    """在旧库上补商品中台新表结构并迁移旧 brand/attrs 到 product_attrs。幂等。"""
    add_cols = (
        ("image_file_id", "INT NULL DEFAULT NULL"),
        ("image_url", "VARCHAR(1024) NOT NULL DEFAULT ''"),
        ("category_code", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("category_name", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("category_path", "VARCHAR(512) NOT NULL DEFAULT ''"),
        ("std_title", "VARCHAR(1024) NOT NULL DEFAULT ''"),
        ("title_status", "VARCHAR(32) NOT NULL DEFAULT ''"),
        ("title_version", "INT NOT NULL DEFAULT 0"),
        ("created_at", "VARCHAR(32) NOT NULL DEFAULT ''"),
        ("updated_at", "VARCHAR(32) NOT NULL DEFAULT ''"),
        ("system_spu", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("source_product_id", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("source", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("supplier", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("supplier_sku", "VARCHAR(128) NOT NULL DEFAULT ''"),
        ("upstream_spu", "VARCHAR(128) NOT NULL DEFAULT ''"),
        ("upstream_sku", "VARCHAR(128) NOT NULL DEFAULT ''"),
    )
    for name, ddl in add_cols:
        if not _column_exists(cur, "products", name):
            cur.execute("ALTER TABLE products ADD COLUMN `%s` %s" % (name, ddl))
    # 旧库遗留 brand / attrs / image 列：新代码不再写这些列（品牌/属性走 product_attrs，图片走 image_url），
    # 旧列若 NOT NULL 且无默认值，新增商品会报 1364 Field 'xxx' doesn't have a default value。
    legacy_cols = (
        ("brand", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("attrs", "TEXT NULL"),
        ("image", "VARCHAR(255) NOT NULL DEFAULT ''"),
    )
    for name, ddl in legacy_cols:
        cur.execute(
            "SELECT IS_NULLABLE, COLUMN_DEFAULT FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='products' AND COLUMN_NAME=%s",
            (name,),
        )
        meta = cur.fetchone()
        if not meta:
            continue
        is_nullable, default = meta[0], meta[1]
        if is_nullable == "NO" and default is None:
            cur.execute("ALTER TABLE products MODIFY COLUMN `%s` %s" % (name, ddl))
    if not _index_exists(cur, "products", "idx_products_category_code"):
        cur.execute("ALTER TABLE products ADD KEY `idx_products_category_code` (`category_code`)")
    if not _index_exists(cur, "products", "idx_products_image_file"):
        cur.execute("ALTER TABLE products ADD KEY `idx_products_image_file` (`image_file_id`)")
    if not _constraint_exists(cur, "products", "fk_products_image_file"):
        cur.execute(
            "ALTER TABLE products ADD CONSTRAINT `fk_products_image_file` "
            "FOREIGN KEY (`image_file_id`) REFERENCES `file` (`id`) ON DELETE SET NULL"
        )
    # 旧表 image 字段迁到 image_url（旧图库 key / data URL / 外链原样保存）
    if _column_exists(cur, "products", "image"):
        cur.execute("UPDATE products SET image_url=`image` WHERE image_url='' AND `image`<>''")
    # 旧 brand / attrs 拆入 product_attrs
    has_brand = _column_exists(cur, "products", "brand")
    has_attrs = _column_exists(cur, "products", "attrs")
    if has_brand or has_attrs:
        import time as _time
        now = _time.strftime("%Y-%m-%d %H:%M:%S")
        select_cols = ["id"] + (["brand"] if has_brand else []) + (["attrs"] if has_attrs else [])
        cur.execute("SELECT %s FROM products" % ", ".join("`%s`" % c for c in select_cols))
        for row in cur.fetchall():
            data = dict(zip(select_cols, row))
            pid = str(data.get("id") or "")
            brand = str(data.get("brand") or "")
            raw_attrs = data.get("attrs")
            pairs = []
            if raw_attrs:
                try:
                    attrs = json.loads(raw_attrs) if isinstance(raw_attrs, str) else raw_attrs
                except Exception:
                    attrs = []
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
            if brand and all(n != "品牌" for n, _, _ in pairs):
                pairs.append(("品牌", brand, "import"))
            for idx, (name, val, src) in enumerate(pairs):
                cur.execute(
                    "INSERT IGNORE INTO product_attrs "
                    "(`product_id`, `attr_name`, `attr_value`, `source`, `sort_order`, `updated_at`) "
                    "VALUES (%s,%s,%s,%s,%s,%s)",
                    (pid, name[:255], val, src[:16], idx, now),
                )


def init_db():
    """建表，幂等。迁移脚本与首次连接前调用。"""
    if not mysql_enabled():
        return False
    conn = _connect()
    try:
        with conn.cursor() as cur:
            for sql in DDL:
                cur.execute(sql)
            # 旧库兼容：扩展已有 products / file 表字段并迁移旧数据
            cur.execute(
                "SELECT COLUMN_TYPE FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='file' AND COLUMN_NAME='biz_type'"
            )
            row = cur.fetchone()
            if row and "varchar(16)" in str(row[0]).lower():
                cur.execute("ALTER TABLE `file` MODIFY COLUMN `biz_type` VARCHAR(32) NOT NULL DEFAULT ''")
            # 文件去重按 (biz_type, content_hash)，避免同一内容跨业务类型复用错误记录。
            if _index_exists(cur, "file", "uk_content_hash"):
                cur.execute("ALTER TABLE `file` DROP INDEX `uk_content_hash`")
            if not _index_exists(cur, "file", "uk_file_biz_hash"):
                cur.execute("ALTER TABLE `file` ADD UNIQUE KEY `uk_file_biz_hash` (`biz_type`, `content_hash`)")
            _migrate_product_center_schema(cur)
            # 旧库补列/补索引：重复列或重复索引会报 1060/1061，静默忽略即可幂等。
            for sql in _MIGRATIONS:
                try:
                    cur.execute(sql)
                except Exception:
                    pass
    finally:
        conn.close()
    return True


# ---------- config ----------

def load_config():
    """返回配置字典；库中无记录时返回空字典，由调用方补默认值。"""
    if not mysql_enabled():
        if CONFIG_FILE.exists():
            try:
                return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}
    cached = _cache_get(CACHE_CONFIG)
    if cached is not None:
        return cached
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `key`, `value` FROM config")
            out = {}
            for key, value in cur.fetchall():
                try:
                    out[key] = json.loads(value)
                except Exception:
                    out[key] = value
            _cache_set(CACHE_CONFIG, out)
            return out
    finally:
        conn.close()


def save_config(cfg):
    """整份配置覆盖写入。"""
    if not mysql_enabled():
        DATA.mkdir(exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM config")
            for key, value in cfg.items():
                cur.execute(
                    "INSERT INTO config (`key`, `value`) VALUES (%s, %s)",
                    (key, json.dumps(value, ensure_ascii=False)),
                )
    finally:
        conn.close()
    _cache_del(CACHE_CONFIG)


# ---------- kb ----------

def load_kb():
    """返回知识库条目列表，结构与 rag.load 一致。"""
    if not mysql_enabled():
        if not KB_FILE.exists():
            return []
        try:
            data = json.loads(KB_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
        return data if isinstance(data, list) else []
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `id`, `title`, `content` FROM kb ORDER BY `id`")
            return [{"id": i, "title": t, "content": c} for i, t, c in cur.fetchall()]
    finally:
        conn.close()


def save_kb(items):
    if not mysql_enabled():
        DATA.mkdir(exist_ok=True)
        KB_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM kb")
            for it in items:
                cur.execute(
                    "INSERT INTO kb (`id`, `title`, `content`) VALUES (%s, %s, %s)",
                    (it.get("id"), it.get("title", ""), it.get("content", "")),
                )
    finally:
        conn.close()


# ---------- products ----------

def load_products():
    """返回商品原始文档 {items, images}，与 products._load_doc 结构一致。"""
    if not mysql_enabled():
        for fp in (PRODUCTS_LIVE, PRODUCTS_EXAMPLE):
            if fp.exists():
                try:
                    doc = json.loads(fp.read_text(encoding="utf-8"))
                    if isinstance(doc, dict) and isinstance(doc.get("items"), list):
                        return doc
                except Exception:
                    continue
        return {"items": [], "images": {}}
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `id`, `name`, `category`, `title`, `image_file_id`, `image_url`, "
                "`category_code`, `category_name`, `category_path`, `std_title`, "
                "`title_status`, `title_version`, `created_at`, `updated_at`, "
                "`system_spu`, `source_product_id`, `source`, `supplier`, `supplier_sku`, "
                "`upstream_spu`, `upstream_sku` "
                "FROM products ORDER BY `id`"
            )
            base_rows = cur.fetchall()
            attrs_map = {}
            cur.execute(
                "SELECT `product_id`, `attr_name`, `attr_value`, `source` "
                "FROM product_attrs ORDER BY `product_id`, `sort_order`, `id`"
            )
            for pid, name, value, source in cur.fetchall():
                item = {"name": name, "value": value}
                if source:
                    item["source"] = source
                attrs_map.setdefault(str(pid), []).append(item)
            items = []
            for (pid, name, cat, title, image_file_id, image_url,
                 category_code, category_name, category_path, std_title,
                 title_status, title_version, created_at, updated_at,
                 system_spu, source_product_id, source, supplier, supplier_sku,
                 upstream_spu, upstream_sku) in base_rows:
                attrs_val = attrs_map.get(str(pid), [])
                brand = ""
                for a in attrs_val:
                    if a.get("name") == "品牌":
                        brand = str(a.get("value", ""))
                        break
                image = ("/api/file/download?id=%d" % int(image_file_id)) if image_file_id else str(image_url or "")
                items.append({
                    "id": pid, "name": name, "brand": brand, "category": cat,
                    "title": title, "image": image, "attrs": attrs_val,
                    "categoryCode": category_code or "",
                    "categoryName": category_name or "",
                    "categoryPath": category_path or "",
                    "stdTitle": std_title or "",
                    "titleStatus": title_status or "",
                    "titleVersion": int(title_version or 0),
                    "systemSpu": system_spu or "",
                    "sourceProductId": source_product_id or "",
                    "source": source or "",
                    "supplier": supplier or "",
                    "supplierSku": supplier_sku or "",
                    "upstreamSpu": upstream_spu or "",
                    "upstreamSku": upstream_sku or "",
                    "createdAt": created_at or "",
                    "updatedAt": updated_at or "",
                })
            images = _cache_get(CACHE_PRODUCT_IMAGES)
            if images is None:
                cur.execute("SELECT `key`, `data_url` FROM product_images")
                images = {k: v for k, v in cur.fetchall()}
                _cache_set(CACHE_PRODUCT_IMAGES, images)
            return {"items": items, "images": images}
    finally:
        conn.close()


# ---------- 商品导入（规格 027）----------

def _now_text():
    import time as _time
    return _time.strftime("%Y-%m-%d %H:%M:%S")


def _next_import_batch_no(cur, date_text):
    """生成 IMP-YYYYMMDD-NNNN 批次号（事务内调用）。"""
    prefix = "IMP-%s-" % date_text
    cur.execute(
        "SELECT `batch_no` FROM product_import_batch "
        "WHERE `batch_no` LIKE %s ORDER BY `batch_no` DESC LIMIT 1 FOR UPDATE",
        (prefix + "%",),
    )
    row = cur.fetchone()
    seq = 1
    if row:
        try:
            seq = int(str(row[0]).rsplit("-", 1)[-1]) + 1
        except Exception:
            seq = 1
    return "%s%04d" % (prefix, seq)


def _attr_map(attrs):
    out = {}
    for a in attrs or []:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name", "")).strip()
        if name:
            out[name] = str(a.get("value", "")).strip()
    return out


def commit_product_import(payload):
    """单事务落库商品导入：批次、商品、属性、治理结果失效、行结果、错误明细。

    payload:
      batch: {file_id, filename, file_hash, mode, created_at}
      items: [{row_no, product_id, action(create/update/failed), name, category,
               title, image_provided, image_file_id, image_url, attrs_mode, attrs}]
      errors: [{row_no, field, message}]
    返回 (ok, result_dict)；数据库不可用/异常时返回 (False, {error})。
    """
    if not mysql_enabled():
        return False, {"error": "MySQL 不可用"}
    batch = payload.get("batch") or {}
    items = list(payload.get("items") or [])
    errors = list(payload.get("errors") or [])
    now = str(batch.get("created_at") or _now_text())
    date_text = now[:10].replace("-", "")
    created = sum(1 for it in items if it.get("action") == "create")
    updated = sum(1 for it in items if it.get("action") == "update")
    failed = sum(1 for it in items if it.get("action") == "failed")
    total = len(items)
    error_total = len(errors)
    if failed == 0:
        status = "success"
    elif created + updated > 0:
        status = "partial"
    else:
        status = "failed"

    conn = _connect()
    try:
        conn.autocommit(False)
        with conn.cursor() as cur:
            batch_id = None
            for _attempt in range(3):
                batch_no = _next_import_batch_no(cur, date_text)
                cur.execute("SAVEPOINT sp_import_batch")
                try:
                    cur.execute(
                        "INSERT INTO product_import_batch "
                        "(`batch_no`, `file_id`, `filename`, `file_hash`, `mode`, `total`, `created`, "
                        " `updated`, `failed`, `status`, `error_total`, `created_at`) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (batch_no, batch.get("file_id"), str(batch.get("filename") or "")[:255],
                         str(batch.get("file_hash") or "")[:64], str(batch.get("mode") or "upsert")[:16],
                         total, created, updated, failed, status, error_total, now),
                    )
                    batch_id = int(cur.lastrowid)
                    cur.execute("RELEASE SAVEPOINT sp_import_batch")
                    break
                except Exception as e:
                    if "Duplicate" not in str(e) and "1062" not in str(e):
                        raise
                    cur.execute("ROLLBACK TO SAVEPOINT sp_import_batch")
                    batch_id = None
            if batch_id is None:
                raise RuntimeError("生成导入批次号冲突，请重试")

            for it in items:
                row_no = int(it.get("row_no") or 0)
                pid = str(it.get("product_id") or "").strip()
                action = str(it.get("action") or "failed")
                if action == "failed":
                    cur.execute(
                        "INSERT INTO product_import_item (`batch_id`, `product_id`, `action`, `row_no`) "
                        "VALUES (%s,%s,%s,%s)",
                        (batch_id, pid or None, "failed", row_no),
                    )
                    continue

                cur.execute(
                    "SELECT `name`, `category`, `title`, `image_file_id`, `image_url`, "
                    "`category_code`, `category_name`, `category_path`, `std_title`, "
                    "`title_status`, `title_version`, `system_spu`, `source_product_id`, "
                    "`source`, `supplier`, `supplier_sku`, `upstream_spu`, `upstream_sku` "
                    "FROM products WHERE `id`=%s FOR UPDATE",
                    (pid,),
                )
                cur_row = cur.fetchone()
                exists = cur_row is not None
                new_name = str(it.get("name") or "")
                new_category = str(it.get("category") or "")
                new_title = str(it.get("title") or "")
                new_source_fields = {
                    "system_spu": str(it.get("system_spu") or "").strip(),
                    "source_product_id": str(it.get("source_product_id") or "").strip(),
                    "source": str(it.get("source") or "").strip(),
                    "supplier": str(it.get("supplier") or "").strip(),
                    "supplier_sku": str(it.get("supplier_sku") or "").strip(),
                    "upstream_spu": str(it.get("upstream_spu") or "").strip(),
                    "upstream_sku": str(it.get("upstream_sku") or "").strip(),
                }
                image_provided = bool(it.get("image_provided"))
                new_image_file_id = it.get("image_file_id")
                new_image_url = str(it.get("image_url") or "")
                attrs_mode = str(it.get("attrs_mode") or "none")
                new_attrs = list(it.get("attrs") or [])
                new_attr_map = _attr_map(new_attrs)

                if not exists:
                    cur.execute(
                        "INSERT INTO products (`id`, `name`, `category`, `title`, `image_file_id`, "
                        "`image_url`, `category_code`, `category_name`, `category_path`, `std_title`, "
                        "`title_status`, `title_version`, `created_at`, `updated_at`, `system_spu`, "
                        "`source_product_id`, `source`, `supplier`, `supplier_sku`, `upstream_spu`, "
                        "`upstream_sku`) "
                        "VALUES (%s,%s,%s,%s,%s,%s,'','','','','',0,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (pid, new_name, new_category, new_title,
                         new_image_file_id if image_provided else None,
                         new_image_url if image_provided else "", now, now,
                         new_source_fields["system_spu"], new_source_fields["source_product_id"],
                         new_source_fields["source"], new_source_fields["supplier"],
                         new_source_fields["supplier_sku"], new_source_fields["upstream_spu"],
                         new_source_fields["upstream_sku"]),
                    )
                    attrs_to_write = new_attrs if attrs_mode in ("replace", "brand_only") else []
                    _insert_import_attrs(cur, pid, attrs_to_write, now)
                    action = "create"
                else:
                    (old_name, old_category, old_title, old_image_file_id, old_image_url,
                     _cat_code, _cat_name, _cat_path, _std_title, _tstatus, _tver,
                     old_system_spu, old_source_product_id, old_source, old_supplier,
                     old_supplier_sku, old_upstream_spu, old_upstream_sku) = cur_row
                    cur.execute(
                        "SELECT `attr_name`, `attr_value` FROM product_attrs "
                        "WHERE `product_id`=%s AND `source`='import'", (pid,))
                    old_import_attrs = {str(n): str(v or "") for n, v in cur.fetchall()}
                    actual_changed = False
                    if new_name and new_name != str(old_name or ""):
                        actual_changed = True
                    if new_category and new_category != str(old_category or ""):
                        actual_changed = True
                    if new_title and new_title != str(old_title or ""):
                        actual_changed = True
                    old_source_map = {
                        "system_spu": str(old_system_spu or ""),
                        "source_product_id": str(old_source_product_id or ""),
                        "source": str(old_source or ""),
                        "supplier": str(old_supplier or ""),
                        "supplier_sku": str(old_supplier_sku or ""),
                        "upstream_spu": str(old_upstream_spu or ""),
                        "upstream_sku": str(old_upstream_sku or ""),
                    }
                    for _key, _val in new_source_fields.items():
                        if _val and _val != old_source_map[_key]:
                            actual_changed = True
                    if image_provided:
                        old_fid = int(old_image_file_id) if old_image_file_id else None
                        new_fid = int(new_image_file_id) if new_image_file_id else None
                        if old_fid != new_fid or str(old_image_url or "") != new_image_url:
                            actual_changed = True
                    if attrs_mode == "replace":
                        if old_import_attrs != new_attr_map:
                            actual_changed = True
                    elif attrs_mode == "brand_only":
                        if old_import_attrs.get("品牌", "") != new_attr_map.get("品牌", ""):
                            actual_changed = True
                    if actual_changed:
                        sets = []
                        args = []
                        if new_name:
                            sets.append("`name`=%s"); args.append(new_name)
                        if new_category:
                            sets.append("`category`=%s"); args.append(new_category)
                        if new_title:
                            sets.append("`title`=%s"); args.append(new_title)
                        for _key, _val in new_source_fields.items():
                            if _val:
                                sets.append("`%s`=%%s" % _key)
                                args.append(_val)
                        if image_provided:
                            sets.append("`image_file_id`=%s"); args.append(new_image_file_id)
                            sets.append("`image_url`=%s"); args.append(new_image_url)
                        # 导入有实际变化：商品统一回到未治理，清空全部旧治理结果
                        sets.extend([
                            "`category_code`=''", "`category_name`=''", "`category_path`=''",
                            "`std_title`=''", "`title_status`=''", "`title_version`=0",
                            "`updated_at`=%s",
                        ])
                        args.append(now)
                        args.append(pid)
                        cur.execute(
                            "UPDATE products SET " + ", ".join(sets) + " WHERE `id`=%s",
                            tuple(args),
                        )
                        # 删除治理来源属性，保留导入属性
                        cur.execute(
                            "DELETE FROM product_attrs WHERE `product_id`=%s AND `source`<>'import'",
                            (pid,),
                        )
                        if attrs_mode == "replace":
                            cur.execute(
                                "DELETE FROM product_attrs WHERE `product_id`=%s AND `source`='import'",
                                (pid,),
                            )
                            _insert_import_attrs(cur, pid, new_attrs, now)
                        elif attrs_mode == "brand_only":
                            cur.execute(
                                "DELETE FROM product_attrs WHERE `product_id`=%s "
                                "AND `source`='import' AND `attr_name`='品牌'", (pid,))
                            _insert_import_attrs(cur, pid, new_attrs, now)
                    action = "update"
                cur.execute(
                    "INSERT INTO product_import_item (`batch_id`, `product_id`, `action`, `row_no`) "
                    "VALUES (%s,%s,%s,%s)",
                    (batch_id, pid, action, row_no),
                )

            for e in errors:
                cur.execute(
                    "INSERT INTO product_import_error (`batch_id`, `row_no`, `field`, `message`) "
                    "VALUES (%s,%s,%s,%s)",
                    (batch_id, int(e.get("row_no") or e.get("row") or 0),
                     str(e.get("field") or "")[:64],
                     str(e.get("message") or e.get("msg") or "")[:500]),
                )
        conn.commit()
        _cache_del(CACHE_PRODUCT_IMAGES)
        return True, {
            "batch_no": batch_no,
            "importId": batch_no,
            "total": total, "created": created, "updated": updated, "failed": failed,
            "status": status, "errorTotal": error_total,
        }
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        return False, {"error": "导入落库失败：" + str(e)[:180]}
    finally:
        conn.close()


def _insert_import_attrs(cur, product_id, attrs, now):
    """写入导入属性（已按名称去重，source=import）。"""
    pos = {}
    for idx, a in enumerate(attrs or []):
        if not isinstance(a, dict):
            continue
        name = str(a.get("name", "")).strip()
        if not name:
            continue
        pos[name] = (str(a.get("value", "")).strip(), idx)
    for i, (name, (value, _idx)) in enumerate(pos.items()):
        cur.execute(
            "INSERT INTO product_attrs (`product_id`, `attr_name`, `attr_value`, `source`, "
            "`sort_order`, `updated_at`) VALUES (%s,%s,%s,'import',%s,%s) "
            "ON DUPLICATE KEY UPDATE `attr_value`=VALUES(`attr_value`), "
            "`source`='import', `sort_order`=VALUES(`sort_order`), `updated_at`=VALUES(`updated_at`)",
            (product_id, name[:255], value, i, now),
        )


def list_import_records(page=1, size=10):
    """导入批次分页列表。"""
    if not mysql_enabled():
        return {"items": [], "total": 0, "page": 1, "size": 10, "pages": 1}
    try:
        page = max(1, int(page))
    except Exception:
        page = 1
    try:
        size = int(size)
    except Exception:
        size = 10
    if size not in (10, 20, 50):
        size = 10
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM product_import_batch")
            total = int(cur.fetchone()[0])
            pages = max(1, (total + size - 1) // size)
            page = min(page, pages)
            cur.execute(
                "SELECT `batch_no`, `file_id`, `filename`, `total`, `created`, `updated`, `failed`, "
                "`status`, `error_total`, `created_at` FROM product_import_batch "
                "ORDER BY `id` DESC LIMIT %s OFFSET %s",
                (size, (page - 1) * size),
            )
            items = []
            for (batch_no, file_id, filename, total_num, created, updated, failed,
                 status, error_total, created_at) in cur.fetchall():
                items.append({
                    "importId": batch_no, "batchNo": batch_no,
                    "fileId": int(file_id) if file_id else None,
                    "fileUrl": ("/api/file/download?id=%d" % int(file_id)) if file_id else "",
                    "filename": filename, "total": int(total_num or 0),
                    "created": int(created or 0), "updated": int(updated or 0),
                    "failed": int(failed or 0), "status": status,
                    "errorTotal": int(error_total or 0), "createdAt": created_at,
                })
            return {"items": items, "total": total, "page": page, "size": size, "pages": pages}
    finally:
        conn.close()


def get_import_record_detail(batch_no):
    """导入批次详情 + 行结果 + 错误明细。"""
    if not mysql_enabled():
        return {"ok": False, "error": "MySQL 不可用"}
    batch_no = str(batch_no or "").strip()
    if not batch_no:
        return {"ok": False, "error": "缺少批次号"}
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `id`, `batch_no`, `file_id`, `filename`, `file_hash`, `mode`, `total`, "
                "`created`, `updated`, `failed`, `status`, `error_total`, `created_at` "
                "FROM product_import_batch WHERE `batch_no`=%s", (batch_no,))
            r = cur.fetchone()
            if not r:
                return {"ok": False, "error": "导入记录不存在"}
            bid = int(r[0])
            batch = {
                "importId": r[1], "batchNo": r[1],
                "fileId": int(r[2]) if r[2] else None,
                "fileUrl": ("/api/file/download?id=%d" % int(r[2])) if r[2] else "",
                "filename": r[3], "fileHash": r[4], "mode": r[5],
                "total": int(r[6] or 0), "created": int(r[7] or 0),
                "updated": int(r[8] or 0), "failed": int(r[9] or 0),
                "status": r[10], "errorTotal": int(r[11] or 0), "createdAt": r[12],
            }
            cur.execute(
                "SELECT `product_id`, `action`, `row_no` FROM product_import_item "
                "WHERE `batch_id`=%s ORDER BY `row_no`, `id` LIMIT 5000", (bid,))
            items = [{"productId": x[0] or "", "action": x[1], "rowNo": int(x[2] or 0)}
                     for x in cur.fetchall()]
            cur.execute(
                "SELECT `row_no`, `field`, `message` FROM product_import_error "
                "WHERE `batch_id`=%s ORDER BY `row_no`, `id` LIMIT 500", (bid,))
            errors = [{"row": int(x[0] or 0), "field": x[1] or "", "msg": x[2] or ""}
                      for x in cur.fetchall()]
            return {"ok": True, "batch": batch, "items": items, "errors": errors}
    finally:
        conn.close()


def save_products_doc(doc):
    """治理等旧逻辑整份写商品文档时，同步写回 MySQL 商品表与属性表。

    只用于 MySQL 模式下的兼容保存；商品导入走 commit_product_import 独立事务。
    """
    if not mysql_enabled():
        return
    items = list((doc or {}).get("items") or [])
    if not items:
        return
    now = _now_text()
    product_rows = []
    attr_rows = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        pid = str(raw.get("id", "")).strip()
        if not pid:
            continue
        image = str(raw.get("image", "")).strip()
        image_file_id = None
        image_url = image
        if image.startswith("/api/file/download?id="):
            try:
                image_file_id = int(image.split("=", 1)[1].split("&", 1)[0])
                image_url = ""
            except Exception:
                image_file_id = None
        attrs = raw.get("attrs") if isinstance(raw.get("attrs"), list) else []
        for idx, a in enumerate(attrs):
            if not isinstance(a, dict):
                continue
            name = str(a.get("name", "")).strip()
            if not name:
                continue
            attr_rows.append((pid, name[:255], str(a.get("value", "")),
                              str(a.get("source", "") or "import")[:16], idx,
                              str(raw.get("updatedAt") or now)[:32]))
        product_rows.append((
            pid, str(raw.get("name", "")), str(raw.get("category", "")),
            str(raw.get("title", "")), image_file_id, image_url,
            str(raw.get("categoryCode", "")), str(raw.get("categoryName", "")),
            str(raw.get("categoryPath", "")), str(raw.get("stdTitle", "")),
            str(raw.get("titleStatus", "")), int(raw.get("titleVersion") or 0),
            str(raw.get("createdAt") or raw.get("updatedAt") or now)[:32],
            str(raw.get("updatedAt") or now)[:32],
            str(raw.get("systemSpu", ""))[:64], str(raw.get("sourceProductId", ""))[:64],
            str(raw.get("source", ""))[:64], str(raw.get("supplier", ""))[:255],
            str(raw.get("supplierSku", ""))[:128], str(raw.get("upstreamSpu", ""))[:128],
            str(raw.get("upstreamSku", ""))[:128],
        ))
    conn = _connect()
    try:
        conn.autocommit(False)
        with conn.cursor() as cur:
            if product_rows:
                cur.executemany(
                    "INSERT INTO products (`id`, `name`, `category`, `title`, `image_file_id`, "
                    "`image_url`, `category_code`, `category_name`, `category_path`, `std_title`, "
                    "`title_status`, `title_version`, `created_at`, `updated_at`, `system_spu`, "
                    "`source_product_id`, `source`, `supplier`, `supplier_sku`, `upstream_spu`, "
                    "`upstream_sku`) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE `name`=VALUES(`name`), `category`=VALUES(`category`), "
                    "`title`=VALUES(`title`), `image_file_id`=VALUES(`image_file_id`), "
                    "`image_url`=VALUES(`image_url`), `category_code`=VALUES(`category_code`), "
                    "`category_name`=VALUES(`category_name`), `category_path`=VALUES(`category_path`), "
                    "`std_title`=VALUES(`std_title`), `title_status`=VALUES(`title_status`), "
                    "`title_version`=VALUES(`title_version`), `updated_at`=VALUES(`updated_at`), "
                    "`system_spu`=VALUES(`system_spu`), `source_product_id`=VALUES(`source_product_id`), "
                    "`source`=VALUES(`source`), `supplier`=VALUES(`supplier`), "
                    "`supplier_sku`=VALUES(`supplier_sku`), `upstream_spu`=VALUES(`upstream_spu`), "
                    "`upstream_sku`=VALUES(`upstream_sku`), "
                    "`created_at`=IF(`created_at`='', VALUES(`created_at`), `created_at`)",
                    product_rows,
                )
            cur.execute("DELETE FROM product_attrs")
            if attr_rows:
                cur.executemany(
                    "INSERT INTO product_attrs (`product_id`, `attr_name`, `attr_value`, `source`, "
                    "`sort_order`, `updated_at`) VALUES (%s,%s,%s,%s,%s,%s)",
                    attr_rows,
                )
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()
    _cache_del(CACHE_PRODUCT_IMAGES)


# ---------- ontology ----------

def load_ontology():
    """返回本体条目列表，与 ontology_tool.load 结构一致。"""
    if not mysql_enabled():
        if not ONTOLOGY_FILE.exists():
            return []
        try:
            data = json.loads(ONTOLOGY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
        return data.get("items") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    cached = _cache_get(CACHE_ONTOLOGY)
    if cached is not None:
        return cached
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `payload` FROM ontology")
            out = []
            for (payload,) in cur.fetchall():
                try:
                    out.append(json.loads(payload))
                except Exception:
                    continue
            _cache_set(CACHE_ONTOLOGY, out)
            return out
    finally:
        conn.close()


# ---------- embedding ----------

def load_embeddings(ref_type, model_version):
    """读某类某个模型版本的全部向量，返回 {ref_id: (向量bytes, content_hash)}。

    缺参数时返回空字典；调用方据此跳过语义路，不报错。
    """
    if not mysql_enabled():
        return {}
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `ref_id`, `vector`, `content_hash` FROM embedding "
                "WHERE `ref_type`=%s AND `model_version`=%s",
                (ref_type, model_version),
            )
            return {str(rid): (bytes(vec), str(ch)) for rid, vec, ch in cur.fetchall()}
    finally:
        conn.close()


def save_embeddings(ref_type, model_version, rows):
    """整类覆盖写入向量。rows 为 [(ref_id, 向量bytes, content_hash)]。

    按 ref_type 与 model_version 覆盖，其它类型与其它版本不受影响。
    """
    if not mysql_enabled():
        return 0
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM embedding WHERE `ref_type`=%s AND `model_version`=%s",
                (ref_type, model_version),
            )
            for ref_id, vec, content_hash in rows:
                cur.execute(
                    "INSERT INTO embedding (`ref_type`, `ref_id`, `model_version`, `vector`, `content_hash`) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (str(ref_id), ref_type, model_version, vec, str(content_hash)),
                )
        return len(rows)
    finally:
        conn.close()


def count_embeddings():
    """返回向量表行数，缺参数返回 0。"""
    if not mysql_enabled():
        return 0
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM embedding")
            return int(cur.fetchone()[0])
    finally:
        conn.close()


def upsert_embeddings(ref_type, model_version, rows):
    """按 ref_id 增量写入向量，已存在的覆盖、不存在的插入，不删除其他行。

    文档切片按文件逐个编码，不能用整类覆盖的 save_embeddings；本函数供
    后台解析任务逐文件写向量。rows 为 [(ref_id, 向量bytes, content_hash)]。
    """
    if not mysql_enabled():
        return 0
    if not rows:
        return 0
    conn = _connect()
    try:
        with conn.cursor() as cur:
            for ref_id, vec, content_hash in rows:
                cur.execute(
                    "INSERT INTO embedding (`ref_type`, `ref_id`, `model_version`, `vector`, `content_hash`) "
                    "VALUES (%s, %s, %s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE `vector`=VALUES(`vector`), "
                    "`content_hash`=VALUES(`content_hash`), `model_version`=VALUES(`model_version`)",
                    (str(ref_id), ref_type, model_version, vec, str(content_hash)),
                )
        return len(rows)
    finally:
        conn.close()


# ---------- file（规格 024）----------

def insert_file(row):
    """写入一条文件元数据。content_hash 唯一，重复时返回 None 不报错。

    row 含 biz_type / original_name / rel_path / mime / size / content_hash /
    ref_id / parse_status / created_at。返回自增 id，重复返回 None。
    """
    if not mysql_enabled():
        return None
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO `file` (`biz_type`, `original_name`, `rel_path`, `mime`, `size`, "
                "`content_hash`, `ref_id`, `parse_status`, `created_at`) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE `id`=`id`",
                (row.get("biz_type", ""), row.get("original_name", ""),
                 row.get("rel_path", ""), row.get("mime", ""), int(row.get("size", 0)),
                 row.get("content_hash", ""), row.get("ref_id", ""),
                 row.get("parse_status", "none"), row.get("created_at", "")),
            )
            cur.execute(
                "SELECT `id` FROM `file` WHERE `biz_type`=%s AND `content_hash`=%s",
                (row.get("biz_type", ""), row.get("content_hash", "")),
            )
            found = cur.fetchone()
            return int(found[0]) if found else None
    finally:
        conn.close()


def get_file_by_hash(content_hash, biz_type=""):
    """按内容哈希查文件元数据，不存在返回 None。

    传入 biz_type 时按 (biz_type, content_hash) 精确匹配，避免跨业务类型复用。
    """
    if not mysql_enabled():
        return None
    conn = _connect()
    try:
        with conn.cursor() as cur:
            if biz_type:
                cur.execute(
                    "SELECT `id`, `biz_type`, `original_name`, `rel_path`, `mime`, `size`, "
                    "`content_hash`, `ref_id`, `parse_status`, `created_at` "
                    "FROM `file` WHERE `biz_type`=%s AND `content_hash`=%s", (biz_type, content_hash))
            else:
                cur.execute(
                    "SELECT `id`, `biz_type`, `original_name`, `rel_path`, `mime`, `size`, "
                    "`content_hash`, `ref_id`, `parse_status`, `created_at` "
                    "FROM `file` WHERE `content_hash`=%s", (content_hash,))
            r = cur.fetchone()
            if not r:
                return None
            return {"id": int(r[0]), "biz_type": r[1], "original_name": r[2],
                    "rel_path": r[3], "mime": r[4], "size": int(r[5]),
                    "content_hash": r[6], "ref_id": r[7],
                    "parse_status": r[8], "created_at": r[9]}
    finally:
        conn.close()


def get_file_by_id(file_id):
    """按 id 查文件元数据，不存在返回 None。"""
    if not mysql_enabled():
        return None
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `id`, `biz_type`, `original_name`, `rel_path`, `mime`, `size`, "
                "`content_hash`, `ref_id`, `parse_status`, `created_at` "
                "FROM `file` WHERE `id`=%s", (file_id,))
            r = cur.fetchone()
            if not r:
                return None
            return {"id": int(r[0]), "biz_type": r[1], "original_name": r[2],
                    "rel_path": r[3], "mime": r[4], "size": int(r[5]),
                    "content_hash": r[6], "ref_id": r[7],
                    "parse_status": r[8], "created_at": r[9]}
    finally:
        conn.close()


def list_files(biz_type="", ref_id=""):
    """列举文件元数据，可按业务类型与关联 ID 过滤，最新在前。"""
    if not mysql_enabled():
        return []
    conn = _connect()
    try:
        with conn.cursor() as cur:
            where, args = [], []
            if biz_type:
                where.append("`biz_type`=%s")
                args.append(biz_type)
            if ref_id:
                where.append("`ref_id`=%s")
                args.append(ref_id)
            sql = ("SELECT `id`, `biz_type`, `original_name`, `rel_path`, `mime`, `size`, "
                   "`content_hash`, `ref_id`, `parse_status`, `created_at` FROM `file`")
            if where:
                sql += " WHERE " + " AND ".join(where)
            sql += " ORDER BY `id` DESC LIMIT 200"
            cur.execute(sql, tuple(args))
            out = []
            for r in cur.fetchall():
                out.append({"id": int(r[0]), "biz_type": r[1], "original_name": r[2],
                            "rel_path": r[3], "mime": r[4], "size": int(r[5]),
                            "content_hash": r[6], "ref_id": r[7],
                            "parse_status": r[8], "created_at": r[9]})
            return out
    finally:
        conn.close()


def pending_docs():
    """返回待解析的文档元数据（biz_type=doc 且 parse_status=pending）。"""
    if not mysql_enabled():
        return []
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `id`, `original_name`, `rel_path`, `content_hash`, `ref_id` "
                "FROM `file` WHERE `biz_type`='doc' AND `parse_status`='pending' "
                "ORDER BY `id` LIMIT 20")
            return [{"id": int(r[0]), "original_name": r[1], "rel_path": r[2],
                     "content_hash": r[3], "ref_id": r[4]} for r in cur.fetchall()]
    finally:
        conn.close()


def set_parse_status(file_id, status):
    """更新文档解析状态：pending / done / failed / none。"""
    if not mysql_enabled():
        return
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE `file` SET `parse_status`=%s WHERE `id`=%s",
                        (status, file_id))
    finally:
        conn.close()


def delete_file(file_id):
    """删除一条文件元数据及其切片与向量，返回是否删除成功。"""
    if not mysql_enabled():
        return False
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `content_hash` FROM `file` WHERE `id`=%s", (file_id,))
            r = cur.fetchone()
            if not r:
                return False
            content_hash = r[0]
            cur.execute("DELETE FROM `file_chunk` WHERE `file_id`=%s", (file_id,))
            cur.execute("DELETE FROM embedding WHERE `ref_type`='doc' "
                        "AND `ref_id` LIKE %s", (content_hash + ":%",))
            cur.execute("DELETE FROM `file` WHERE `id`=%s", (file_id,))
            return True
    finally:
        conn.close()


# ---------- file_chunk（规格 024）----------

def save_chunks(file_id, chunks):
    """整文件覆盖写入切片。chunks 为 [(chunk_index, text, content_hash)]。"""
    if not mysql_enabled():
        return 0
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `file_chunk` WHERE `file_id`=%s", (file_id,))
            for idx, text, ch in chunks:
                cur.execute(
                    "INSERT INTO `file_chunk` (`file_id`, `chunk_index`, `text`, `content_hash`) "
                    "VALUES (%s,%s,%s,%s)", (file_id, idx, text, ch))
        return len(chunks)
    finally:
        conn.close()


def load_doc_items():
    """读取全部已解析文档切片，组装成检索条目列表。

    每条含 id（文件哈希:切片序号）、title（文件名）、content（切片文本）、
    file_name、chunk_index、source=doc。供 rag 的 doc 路检索使用。
    缺参数、解析失败文件均自动跳过，返回空列表。
    """
    if not mysql_enabled():
        return []
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT f.id, f.content_hash, f.original_name, c.chunk_index, c.text "
                "FROM `file` f JOIN `file_chunk` c ON f.id=c.file_id "
                "WHERE f.`biz_type`='doc' AND f.`parse_status`='done' "
                "ORDER BY f.id, c.chunk_index")
            out = []
            for fid, ch, name, idx, text in cur.fetchall():
                out.append({
                    "id": "%s:%d" % (ch, idx),
                    "title": name,
                    "content": text,
                    "file_name": name,
                    "chunk_index": int(idx),
                    "file_id": int(fid),
                    "source": "doc",
                })
            return out
    finally:
        conn.close()


if __name__ == "__main__":
    enabled = mysql_enabled()
    print("MySQL 启用:", enabled)
    if enabled:
        init_db()
        print("建表完成")
    print("config 条数:", len(load_config()))
    print("kb 条数:", len(load_kb()))
    print("products 条数:", len(load_products()["items"]))
    print("ontology 条数:", len(load_ontology()))
