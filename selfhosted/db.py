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
    """CREATE TABLE IF NOT EXISTS products (
        `id` VARCHAR(64) NOT NULL PRIMARY KEY,
        `name` VARCHAR(255) NOT NULL DEFAULT '',
        `brand` VARCHAR(255) NOT NULL DEFAULT '',
        `category` VARCHAR(255) NOT NULL DEFAULT '',
        `title` TEXT NOT NULL,
        `image` VARCHAR(255) NOT NULL DEFAULT '',
        `attrs` TEXT NOT NULL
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
            cur.execute("SELECT `id`, `name`, `brand`, `category`, `title`, `image`, `attrs` FROM products")
            items = []
            for pid, name, brand, cat, title, image, attrs in cur.fetchall():
                try:
                    attrs_val = json.loads(attrs)
                except Exception:
                    attrs_val = []
                items.append({
                    "id": pid, "name": name, "brand": brand, "category": cat,
                    "title": title, "image": image, "attrs": attrs_val,
                })
            images = _cache_get(CACHE_PRODUCT_IMAGES)
            if images is None:
                cur.execute("SELECT `key`, `data_url` FROM product_images")
                images = {k: v for k, v in cur.fetchall()}
                _cache_set(CACHE_PRODUCT_IMAGES, images)
            return {"items": items, "images": images}
    finally:
        conn.close()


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
