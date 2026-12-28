# -*- coding: utf-8 -*-
"""系统用户、会话与菜单/按钮级权限。

权威数据存 MySQL（sys_user / sys_user_permission / sys_session），
权限目录以代码为准，由本文件下发前端渲染菜单与按钮勾选树。
所有后台接口由网关统一验令牌，令牌由本模块签发与校验。
"""
import datetime
import hashlib
import hmac
import os
import secrets
import threading
import time

# 权限目录：模块 -> 菜单 -> 按钮。code 全系统唯一，前端菜单与按钮按 code 管控。
PERMISSION_CATALOG = [
    {
        "key": "workspace", "label": "工作台",
        "menus": [
            {"code": "menu:overview", "name": "工作台驾驶舱", "buttons": [
                {"code": "btn:overview:changelog", "name": "查看更新日志"},
                {"code": "btn:overview:detail", "name": "查看运行指标详情"},
            ]},
        ],
    },
    {
        "key": "service", "label": "客服中心",
        "menus": [
            {"code": "menu:service", "name": "客服配置", "buttons": [
                {"code": "btn:service:save", "name": "保存客服配置"},
                {"code": "btn:service:dict", "name": "编辑预处理与识别词典"},
                {"code": "btn:service:intent", "name": "新增与删除意图"},
            ]},
            {"code": "menu:conversations", "name": "对话管理", "buttons": [
                {"code": "btn:conversations:detail", "name": "查看对话详情"},
                {"code": "btn:conversations:query", "name": "查询与重置对话"},
            ]},
        ],
    },
    {
        "key": "product", "label": "商品中心",
        "menus": [
            {"code": "menu:products", "name": "商品库", "buttons": [
                {"code": "btn:products:import", "name": "导入商品与下载模板"},
                {"code": "btn:products:detail", "name": "查看商品详情"},
                {"code": "btn:products:query", "name": "查询与重置商品"},
            ]},
            {"code": "menu:category-standards", "name": "品类标准", "buttons": [
                {"code": "btn:category-standards:import", "name": "导入类目属性表"},
                {"code": "btn:category-standards:rollback", "name": "回滚本体导入批次"},
                {"code": "btn:category-standards:query", "name": "查询与重置品类"},
            ]},
            {"code": "menu:governance", "name": "商品治理", "buttons": [
                {"code": "btn:governance:config", "name": "保存治理配置并执行治理"},
                {"code": "btn:governance:task", "name": "创建与执行治理任务"},
                {"code": "btn:governance:adopt", "name": "采纳与回填治理建议"},
                {"code": "btn:governance:rollback", "name": "放弃批次与整批回退"},
                {"code": "btn:governance:generate", "name": "批量生成标题候选"},
                {"code": "btn:governance:query", "name": "查询与重置治理数据"},
            ]},
        ],
    },
    {
        "key": "orchestration", "label": "编排中心",
        "menus": [
            {"code": "menu:kb", "name": "知识库", "buttons": [
                {"code": "btn:kb:save", "name": "保存知识库"},
                {"code": "btn:kb:delete", "name": "删除知识条目"},
                {"code": "btn:kb:search", "name": "检索知识库"},
            ]},
            {"code": "menu:tools", "name": "工具中心", "buttons": [
                {"code": "btn:tools:save", "name": "保存工具配置"},
                {"code": "btn:tools:test", "name": "运行工具测试"},
                {"code": "btn:tools:query", "name": "查询与重置工具"},
            ]},
            {"code": "menu:agents", "name": "智能体管理", "buttons": [
                {"code": "btn:agents:save", "name": "保存智能体配置"},
                {"code": "btn:agents:preview", "name": "生成提示词预览"},
                {"code": "btn:agents:entry", "name": "配置客服与围棋入口"},
            ]},
            {"code": "menu:skills", "name": "技能中心", "buttons": [
                {"code": "btn:skills:save", "name": "保存技能编排"},
                {"code": "btn:skills:delete", "name": "删除技能"},
                {"code": "btn:skills:run", "name": "试运行技能编排"},
            ]},
        ],
    },
    {
        "key": "system", "label": "系统管理",
        "menus": [
            {"code": "menu:users", "name": "用户管理", "buttons": [
                {"code": "btn:users:create", "name": "创建系统用户"},
                {"code": "btn:users:edit", "name": "编辑与启停系统用户"},
                {"code": "btn:users:reset_password", "name": "重置用户密码"},
            ]},
            {"code": "menu:permissions", "name": "权限管理", "buttons": [
                {"code": "btn:permissions:view", "name": "查看用户权限"},
                {"code": "btn:permissions:save", "name": "保存权限配置"},
            ]},
            {"code": "menu:connectors", "name": "连接器", "buttons": [
                {"code": "btn:connectors:save", "name": "保存连接器配置"},
                {"code": "btn:connectors:push", "name": "发送消息与事件推送"},
            ]},
        ],
    },
]

