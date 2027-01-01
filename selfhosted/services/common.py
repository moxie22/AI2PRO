# -*- coding: utf-8 -*-
"""服务层共享构件：HTTP 响应基类、配置读写、路径路由映射、网关转发。

阶段二服务拆分后，四个独立服务与统一网关共用本文件。
业务数据模块（db/rag/products/ontology_tool/tools）保持独立，不依赖本文件。
单体 server.py 不引用本文件，原样保留作回滚开关。
"""
import sys
from pathlib import Path

# 服务以 services/ 为工作目录运行，业务模块在父目录；加入搜索路径。
# services 目录由宿主机挂载覆盖镜像，同名模块优先于镜像内旧文件。
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import os
import json
import time
import datetime
import ssl
import urllib.request
from http.server import BaseHTTPRequestHandler

import tools
import db

# 服务启动后异步预热共享缓存，避免用户首个请求触发 53MB 本体全表重扫
db.warm_cache_async()

from agent_prompt import default_agent, DEFAULT_MAIN_PROMPTS

# agent_prompt 导入时把父目录插到搜索路径首位，使后续业务模块误加载镜像内旧文件；
# 这里把挂载覆盖目录重新置顶，保证 services/ 下的新版始终优先。
_SERVICES_DIR = str(Path(__file__).resolve().parent)
while _SERVICES_DIR in sys.path:
    sys.path.remove(_SERVICES_DIR)
sys.path.insert(0, _SERVICES_DIR)
from go_agent_prompt import default_go_agent
from video_agent_prompt import default_video_agent
from stock_agent_prompt import default_stock_agent
from product_guide_prompt import default_product_guide_agent
from paper_writer_prompt import default_paper_writer_agent
from product_audit_prompt import default_product_audit_agent

# 容器（nanoserver 精简系统）缺少部分公共根证书，urllib 默认校验外网 HTTPS 会报
# "self-signed certificate in certificate chain"。统一改用 certifi 公共根证书包建
# SSL context；certifi 未安装时回退系统默认，单机/宿主机行为不变。
try:
    import certifi
    _CA_FILE = certifi.where()
except Exception:
    _CA_FILE = None


def tls_context():
    """外网 HTTPS 调用使用的 SSL context：优先 certifi 根证书包。"""
    if _CA_FILE:
        return ssl.create_default_context(cafile=_CA_FILE)
    return ssl.create_default_context()

BASE = Path(__file__).resolve().parent.parent
PUBLIC = BASE / "public"
DATA = BASE / "data"
CONFIG_FILE = DATA / "config.json"
KB_FILE = DATA / "kb.json"

ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "change-me")
DEEPSEEK_KEY = os.environ.get("DEEPSEEK_KEY", "")
MAX_TOOL_ROUNDS = 5

# 语义检索开关：默认关闭，显式设为 on 才启用。
SEMANTIC_SEARCH = os.environ.get("SEMANTIC_SEARCH", "off").strip().lower() == "on"

# 文件服务开关：默认关闭，显式设为 on 才启用上传下载与文档解析。
FILE_SERVICE = os.environ.get("FILE_SERVICE", "off").strip().lower() == "on"
# 文件存储根目录：宿主机目录，容器内挂载为 C:/app/files。
FILE_DIR = os.environ.get("FILE_DIR", str(BASE / "files"))
# 后台解析任务扫描间隔（秒）。
DOC_SCAN_INTERVAL = int(os.environ.get("DOC_SCAN_INTERVAL", "5"))

ORCHESTRATION_PROMPT = (
    "你是一名产品咨询客服。只依据知识库资料回答问题，语气友好、简洁。"
    "资料里没有的就说明不确定，不要编造。"
)

