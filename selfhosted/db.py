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
    """CREATE TABLE IF NOT EXISTS `file` (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `biz_type` VARCHAR(16) NOT NULL DEFAULT '',
        `original_name` VARCHAR(255) NOT NULL DEFAULT '',
        `rel_path` VARCHAR(512) NOT NULL DEFAULT '',
        `mime` VARCHAR(128) NOT NULL DEFAULT '',
        `size` BIGINT NOT NULL DEFAULT 0,
        `content_hash` VARCHAR(64) NOT NULL DEFAULT '',
        `ref_id` VARCHAR(64) NOT NULL DEFAULT '',
        `parse_status` VARCHAR(16) NOT NULL DEFAULT 'none',
        `created_at` VARCHAR(32) NOT NULL DEFAULT '',
        UNIQUE KEY `uk_content_hash` (`content_hash`),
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


def init_db():
    """建表，幂等。迁移脚本与首次连接前调用。"""
    if not mysql_enabled():
        return False
    conn = _connect()
    try:
        with conn.cursor() as cur:
            for sql in DDL:
                cur.execute(sql)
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
            cur.execute("SELECT `id` FROM `file` WHERE `content_hash`=%s",
                        (row.get("content_hash", ""),))
            found = cur.fetchone()
            return int(found[0]) if found else None
    finally:
        conn.close()


def get_file_by_hash(content_hash):
    """按内容哈希查文件元数据，不存在返回 None。"""
    if not mysql_enabled():
        return None
    conn = _connect()
    try:
        with conn.cursor() as cur:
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