ALL_PERMS = [m["code"] for mod in PERMISSION_CATALOG for m in mod["menus"]]
MENU_PERMS = set(ALL_PERMS)
BUTTON_PERMS = {b["code"] for mod in PERMISSION_CATALOG for m in mod["menus"] for b in m["buttons"]}
ALL_PERMS = MENU_PERMS | BUTTON_PERMS

# 视图 -> 菜单权限码
VIEW_MENU_PERM = {
    "overview": "menu:overview",
    "service": "menu:service",
    "conversations": "menu:conversations",
    "products": "menu:products",
    "category-standards": "menu:category-standards",
    "governance": "menu:governance",
    "kb": "menu:kb",
    "tools": "menu:tools",
    "agents": "menu:agents",
    "skills": "menu:skills",
    "users": "menu:users",
    "permissions": "menu:permissions",
    "connectors": "menu:connectors",
}

# 网关 API 权限映射：按路径前缀与方法要求权限码（任一满足即可）。
# 前缀长的排前面；未列出的后台接口只需登录即可访问；公开接口见 gateway.PUBLIC_API。
API_PERM_RULES = (
    # 系统管理
    ("/api/users/password", "POST", ("btn:users:reset_password",)),
    ("/api/users", "POST", ("btn:users:create",)),
    ("/api/users", "PUT", ("btn:users:edit",)),
    ("/api/users", "DELETE", ("btn:users:edit",)),
    ("/api/users", "GET", ("menu:users",)),
    ("/api/permissions/catalog", "GET", ("btn:permissions:view", "btn:permissions:save")),
    ("/api/permissions", "GET", ("btn:permissions:view", "btn:permissions:save")),
    ("/api/permissions", "POST", ("btn:permissions:save",)),
    # 连接器：Caddy 直反代 connector_service，鉴权规则在此统一定义
    ("/api/connectors/messages", "GET", ("menu:connectors",)),
    ("/api/connectors/test", "POST", ("btn:connectors:save",)),
    ("/api/connectors/send", "POST", ("btn:connectors:push",)),
    ("/api/connectors/event", "POST", ("btn:connectors:push",)),
    ("/api/connectors", "GET", ("menu:connectors",)),
    ("/api/connectors", "PUT", ("btn:connectors:save",)),
    # 工作台
    ("/api/changelog", "GET", ("btn:overview:changelog",)),
    # 对话管理
    ("/api/conversations/detail", "GET", ("btn:conversations:detail", "menu:conversations")),
    ("/api/conversations", "GET", ("menu:conversations",)),
    ("/api/conversations", "POST", ("btn:conversations:query",)),
    ("/api/conversations", "DELETE", ("btn:conversations:query",)),
    # 工具中心与智能体
    ("/api/tool/test", "POST", ("btn:tools:test",)),
    ("/api/tool/usage", "GET", ("menu:tools", "btn:tools:query")),
    ("/api/tools", "GET", ("menu:tools", "btn:tools:query")),
    # 技能中心：编排维护按按钮权限，试运行与查看按菜单权限
    ("/api/skills/preview", "POST", ("menu:skills", "btn:skills:run")),
    ("/api/skills/usage", "GET", ("menu:skills", "btn:skills:save")),
    ("/api/skills", "GET", ("menu:skills", "btn:skills:save")),
    ("/api/skills", "POST", ("btn:skills:save",)),
    ("/api/skills", "PUT", ("btn:skills:save",)),
    ("/api/skills", "DELETE", ("btn:skills:delete",)),
    ("/api/tools", "POST", ("btn:tools:save",)),
    ("/api/tools", "PUT", ("btn:tools:save",)),
    ("/api/tools", "DELETE", ("btn:tools:save",)),
    ("/api/agent/preview", "POST", ("btn:agents:preview",)),
    ("/api/config", "POST", ("btn:service:save", "btn:agents:save", "btn:agents:entry", "btn:tools:save")),
    # 知识库与文件
    ("/api/file/list", "GET", ("menu:kb", "btn:kb:save", "btn:kb:delete")),
    ("/api/file/status", "GET", ("menu:kb", "btn:kb:save")),
    ("/api/file/download", "GET", ("menu:kb", "btn:kb:save")),
    ("/api/file/preview", "GET", ("menu:kb", "btn:kb:save")),
    ("/api/file/reparse", "POST", ("btn:kb:save",)),
    ("/api/file/upload", "POST", ("btn:kb:save",)),
    ("/api/file", "POST", ("btn:kb:save",)),
    ("/api/file", "DELETE", ("btn:kb:delete",)),
    ("/api/doc/search", "GET", ("btn:kb:search", "menu:kb")),
    ("/api/kb/search", "GET", ("btn:kb:search", "menu:kb")),
    ("/api/ontology/search", "GET", ("btn:kb:search", "menu:kb")),
    ("/api/ontology/list", "GET", ("btn:kb:search", "menu:kb")),
    # 知识库 Wiki：留言面向具备知识库菜单权限的用户，库与文档维护按按钮权限控制
    ("/api/kb/wiki/comments", "POST", ("menu:kb",)),
    ("/api/kb/wiki/comments", "DELETE", ("menu:kb",)),
    ("/api/kb/wiki", "GET", ("menu:kb", "btn:kb:search")),
    ("/api/kb/wiki", "POST", ("btn:kb:save",)),
    ("/api/kb/wiki", "PUT", ("btn:kb:save",)),
    ("/api/kb/wiki", "DELETE", ("btn:kb:delete",)),
    ("/api/kb", "GET", ("menu:kb",)),
    ("/api/kb", "POST", ("btn:kb:save",)),
    ("/api/kb", "DELETE", ("btn:kb:delete",)),
    # 商品治理写接口
    ("/api/products/governance/attrs/fill", "POST", ("btn:governance:adopt", "btn:governance:config")),
    ("/api/products/governance/attrs/rerun_ai", "POST", ("btn:governance:generate", "btn:governance:config")),
    ("/api/products/governance/tasks/create", "POST", ("btn:governance:task",)),
    ("/api/products/governance/tasks/accept", "POST", ("btn:governance:adopt",)),
    ("/api/products/governance/tasks/rollback", "POST", ("btn:governance:rollback",)),
    ("/api/products/governance/tasks/terminate", "POST", ("btn:governance:rollback", "btn:governance:task")),
    ("/api/products/governance/tasks/run", "POST", ("btn:governance:task",)),
    ("/api/products/governance/tasks/judge", "POST", ("btn:governance:task",)),
    ("/api/products/governance/category/auto_accept", "POST", ("btn:governance:adopt", "btn:governance:config")),
    ("/api/products/governance/category/commit", "POST", ("btn:governance:adopt", "btn:governance:config")),
    ("/api/products/governance/category/review", "POST", ("btn:governance:adopt", "btn:governance:config")),
    ("/api/products/governance/anomalies/action", "POST", ("btn:governance:config",)),
    ("/api/products/governance/apply", "POST", ("btn:governance:config",)),
    ("/api/products/governance/preview", "POST", ("btn:governance:config",)),
    ("/api/products/governance/extract", "POST", ("btn:governance:generate", "btn:governance:config")),
    ("/api/products/governance/titles/generate", "POST", ("btn:governance:generate",)),
    ("/api/products/governance/titles/adopt", "POST", ("btn:governance:adopt",)),
    ("/api/products/governance/titles/rollback", "POST", ("btn:governance:rollback",)),
    # 品类本体写接口
    ("/api/products/ontology/import/commit", "POST", ("btn:category-standards:import",)),
    ("/api/products/ontology/import/preview", "POST", ("btn:category-standards:import", "btn:category-standards:query")),
    ("/api/products/ontology/import/rollback", "POST", ("btn:category-standards:rollback",)),
    # 商品写接口
    ("/api/embeddings/rebuild", "POST", ("btn:products:import",)),
    ("/api/products/import/preview", "POST", ("btn:products:import", "btn:products:query")),
    ("/api/products/import", "POST", ("btn:products:import",)),
    # 读接口（按菜单放行）
    ("/api/products/governance", "GET", ("menu:governance", "btn:governance:query")),
    ("/api/products/ontology", "GET", ("menu:category-standards", "btn:category-standards:query")),
    ("/api/products/import", "GET", ("btn:products:import", "menu:products")),
    ("/api/products/detail", "GET", ("btn:products:detail", "menu:products")),
    ("/api/products/image", "GET", ("btn:products:detail", "menu:products")),
    ("/api/products/template", "GET", ("btn:products:import", "menu:products")),
    ("/api/products/categories", "GET", ("menu:category-standards", "menu:products")),
    ("/api/products/open", "GET", ("menu:products",)),
    ("/api/products", "GET", ("menu:products", "btn:products:query")),
)

