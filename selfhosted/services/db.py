# -*- coding: utf-8 -*-
"""统一数据访问层：MySQL 存权威数据，Redis 缓存热点，缺参数回退 JSON。

四类数据（config / kb / products / ontology）的读写全部收在这里，
其它模块只调用本文件的函数，不直接碰 SQL，也不直接读数据文件。

MySQL 连接参数：MYSQL_HOST、MYSQL_PORT、MYSQL_USER、MYSQL_PASSWORD、MYSQL_DB，
五个齐全才启用 MySQL，缺任一个走 JSON 回退。
Redis 连接参数：REDIS_HOST、REDIS_PORT、REDIS_PASSWORD、REDIS_DB，密码可空；
Redis 缓存本体、商品、配置、知识库四类热点，进程内再缓存已解析对象；缺参数或连接失败时静默降级直读。
运行态数据（口令、库名）不进仓库，只留在服务器环境变量。
"""
import base64
import datetime
import gzip
import json
import os
import queue
import threading
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
BASE = _HERE.parent if _HERE.name == "services" else _HERE
DATA = BASE / "data"

CONFIG_FILE = DATA / "config.json"
KB_FILE = DATA / "kb.json"
PRODUCTS_LIVE = DATA / "products.json"
PRODUCTS_EXAMPLE = DATA / "products.example.json"
ONTOLOGY_FILE = DATA / "ontology.json"

ENV_KEYS = ("MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DB")
REDIS_KEYS = ("REDIS_PORT", "REDIS_DB")

# 缓存键，统一前缀，避免与同实例其它应用冲突
CACHE_PREFIX = "cs:"
CACHE_CONFIG = CACHE_PREFIX + "config"
CACHE_KB = CACHE_PREFIX + "kb"
CACHE_ONTOLOGY = CACHE_PREFIX + "ontology"
CACHE_PRODUCTS = CACHE_PREFIX + "products"
CACHE_PRODUCT_IMAGES = CACHE_PREFIX + "product_images"
CACHE_VER_PREFIX = CACHE_PREFIX + "ver:"
# 治理计算结果缓存的统一版本键：任一影响计算的数据写入后递增，跨服务即时失效
CACHE_GOV_ALL = CACHE_PREFIX + "gov_all"

# 进程内对象缓存：已反序列化的对象长期驻留，避免每个请求重复解析 26MB 本体 JSON。
# Redis 存版本号，任一服务写入后递增版本号，其它服务据此立即失效本地对象。
_L1 = {}
_ONTOLOGY_NAV = None
_L1_TTL = 3600
_L2_TTL = 600
_L2_ONTOLOGY_TTL = 3600
_REDIS_RETRY = 30
_redis_client = None
_redis_checked_at = 0.0
# 大对象压缩后写 Redis：53MB 本体 gzip 后约数 MB，跨服务共享且容器重启无需全表重扫
_PACK_THRESHOLD = 256 * 1024
_GZ_MARK = "GZ1:"
# 版本号进程内短缓存：把每次读取的 Redis GET 降到最多 1 次 / 2 秒，写入侧立即失效
_VER_CACHE = {}
_VER_TTL = 2.0
_VER_LOCK = threading.Lock()


def _pack(value):
    """序列化缓存值；超过阈值用 gzip+base64 压缩，保持纯 ASCII 兼容 decode_responses。"""
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    try:
        import site_config
        threshold = int(site_config.runtime("cache_compress_kb", 256)) * 1024
    except Exception:
        threshold = _PACK_THRESHOLD
    if len(raw) >= threshold:
        try:
            return _GZ_MARK + base64.b64encode(
                gzip.compress(raw.encode("utf-8"), compresslevel=1)
            ).decode("ascii")
        except Exception:
            pass
    return raw


def _unpack(raw):
    """反序列化缓存值，兼容压缩格式与历史未压缩 JSON。"""
    if isinstance(raw, str) and raw.startswith(_GZ_MARK):
        return json.loads(gzip.decompress(base64.b64decode(raw[len(_GZ_MARK):])).decode("utf-8"))
    return json.loads(raw)

# 慢查询观测：超过阈值把 SQL 摘要写入 data/slow_sql.log，不依赖 MySQL SUPER 权限。
SLOW_SQL_MS = max(1, int(os.environ.get("SLOW_SQL_MS", "300") or 300))
SLOW_SQL_LOG = DATA / "slow_sql.log"
_SLOW_LOG_LOCK = threading.Lock()
_SLOW_LOG_MAX = 512 * 1024

# 有限连接池：避免每个请求新建 TCP 与 MySQL 握手；线程归还前恢复 autocommit。
_POOL_MAX = max(1, int(os.environ.get("MYSQL_POOL_SIZE", "12") or 12))
_POOL = queue.Queue(maxsize=_POOL_MAX)


def mysql_enabled():
    """连接参数齐全才启用 MySQL，否则回退 JSON。"""
    return all(os.environ.get(k, "").strip() for k in ENV_KEYS)


def _redis_host():
    """Redis 与 MySQL 同在宿主机时，未单独配置地址则沿用 MYSQL_HOST（容器网关）。"""
    return (os.environ.get("REDIS_HOST", "").strip()
            or os.environ.get("MYSQL_HOST", "").strip())


def redis_enabled():
    """Redis 地址齐全才尝试缓存；密码可空。只在 MySQL 模式下有意义。"""
    return mysql_enabled() and bool(_redis_host()) and all(os.environ.get(k, "").strip() for k in REDIS_KEYS)


def _redis():
    """惰性建立 Redis 连接；失败后间隔重试，缓存静默降级。"""
    global _redis_client, _redis_checked_at
    import time
    if _redis_client is not None:
        return _redis_client
    if time.time() - _redis_checked_at < _REDIS_RETRY:
        return None
    _redis_checked_at = time.time()
    if not redis_enabled():
        return None
    try:
        import redis
        client = redis.Redis(
            host=_redis_host(),
            port=int(os.environ.get("REDIS_PORT", "6379")),
            db=int(os.environ.get("REDIS_DB", "0")),
            password=os.environ.get("REDIS_PASSWORD") or None,
            socket_connect_timeout=1,
            socket_timeout=2,
            decode_responses=True,
            protocol=2,
        )
        client.ping()
        _redis_client = client
        return client
    except Exception:
        _redis_client = None
        return None


def _cache_version(key):
    """返回 Redis 中的缓存版本号；Redis 不可用时返回 None。"""
    now = time.time()
    with _VER_LOCK:
        hit = _VER_CACHE.get(key)
        if hit is not None and hit[0] > now:
            return hit[1]
    client = _redis()
    if client is None:
        return None
    try:
        val = client.get(CACHE_VER_PREFIX + key)
        val = val if val is not None else "0"
        with _VER_LOCK:
            _VER_CACHE[key] = (now + _VER_TTL, val)
        return val
    except Exception:
        return None


def _cache_get(key):
    """先查进程内对象缓存，再查 Redis；未命中或缓存故障返回 None。"""
    import time
    ver = _cache_version(key)
    now = time.time()
    hit = _L1.get(key)
    if hit is not None and hit[0] > now and (ver is None or hit[1] == ver):
        val = hit[2]
        return list(val) if isinstance(val, list) else (dict(val) if isinstance(val, dict) else val)
    client = _redis()
    if client is None:
        return None
    try:
        raw = client.get(key)
        if raw is None:
            return None
        val = _unpack(raw)
        _L1[key] = (now + _L1_TTL, ver, val)
        return val
    except Exception:
        return None


def _cache_set(key, value, ttl=None):
    """写进程内对象缓存与 Redis；Redis 失败静默忽略。"""
    import time
    client = _redis()
    ver = _cache_version(key) if client is not None else "0"
    _L1[key] = (time.time() + _L1_TTL, ver if ver is not None else "0", value)
    if client is None:
        return
    try:
        client.set(key, _pack(value), ex=ttl or _L2_TTL)
    except Exception:
        pass


def _cache_del(key):
    """失效本地对象缓存与 Redis 数据，并递增版本号通知其它服务。"""
    global _ONTOLOGY_NAV
    if key == CACHE_ONTOLOGY:
        _ONTOLOGY_NAV = None
    _L1.pop(key, None)
    with _VER_LOCK:
        _VER_CACHE.pop(key, None)
        _VER_CACHE.pop(CACHE_GOV_ALL, None)
    _bump_gov_version()
    client = _redis()
    if client is None:
        return
    try:
        client.delete(key)
        client.incr(CACHE_VER_PREFIX + key)
    except Exception:
        pass