DEFAULT_CONFIG = {
    "bot_name": "产品咨询客服",
    "welcome": "你好，有什么可以帮你？",
    "temperature": 0.3,
    "max_tokens": 800,
    "model": "deepseek-chat",
    "tools_enabled": [t["name"] for t in tools.TOOLS],
    "scenes": {
        "chitchat": {"temperature": 0.8, "max_tokens": 800,
                     "prompt": DEFAULT_MAIN_PROMPTS["chitchat"]},
        "query": {"temperature": 0.3, "max_tokens": 800,
                  "prompt": DEFAULT_MAIN_PROMPTS["query"]},
        "clarify": {"temperature": 0.3, "max_tokens": 800, "options_count": 4, "max_rounds": 3,
                    "prompt": DEFAULT_MAIN_PROMPTS["clarify"]},
    },
    "preprocessor": {
        "enabled": True,
        "corrections": [
            {"from": "平果", "to": "苹果"},
            {"from": "华伟", "to": "华为"},
            {"from": "小迷", "to": "小米"},
            {"from": "手几", "to": "手机"},
            {"from": "价各", "to": "价格"},
            {"from": "天汽", "to": "天气"},
            {"from": "多小钱", "to": "多少钱"},
            {"from": "笔记本电恼", "to": "笔记本电脑"},
            {"from": "智能手几", "to": "智能手机"},
            {"from": "天气预抱", "to": "天气预报"},
        ],
        "aliases": [
            {"from": "气象", "to": "天气"},
            {"from": "价钱", "to": "价格"},
            {"from": "几多钱", "to": "多少钱"},
            {"from": "手机号码", "to": "手机号"},
            {"from": "联系电话", "to": "手机号"},
            {"from": "手提电话", "to": "手机"},
            {"from": "手提电脑", "to": "笔记本电脑"},
            {"from": "笔电", "to": "笔记本电脑"},
            {"from": "智能机", "to": "智能手机"},
            {"from": "查下", "to": "查询"},
            {"from": "电邮", "to": "邮箱"},
        ],
        "normalize_width": True,
        "normalize_space": True,
    },
    "entity_recognizer": {
        "enabled": True,
        "types": ["brand", "category", "product_id", "city", "date", "phone", "price", "email", "id_card"],
        "dict": [
            {"value": "手机号", "type": "phone", "aliases": ["手机号码", "联系电话", "电话号码"], "intent": ""},
            {"value": "商品编号", "type": "product_id", "aliases": ["商品编码", "货号", "SKU"], "intent": "product_query"},
            {"value": "苹果", "type": "brand", "aliases": ["Apple", "iPhone"], "intent": "product_query"},
            {"value": "华为", "type": "brand", "aliases": ["HUAWEI"], "intent": "product_query"},
            {"value": "小米", "type": "brand", "aliases": ["Xiaomi", "红米"], "intent": "product_query"},
            {"value": "手机", "type": "category", "aliases": ["智能手机"], "intent": "product_query"},
            {"value": "笔记本电脑", "type": "category", "aliases": ["笔记本", "手提电脑"], "intent": "product_query"},
            {"value": "拿铁", "type": "category", "aliases": ["咖啡"], "intent": "knowledge_query"},
            {"value": "广州", "type": "city", "aliases": ["穗"], "intent": "weather_query"},
            {"value": "北京", "type": "city", "aliases": [], "intent": "weather_query"},
            {"value": "上海", "type": "city", "aliases": [], "intent": "weather_query"},
            {"value": "深圳", "type": "city", "aliases": [], "intent": "weather_query"},
            {"value": "今天", "type": "date", "aliases": ["今日"], "intent": ""},
            {"value": "明天", "type": "date", "aliases": ["明日"], "intent": ""},
        ],
        "regex": [
            {"pattern": r"(?<!\d)1[3-9]\d{9}(?!\d)", "type": "phone"},
            {"pattern": r"(?<!\d)\d{17}[\dXx](?!\d)", "type": "id_card"},
            {"pattern": r"[\w.+-]+@[\w-]+\.[\w.-]+", "type": "email"},
            {"pattern": r"(?<![A-Za-z0-9])[A-Z]{2,4}\d{4,10}(?![A-Za-z0-9])", "type": "product_id"},
            {"pattern": r"\d{4}[-/年]\d{1,2}[-/月]\d{1,2}", "type": "date"},
            {"pattern": r"\d+(?:\.\d{1,2})?\s*(?:元|块钱|人民币)", "type": "price"},
        ],
    },
    "intent_classifier": {
        "enabled": True,
        "threshold": 0.35,
        "intents": [
            {"name": "chitchat", "scene": "chitchat", "description": "问候、寒暄、感谢、闲聊",
             "examples": ["你好", "在吗", "谢谢", "hi", "早上好", "你是谁"], "priority": 1, "enabled": True},
            {"name": "product_query", "scene": "query", "description": "查询商品、品牌、品类、规格、价格",
             "examples": ["商品", "产品", "品牌", "价格", "规格", "型号", "推荐", "多少钱",
                          "这款", "参数", "资料", "哪款", "有没有", "适合"], "priority": 5, "enabled": True},
            {"name": "knowledge_query", "scene": "query", "description": "查询业务知识、文档、知识库",
             "examples": ["知识", "文档", "政策", "流程", "怎么", "为什么", "资料"], "priority": 4, "enabled": True},
            {"name": "weather_query", "scene": "query", "description": "查询城市实时天气、气温、雨雪",
             "examples": ["天气", "气温", "冷不冷", "热不热", "下不下雨", "温度多少"], "priority": 5, "enabled": True},
            {"name": "clarify", "scene": "clarify", "description": "表达含糊、指代不明、需要澄清",
             "examples": ["那个", "这个怎么样", "帮我查一下", "嗯", "不确定"], "priority": 2, "enabled": True},
        ],
    },
    "ner": {
        "enabled": True,
        "types": ["person", "organization", "location", "time", "number"],
        "prompt": "识别文本中的人名、机构、地名、时间、数字等通用命名实体。",
        "type_map": [
            {"type": "location", "keywords": ["北京", "上海", "广州", "深圳", "杭州", "成都", "广东", "浙江", "中国"]},
            {"type": "organization", "keywords": ["公司", "集团", "银行", "大学", "医院", "研究院"]},
            {"type": "person", "keywords": ["先生", "女士", "经理", "老板", "老师"]},
            {"type": "time", "keywords": ["今天", "明天", "昨天", "上午", "下午", "晚上", "周末", "本周", "下周"]},
        ],
    },
    "voice": {"enabled": True, "language": "zh-CN"},
    "conversation_retention": {"max_rows": 10000, "max_days": 90},
    "agents": {"customer_service": default_agent(), "go": default_go_agent(),
               "video_extract": default_video_agent(), "stock": default_stock_agent(),
               "product_guide": default_product_guide_agent(),
               "paper_writer": default_paper_writer_agent(),
               "product_audit": default_product_audit_agent()},
    "entries": {
        "chat": True,
        "go": True,
        "video_extract": True,
        "stock": True,
        "product_guide": True,
        "paper_writer": True,
        "product_audit": True,
        "pos": {"chat": {"x": 0, "y": 0}, "go": {"x": 0, "y": 0},
                "video_extract": {"x": 0, "y": 0}, "stock": {"x": 0, "y": 0},
                "product_guide": {"x": 0, "y": 0}, "paper_writer": {"x": 0, "y": 0},
                "product_audit": {"x": 0, "y": 0}},
    },
}

