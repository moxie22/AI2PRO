# -*- coding: utf-8 -*-
"""系统用户、角色、会话与菜单/按钮级权限。

权威数据存 MySQL（sys_user / sys_role / sys_role_permission / sys_user_role / sys_session），
权限目录以代码为准，由本文件下发前端渲染菜单与按钮勾选树。
权限来源：用户 → 角色 → 权限码；旧表 sys_user_permission 仅保留作回退兼容，不参与判定。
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
            {"code": "menu:roles", "name": "角色管理", "buttons": [
                {"code": "btn:roles:create", "name": "创建角色"},
                {"code": "btn:roles:edit", "name": "编辑角色"},
                {"code": "btn:roles:delete", "name": "删除角色"},
            ]},
            {"code": "menu:permissions", "name": "权限管理", "buttons": [
                {"code": "btn:permissions:view", "name": "查看用户权限"},
                {"code": "btn:permissions:save", "name": "保存权限配置"},
            ]},
            {"code": "menu:widget-skin", "name": "悬浮球形象", "buttons": [
                {"code": "btn:widget-skin:save", "name": "保存与发布悬浮球形象"},
            ]},
            {"code": "menu:system-config", "name": "系统配置", "buttons": [
                {"code": "btn:system-config:save", "name": "保存全局站点配置"},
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
    "roles": "menu:roles",
    "permissions": "menu:permissions",
    "widget-skin": "menu:widget-skin",
    "system-config": "menu:system-config",
    "connectors": "menu:connectors",
}

# 网关 API 权限映射：按路径前缀与方法要求权限码（任一满足即可）。
# 前缀长的排前面；未列出的后台接口只需登录即可访问；公开接口见 gateway.PUBLIC_API。
API_PERM_RULES = (
    # 系统管理
    ("/api/users/password", "POST", ("btn:users:reset_password",)),
    ("/api/users/roles", "POST", ("btn:users:edit",)),
    ("/api/users", "POST", ("btn:users:create",)),
    ("/api/users", "PUT", ("btn:users:edit",)),
    ("/api/users", "DELETE", ("btn:users:edit",)),
    ("/api/users", "GET", ("menu:users",)),
    ("/api/roles/permissions", "POST", ("btn:permissions:save",)),
    ("/api/roles", "GET", ("menu:roles", "menu:users", "menu:permissions")),
    ("/api/roles", "POST", ("btn:roles:create",)),
    ("/api/roles", "PUT", ("btn:roles:edit",)),
    ("/api/roles", "DELETE", ("btn:roles:delete",)),
    ("/api/permissions/catalog", "GET", ("menu:roles", "menu:permissions",
                                         "btn:permissions:view", "btn:permissions:save")),
    ("/api/permissions", "GET", ("btn:permissions:view", "btn:permissions:save")),
    ("/api/permissions", "POST", ("btn:permissions:save",)),
    # 悬浮球形象：GET 公开读取，写操作需后台按钮权限
    ("/api/widget-skin", "POST", ("btn:widget-skin:save",)),
    ("/api/widget-skin", "DELETE", ("btn:widget-skin:save",)),
    # 系统配置：GET 公开读取（首页名称与视频），写操作需后台按钮权限
    ("/api/site-config", "POST", ("btn:system-config:save",)),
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
    ("/api/kb/wiki/upload", "POST", ("btn:kb:save",)),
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


def _session_ttl():
    try:
        import site_config
        return int(site_config.runtime("session_ttl_hours", 6)) * 3600
    except Exception:
        return SESSION_TTL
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
LOGIN_FAIL_MAX_KEYS = 5000
_LOGIN_FAILS = {}
_LOGIN_LOCK = threading.Lock()


def _prune_login_fails(now):
    """清理过期与超量失败记录，避免大量不同来源 IP 堆积耗尽内存。"""
    if len(_LOGIN_FAILS) <= LOGIN_FAIL_MAX_KEYS:
        return
    for k, (_, first, lock_until) in list(_LOGIN_FAILS.items()):
        if lock_until <= now and now - first > LOGIN_WINDOW:
            _LOGIN_FAILS.pop(k, None)
    excess = len(_LOGIN_FAILS) - LOGIN_FAIL_MAX_KEYS
    if excess > 0:
        for k in sorted(_LOGIN_FAILS, key=lambda x: _LOGIN_FAILS[x][1])[:excess]:
            _LOGIN_FAILS.pop(k, None)


def login_allowed(key):
    """返回 (是否允许尝试, 剩余锁定秒数)。"""
    now = time.time()
    with _LOGIN_LOCK:
        _prune_login_fails(now)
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
        _prune_login_fails(now)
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
        `last_login_at` VARCHAR(24) NOT NULL DEFAULT '',
        `avatar_file_id` INT NULL DEFAULT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS sys_user_permission (
        `user_id` INT NOT NULL,
        `perm_code` VARCHAR(96) NOT NULL,
        `created_at` VARCHAR(24) NOT NULL DEFAULT '',
        PRIMARY KEY (`user_id`, `perm_code`),
        KEY `idx_perm_code` (`perm_code`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS sys_role (
        `id` INT AUTO_INCREMENT PRIMARY KEY,
        `name` VARCHAR(64) NOT NULL UNIQUE,
        `description` VARCHAR(255) NOT NULL DEFAULT '',
        `is_builtin` TINYINT NOT NULL DEFAULT 0,
        `created_at` VARCHAR(24) NOT NULL DEFAULT '',
        `updated_at` VARCHAR(24) NOT NULL DEFAULT ''
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS sys_role_permission (
        `role_id` INT NOT NULL,
        `perm_code` VARCHAR(96) NOT NULL,
        `created_at` VARCHAR(24) NOT NULL DEFAULT '',
        PRIMARY KEY (`role_id`, `perm_code`),
        KEY `idx_role_perm_code` (`perm_code`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS sys_user_role (
        `user_id` INT NOT NULL,
        `role_id` INT NOT NULL,
        `created_at` VARCHAR(24) NOT NULL DEFAULT '',
        PRIMARY KEY (`user_id`, `role_id`),
        KEY `idx_user_role_role` (`role_id`)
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


BUILTIN_ROLE_NAME = "系统管理员"


def _system_perm_codes():
    """系统管理模块下的全部权限码，用于内置角色保护校验。"""
    codes = set()
    for mod in PERMISSION_CATALOG:
        if mod.get("key") != "system":
            continue
        for menu in mod.get("menus") or []:
            codes.add(menu["code"])
            codes.update(b["code"] for b in (menu.get("buttons") or []))
    return codes


def _ensure_builtin_admin_role(cur, now=None):
    """确保内置「系统管理员」角色存在并补齐权限目录全部权限，返回角色 id。幂等。"""
    now = now or _now()
    cur.execute("SELECT id FROM sys_role WHERE is_builtin=1 ORDER BY id LIMIT 1")
    row = cur.fetchone()
    if row:
        rid = row[0]
    else:
        cur.execute("SELECT id FROM sys_role WHERE name=%s", (BUILTIN_ROLE_NAME,))
        row = cur.fetchone()
        if row:
            rid = row[0]
            cur.execute("UPDATE sys_role SET is_builtin=1, updated_at=%s WHERE id=%s", (now, rid))
        else:
            cur.execute(
                "INSERT INTO sys_role (`name`,`description`,`is_builtin`,`created_at`,`updated_at`) "
                "VALUES (%s,%s,1,%s,%s)",
                (BUILTIN_ROLE_NAME, "内置管理员角色，拥有后台全部功能权限", now, now),
            )
            rid = cur.lastrowid
    for code in sorted(ALL_PERMS):
        cur.execute(
            "INSERT IGNORE INTO sys_role_permission (`role_id`,`perm_code`,`created_at`) VALUES (%s,%s,%s)",
            (rid, code, now),
        )
    return rid


def _migrate_user_permissions(cur, now=None):
    """存量直授权限迁移：尚无角色的用户若有 sys_user_permission 记录，生成个人角色完成切换。幂等。"""
    now = now or _now()
    cur.execute("SELECT id, username FROM sys_user ORDER BY id")
    for uid, username in cur.fetchall():
        cur.execute("SELECT COUNT(*) FROM sys_user_role WHERE user_id=%s", (uid,))
        if int(cur.fetchone()[0] or 0) > 0:
            continue
        cur.execute("SELECT perm_code FROM sys_user_permission WHERE user_id=%s", (uid,))
        perms = sorted({r[0] for r in cur.fetchall() if r[0] in ALL_PERMS})
        if not perms:
            continue
        role_name = ("%s 的原权限" % username)[:64]
        cur.execute("SELECT id FROM sys_role WHERE name=%s", (role_name,))
        row = cur.fetchone()
        if row:
            rid = row[0]
        else:
            cur.execute(
                "INSERT INTO sys_role (`name`,`description`,`is_builtin`,`created_at`,`updated_at`) "
                "VALUES (%s,%s,0,%s,%s)",
                (role_name, "由原用户直授权限自动迁移生成", now, now),
            )
            rid = cur.lastrowid
        for code in perms:
            cur.execute(
                "INSERT IGNORE INTO sys_role_permission (`role_id`,`perm_code`,`created_at`) VALUES (%s,%s,%s)",
                (rid, code, now),
            )
        cur.execute(
            "INSERT IGNORE INTO sys_user_role (`user_id`,`role_id`,`created_at`) VALUES (%s,%s,%s)",
            (uid, rid, now),
        )


def _ensure_avatar_column(cur):
    """旧库 sys_user 没有 avatar_file_id 列时自动补列。幂等。"""
    cur.execute("SHOW COLUMNS FROM sys_user LIKE 'avatar_file_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE sys_user ADD COLUMN `avatar_file_id` INT NULL DEFAULT NULL")


def init_auth():
    """建表并初始化系统账号与内置管理员角色，重复执行不覆盖已有口令与角色调整。"""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            for sql in DDL:
                cur.execute(sql)
            _ensure_avatar_column(cur)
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
                # 旧表兼容：初始化账号继续保留全量直授权限，回退旧版本时仍可登录
                for code in ALL_PERMS:
                    cur.execute(
                        "INSERT IGNORE INTO sys_user_permission (`user_id`,`perm_code`,`created_at`) VALUES (%s,%s,%s)",
                        (uid, code, now),
                    )
            admin_rid = _ensure_builtin_admin_role(cur, now)
            for username in INIT_USERS:
                cur.execute("SELECT id FROM sys_user WHERE username=%s", (username,))
                row = cur.fetchone()
                if row:
                    cur.execute(
                        "INSERT IGNORE INTO sys_user_role (`user_id`,`role_id`,`created_at`) VALUES (%s,%s,%s)",
                        (row[0], admin_rid, now),
                    )
            _migrate_user_permissions(cur, now)
    finally:
        conn.close()
    return True


def grant_init_permissions():
    """为内置管理员角色补齐权限目录新增权限并确保初始化账号绑定，不依赖建表 DDL，只增不删。"""
    conn = _connect()
    try:
        with conn.cursor() as cur:
            now = _now()
            admin_rid = _ensure_builtin_admin_role(cur, now)
            for username in INIT_USERS:
                cur.execute("SELECT id FROM sys_user WHERE username=%s", (username,))
                row = cur.fetchone()
                if not row:
                    continue
                uid = row[0]
                cur.execute(
                    "INSERT IGNORE INTO sys_user_role (`user_id`,`role_id`,`created_at`) VALUES (%s,%s,%s)",
                    (uid, admin_rid, now),
                )
                # 旧表兼容：与初始化账号权限保持一致，方便回退旧版本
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
                cap = created_ts + _session_ttl()
                if int(expires_at or 0) > cap:
                    cur.execute("UPDATE sys_session SET expires_at=%s WHERE token_hash=%s",
                                (cap, token_hash))
    except Exception:
        pass
    finally:
        conn.close()


def _user_perms(cur, user_id):
    """用户权限 = 所挂全部角色权限的并集。"""
    cur.execute(
        "SELECT DISTINCT rp.perm_code FROM sys_user_role ur "
        "JOIN sys_role_permission rp ON rp.role_id = ur.role_id WHERE ur.user_id=%s",
        (user_id,),
    )
    return {r[0] for r in cur.fetchall() if r[0] in ALL_PERMS}


def _user_roles(cur, user_id):
    cur.execute(
        "SELECT r.id, r.name, r.description, r.is_builtin FROM sys_user_role ur "
        "JOIN sys_role r ON r.id = ur.role_id WHERE ur.user_id=%s ORDER BY r.id ASC",
        (user_id,),
    )
    return [
        {"id": r[0], "name": r[1], "description": r[2] or "", "is_builtin": bool(r[3])}
        for r in cur.fetchall()
    ]


def _user_out(row, perms, roles=None, avatar_file_id=None):
    return {
        "id": row[0],
        "username": row[1],
        "display_name": row[2] or row[1],
        "status": int(row[3]),
        "created_at": row[4] or "",
        "last_login_at": row[5] or "",
        "avatar_file_id": avatar_file_id,
        "permissions": sorted(perms),
        "roles": roles or [],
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
                "SELECT id,username,display_name,status,password_hash,created_at,last_login_at,avatar_file_id "
                "FROM sys_user WHERE username=%s", (username,)
            )
            row = cur.fetchone()
            if not row or int(row[3]) != 1 or not verify_password(password, row[4]):
                return None
            perms = _user_perms(cur, row[0])
            roles = _user_roles(cur, row[0])
            cur.execute("UPDATE sys_user SET last_login_at=%s WHERE id=%s", (_now(), row[0]))
            return _user_out((row[0], row[1], row[2], row[3], row[5], row[6]), perms, roles, row[7])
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
                (_token_hash(token), user_id, _now(), now_ts + _session_ttl()),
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
                "SELECT u.id,u.username,u.display_name,u.status,u.created_at,u.last_login_at,u.avatar_file_id,s.expires_at "
                "FROM sys_session s JOIN sys_user u ON u.id=s.user_id "
                "WHERE s.token_hash=%s", (token_hash,)
            )
            row = cur.fetchone()
            if not row or int(row[7]) < int(time.time()) or int(row[3]) != 1:
                return None
            if client is not None:
                try:
                    client.expire(IDLE_KEY_PREFIX + token_hash, SESSION_IDLE_TTL)
                except Exception:
                    pass
            return _user_out(row[:6], _user_perms(cur, row[0]), _user_roles(cur, row[0]), row[6])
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


def _purge_idle_keys(token_hashes):
    """吊销会话时同步清理 Redis 空闲窗口键，避免残留键占用内存或被误复用。"""
    hashes = list(token_hashes or [])
    if not hashes:
        return
    try:
        import db
        client = db._redis()
        if client is not None:
            client.delete(*[IDLE_KEY_PREFIX + h for h in hashes])
    except Exception:
        pass


def invalidate_user_sessions(user_id):
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT token_hash FROM sys_session WHERE user_id=%s", (int(user_id),))
            hashes = [r[0] for r in cur.fetchall()]
            cur.execute("DELETE FROM sys_session WHERE user_id=%s", (int(user_id),))
    finally:
        conn.close()
    _purge_idle_keys(hashes)
    return True


def _invalidate_users(cur, user_ids):
    """清空指定用户的全部会话并返回对应用户名列表。"""
    ids = sorted({int(x) for x in (user_ids or [])})
    if not ids:
        return []
    marks = ",".join(["%s"] * len(ids))
    cur.execute("SELECT token_hash FROM sys_session WHERE user_id IN (%s)" % marks, ids)
    _purge_idle_keys([r[0] for r in cur.fetchall()])
    cur.execute("DELETE FROM sys_session WHERE user_id IN (%s)" % marks, ids)
    cur.execute("SELECT username FROM sys_user WHERE id IN (%s) ORDER BY id ASC" % marks, ids)
    return [r[0] for r in cur.fetchall()]


def list_users():
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,username,display_name,status,created_at,last_login_at,avatar_file_id "
                "FROM sys_user ORDER BY id ASC"
            )
            rows = cur.fetchall()
            out = []
            for row in rows:
                perms = _user_perms(cur, row[0])
                roles = _user_roles(cur, row[0])
                out.append(_user_out((row[0], row[1], row[2], row[3], row[4], row[5]), perms, roles, row[6]))
            return out
    finally:
        conn.close()


def _clean_role_ids(cur, role_ids):
    ids = []
    for x in (role_ids or []):
        try:
            v = int(x)
        except (TypeError, ValueError):
            raise ValueError("角色参数不合法")
        if v not in ids:
            ids.append(v)
    if ids:
        marks = ",".join(["%s"] * len(ids))
        cur.execute("SELECT id FROM sys_role WHERE id IN (%s)" % marks, ids)
        found = {r[0] for r in cur.fetchall()}
        if len(found) != len(ids):
            raise ValueError("包含不存在的角色")
    return ids


def create_user(username, password, display_name="", status=1, role_ids=None):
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
            ids = _clean_role_ids(cur, role_ids)
            cur.execute(
                "INSERT INTO sys_user (`username`,`password_hash`,`display_name`,`status`,`created_at`,`updated_at`) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (username, hash_password(password), display_name, 1 if status else 0, now, now),
            )
            uid = cur.lastrowid
            for rid in ids:
                cur.execute(
                    "INSERT IGNORE INTO sys_user_role (`user_id`,`role_id`,`created_at`) VALUES (%s,%s,%s)",
                    (uid, rid, now),
                )
            return _user_out((uid, username, display_name, 1 if status else 0, now, ""),
                             _user_perms(cur, uid), _user_roles(cur, uid), None)
    finally:
        conn.close()


def update_user(uid, display_name=None, status=None, password=None):
    uid = int(uid)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,username,display_name,status,created_at,last_login_at,avatar_file_id FROM sys_user WHERE id=%s", (uid,)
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
            return _user_out((uid, row[1], name, st, row[4], row[5]),
                             _user_perms(cur, uid), _user_roles(cur, uid), row[6])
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
            cur.execute("DELETE FROM sys_user_role WHERE user_id=%s", (uid,))
            cur.execute("DELETE FROM sys_user_permission WHERE user_id=%s", (uid,))
            cur.execute("DELETE FROM sys_session WHERE user_id=%s", (uid,))
            cur.execute("DELETE FROM sys_user WHERE id=%s", (uid,))
    finally:
        conn.close()
    return True


def set_user_roles(uid, role_ids):
    """整表替换用户角色；角色变化后清空该用户会话。返回 (user, affected_usernames)。"""
    uid = int(uid)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,username,display_name,status,created_at,last_login_at,avatar_file_id FROM sys_user WHERE id=%s", (uid,)
            )
            row = cur.fetchone()
            if not row:
                raise ValueError("用户不存在")
            ids = _clean_role_ids(cur, role_ids)
            cur.execute("SELECT role_id FROM sys_user_role WHERE user_id=%s", (uid,))
            old_ids = {r[0] for r in cur.fetchall()}
            affected = []
            if old_ids != set(ids):
                cur.execute("DELETE FROM sys_user_role WHERE user_id=%s", (uid,))
                now = _now()
                for rid in ids:
                    cur.execute(
                        "INSERT INTO sys_user_role (`user_id`,`role_id`,`created_at`) VALUES (%s,%s,%s)",
                        (uid, rid, now),
                    )
                affected = _invalidate_users(cur, [uid])
            user = _user_out(row[:6], _user_perms(cur, uid), _user_roles(cur, uid), row[6])
            return user, affected
    finally:
        conn.close()


_AVATAR_UNSET = object()
AVATAR_MIMES = frozenset(("image/jpeg", "image/png", "image/webp"))
AVATAR_MAX_BYTES = 2 * 1024 * 1024
DISPLAY_NAME_MAX = 32


def _validate_avatar_file(avatar_file_id):
    """校验头像文件引用：必须存在、为 jpg/png/webp 图片且不超过 2MB；None/空值表示清空。"""
    if avatar_file_id in (None, "", 0, "0"):
        return None
    try:
        fid = int(avatar_file_id)
    except (TypeError, ValueError):
        raise ValueError("头像文件不合法")
    try:
        import db
        meta = db.get_file_by_id(fid)
    except Exception:
        meta = None
    if not meta:
        raise ValueError("头像文件不存在")
    if str(meta.get("mime") or "").lower() not in AVATAR_MIMES:
        raise ValueError("头像仅支持 jpg / png / webp 图片")
    try:
        size = int(meta.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    if size > AVATAR_MAX_BYTES:
        raise ValueError("头像不能超过 2MB")
    return fid


def update_own_profile(uid, display_name=_AVATAR_UNSET, avatar_file_id=_AVATAR_UNSET):
    """本人在线修改自己的显示名称与头像文件引用；只处理传入的字段。"""
    uid = int(uid)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,username,display_name,status,created_at,last_login_at,avatar_file_id FROM sys_user WHERE id=%s",
                (uid,),
            )
            if not cur.fetchone():
                raise ValueError("用户不存在")
            sets, args = [], []
            if display_name is not _AVATAR_UNSET:
                name = str(display_name or "").strip()
                if not name:
                    raise ValueError("显示名称不能为空")
                if len(name) > DISPLAY_NAME_MAX:
                    raise ValueError("显示名称不能超过 %d 个字符" % DISPLAY_NAME_MAX)
                sets.append("display_name=%s")
                args.append(name)
            if avatar_file_id is not _AVATAR_UNSET:
                fid = _validate_avatar_file(avatar_file_id)
                sets.append("avatar_file_id=%s")
                args.append(fid)
            if sets:
                sets.append("updated_at=%s")
                args.extend([_now(), uid])
                cur.execute("UPDATE sys_user SET " + ", ".join(sets) + " WHERE id=%s", args)
            cur.execute(
                "SELECT id,username,display_name,status,created_at,last_login_at,avatar_file_id FROM sys_user WHERE id=%s",
                (uid,),
            )
            row = cur.fetchone()
            return _user_out(row[:6], _user_perms(cur, uid), _user_roles(cur, uid), row[6])
    finally:
        conn.close()


def change_own_password(uid, old_password, new_password):
    """本人修改密码：校验原密码与强度、禁止与原密码相同，成功后清空该账号全部会话。返回用户名。"""
    uid = int(uid)
    old = str(old_password or "")
    new = str(new_password or "")
    if not old:
        raise ValueError("请输入原密码")
    pwd = validate_password_strength(new)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id,username,password_hash FROM sys_user WHERE id=%s", (uid,))
            row = cur.fetchone()
            if not row:
                raise ValueError("用户不存在")
            if not verify_password(old, row[2]):
                raise ValueError("原密码不正确")
            if verify_password(pwd, row[2]):
                raise ValueError("新密码不能与原密码相同")
            cur.execute(
                "UPDATE sys_user SET password_hash=%s,updated_at=%s WHERE id=%s",
                (hash_password(pwd), _now(), uid),
            )
            cur.execute("SELECT token_hash FROM sys_session WHERE user_id=%s", (uid,))
            _purge_idle_keys([r[0] for r in cur.fetchall()])
            cur.execute("DELETE FROM sys_session WHERE user_id=%s", (uid,))
            return row[1]
    finally:
        conn.close()


def _role_out(cur, row):
    rid, name, desc, is_builtin, created_at, updated_at = row
    cur.execute("SELECT perm_code FROM sys_role_permission WHERE role_id=%s", (rid,))
    perms = sorted({r[0] for r in cur.fetchall() if r[0] in ALL_PERMS})
    cur.execute("SELECT COUNT(*) FROM sys_user_role WHERE role_id=%s", (rid,))
    return {
        "id": rid,
        "name": name,
        "description": desc or "",
        "is_builtin": bool(is_builtin),
        "permissions": perms,
        "user_count": int(cur.fetchone()[0] or 0),
        "created_at": created_at or "",
        "updated_at": updated_at or "",
    }


def _validate_role_name(name):
    name = str(name or "").strip()
    if not name:
        raise ValueError("角色名不能为空")
    if len(name) > 64:
        raise ValueError("角色名不能超过 64 个字符")
    return name


def _clean_perms(permissions):
    if permissions is None:
        return []
    if not isinstance(permissions, (list, tuple, set)):
        raise ValueError("权限参数格式不正确")
    return sorted({str(c) for c in permissions if str(c) in ALL_PERMS})


def list_roles():
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,name,description,is_builtin,created_at,updated_at FROM sys_role "
                "ORDER BY is_builtin DESC, id ASC"
            )
            items = [_role_out(cur, r) for r in cur.fetchall()]
            return {"items": items, "total": len(items)}
    finally:
        conn.close()


def create_role(name, description="", permissions=None):
    name = _validate_role_name(name)
    desc = str(description or "").strip()[:255]
    codes = _clean_perms(permissions)
    now = _now()
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM sys_role WHERE name=%s", (name,))
            if cur.fetchone():
                raise ValueError("角色名已存在")
            cur.execute(
                "INSERT INTO sys_role (`name`,`description`,`is_builtin`,`created_at`,`updated_at`) "
                "VALUES (%s,%s,0,%s,%s)",
                (name, desc, now, now),
            )
            rid = cur.lastrowid
            for code in codes:
                cur.execute(
                    "INSERT INTO sys_role_permission (`role_id`,`perm_code`,`created_at`) VALUES (%s,%s,%s)",
                    (rid, code, now),
                )
            cur.execute(
                "SELECT id,name,description,is_builtin,created_at,updated_at FROM sys_role WHERE id=%s", (rid,)
            )
            return _role_out(cur, cur.fetchone())
    finally:
        conn.close()


def update_role(role_id, name=None, description=None, permissions=None):
    """编辑角色；内置角色名称不可改且至少保留一项系统管理权限。返回 (role, affected_usernames)。"""
    rid = int(role_id)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id,name,description,is_builtin,created_at,updated_at FROM sys_role WHERE id=%s", (rid,)
            )
            row = cur.fetchone()
            if not row:
                raise ValueError("角色不存在")
            cur_name, cur_desc, is_builtin = row[1], row[2] or "", int(row[3] or 0)
            new_name = cur_name if name is None else _validate_role_name(name)
            new_desc = cur_desc if description is None else str(description or "").strip()[:255]
            if is_builtin and new_name != cur_name:
                raise ValueError("内置角色名称不可修改")
            if new_name != cur_name:
                cur.execute("SELECT id FROM sys_role WHERE name=%s AND id<>%s", (new_name, rid))
                if cur.fetchone():
                    raise ValueError("角色名已存在")
            affected = []
            if permissions is not None:
                codes = set(_clean_perms(permissions))
                if is_builtin and not (codes & _system_perm_codes()):
                    raise ValueError("内置角色至少需保留一项系统管理权限")
                cur.execute("SELECT perm_code FROM sys_role_permission WHERE role_id=%s", (rid,))
                old_codes = {r[0] for r in cur.fetchall() if r[0] in ALL_PERMS}
                if codes != old_codes:
                    cur.execute("DELETE FROM sys_role_permission WHERE role_id=%s", (rid,))
                    now = _now()
                    for code in sorted(codes):
                        cur.execute(
                            "INSERT INTO sys_role_permission (`role_id`,`perm_code`,`created_at`) VALUES (%s,%s,%s)",
                            (rid, code, now),
                        )
                    cur.execute("SELECT user_id FROM sys_user_role WHERE role_id=%s", (rid,))
                    affected = _invalidate_users(cur, [r[0] for r in cur.fetchall()])
            cur.execute(
                "UPDATE sys_role SET name=%s,description=%s,updated_at=%s WHERE id=%s",
                (new_name, new_desc, _now(), rid),
            )
            cur.execute(
                "SELECT id,name,description,is_builtin,created_at,updated_at FROM sys_role WHERE id=%s", (rid,)
            )
            return _role_out(cur, cur.fetchone()), affected
    finally:
        conn.close()


def delete_role(role_id):
    """删除角色并解除用户绑定；内置角色不可删除。返回受影响用户名列表。"""
    rid = int(role_id)
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id,name,is_builtin FROM sys_role WHERE id=%s", (rid,))
            row = cur.fetchone()
            if not row:
                raise ValueError("角色不存在")
            if int(row[2] or 0):
                raise ValueError("内置角色不可删除")
            cur.execute("SELECT user_id FROM sys_user_role WHERE role_id=%s", (rid,))
            uids = [r[0] for r in cur.fetchall()]
            cur.execute("DELETE FROM sys_role_permission WHERE role_id=%s", (rid,))
            cur.execute("DELETE FROM sys_user_role WHERE role_id=%s", (rid,))
            cur.execute("DELETE FROM sys_role WHERE id=%s", (rid,))
            return _invalidate_users(cur, uids)
    finally:
        conn.close()


def required_permissions(path, method):
    """按 API 路径与方法返回所需权限码集合；未命中返回 None（仅需登录）。"""
    method = (method or "GET").upper()
    for prefix, rule_method, codes in API_PERM_RULES:
        if method == rule_method and (path == prefix or path.startswith(prefix + "/")):
            return set(codes)
    return None