def _bump_gov_version():
    """递增治理计算缓存版本，并清空当前进程的计算结果。"""
    with _VER_LOCK:
        _VER_CACHE.pop(CACHE_GOV_ALL, None)
    try:
        import calc_cache
        calc_cache.clear()
    except Exception:
        pass
    client = _redis()
    if client is None:
        return
    try:
        client.incr(CACHE_VER_PREFIX + CACHE_GOV_ALL)
    except Exception:
        pass


def _gov_version():
    """治理计算数据版本；Redis 不可用时按 60 秒时间片失效，避免长期返回旧结果。"""
    ver = _cache_version(CACHE_GOV_ALL)
    if ver is not None:
        return ver
    import time
    return "local:%d" % (int(time.time()) // 60)


def _l1_get(key):
    """仅读进程内对象缓存，靠 Redis 版本号跨服务失效（用于超大对象）。"""
    import time
    ver = _cache_version(key)
    now = time.time()
    hit = _L1.get(key)
    if hit is not None and hit[0] > now and (ver is None or hit[1] == ver):
        val = hit[2]
        return list(val) if isinstance(val, list) else (dict(val) if isinstance(val, dict) else val)
    return None


def _l1_set(key, value):
    """仅写进程内对象缓存并记录当前版本号。"""
    import time
    ver = _cache_version(key) or "0"
    _L1[key] = (time.time() + _L1_TTL, ver, value)


def _slow_sql(sql, ms, rows):
    """记录超过阈值的 SQL；文件超限时截断保留最近记录。"""
    if ms < SLOW_SQL_MS:
        return
    text = " ".join(str(sql or "").split())[:400]
    line = "%s %7.1fms rows=%-6s %s\n" % (
        datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), ms, rows, text)
    try:
        with _SLOW_LOG_LOCK:
            DATA.mkdir(parents=True, exist_ok=True)
            if SLOW_SQL_LOG.exists() and SLOW_SQL_LOG.stat().st_size > _SLOW_LOG_MAX:
                old = SLOW_SQL_LOG.read_text(encoding="utf-8", errors="ignore").splitlines(True)
                SLOW_SQL_LOG.write_text("".join(old[-200:]), encoding="utf-8")
            with SLOW_SQL_LOG.open("a", encoding="utf-8") as fp:
                fp.write(line)
    except Exception:
        pass


class _TimedCursor:
    """包装游标统计执行耗时，超阈值落慢查询日志。"""

    def __init__(self, raw, owner):
        self._raw = raw
        self._owner = owner

    def execute(self, sql, args=None):
        t = time.perf_counter()
        try:
            out = self._raw.execute(sql, args) if args is not None else self._raw.execute(sql)
            return out
        finally:
            _slow_sql(sql, (time.perf_counter() - t) * 1000, self._raw.rowcount)

    def executemany(self, sql, args):
        t = time.perf_counter()
        try:
            return self._raw.executemany(sql, args)
        finally:
            _slow_sql(sql, (time.perf_counter() - t) * 1000, self._raw.rowcount)

    def __getattr__(self, name):
        return getattr(self._raw, name)

    def __enter__(self):
        self._raw.__enter__()
        return self

    def __exit__(self, *exc):
        return self._raw.__exit__(*exc)


class _PooledConn:
    """带慢查询计时的池化连接，close 时归还并恢复 autocommit。"""

    def __init__(self, raw):
        self._raw = raw
        self._closed = False

    def cursor(self, *args, **kwargs):
        return _TimedCursor(self._raw.cursor(*args, **kwargs), self)

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self._raw.rollback()
            self._raw.autocommit(True)
        except Exception:
            try:
                self._raw.close()
            except Exception:
                pass
            return
        try:
            _POOL.put_nowait(self._raw)
        except queue.Full:
            self._raw.close()

    def __getattr__(self, name):
        return getattr(self._raw, name)


def _new_mysql_conn():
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