# 服务端口：业务服务由网关对外暴露。
SERVICE_PORTS = {
    "chat": int(os.environ.get("CHAT_PORT", "8101")),
    "kb": int(os.environ.get("KB_PORT", "8102")),
    "product": int(os.environ.get("PRODUCT_PORT", "8103")),
    "admin": int(os.environ.get("ADMIN_PORT", "8104")),
    "file": int(os.environ.get("FILE_PORT", "8105")),
    "go": int(os.environ.get("GO_PORT", "8106")),
}

# 监听地址：本地默认回环（无回归）；容器编排时设 SERVICE_BIND=0.0.0.0 供网关跨容器访问。
SERVICE_BIND = os.environ.get("SERVICE_BIND", "127.0.0.1")


def service_host(name):
    """网关转发目标主机：默认回环，容器里设 <NAME>_HOST 为服务名。"""
    return os.environ.get(name.upper() + "_HOST", "127.0.0.1")

# 路径到服务的映射。静态资源不在此表，由网关直接处理。
# 顺序敏感：前缀长的排前面，避免 /api/products 抢先匹配 /api/products/detail。
API_ROUTES = (
    ("/api/auth", "admin"),
    ("/api/users", "admin"),
    ("/api/roles", "admin"),
    ("/api/permissions", "admin"),
    ("/api/agent/defaults", "chat"),
    ("/api/agent/preview", "chat"),
    ("/api/product-audit", "chat"),
    ("/api/paper", "chat"),
    ("/api/chat/file", "file"),
    ("/api/chat", "chat"),
    ("/api/video", "chat"),
    ("/api/stock", "chat"),
    ("/api/tool/test", "chat"),
    ("/api/tool/usage", "chat"),
    ("/api/tools", "chat"),
    ("/api/skills", "chat"),
    ("/api/embeddings", "chat"),
    ("/api/kb/search", "kb"),
    ("/api/doc/search", "kb"),
    ("/api/kb", "kb"),
    ("/api/ontology/search", "kb"),
    ("/api/ontology/list", "kb"),
    ("/api/products/detail", "product"),
    ("/api/products", "product"),
    ("/api/go", "go"),
    ("/api/file", "file"),
    ("/api/widget-skin", "admin"),
    ("/api/site-config", "admin"),
    ("/api/changelog", "admin"),
    ("/api/config", "admin"),
    ("/api/status", "admin"),
    ("/api/baseline", "admin"),
    ("/api/conversations/detail", "admin"),
    ("/api/conversations", "admin"),
)