INIT_USERS = ("moxie22", "zkk-bot")
# 初始口令支持部署时通过环境变量覆盖；已存在账号的口令不受影响。
INIT_PASSWORD = os.environ.get("INIT_PASSWORD", "123456")
SESSION_TTL = 6 * 3600
SESSION_IDLE_TTL = 2 * 3600
_PBKDF2_ROUNDS = 120000
# 密码强度：不少于 10 位、同时含字母与数字，且不得为常见弱口令。
WEAK_PASSWORDS = frozenset((
    "123456", "12345678", "123456789", "1234567890", "111111", "000000",
    "password", "password123", "admin", "admin123", "qwerty", "abc123",
    "moxie22", "zkk-bot", "iloveyou", "888888", "666666",
))


def validate_password_strength(password):
    """校验新建与重置密码强度，不合格抛 ValueError。"""
    pwd = str(password or "")
    if len(pwd) < 10 or len(pwd) > 64:
        raise ValueError("密码长度需为 10–64 位")
    if not (any(c.isalpha() for c in pwd) and any(c.isdigit() for c in pwd)):
        raise ValueError("密码需同时包含字母与数字")
    if pwd.lower() in WEAK_PASSWORDS:
        raise ValueError("密码过于简单，请更换")
    return pwd

# 登录失败限流：按来源 IP 统计，5 分钟内失败 10 次锁定 5 分钟，阻断口令爆破
LOGIN_MAX_FAILS = 10
LOGIN_WINDOW = 300
LOGIN_LOCK_SECS = 300
_LOGIN_FAILS = {}
_LOGIN_LOCK = threading.Lock()