def _connect():
    while True:
        try:
            raw = _POOL.get_nowait()
        except queue.Empty:
            return _PooledConn(_new_mysql_conn())
        try:
            raw.ping(reconnect=True)
            return _PooledConn(raw)
        except Exception:
            try:
                raw.close()
            except Exception:
                pass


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
        `title_updated_at` VARCHAR(32) NOT NULL DEFAULT '',
        `title_history` LONGTEXT NULL,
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
    """CREATE TABLE IF NOT EXISTS ontology_import_batch (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `batch_no` VARCHAR(32) NOT NULL,
        `filename` VARCHAR(255) NOT NULL DEFAULT '',
        `file_id` INT NULL DEFAULT NULL,
        `file_hash` VARCHAR(64) NOT NULL DEFAULT '',
        `status` VARCHAR(16) NOT NULL DEFAULT '',
        `category_count` INT NOT NULL DEFAULT 0,
        `attr_count` INT NOT NULL DEFAULT 0,
        `unit_count` INT NOT NULL DEFAULT 0,
        `brand_count` INT NOT NULL DEFAULT 0,
        `added_count` INT NOT NULL DEFAULT 0,
        `updated_count` INT NOT NULL DEFAULT 0,
        `removed_count` INT NOT NULL DEFAULT 0,
        `summary_json` LONGTEXT NULL,
        `created_at` VARCHAR(32) NOT NULL DEFAULT '',
        `rolled_back_at` VARCHAR(32) NOT NULL DEFAULT '',
        UNIQUE KEY `uk_ontology_batch_no` (`batch_no`),
        KEY `idx_ontology_batch_created` (`created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS ontology_backup (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `batch_no` VARCHAR(32) NOT NULL,
        `category_code` VARCHAR(64) NOT NULL DEFAULT '',
        `payload` LONGTEXT NOT NULL,
        UNIQUE KEY `uk_ontology_backup` (`batch_no`, `category_code`)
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
        `skill_id` VARCHAR(64) GENERATED ALWAYS AS (JSON_UNQUOTE(JSON_EXTRACT(`trace_json`,'$.skill.id'))) STORED,
        `total_ms` INT NOT NULL DEFAULT 0,
        `created_at` DATETIME NOT NULL,
        KEY `idx_trace_session` (`session_id`, `turn_index`),
        KEY `idx_trace_visitor` (`visitor_id`),
        KEY `idx_trace_created` (`created_at`),
        KEY `idx_trace_skill` (`skill_id`, `id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS governance_batch (
        `id` VARCHAR(64) NOT NULL PRIMARY KEY,
        `name` VARCHAR(255) NOT NULL DEFAULT '',
        `status` VARCHAR(16) NOT NULL DEFAULT '',
        `scope_type` VARCHAR(16) NOT NULL DEFAULT '',
        `scope_label` VARCHAR(255) NOT NULL DEFAULT '',
        `dimensions` TEXT NOT NULL,
        `sample_rate` FLOAT NOT NULL DEFAULT 5,
        `rule_version` VARCHAR(32) NOT NULL DEFAULT '',
        `total` INT NOT NULL DEFAULT 0,
        `processed` INT NOT NULL DEFAULT 0,
        `progress` FLOAT NOT NULL DEFAULT 0,
        `sample_pass_rate` FLOAT NOT NULL DEFAULT 0,
        `result_summary` LONGTEXT NOT NULL,
        `summary_json` LONGTEXT NULL,
        `created_at` VARCHAR(32) NOT NULL DEFAULT '',
        `executed_at` VARCHAR(32) NOT NULL DEFAULT '',
        `accepted_at` VARCHAR(32) NOT NULL DEFAULT '',
        `rolled_back_at` VARCHAR(32) NOT NULL DEFAULT '',
        `rollback_reason` VARCHAR(500) NOT NULL DEFAULT '',
        `termination_reason` VARCHAR(500) NOT NULL DEFAULT '',
        `payload` LONGTEXT NOT NULL,
        `updated_at` VARCHAR(32) NOT NULL DEFAULT '',
        KEY `idx_gov_batch_created` (`created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS governance_batch_item (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `batch_id` VARCHAR(64) NOT NULL,
        `product_id` VARCHAR(64) NOT NULL,
        `name` VARCHAR(255) NOT NULL DEFAULT '',
        `change_type` VARCHAR(32) NOT NULL DEFAULT '',
        `before_json` LONGTEXT NOT NULL,
        `after_json` LONGTEXT NOT NULL,
        `source_layer` VARCHAR(32) NOT NULL DEFAULT '',
        `confidence` FLOAT NOT NULL DEFAULT 0,
        `auto_adopted` TINYINT(1) NOT NULL DEFAULT 0,
        `review_hint` VARCHAR(255) NOT NULL DEFAULT '',
        `payload` LONGTEXT NOT NULL,
        UNIQUE KEY `uk_gov_batch_product` (`batch_id`, `product_id`),
        KEY `idx_gov_item_product` (`product_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS governance_sample (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `batch_id` VARCHAR(64) NOT NULL,
        `product_id` VARCHAR(64) NOT NULL,
        `dimensions` TEXT NOT NULL,
        `conclusion` VARCHAR(16) NOT NULL DEFAULT '待判定',
        `note` VARCHAR(255) NOT NULL DEFAULT '',
        `judged_at` VARCHAR(32) NOT NULL DEFAULT '',
        `judged_by` VARCHAR(64) NOT NULL DEFAULT '',
        `payload` LONGTEXT NOT NULL,
        UNIQUE KEY `uk_gov_sample` (`batch_id`, `product_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS governance_snapshot (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `batch_id` VARCHAR(64) NOT NULL,
        `product_id` VARCHAR(64) NOT NULL,
        `snapshot_json` LONGTEXT NOT NULL,
        UNIQUE KEY `uk_gov_snapshot` (`batch_id`, `product_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS governance_log (
        `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `batch_id` VARCHAR(64) NOT NULL,
        `at` VARCHAR(32) NOT NULL DEFAULT '',
        `text` TEXT NOT NULL,
        KEY `idx_gov_log_batch` (`batch_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
)

# 规格 026：旧库已有的 chat_log 没有 scene/intent，init_db 里幂等补列。
_MIGRATIONS = (
    "ALTER TABLE chat_log ADD COLUMN `scene` VARCHAR(24) NOT NULL DEFAULT ''",
    "ALTER TABLE chat_log ADD COLUMN `intent` VARCHAR(48) NOT NULL DEFAULT ''",
    "ALTER TABLE chat_log ADD INDEX `idx_log_scene_intent` (`scene`, `intent`)",
    "ALTER TABLE governance_batch ADD COLUMN `summary_json` LONGTEXT NULL",
    "ALTER TABLE `chat_trace` ADD COLUMN `skill_id` VARCHAR(64) GENERATED ALWAYS AS (JSON_UNQUOTE(JSON_EXTRACT(`trace_json`,'$.skill.id'))) STORED",
    "ALTER TABLE `chat_trace` ADD INDEX `idx_trace_skill` (`skill_id`, `id`)",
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
        ("title_updated_at", "VARCHAR(32) NOT NULL DEFAULT ''"),
        ("title_history", "LONGTEXT NULL"),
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


# ---------- 本体轻量检索索引（不依赖 DDL 权限） ----------
# 线上业务账号仅具备 SELECT/INSERT/UPDATE/DELETE，无法 ALTER 表加检索列。
# 用 config 表分片保存 [[id, [检索字段...]], ...]（TEXT 上限 64KB），Redis 做跨服务缓存；
# 搜索时只在内存中匹配 id，再按命中页 id 精确读取 payload，避免 61MB 全表扫描。

CACHE_ONTOLOGY_SEARCH = CACHE_PREFIX + "ontology_search_index"
_INDEX_PREFIX = "ontology_search_index_"
_INDEX_META = "ontology_search_index_meta"
_INDEX_CHUNK_BYTES = 56000
_ONTOLOGY_SEARCH_READY = False


def _ontology_search_fields(cat):
    """提取参与检索的字段，与 ontology_tool.paginate 的精确过滤口径一致。"""
    if not isinstance(cat, dict):
        return []
    fields = [cat.get("name", ""), cat.get("ontologyId", ""), cat.get("categoryCode", "")]
    fields += list(cat.get("synonyms") or []) + list(cat.get("terms") or [])
    return [str(x or "").lower() for x in fields]


def _build_ontology_search_index():
    """一次性从 ontology 表构建检索索引，分片落到 config 表与 Redis。"""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `id`, `payload` FROM ontology ORDER BY `id`")
            index = []
            for oid, payload in cur.fetchall():
                try:
                    cat = json.loads(payload)
                except Exception:
                    continue
                index.append([int(oid), _ontology_search_fields(cat)])
            chunks, buf, size = [], [], 0
            for row in index:
                s = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                b = len(s.encode("utf-8")) + 1
                if buf and size + b > _INDEX_CHUNK_BYTES:
                    chunks.append("[" + ",".join(buf) + "]")
                    buf, size = [], 0
                buf.append(s)
                size += b
            if buf:
                chunks.append("[" + ",".join(buf) + "]")
            cur.execute("DELETE FROM config WHERE `key` LIKE %s", (_INDEX_PREFIX + "%",))
            for i, chunk in enumerate(chunks):
                cur.execute("REPLACE INTO config (`key`, `value`) VALUES (%s,%s)",
                            (_INDEX_PREFIX + "%03d" % i, chunk))
            cur.execute("REPLACE INTO config (`key`, `value`) VALUES (%s,%s)",
                        (_INDEX_META, json.dumps(len(chunks))))
        _cache_set(CACHE_ONTOLOGY_SEARCH, index)
        return index
    except Exception:
        return None
    finally:
        conn.close()


def ensure_ontology_search_index():
    """返回 [[id, fields], ...]；缺失时构建一次，供本体搜索按 id 精确定位。"""
    global _ONTOLOGY_SEARCH_READY
    cached = _cache_get(CACHE_ONTOLOGY_SEARCH)
    if cached is not None:
        return cached
    if _ONTOLOGY_SEARCH_READY or not mysql_enabled():
        return None
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `value` FROM config WHERE `key`=%s", (_INDEX_META,))
            meta = cur.fetchone()
            index = []
            if meta:
                n = int(json.loads(meta[0]))
                cur.execute("SELECT `key`, `value` FROM config WHERE `key` LIKE %s ORDER BY `key`",
                            (_INDEX_PREFIX + "%",))
                parts = dict(cur.fetchall())
                for i in range(n):
                    index.extend(json.loads(parts[_INDEX_PREFIX + "%03d" % i]))
    finally:
        conn.close()
    if index:
        _cache_set(CACHE_ONTOLOGY_SEARCH, index)
        _ONTOLOGY_SEARCH_READY = True
        return index
    index = _build_ontology_search_index()
    _ONTOLOGY_SEARCH_READY = index is not None
    return index


def invalidate_ontology_search_index():
    """本体整表导入或回滚后清空检索索引，下次搜索重建。"""
    global _ONTOLOGY_SEARCH_READY
    _ONTOLOGY_SEARCH_READY = False
    _L1.pop(CACHE_ONTOLOGY_SEARCH, None)
    try:
        client = _redis()
        if client is not None:
            client.delete(CACHE_ONTOLOGY_SEARCH)
    except Exception:
        pass
    try:
        conn = _connect()
        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM config WHERE `key` LIKE %s", (_INDEX_PREFIX + "%",))
        finally:
            conn.close()
    except Exception:
        pass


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
    _cache_del(CACHE_PRODUCTS)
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
            cur.execute("SELECT `key`, `value` FROM config WHERE `key` NOT LIKE %s AND `key` <> %s",
                        (_INDEX_PREFIX + "%", _INDEX_META))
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
            cur.execute("DELETE FROM config WHERE `key` NOT LIKE %s", (_INDEX_PREFIX + "%",))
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
    cached = _cache_get(CACHE_KB)
    if cached is not None:
        return cached
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `id`, `title`, `content` FROM kb ORDER BY `id`")
            out = [{"id": i, "title": t, "content": c} for i, t, c in cur.fetchall()]
            _cache_set(CACHE_KB, out)
            return out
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
    _cache_del(CACHE_KB)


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
    cached = _cache_get(CACHE_PRODUCTS)
    if cached is not None:
        return cached
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `id`, `name`, `category`, `title`, `image_file_id`, `image_url`, "
                "`category_code`, `category_name`, `category_path`, `std_title`, "
                "`title_status`, `title_version`, `title_updated_at`, `title_history`, "
                "`created_at`, `updated_at`, "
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
                 title_status, title_version, title_updated_at, title_history,
                 created_at, updated_at,
                 system_spu, source_product_id, source, supplier, supplier_sku,
                 upstream_spu, upstream_sku) in base_rows:
                attrs_val = attrs_map.get(str(pid), [])
                brand = ""
                for a in attrs_val:
                    if a.get("name") == "品牌":
                        brand = str(a.get("value", ""))
                        break
                image = ("/api/file/download?id=%d" % int(image_file_id)) if image_file_id else str(image_url or "")
                history_val = []
                if title_history:
                    try:
                        parsed = json.loads(title_history)
                        history_val = parsed if isinstance(parsed, list) else []
                    except Exception:
                        history_val = []
                items.append({
                    "id": pid, "name": name, "brand": brand, "category": cat,
                    "title": title, "image": image, "attrs": attrs_val,
                    "categoryCode": category_code or "",
                    "categoryName": category_name or "",
                    "categoryPath": category_path or "",
                    "stdTitle": std_title or "",
                    "titleStatus": title_status or "",
                    "titleVersion": int(title_version or 0),
                    "titleUpdatedAt": title_updated_at or "",
                    "titleHistory": history_val,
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
            out = {"items": items, "images": images}
            _cache_set(CACHE_PRODUCTS, out)
            return out
    finally:
        conn.close()


def _like_term(text):
    s = str(text or "")
    s = s.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return "%" + s + "%"


def query_products_page(page=1, size=10, q="", bound="all", allowed_ids=None,
                        brand="", category="", category_code="",
                        updated_since="", updated_before=""):
    """按数据库分页查询商品列表；SQL 完成筛选与 LIMIT，仅取当前页属性。"""
    if not mysql_enabled():
        return None
    page = max(1, int(page or 1))
    size = max(1, int(size or 10))
    where, args = [], []
    kw = str(q or "").strip()
    if kw:
        pat = _like_term(kw)
        where.append(
            "("
            "p.`id` LIKE %s ESCAPE '!' OR p.`name` LIKE %s ESCAPE '!' OR "
            "p.`category` LIKE %s ESCAPE '!' OR p.`category_name` LIKE %s ESCAPE '!' OR "
            "p.`category_path` LIKE %s ESCAPE '!' OR p.`title` LIKE %s ESCAPE '!' OR "
            "p.`std_title` LIKE %s ESCAPE '!' OR EXISTS ("
            "SELECT 1 FROM `product_attrs` qa WHERE qa.`product_id`=p.`id` AND ("
            "qa.`attr_name` LIKE %s ESCAPE '!' OR qa.`attr_value` LIKE %s ESCAPE '!')"
            ")"
            ")"
        )
        args.extend([pat] * 9)
    if bound == "bound":
        where.append("p.`category_code` <> ''")
    elif bound == "unbound":
        where.append("p.`category_code` = ''")
    if allowed_ids is not None:
        ids = [str(x) for x in allowed_ids if str(x or "").strip()]
        if not ids:
            return {"items": [], "total": 0, "images": {}}
        ph = ",".join(["%s"] * len(ids))
        where.append("p.`id` IN (" + ph + ")")
        args.extend(ids)
    if brand:
        where.append(
            "EXISTS (SELECT 1 FROM `product_attrs` ba WHERE ba.`product_id`=p.`id` "
            "AND ba.`attr_name`='品牌' AND ba.`attr_value`=%s)"
        )
        args.append(str(brand).strip())
    if category:
        where.append("p.`category`=%s")
        args.append(str(category).strip())
    if category_code:
        where.append("p.`category_code`=%s")
        args.append(str(category_code).strip())
    if updated_since:
        where.append("p.`updated_at` >= %s")
        args.append(str(updated_since))
    if updated_before:
        where.append("p.`updated_at` <= %s")
        args.append(str(updated_before))
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM `products` p" + where_sql, args)
            total = int((cur.fetchone() or [0])[0] or 0)
            offset = (page - 1) * size
            cols = (
                "p.`id`, p.`name`, p.`category`, p.`title`, p.`image_file_id`, p.`image_url`, "
                "p.`category_code`, p.`category_name`, p.`category_path`, p.`std_title`, "
                "p.`title_status`, p.`title_version`, p.`title_updated_at`, "
                "p.`created_at`, p.`updated_at`, "
                "p.`system_spu`, p.`source_product_id`, p.`source`, p.`supplier`, p.`supplier_sku`, "
                "p.`upstream_spu`, p.`upstream_sku`"
            )
            cur.execute(
                "SELECT " + cols + " FROM `products` p" + where_sql +
                " ORDER BY p.`id` LIMIT %s OFFSET %s",
                args + [size, offset],
            )
            base_rows = cur.fetchall()
            attrs_map = {}
            ids = [str(r[0]) for r in base_rows]
            if ids:
                ph = ",".join(["%s"] * len(ids))
                cur.execute(
                    "SELECT `product_id`, `attr_name`, `attr_value`, `source` "
                    "FROM `product_attrs` WHERE `product_id` IN (" + ph + ") "
                    "ORDER BY `product_id`, `sort_order`, `id`",
                    ids,
                )
                for pid, name, value, source in cur.fetchall():
                    item = {"name": name, "value": value}
                    if source:
                        item["source"] = source
                    attrs_map.setdefault(str(pid), []).append(item)
            items = []
            for (pid, name, cat, title, image_file_id, image_url,
                 c_code, c_name, c_path, std_title,
                 title_status, title_version, title_updated_at,
                 created_at, updated_at,
                 system_spu, source_product_id, source, supplier, supplier_sku,
                 upstream_spu, upstream_sku) in base_rows:
                attrs_val = attrs_map.get(str(pid), [])
                brand_val = ""
                for a in attrs_val:
                    if a.get("name") == "品牌":
                        brand_val = str(a.get("value", ""))
                        break
                image = ("/api/file/download?id=%d" % int(image_file_id)) if image_file_id else str(image_url or "")
                items.append({
                    "id": pid, "name": name, "brand": brand_val, "category": cat,
                    "title": title, "image": image, "attrs": attrs_val,
                    "categoryCode": c_code or "", "categoryName": c_name or "",
                    "categoryPath": c_path or "", "stdTitle": std_title or "",
                    "titleStatus": title_status or "", "titleVersion": int(title_version or 0),
                    "titleUpdatedAt": title_updated_at or "",
                    "systemSpu": system_spu or "", "sourceProductId": source_product_id or "",
                    "source": source or "", "supplier": supplier or "",
                    "supplierSku": supplier_sku or "", "upstreamSpu": upstream_spu or "",
                    "upstreamSku": upstream_sku or "",
                    "createdAt": created_at or "", "updatedAt": updated_at or "",
                })
            images = _cache_get(CACHE_PRODUCT_IMAGES)
            if images is None:
                cur.execute("SELECT `key`, `data_url` FROM `product_images`")
                images = {k: v for k, v in cur.fetchall()}
                _cache_set(CACHE_PRODUCT_IMAGES, images)
            return {"items": items, "total": total, "images": images}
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
                            "`title_updated_at`=''", "`title_history`=NULL",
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
        _cache_del(CACHE_PRODUCTS)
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
            str(raw.get("titleUpdatedAt") or "")[:32],
            json.dumps(raw.get("titleHistory") or [], ensure_ascii=False),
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
                    "`title_status`, `title_version`, `title_updated_at`, `title_history`, "
                    "`created_at`, `updated_at`, `system_spu`, "
                    "`source_product_id`, `source`, `supplier`, `supplier_sku`, `upstream_spu`, "
                    "`upstream_sku`) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE `name`=VALUES(`name`), `category`=VALUES(`category`), "
                    "`title`=VALUES(`title`), `image_file_id`=VALUES(`image_file_id`), "
                    "`image_url`=VALUES(`image_url`), `category_code`=VALUES(`category_code`), "
                    "`category_name`=VALUES(`category_name`), `category_path`=VALUES(`category_path`), "
                    "`std_title`=VALUES(`std_title`), `title_status`=VALUES(`title_status`), "
                    "`title_version`=VALUES(`title_version`), "
                    "`title_updated_at`=VALUES(`title_updated_at`), "
                    "`title_history`=VALUES(`title_history`), `updated_at`=VALUES(`updated_at`), "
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
    _cache_del(CACHE_PRODUCTS)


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
    cached = _l1_get(CACHE_ONTOLOGY)
    if cached is not None:
        return cached
    client = _redis()
    if client is not None:
        try:
            raw = client.get(CACHE_ONTOLOGY)
            if raw is not None:
                out = _unpack(raw)
                _l1_set(CACHE_ONTOLOGY, out)
                return out
        except Exception:
            pass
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
            _l1_set(CACHE_ONTOLOGY, out)
            client = _redis()
            if client is not None:
                try:
                    client.set(CACHE_ONTOLOGY, _pack(out), ex=_L2_ONTOLOGY_TTL)
                except Exception:
                    pass
            return out
    finally:
        conn.close()


def warm_cache_async():
    """后台预热共享缓存：分布式锁确保多服务并发启动只压缩一次大对象。

    容器重启后用户首个请求直接命中 Redis 压缩缓存，避免 53MB 本体全表重扫。
    """
    if not mysql_enabled() or os.environ.get("CACHE_WARM", "1").strip().lower() != "1":
        return
    def _run():
        client = _redis()
        if client is None:
            return
        try:
            if client.get(CACHE_ONTOLOGY) is not None and client.get(CACHE_PRODUCTS) is not None:
                return
            if not client.set("cs:warm_lock", "1", nx=True, ex=120):
                for _ in range(40):
                    time.sleep(0.25)
                    if client.get(CACHE_ONTOLOGY) is not None:
                        return
                return
        except Exception:
            return
        try:
            load_config()
            load_products()
            ensure_ontology_search_index()
            load_ontology()
        except Exception:
            pass
        finally:
            try:
                client.delete("cs:warm_lock")
            except Exception:
                pass
    threading.Thread(target=_run, daemon=True, name="cs-cache-warm").start()


# ---------- 本体品类穿透（规格 036） ----------

def _ontology_summary_rows():
    """从已缓存的本体条目提取类目摘要，避免对 61MB payload 做逐行 JSON 解析。"""
    rows = []
    for it in load_ontology():
        if not isinstance(it, dict):
            continue
        rows.append((
            it.get("categoryCode") or it.get("ontologyId") or "",
            it.get("name") or "",
            it.get("categoryPath") or "",
            it.get("modelingDepth") or "",
            len(it.get("attrs") or []),
            it.get("source") or "",
            json.dumps(it.get("synonyms") or [], ensure_ascii=False),
            json.dumps(it.get("terms") or [], ensure_ascii=False),
        ))
    return rows


def _json_list(value):
    if isinstance(value, list):
        return value
    try:
        parsed = json.loads(value or "[]")
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def _ontology_nav_index():
    """进程内缓存类目路径索引；本体导入/回滚后由 _cache_del 立即失效。"""
    global _ONTOLOGY_NAV
    ver = _cache_version(CACHE_ONTOLOGY)
    if _ONTOLOGY_NAV is not None and _ONTOLOGY_NAV[0] == ver:
        return _ONTOLOGY_NAV[1]
    rows = _ontology_summary_rows()
    nodes = {}
    leaf_paths = []
    for r in rows:
        code = str(r[0] or "").strip()
        name = str(r[1] or "").strip()
        path = str(r[2] or "").strip() or name
        modeling = str(r[3] or "").strip()
        try:
            attr_count = int(r[4] or 0)
        except Exception:
            attr_count = 0
        source = str(r[5] or "").strip()
        syns = [str(x) for x in _json_list(r[6]) if x]
        terms = [str(x) for x in _json_list(r[7]) if x]
        parts = [p.strip() for p in path.split(">") if p.strip()]
        if not parts:
            continue
        norm_path = ">".join(parts)
        for i in range(1, len(parts) + 1):
            key = ">".join(parts[:i])
            node = nodes.get(key)
            if node is None:
                node = {
                    "name": parts[i - 1], "path": key, "level": i,
                    "children": [], "_childSet": set(), "leafCount": 0,
                    "code": "", "attrCount": 0, "modelingDepth": "",
                    "source": "", "minCode": "", "search": [],
                }
                nodes[key] = node
            if i > 1:
                parent = nodes[">".join(parts[:i - 1])]
                if key not in parent["_childSet"]:
                    parent["_childSet"].add(key)
                    parent["children"].append(key)
        leaf = nodes[norm_path]
        if not leaf.get("code"):
            leaf["code"] = code
            leaf["attrCount"] = attr_count
            leaf["modelingDepth"] = modeling
            leaf["source"] = source
            leaf["search"] = [name or leaf["name"], norm_path, code] + syns + terms
            leaf["leafCount"] = 1
            leaf_paths.append(norm_path)
    # 子级按类目编码升序，一级类目稳定呈现 01~13；倒序计算保证叶子先算、父级后汇总
    for node in reversed(list(nodes.values())):
        if node["children"]:
            node["leafCount"] = sum(nodes[c]["leafCount"] for c in node["children"])
        leaf_codes = []
        if node["code"]:
            leaf_codes.append(node["code"])
        for child in node["children"]:
            mc = nodes[child].get("minCode") or ""
            if mc:
                leaf_codes.append(mc)
        node["minCode"] = min(leaf_codes) if leaf_codes else ""
        node["children"].sort(key=lambda c: (nodes[c].get("minCode") or "", nodes[c]["name"]))
    index = {
        "nodes": nodes,
        "leaves": leaf_paths,
        "roots": sorted(
            [k for k, n in nodes.items() if n["level"] == 1],
            key=lambda k: (nodes[k].get("minCode") or "", nodes[k]["name"]),
        ),
        "totalCategories": len(leaf_paths),
        "totalAttrs": sum(nodes[k]["attrCount"] for k in leaf_paths),
    }
    _ONTOLOGY_NAV = (ver, index)
    return index


def _ontology_node_out(node):
    return {
        "name": node["name"],
        "path": node["path"],
        "level": node["level"],
        "code": node.get("code") or "",
        "leafCount": int(node.get("leafCount") or 0),
        "childCount": len(node.get("children") or []),
        "attrCount": int(node.get("attrCount") or 0),
        "modelingDepth": node.get("modelingDepth") or "",
        "source": node.get("source") or "",
        "hasChildren": bool(node.get("children")),
    }


def _ontology_crumbs(path):
    parts = [p for p in str(path or "").split(">") if p]
    return [{"name": name, "path": ">".join(parts[:i + 1])} for i, name in enumerate(parts)]


def ontology_tree(path="", q=""):
    """品类穿透接口：空路径返回 13 个一级类目，路径逐级返回下级，q 搜四级品类。"""
    try:
        idx = _ontology_nav_index()
    except Exception as e:
        return {"ok": False, "error": "本体目录加载失败：" + str(e)[:120], "items": []}
    nodes = idx["nodes"]
    kw = str(q or "").strip().lower()
    base = {
        "ok": True, "totalCategories": idx["totalCategories"],
        "totalAttrs": idx["totalAttrs"], "rootCount": len(idx["roots"]),
    }
    if kw:
        matched = []
        for key in idx["leaves"]:
            node = nodes[key]
            hay = [str(x).lower() for x in (node.get("search") or [node["name"], key, node.get("code") or ""])]
            if any(kw in h for h in hay):
                matched.append(node)
        # 品类名精确/前缀优先，其次路径包含；稳定排序
        matched.sort(key=lambda n: (
            0 if n["name"].lower().startswith(kw) else 1,
            0 if kw in n["name"].lower() else 1,
            n.get("minCode") or n.get("code") or "",
        ))
        items = [_ontology_node_out(n) for n in matched[:80]]
        return {**base, "level": 0, "path": "", "crumbs": [], "isLeaf": False,
                "search": True, "matched": len(matched), "items": items}
    parent = str(path or "").strip()
    if not parent:
        items = [_ontology_node_out(nodes[k]) for k in idx["roots"]]
        return {**base, "level": 0, "path": "", "crumbs": [], "isLeaf": False,
                "search": False, "items": items}
    node = nodes.get(parent)
    if node is None:
        return {**base, "ok": False, "error": "类目不存在或已更新", "level": 0,
                "path": parent, "crumbs": _ontology_crumbs(parent), "items": []}
    if not node["children"]:
        return {**base, "level": node["level"], "path": parent,
                "crumbs": _ontology_crumbs(parent), "isLeaf": True, "search": False,
                "items": []}
    items = [_ontology_node_out(nodes[k]) for k in node["children"]]
    return {**base, "level": node["level"], "path": parent,
            "crumbs": _ontology_crumbs(parent), "isLeaf": False, "search": False,
            "items": items}


def ontology_detail(code):
    """按类目编码读取单个品类的完整属性和模板信息。"""
    code = str(code or "").strip()
    if not code:
        return {"ok": False, "error": "缺少类目编码"}
    item = None
    if mysql_enabled():
        conn = _connect()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT `payload` FROM ontology WHERE `category_code`=%s "
                    "ORDER BY `id` DESC LIMIT 1", (code,))
                row = cur.fetchone()
            if row:
                item = json.loads(row[0])
        except Exception as e:
            return {"ok": False, "error": "品类参数读取失败：" + str(e)[:120]}
        finally:
            conn.close()
    else:
        for it in load_ontology():
            if isinstance(it, dict) and str(it.get("categoryCode") or it.get("ontologyId") or "") == code:
                item = it
                break
    if not isinstance(item, dict):
        return {"ok": False, "error": "品类不存在或已更新"}
    attrs = item.get("attrs") if isinstance(item.get("attrs"), list) else []
    path = str(item.get("categoryPath") or item.get("name") or "")
    parts = [p for p in path.split(">") if p]
    return {
        "ok": True,
        "item": {
            **item,
            "path": path,
            "level": len(parts),
            "crumbs": _ontology_crumbs(path),
            "attrCount": len(attrs),
            "requiredCount": sum(1 for a in attrs if isinstance(a, dict) and a.get("required")),
        },
    }


# ---------- 本体导入（规格 035） ----------

def _next_ontology_batch_no(cur):
    day = datetime.datetime.now().strftime("%Y%m%d")
    prefix = "ONT-%s-" % day
    cur.execute("SELECT `batch_no` FROM ontology_import_batch WHERE `batch_no` LIKE %s", (prefix + "%",))
    mx = 0
    for (bn,) in cur.fetchall():
        try:
            mx = max(mx, int(str(bn).rsplit("-", 1)[-1]))
        except Exception:
            pass
    return prefix + "%04d" % (mx + 1)


def _insert_ontology_rows(cur, items, batch_no):
    """按大小分批写入 ontology，避免单条 SQL 超过 max_allowed_packet。"""
    rows, size = [], 0
    total = 0

    def flush():
        nonlocal rows, size, total
        if not rows:
            return
        ph = ",".join(["(%s,%s)"] * len(rows))
        sql = "INSERT INTO ontology (`category_code`, `payload`) VALUES " + ph
        args = []
        for code, payload in rows:
            args.extend([code, payload])
        cur.execute(sql, args)
        total += len(rows)
        rows, size = [], 0

    for cat in items:
        if not isinstance(cat, dict):
            continue
        code = str(cat.get("categoryCode") or cat.get("ontologyId") or "").strip()
        if not code:
            continue
        payload = json.dumps(cat, ensure_ascii=False, separators=(",", ":"))
        plen = len(payload.encode("utf-8"))
        if rows and (size + plen > 3 * 1024 * 1024 or len(rows) >= 200):
            flush()
        rows.append((code, payload))
        size += plen
    flush()
    return total


def commit_ontology_import(meta, items):
    """事务整表替换 ontology：先备份旧本体，再写新本体与批次记录。"""
    if not mysql_enabled():
        return {"ok": False, "error": "MySQL 不可用"}
    conn = _connect()
    try:
        conn.autocommit(False)
        with conn.cursor() as cur:
            batch_no = _next_ontology_batch_no(cur)
            cur.execute(
                "INSERT INTO ontology_backup (`batch_no`, `category_code`, `payload`) "
                "SELECT %s, o.`category_code`, o.`payload` FROM ontology o "
                "JOIN (SELECT `category_code`, MAX(`id`) AS mid FROM ontology GROUP BY `category_code`) x "
                "ON o.`id` = x.mid", (batch_no,))
            backup_count = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            cur.execute("DELETE FROM ontology")
            written = _insert_ontology_rows(cur, items, batch_no)
            now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            summary = json.dumps(meta or {}, ensure_ascii=False, separators=(",", ":"))
            cur.execute(
                "INSERT INTO ontology_import_batch (`batch_no`, `filename`, `file_id`, `file_hash`, "
                "`status`, `category_count`, `attr_count`, `unit_count`, `brand_count`, "
                "`added_count`, `updated_count`, `removed_count`, `summary_json`, `created_at`, `rolled_back_at`) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'')",
                (batch_no, str((meta or {}).get("filename") or "")[:255],
                 (meta or {}).get("fileId"), str((meta or {}).get("fileHash") or "")[:64],
                 "已更新", int((meta or {}).get("categoryCount") or written),
                 int((meta or {}).get("attrCount") or 0),
                 int((meta or {}).get("unitCount") or 0),
                 int((meta or {}).get("brandCount") or 0),
                 int((meta or {}).get("added") or 0),
                 int((meta or {}).get("updated") or 0),
                 int((meta or {}).get("removed") or 0),
                 summary, now))
        conn.commit()
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        return {"ok": False, "error": "本体更新失败：" + str(e)[:160]}
    finally:
        conn.close()
    _cache_del(CACHE_ONTOLOGY)
    invalidate_ontology_search_index()
    return {"ok": True, "batchNo": batch_no, "categoryCount": written,
            "backupCount": backup_count}


def list_ontology_import_records(page=1, size=10):
    try:
        page = max(1, int(page))
    except Exception:
        page = 1
    try:
        size = max(1, min(50, int(size)))
    except Exception:
        size = 10
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM ontology_import_batch")
            total = int(cur.fetchone()[0] or 0)
            pages = max(1, (total + size - 1) // size)
            page = min(page, pages)
            offset = (page - 1) * size
            cur.execute(
                "SELECT `batch_no`, `filename`, `file_id`, `status`, `category_count`, `attr_count`, "
                "`unit_count`, `brand_count`, `added_count`, `updated_count`, `removed_count`, "
                "`created_at`, `rolled_back_at` FROM ontology_import_batch "
                "ORDER BY `id` DESC LIMIT %s OFFSET %s", (size, offset))
            rows = cur.fetchall()
    finally:
        conn.close()
    items = []
    for r in rows:
        items.append({
            "batchNo": r[0], "filename": r[1] or "", "fileId": r[2],
            "status": r[3] or "", "categoryCount": int(r[4] or 0),
            "attrCount": int(r[5] or 0), "unitCount": int(r[6] or 0),
            "brandCount": int(r[7] or 0), "added": int(r[8] or 0),
            "updated": int(r[9] or 0), "removed": int(r[10] or 0),
            "createdAt": r[11] or "", "rolledBackAt": r[12] or "",
        })
    return {"ok": True, "total": total, "page": page, "size": size, "pages": pages, "items": items}


def get_ontology_import_detail(batch_no):
    batch_no = str(batch_no or "").strip()
    if not batch_no:
        return {"ok": False, "error": "缺少批次号"}
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `batch_no`, `filename`, `file_id`, `file_hash`, `status`, `category_count`, "
                "`attr_count`, `unit_count`, `brand_count`, `added_count`, `updated_count`, "
                "`removed_count`, `summary_json`, `created_at`, `rolled_back_at` "
                "FROM ontology_import_batch WHERE `batch_no`=%s", (batch_no,))
            r = cur.fetchone()
            if not r:
                return {"ok": False, "error": "批次不存在"}
            cur.execute("SELECT COUNT(*) FROM ontology_backup WHERE `batch_no`=%s", (batch_no,))
            backup_count = int(cur.fetchone()[0] or 0)
    finally:
        conn.close()
    try:
        summary = json.loads(r[12] or "{}")
    except Exception:
        summary = {}
    return {
        "ok": True, "batchNo": r[0], "filename": r[1] or "", "fileId": r[2],
        "fileHash": r[3] or "", "status": r[4] or "", "categoryCount": int(r[5] or 0),
        "attrCount": int(r[6] or 0), "unitCount": int(r[7] or 0),
        "brandCount": int(r[8] or 0), "added": int(r[9] or 0),
        "updated": int(r[10] or 0), "removed": int(r[11] or 0),
        "summary": summary, "backupCount": backup_count,
        "createdAt": r[13] or "", "rolledBackAt": r[14] or "",
        "fileUrl": ("/api/file/download?id=%d" % int(r[2])) if r[2] else "",
    }


def rollback_ontology_import(batch_no):
    batch_no = str(batch_no or "").strip()
    if not batch_no:
        return {"ok": False, "error": "缺少批次号"}
    if not mysql_enabled():
        return {"ok": False, "error": "MySQL 不可用"}
    conn = _connect()
    try:
        conn.autocommit(False)
        with conn.cursor() as cur:
            cur.execute("SELECT `id`, `status` FROM ontology_import_batch WHERE `batch_no`=%s", (batch_no,))
            r = cur.fetchone()
            if not r:
                conn.rollback()
                return {"ok": False, "error": "批次不存在"}
            bid, status = r[0], r[1]
            if status != "已更新":
                conn.rollback()
                return {"ok": False, "error": "该批次状态为「%s」，不能回滚" % status}
            cur.execute("SELECT `batch_no` FROM ontology_import_batch WHERE `status`='已更新' ORDER BY `id` DESC LIMIT 1")
            last = cur.fetchone()
            if not last or last[0] != batch_no:
                conn.rollback()
                return {"ok": False, "error": "仅支持回滚最近一次成功更新的批次"}
            cur.execute("SELECT COUNT(*) FROM ontology_backup WHERE `batch_no`=%s", (batch_no,))
            backup_count = int(cur.fetchone()[0] or 0)
            cur.execute("DELETE FROM ontology")
            cur.execute("INSERT INTO ontology (`category_code`, `payload`) "
                        "SELECT `category_code`, `payload` FROM ontology_backup WHERE `batch_no`=%s", (batch_no,))
            restored = cur.rowcount if cur.rowcount and cur.rowcount > 0 else backup_count
            cur.execute("UPDATE ontology_import_batch SET `status`='已回滚', `rolled_back_at`=%s WHERE `id`=%s",
                        (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), bid))
        conn.commit()
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        return {"ok": False, "error": "本体回滚失败：" + str(e)[:160]}
    finally:
        conn.close()
    _cache_del(CACHE_ONTOLOGY)
    invalidate_ontology_search_index()
    return {"ok": True, "batchNo": batch_no, "restored": restored}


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
                    (ref_type, str(ref_id), model_version, vec, str(content_hash)),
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
                    (ref_type, str(ref_id), model_version, vec, str(content_hash)),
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


def recover_stale_processing(minutes=10):
    """把长时间卡在 processing 的文档复位为 pending，供解析线程重试。"""
    if not mysql_enabled():
        return 0
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE `file` SET `parse_status`='pending' "
                "WHERE `biz_type`='doc' AND `parse_status`='processing' "
                "AND `created_at` < DATE_SUB(NOW(), INTERVAL %s MINUTE)", (minutes,))
            n = cur.rowcount
        conn.commit()
        return n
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
                        "AND `ref_id` LIKE %s", (content_hash[:56] + ":%",))
            cur.execute("DELETE FROM `file` WHERE `id`=%s", (file_id,))
            return True
    finally:
        conn.close()


# ---------- file_chunk（规格 024）----------

def save_chunks(file_id, chunks):
    """整文件覆盖写入切片。chunks 为 [(chunk_index, text, content_hash)]。

    分批 executemany 提交，避免大表产生数万条逐条 INSERT 长时间占用事务。
    """
    if not mysql_enabled():
        return 0
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM `file_chunk` WHERE `file_id`=%s", (file_id,))
            conn.commit()
            sql = ("INSERT INTO `file_chunk` (`file_id`, `chunk_index`, `text`, `content_hash`) "
                   "VALUES (%s,%s,%s,%s)")
            batch = []
            for idx, text, ch in chunks:
                batch.append((file_id, idx, text, ch))
                if len(batch) >= 500:
                    cur.executemany(sql, batch)
                    conn.commit()
                    batch = []
            if batch:
                cur.executemany(sql, batch)
                conn.commit()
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


_GOV_SCHEMA_READY = False


def _ensure_governance_schema():
    """治理表结构由部署迁移（root）创建；运行账号只做 DML，不在这里执行 DDL。"""
    global _GOV_SCHEMA_READY
    _GOV_SCHEMA_READY = True


def _gov_task_items(task):
    """把批次结果按商品合并成治理明细，供 governance_batch_item 落库。"""
    res = task.get("results") or {}
    cat_auto = list((res.get("category") or {}).get("auto") or [])
    cat_pending = list((res.get("category") or {}).get("pending") or [])
    attrs = list((res.get("attribute") or {}).get("items") or [])
    titles = list((res.get("title") or {}).get("items") or [])
    merged = {}
    order = []

    def slot(pid, name=""):
        if pid not in merged:
            merged[pid] = {"id": pid, "name": name or "", "category": [], "attributes": [],
                           "title": [], "changes": [], "layers": [], "confidence": 0.0,
                           "autoAdopted": False, "review": []}
            order.append(pid)
        if name and not merged[pid]["name"]:
            merged[pid]["name"] = name
        return merged[pid]

    for it in cat_auto + cat_pending:
        pid = str(it.get("id", "")).strip()
        if not pid:
            continue
        rec = slot(pid, str(it.get("name", "")))
        rec["category"].append(it)
        if "category" not in rec["changes"]:
            rec["changes"].append("category")
        layer = str(it.get("sourceLayer") or "rule")
        if layer not in rec["layers"]:
            rec["layers"].append(layer)
        rec["confidence"] = max(rec["confidence"], float(it.get("confidence") or 0))
        if it.get("bucket") == "auto":
            rec["autoAdopted"] = True
        else:
            rec["review"].append(str(it.get("reason") or "类目待人工确认"))
    for it in attrs:
        pid = str(it.get("id", "")).strip()
        if not pid:
            continue
        rec = slot(pid, str(it.get("name", "")))
        rec["attributes"].append(it)
        if "attribute" not in rec["changes"]:
            rec["changes"].append("attribute")
        layer = str(it.get("sourceLayer") or ("model" if it.get("source") == "AI预填" else "rule"))
        if layer not in rec["layers"]:
            rec["layers"].append(layer)
        rec["confidence"] = max(rec["confidence"], float(it.get("confidence") or 0))
        if layer == "model" or (float(it.get("confidence") or 0) < 0.8):
            rec["review"].append("%s：低置信/模型补全，建议复核" % str(it.get("attrName") or "属性"))
    for it in titles:
        pid = str(it.get("id", "")).strip()
        if not pid:
            continue
        rec = slot(pid, str(it.get("name", "")))
        rec["title"].append(it)
        if "title" not in rec["changes"]:
            rec["changes"].append("title")
        layer = str(it.get("sourceLayer") or "rule")
        if layer not in rec["layers"]:
            rec["layers"].append(layer)
        rec["confidence"] = max(rec["confidence"], float(it.get("confidence") or 0))
        if it.get("selfCheck") != "通过":
            rec["review"].append("标题自检未通过")

    out = []
    for pid in order:
        rec = merged[pid]
        before, after = {}, {}
        if rec["category"]:
            it = rec["category"][0]
            before["category"] = {"code": it.get("fromCode", ""), "path": it.get("fromPath", "")}
            after["category"] = {"code": it.get("toCode", ""), "path": it.get("toPath", ""),
                                 "bucket": it.get("bucket", ""), "reason": it.get("reason", "")}
        if rec["attributes"]:
            before["attrs"] = {str(x.get("attrName", "")): str(x.get("rawValue", ""))
                               for x in rec["attributes"]}
            after["attrs"] = {str(x.get("attrName", "")): str(x.get("standardValue", ""))
                              for x in rec["attributes"]}
        if rec["title"]:
            it = rec["title"][0]
            before["title"] = it.get("originalTitle", "")
            after["title"] = it.get("candidate", "")
            after["selfCheck"] = it.get("selfCheck", "")
        out.append({
            "product_id": pid, "name": rec["name"][:255],
            "change_type": ",".join(rec["changes"]),
            "before_json": json.dumps(before, ensure_ascii=False),
            "after_json": json.dumps(after, ensure_ascii=False),
            "source_layer": ",".join(rec["layers"])[:32],
            "confidence": float(rec["confidence"] or 0),
            "auto_adopted": 1 if rec["autoAdopted"] else 0,
            "review_hint": "；".join(dict.fromkeys(rec["review"]))[:255],
            "payload": json.dumps(rec, ensure_ascii=False),
        })
    return out


def _governance_task_summary(task):
    """轻量批次摘要，列表查询不必读取几十 MB 的完整 payload。"""
    res = task.get("results") or {}
    cat_res = res.get("category") or {"auto": [], "pending": []}
    attr_res = res.get("attribute") or {"items": []}
    title_res = res.get("title") or {"items": []}
    return {
        "id": task.get("id"), "name": task.get("name"),
        "dimensions": task.get("dimensions", []),
        "scopeType": task.get("scopeType"), "scopeLabel": task.get("scopeLabel"),
        "total": task.get("total", 0), "processed": task.get("processed", 0),
        "progress": task.get("progress", 0), "ruleVersion": task.get("ruleVersion"),
        "window": task.get("window"), "sampleRate": task.get("sampleRate"),
        "priority": task.get("priority"), "useLlm": task.get("useLlm", True),
        "governMode": task.get("governMode", "rule"), "status": task.get("status"),
        "createdAt": task.get("createdAt"), "executedAt": task.get("executedAt"),
        "acceptedAt": task.get("acceptedAt"), "rolledBackAt": task.get("rolledBackAt"),
        "terminationReason": task.get("terminationReason"),
        "rollbackReason": task.get("rollbackReason"),
        "resultSummary": task.get("resultSummary"),
        "proposalCounts": {
            "categoryAuto": len(cat_res.get("auto") or []),
            "categoryPending": len(cat_res.get("pending") or []),
            "attribute": len(attr_res.get("items") or []),
            "title": len(title_res.get("items") or []),
        } if task.get("results") else None,
        "sampleCount": len(task.get("sample") or []),
    }


def load_governance_task_summaries():
    """读取治理批次列表摘要，避免拉取完整 payload。"""
    if not mysql_enabled():
        return None
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `id`, `name`, `status`, `scope_type`, `scope_label`, `dimensions`, "
                "`sample_rate`, `rule_version`, `total`, `processed`, `progress`, "
                "`result_summary`, `created_at`, `executed_at`, `accepted_at`, `rolled_back_at`, "
                "`rollback_reason`, `termination_reason`, `summary_json` "
                "FROM governance_batch ORDER BY `created_at`, `id`"
            )
            out, seq = [], 0
            for (tid, name, status, scope_type, scope_label, dimensions, sample_rate,
                 rule_version, total, processed, progress, result_summary, created_at,
                 executed_at, accepted_at, rolled_back_at, rollback_reason,
                 termination_reason, summary_json) in cur.fetchall():
                try:
                    seq = max(seq, int(str(tid).rsplit("-", 1)[-1]))
                except Exception:
                    pass
                summary = None
                if summary_json:
                    try:
                        summary = json.loads(summary_json)
                    except Exception:
                        summary = None
                if not isinstance(summary, dict):
                    try:
                        dims = json.loads(dimensions) if isinstance(dimensions, str) else (dimensions or [])
                    except Exception:
                        dims = []
                    try:
                        result_sum = json.loads(result_summary) if isinstance(result_summary, str) else result_summary
                    except Exception:
                        result_sum = None
                    summary = {
                        "id": tid, "name": name, "dimensions": dims,
                        "scopeType": scope_type, "scopeLabel": scope_label,
                        "total": int(total or 0), "processed": int(processed or 0),
                        "progress": float(progress or 0), "ruleVersion": rule_version,
                        "window": "22:00-06:00", "sampleRate": float(sample_rate or 5),
                        "priority": "P2", "useLlm": True, "governMode": "rule",
                        "status": status, "createdAt": created_at, "executedAt": executed_at,
                        "acceptedAt": accepted_at, "rolledBackAt": rolled_back_at,
                        "terminationReason": termination_reason, "rollbackReason": rollback_reason,
                        "resultSummary": result_sum, "proposalCounts": None, "sampleCount": 0,
                    }
                out.append(summary)
            return {"seq": seq, "tasks": out}
    finally:
        conn.close()


def backfill_governance_task_summaries():
    """一次性把已有批次的 summary_json 补齐，不改动其他过程表。"""
    if not mysql_enabled():
        return 0
    doc = load_governance_tasks() or {}
    tasks = list(doc.get("tasks") or [])
    if not tasks:
        return 0
    conn = _connect()
    try:
        with conn.cursor() as cur:
            n = 0
            for task in tasks:
                tid = str((task or {}).get("id") or "").strip()
                if not tid:
                    continue
                cur.execute(
                    "UPDATE governance_batch SET `summary_json`=%s WHERE `id`=%s",
                    (json.dumps(_governance_task_summary(task), ensure_ascii=False), tid),
                )
                n += 1
            conn.commit()
            return n
    finally:
        conn.close()


def load_governance_tasks():
    """读取治理批次文档；未启用 MySQL 返回 None，带进程内缓存与治理版本失效。"""
    if not mysql_enabled():
        return None
    cached = _l1_get(CACHE_GOV_ALL)
    if cached is not None:
        return cached
    _ensure_governance_schema()
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `id`, `payload` FROM governance_batch ORDER BY `created_at`, `id`")
            tasks = []
            seq = 0
            for tid, payload in cur.fetchall():
                try:
                    obj = json.loads(payload) if isinstance(payload, str) else payload
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                tasks.append(obj)
                try:
                    seq = max(seq, int(str(tid).rsplit("-", 1)[-1]))
                except Exception:
                    pass
            out = {"seq": seq, "tasks": tasks}
            _l1_set(CACHE_GOV_ALL, out)
            return out
    finally:
        conn.close()


def save_governance_tasks(doc):
    """把治理批次文档同步到 MySQL 五张过程表；未启用 MySQL 返回 False。"""
    if not mysql_enabled():
        return False
    _ensure_governance_schema()
    doc = doc if isinstance(doc, dict) else {}
    tasks = list(doc.get("tasks") or [])
    now = _now_text()
    conn = _connect()
    try:
        conn.autocommit(False)
        with conn.cursor() as cur:
            for task in tasks:
                if not isinstance(task, dict):
                    continue
                tid = str(task.get("id") or "").strip()
                if not tid:
                    continue
                sample = list(task.get("sample") or [])
                total = len(sample)
                qualified = sum(1 for s in sample if s.get("conclusion") == "合格")
                pass_rate = (qualified / float(total)) if total else 0.0
                cur.execute(
                    "INSERT INTO governance_batch (`id`, `name`, `status`, `scope_type`, `scope_label`, "
                    "`dimensions`, `sample_rate`, `rule_version`, `total`, `processed`, `progress`, "
                    "`sample_pass_rate`, `result_summary`, `summary_json`, `created_at`, `executed_at`, `accepted_at`, "
                    "`rolled_back_at`, `rollback_reason`, `termination_reason`, `payload`, `updated_at`) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE `name`=VALUES(`name`), `status`=VALUES(`status`), "
                    "`scope_type`=VALUES(`scope_type`), `scope_label`=VALUES(`scope_label`), "
                    "`dimensions`=VALUES(`dimensions`), `sample_rate`=VALUES(`sample_rate`), "
                    "`rule_version`=VALUES(`rule_version`), `total`=VALUES(`total`), "
                    "`processed`=VALUES(`processed`), `progress`=VALUES(`progress`), "
                    "`sample_pass_rate`=VALUES(`sample_pass_rate`), `result_summary`=VALUES(`result_summary`), "
                    "`summary_json`=VALUES(`summary_json`), "
                    "`executed_at`=VALUES(`executed_at`), `accepted_at`=VALUES(`accepted_at`), "
                    "`rolled_back_at`=VALUES(`rolled_back_at`), `rollback_reason`=VALUES(`rollback_reason`), "
                    "`termination_reason`=VALUES(`termination_reason`), `payload`=VALUES(`payload`), "
                    "`updated_at`=VALUES(`updated_at`)",
                    (
                        tid, str(task.get("name") or "")[:255], str(task.get("status") or "")[:16],
                        str(task.get("scopeType") or "")[:16], str(task.get("scopeLabel") or "")[:255],
                        json.dumps(task.get("dimensions") or [], ensure_ascii=False),
                        float(task.get("sampleRate") or 5), str(task.get("ruleVersion") or "")[:32],
                        int(task.get("total") or 0), int(task.get("processed") or 0),
                        float(task.get("progress") or 0), float(pass_rate),
                        json.dumps(task.get("resultSummary"), ensure_ascii=False),
                        json.dumps(_governance_task_summary(task), ensure_ascii=False),
                        str(task.get("createdAt") or "")[:32], str(task.get("executedAt") or "")[:32],
                        str(task.get("acceptedAt") or "")[:32], str(task.get("rolledBackAt") or "")[:32],
                        str(task.get("rollbackReason") or "")[:500],
                        str(task.get("terminationReason") or "")[:500],
                        json.dumps(task, ensure_ascii=False), now[:32],
                    ),
                )
                for tbl in ("governance_batch_item", "governance_sample",
                            "governance_snapshot", "governance_log"):
                    cur.execute("DELETE FROM %s WHERE `batch_id`=%%s" % tbl, (tid,))
                for it in _gov_task_items(task):
                    cur.execute(
                        "INSERT INTO governance_batch_item (`batch_id`, `product_id`, `name`, "
                        "`change_type`, `before_json`, `after_json`, `source_layer`, `confidence`, "
                        "`auto_adopted`, `review_hint`, `payload`) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (tid, it["product_id"], it["name"], it["change_type"], it["before_json"],
                         it["after_json"], it["source_layer"], it["confidence"], it["auto_adopted"],
                         it["review_hint"], it["payload"]),
                    )
                for s in sample:
                    pid = str(s.get("id") or "").strip()
                    if not pid:
                        continue
                    cur.execute(
                        "INSERT INTO governance_sample (`batch_id`, `product_id`, `dimensions`, "
                        "`conclusion`, `note`, `judged_at`, `judged_by`, `payload`) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
                        "ON DUPLICATE KEY UPDATE `dimensions`=VALUES(`dimensions`), "
                        "`conclusion`=VALUES(`conclusion`), `note`=VALUES(`note`), "
                        "`judged_at`=VALUES(`judged_at`), `judged_by`=VALUES(`judged_by`), "
                        "`payload`=VALUES(`payload`)",
                        (tid, pid, json.dumps(s.get("dimensions") or [], ensure_ascii=False),
                         str(s.get("conclusion") or "待判定")[:16], str(s.get("note") or "")[:255],
                         str(s.get("judgedAt") or "")[:32], str(s.get("judgedBy") or "")[:64],
                         json.dumps(s, ensure_ascii=False)),
                    )
                for snap in list(task.get("snapshot") or []):
                    pid = str(snap.get("id") or "").strip()
                    if not pid:
                        continue
                    cur.execute(
                        "INSERT INTO governance_snapshot (`batch_id`, `product_id`, `snapshot_json`) "
                        "VALUES (%s,%s,%s)",
                        (tid, pid, json.dumps(snap, ensure_ascii=False)),
                    )
                for log in list(task.get("logs") or []):
                    if not isinstance(log, dict):
                        continue
                    cur.execute(
                        "INSERT INTO governance_log (`batch_id`, `at`, `text`) VALUES (%s,%s,%s)",
                        (tid, str(log.get("at") or "")[:32], str(log.get("text") or "")),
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
    _cache_del(CACHE_GOV_ALL)
    return True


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