def route_service(path):
    """返回路径归属的服务名，未匹配返回 None。精确相等或带子路径。"""
    for prefix, service in API_ROUTES:
        if path == prefix or path.startswith(prefix + "/"):
            return service
    return None


def merge_defaults(saved):
    """把已保存配置按 DEFAULT_CONFIG 逐层补齐；内嵌对象缺字段时用默认值填。"""
    out = {}
    for key, default in DEFAULT_CONFIG.items():
        value = saved.get(key) if isinstance(saved, dict) else None
        if isinstance(default, dict):
            merged = dict(default)
            if isinstance(value, dict):
                # 第一层子键：场景对象再补一层，其余按整体替换但缺字段补默认
                for sub_key, sub_default in default.items():
                    if isinstance(sub_default, dict) and isinstance(value.get(sub_key), dict):
                        inner = dict(sub_default)
                        inner.update(value[sub_key])
                        merged[sub_key] = inner
                    elif value.get(sub_key) is not None:
                        merged[sub_key] = value[sub_key]
            out[key] = merged
        elif value is not None:
            out[key] = value
        else:
            out[key] = default
    # 保留默认表之外的未知键（例如历史遗留字段），由调用方按需清理
    if isinstance(saved, dict):
        for key, value in saved.items():
            if key not in out:
                out[key] = value
    saved_scenes = saved.get("scenes") if isinstance(saved, dict) and isinstance(saved.get("scenes"), dict) else {}
    scenes = out.get("scenes") if isinstance(out.get("scenes"), dict) else {}
    for key in ("chitchat", "query", "clarify"):
        if isinstance(scenes.get(key), dict):
            scenes[key].pop("prompt", None)
    clf = out.get("intent_classifier") if isinstance(out.get("intent_classifier"), dict) else {}
    intents = clf.get("intents") if isinstance(clf.get("intents"), list) else None
    if intents is not None:
        intents = list(intents)
        names = {str(i.get("name")) for i in intents if isinstance(i, dict)}
        default_intents = (DEFAULT_CONFIG.get("intent_classifier") or {}).get("intents") or []
        for item in default_intents:
            if item["name"] not in names:
                intents.append(dict(item))
        # 已保存的商品查询示例词增量补齐，不覆盖运营自定义词
        default_product = next((i for i in default_intents if i.get("name") == "product_query"), None)
        if default_product:
            for item in intents:
                if isinstance(item, dict) and item.get("name") == "product_query":
                    examples = item.get("examples")
                    if isinstance(examples, list):
                        for e in default_product["examples"]:
                            if e not in examples:
                                examples.append(e)
        clf["intents"] = intents
    saved_agents = saved.get("agents") if isinstance(saved, dict) and isinstance(saved.get("agents"), dict) else {}
    cs = saved_agents.get("customer_service") if isinstance(saved_agents.get("customer_service"), dict) else {}
    agents = dict(saved_agents)
    agents["customer_service"] = default_agent(cs, scenes=saved_scenes)
    agents["go"] = default_go_agent(saved_agents.get("go"))
    agents["video_extract"] = default_video_agent(saved_agents.get("video_extract"))
    agents["stock"] = default_stock_agent(saved_agents.get("stock"))
    agents["product_guide"] = default_product_guide_agent(saved_agents.get("product_guide"))
    agents["paper_writer"] = default_paper_writer_agent(saved_agents.get("paper_writer"))
    agents["product_audit"] = default_product_audit_agent(saved_agents.get("product_audit"))
    out["agents"] = agents
    # 首页悬浮入口与智能体启用状态归一，入口由启用单一控制
    entries = out.get("entries") if isinstance(out.get("entries"), dict) else {}
    for key, agent_id in (("chat", "customer_service"), ("go", "go"),
                          ("video_extract", "video_extract"), ("stock", "stock"),
                          ("product_guide", "product_guide"), ("paper_writer", "paper_writer"),
                          ("product_audit", "product_audit")):
        entries[key] = bool((agents.get(agent_id) or {}).get("enabled", True))
    out["entries"] = entries
    return out