def login_allowed(key):
    """返回 (是否允许尝试, 剩余锁定秒数)。"""
    now = time.time()
    with _LOGIN_LOCK:
        item = _LOGIN_FAILS.get(key)
        if not item:
            return True, 0
        fails, first, lock_until = item
        if lock_until > now:
            return False, int(lock_until - now)
        if now - first > LOGIN_WINDOW:
            _LOGIN_FAILS.pop(key, None)
        return True, 0


def note_login_failure(key):
    now = time.time()
    with _LOGIN_LOCK:
        fails, first, lock_until = _LOGIN_FAILS.get(key, (0, now, 0))
        if lock_until > now:
            return
        if now - first > LOGIN_WINDOW:
            fails, first = 0, now
        fails += 1
        _LOGIN_FAILS[key] = (fails, first, now + LOGIN_LOCK_SECS if fails >= LOGIN_MAX_FAILS else 0)


def clear_login_fails(key):
    with _LOGIN_LOCK:
        _LOGIN_FAILS.pop(key, None)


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


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ROUNDS)
    return "pbkdf2_sha256$%d$%s$%s" % (_PBKDF2_ROUNDS, salt, digest.hex())


def verify_password(password, stored):
    try:
        algo, rounds, salt, hexdigest = str(stored).split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt.encode("utf-8"), int(rounds))
        return hmac.compare_digest(digest.hex(), hexdigest)
    except Exception:
        return False