def load_config():
    """读取配置并用默认值补齐缺失字段，行为与 server.py 保持一致。"""
    cfg = merge_defaults(db.load_config())
    if not isinstance(cfg.get("tools_enabled"), list):
        cfg["tools_enabled"] = list(DEFAULT_CONFIG["tools_enabled"])
    cfg.pop("system_prompt", None)
    cfg.pop("knowledge", None)
    return cfg


def save_config(cfg):
    db.save_config(cfg)


class ServiceHandler(BaseHTTPRequestHandler):
    """四个业务服务共用的响应基类，行为逐字对齐 server.py 的 Handler。"""

    def log_message(self, fmt, *args):
        print("[%s] %s" % (self.log_date_time_string(), fmt % args))

    def _send(self, code, body, ctype="application/json; charset=utf-8", cache_control=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        # 跨域策略统一由网关按公开接口下发；业务服务仅对内网开放，不再无条件放行所有来源。
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if isinstance(body, bytes) and len(body) > 1024 * 1024:
            self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(204, "")


def call_model(messages, tool_schemas, cfg, timeout=90):
    """调用大模型一次，返回 (assistant消息, usage, 耗时毫秒)。不打印输入内容。"""
    payload = {
        "model": cfg.get("model", "deepseek-chat"),
        "messages": messages,
        "temperature": cfg.get("temperature", 0.3),
        "max_tokens": cfg.get("max_tokens", 800),
        "stream": False,
    }
    if tool_schemas:
        payload["tools"] = tool_schemas
        payload["tool_choice"] = "auto"
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + DEEPSEEK_KEY, "Content-Type": "application/json"},
        method="POST",
    )
    started = time.time()
    with urllib.request.urlopen(req, timeout=timeout, context=tls_context()) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    elapsed_ms = round((time.time() - started) * 1000)
    message = result["choices"][0]["message"]
    u = result.get("usage") or {}
    usage = {
        "prompt": u.get("prompt_tokens"),
        "completion": u.get("completion_tokens"),
        "total": u.get("total_tokens"),
    }
    return message, usage, elapsed_ms