DDL = (
    """CREATE TABLE IF NOT EXISTS sys_user (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `username` VARCHAR(64) NOT NULL UNIQUE,
        `password_hash` VARCHAR(255) NOT NULL DEFAULT '',
        `display_name` VARCHAR(64) NOT NULL DEFAULT '',
        `status` TINYINT NOT NULL DEFAULT 1,
        `created_at` VARCHAR(24) NOT NULL DEFAULT '',
        `updated_at` VARCHAR(24) NOT NULL DEFAULT '',
        `last_login_at` VARCHAR(24) NOT NULL DEFAULT ''
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS sys_user_permission (
        `user_id` INT NOT NULL,
        `perm_code` VARCHAR(96) NOT NULL,
        `created_at` VARCHAR(24) NOT NULL DEFAULT '',
        PRIMARY KEY (`user_id`, `perm_code`),
        KEY `idx_perm_code` (`perm_code`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS sys_session (
        `token_hash` VARCHAR(64) NOT NULL PRIMARY KEY,
        `user_id` INT NOT NULL,
        `created_at` VARCHAR(24) NOT NULL DEFAULT '',
        `expires_at` INT NOT NULL DEFAULT 0,
        KEY `idx_session_user` (`user_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
)

# 登录审计写运行态挂载卷，不依赖数据库建表权限
AUDIT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "data", "auth_audit.log")
IDLE_KEY_PREFIX = "sys:idle:"


def log_login(username, client_ip, result, reason=""):
    """记录登录审计（成功/失败/锁定）；写入失败不影响登录主流程。"""
    import json
    line = json.dumps({
        "at": _now(),
        "username": str(username or "")[:64],
        "ip": str(client_ip or "")[:64],
        "result": str(result)[:16],
        "reason": str(reason or "")[:128],
    }, ensure_ascii=False)
    print("[AUDIT] " + line, flush=True)
    try:
        os.makedirs(os.path.dirname(AUDIT_FILE), exist_ok=True)
        with open(AUDIT_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def log_security_event(username, client_ip, action, detail=""):
    """记录越权拒绝等安全事件，与登录审计共用同一日志文件。"""
    import json
    line = json.dumps({
        "at": _now(),
        "username": str(username or "")[:64],
        "ip": str(client_ip or "")[:64],
        "result": str(action)[:16],
        "reason": str(detail or "")[:160],
    }, ensure_ascii=False)
    print("[SECURITY] " + line, flush=True)
    try:
        os.makedirs(os.path.dirname(AUDIT_FILE), exist_ok=True)
        with open(AUDIT_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def init_auth():
    """建表并初始化两个系统账号，重复执行不覆盖已有口令与权限。"""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            for sql in DDL:
                cur.execute(sql)
            now = _now()
            for username in INIT_USERS:
                cur.execute("SELECT id FROM sys_user WHERE username=%s", (username,))
                row = cur.fetchone()
                if row:
                    uid = row[0]
                else:
                    cur.execute(
                        "INSERT INTO sys_user (`username`,`password_hash`,`display_name`,`status`,`created_at`,`updated_at`) "
                        "VALUES (%s,%s,%s,1,%s,%s)",
                        (username, hash_password(INIT_PASSWORD), username, now, now),
                    )
                    uid = cur.lastrowid
                # 初始化账号补齐全权限（只增不删，保留管理员后续调整）
                for code in ALL_PERMS:
                    cur.execute(
                        "INSERT IGNORE INTO sys_user_permission (`user_id`,`perm_code`,`created_at`) VALUES (%s,%s,%s)",
                        (uid, code, now),
                    )
    finally:
        conn.close()
    return True


def grant_init_permissions():
    """为初始化账号补齐权限目录中的新增权限，不依赖建表 DDL，只增不删。"""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            now = _now()
            for username in INIT_USERS:
                cur.execute("SELECT id FROM sys_user WHERE username=%s", (username,))
                row = cur.fetchone()
                if not row:
                    continue
                uid = row[0]
                for code in ALL_PERMS:
                    cur.execute(
                        "INSERT IGNORE INTO sys_user_permission (`user_id`,`perm_code`,`created_at`) VALUES (%s,%s,%s)",
                        (uid, code, now),
                    )
    finally:
        conn.close()
    return True


def enforce_session_ttl():
    """将历史会话的绝对到期时间收紧到 SESSION_TTL，确保 6 小时强制重登立即生效。"""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT token_hash, created_at, expires_at FROM sys_session")
            for token_hash, created_at, expires_at in cur.fetchall():
                try:
                    created_ts = int(datetime.datetime.strptime(
                        str(created_at or "")[:19], "%Y-%m-%d %H:%M:%S").timestamp())
                except (TypeError, ValueError):
                    continue
                cap = created_ts + SESSION_TTL
                if int(expires_at or 0) > cap:
                    cur.execute("UPDATE sys_session SET expires_at=%s WHERE token_hash=%s",
                                (cap, token_hash))
    except Exception:
        pass
    finally:
        conn.close()


def _user_perms(cur, user_id):
    cur.execute("SELECT perm_code FROM sys_user_permission WHERE user_id=%s", (user_id,))
    return {r[0] for r in cur.fetchall() if r[0] in ALL_PERMS}


def _user_out(row, perms):
    return {
        "id": row[0],
        "username": row[1],
        "display_name": row[2] or row[1],
        "status": int(row[3]),
        "created_at": row[4] or "",
        "last_login_at": row[5] or "",
        "permissions": sorted(perms),
        "is_init": row[1] in INIT_USERS,
    }


def authenticate(username, password):
    username = str(username or "").strip()
    password = str(password or "")
    if not username or not password:
        return None
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,username,display_name,status,password_hash,created_at,last_login_at "
                "FROM sys_user WHERE username=%s", (username,)
            )
            row = cur.fetchone()
            if not row or int(row[3]) != 1 or not verify_password(password, row[4]):
                return None
            perms = _user_perms(cur, row[0])
            cur.execute("UPDATE sys_user SET last_login_at=%s WHERE id=%s", (_now(), row[0]))
            return _user_out((row[0], row[1], row[2], row[3], row[4], row[5], row[6]), perms)
    finally:
        conn.close()


def _token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            now_ts = int(time.time())
            cur.execute(
                "INSERT INTO sys_session (`token_hash`,`user_id`,`created_at`,`expires_at`) "
                "VALUES (%s,%s,%s,%s)",
                (_token_hash(token), user_id, _now(), now_ts + SESSION_TTL),
            )
            cur.execute("DELETE FROM sys_session WHERE expires_at < %s", (now_ts,))
    finally:
        conn.close()
    # Redis 记录空闲窗口；Redis 不可用时退回到绝对有效期
    try:
        import db
        client = db._redis()
        if client is not None:
            client.setex(IDLE_KEY_PREFIX + _token_hash(token), SESSION_IDLE_TTL, "1")
    except Exception:
        pass
    return token


def get_session(token):
    if not token or len(token) > 256:
        return None
    token_hash = _token_hash(token)
    try:
        import db
        client = db._redis()
        if client is not None and client.get(IDLE_KEY_PREFIX + token_hash) is None:
            conn = _connect()
            try:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM sys_session WHERE token_hash=%s", (token_hash,))
            finally:
                conn.close()
            return None
    except Exception:
        client = None
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT u.id,u.username,u.display_name,u.status,u.created_at,u.last_login_at,s.expires_at "
                "FROM sys_session s JOIN sys_user u ON u.id=s.user_id "
                "WHERE s.token_hash=%s", (token_hash,)
            )
            row = cur.fetchone()
            if not row or int(row[6]) < int(time.time()) or int(row[3]) != 1:
                return None
            if client is not None:
                try:
                    client.expire(IDLE_KEY_PREFIX + token_hash, SESSION_IDLE_TTL)
                except Exception:
                    pass
            return _user_out(row[:6], _user_perms(cur, row[0]))
    finally:
        conn.close()


def delete_session(token):
    if not token:
        return True
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM sys_session WHERE token_hash=%s", (_token_hash(token),))
    finally:
        conn.close()
    try:
        import db
        client = db._redis()
        if client is not None:
            client.delete(IDLE_KEY_PREFIX + _token_hash(token))
    except Exception:
        pass
    return True


def invalidate_user_sessions(user_id):
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM sys_session WHERE user_id=%s", (int(user_id),))
    finally:
        conn.close()
    return True


def list_users():
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,username,display_name,status,created_at,last_login_at "
                "FROM sys_user ORDER BY id ASC"
            )
            rows = cur.fetchall()
            out = []
            for row in rows:
                perms = _user_perms(cur, row[0])
                out.append(_user_out((row[0], row[1], row[2], row[3], row[4], row[5]), perms))
            return out
    finally:
        conn.close()


def create_user(username, password, display_name="", status=1, permissions=None):
    username = str(username or "").strip()
    password = str(password or "")
    display_name = str(display_name or "").strip() or username
    if not username or len(username) > 64:
        raise ValueError("账户名不能为空且不超过 64 个字符")
    validate_password_strength(password)
    now = _now()
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM sys_user WHERE username=%s", (username,))
            if cur.fetchone():
                raise ValueError("账户名已存在")
            cur.execute(
                "INSERT INTO sys_user (`username`,`password_hash`,`display_name`,`status`,`created_at`,`updated_at`) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (username, hash_password(password), display_name, 1 if status else 0, now, now),
            )
            uid = cur.lastrowid
            for code in (permissions if permissions is not None else []):
                if code in ALL_PERMS:
                    cur.execute(
                        "INSERT IGNORE INTO sys_user_permission (`user_id`,`perm_code`,`created_at`) VALUES (%s,%s,%s)",
                        (uid, str(code), now),
                    )
            return _user_out((uid, username, display_name, 1 if status else 0, now, ""),
                             _user_perms(cur, uid))
    finally:
        conn.close()


def update_user(uid, display_name=None, status=None, password=None):
    uid = int(uid)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,username,display_name,status,created_at,last_login_at FROM sys_user WHERE id=%s", (uid,)
            )
            row = cur.fetchone()
            if not row:
                raise ValueError("用户不存在")
            name = row[2] if display_name is None else str(display_name).strip() or row[1]
            st = int(row[3]) if status is None else (1 if status else 0)
            if st == 0 and row[1] in INIT_USERS:
                raise ValueError("初始化账号不可停用")
            if password:
                pwd = validate_password_strength(password)
                cur.execute(
                    "UPDATE sys_user SET display_name=%s,status=%s,password_hash=%s,updated_at=%s WHERE id=%s",
                    (name, st, hash_password(pwd), _now(), uid),
                )
            else:
                cur.execute(
                    "UPDATE sys_user SET display_name=%s,status=%s,updated_at=%s WHERE id=%s",
                    (name, st, _now(), uid),
                )
            return _user_out((uid, row[1], name, st, row[4], row[5]), _user_perms(cur, uid))
    finally:
        conn.close()


def delete_user(uid):
    uid = int(uid)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT username FROM sys_user WHERE id=%s", (uid,))
            row = cur.fetchone()
            if not row:
                raise ValueError("用户不存在")
            if row[0] in INIT_USERS:
                raise ValueError("初始化账号不可删除")
            cur.execute("DELETE FROM sys_user_permission WHERE user_id=%s", (uid,))
            cur.execute("DELETE FROM sys_session WHERE user_id=%s", (uid,))
            cur.execute("DELETE FROM sys_user WHERE id=%s", (uid,))
    finally:
        conn.close()
    return True


def get_user_permissions(username):
    username = str(username or "").strip()
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,username,display_name,status,created_at,last_login_at FROM sys_user WHERE username=%s",
                (username,)
            )
            row = cur.fetchone()
            if not row:
                raise ValueError("用户不存在")
            return _user_out(row, _user_perms(cur, row[0]))
    finally:
        conn.close()


def set_user_permissions(username, permissions):
    username = str(username or "").strip()
    codes = [str(c) for c in (permissions or []) if str(c) in ALL_PERMS]
    now = _now()
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id,username,display_name,status,created_at,last_login_at FROM sys_user WHERE username=%s",
                        (username,))
            row = cur.fetchone()
            if not row:
                raise ValueError("用户不存在")
            uid = row[0]
            cur.execute("DELETE FROM sys_user_permission WHERE user_id=%s", (uid,))
            for code in sorted(set(codes)):
                cur.execute(
                    "INSERT INTO sys_user_permission (`user_id`,`perm_code`,`created_at`) VALUES (%s,%s,%s)",
                    (uid, code, now),
                )
            # 权限变更后强制该用户重新登录
            cur.execute("DELETE FROM sys_session WHERE user_id=%s", (uid,))
            return _user_out(row, _user_perms(cur, uid))
    finally:
        conn.close()


def required_permissions(path, method):
    """按 API 路径与方法返回所需权限码集合；未命中返回 None（仅需登录）。"""
    method = (method or "GET").upper()
    for prefix, rule_method, codes in API_PERM_RULES:
        if method == rule_method and (path == prefix or path.startswith(prefix + "/")):
            return set(codes)
    return None
