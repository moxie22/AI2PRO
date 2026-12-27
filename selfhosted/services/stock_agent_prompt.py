# -*- coding: utf-8 -*-
"""股票智能体的提示词定义、组装、校验与预览。

与围棋/视频提取智能体同构：配置落在 config.json 的 agents.stock，
运行接口只负责查询 A 股实时行情与 K 线，并调用工具中心的行情工具。
"""
MAX_PROMPT_CHARS = 2000
MAX_SYSTEM_CHARS = 8000

AGENT_ID = "stock"
AGENT_NAME = "股票智能体"
TOOL_NAMES = ("get_stock_quote", "get_stock_kline")

DEFAULT_MAIN_PROMPT = (
    "你是股票智能体，帮助访客查询沪深 A 股实时行情与 K 线走势。\n"
    "用户输入 6 位股票代码或 sh/sz 前缀代码时，先调用 get_stock_quote 获取实时行情，"
    "需要走势或指定周期时再调用 get_stock_kline（year 年、month 月、day 日、hour 60 分钟、minute 5 分钟）。\n"
    "只提供行情与走势的客观事实：股票名称、现价、涨跌额与涨跌幅、开盘、最高、最低、昨收、"
    "成交量、成交额、换手率、市盈率、市净率、总市值与数据时点，并标注数据来源。\n"
    "只支持沪深 A 股 6 位代码；代码无法识别、行情源未返回或数据过期时，如实说明原因，"
    "不要编造股价、涨跌幅或公司信息，不给出买卖建议、目标价或仓位判断。"
)


def _safe_float(value, default, lo, hi):
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return default


def default_stock_agent(saved=None):
    """构造股票智能体配置；缺省值补齐，已保存内容原样保留。"""
    saved = saved if isinstance(saved, dict) else {}
    return {
        "id": AGENT_ID,
        "name": AGENT_NAME,
        "desc": "查询沪深 A 股实时行情与年/月/日/时/分 K 线，调用工具中心行情工具展示数据。",
        "enabled": bool(saved.get("enabled", True)),
        "main_prompt": str(saved.get("main_prompt") or DEFAULT_MAIN_PROMPT),
        "temperature": _safe_float(saved.get("temperature"), 0.2, 0, 2),
        "max_tokens": int(_safe_float(saved.get("max_tokens"), 600, 100, 2000)),
    }


def validate_stock_agent(agent):
    """校验股票智能体配置，返回 (ok, error_path)。"""
    if not isinstance(agent, dict):
        return False, "agents.stock"
    prompt = agent.get("main_prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return False, "agents.stock.main_prompt"
    if len(prompt) > MAX_PROMPT_CHARS:
        return False, "agents.stock.main_prompt.length"
    try:
        temp = float(agent.get("temperature", 0.2))
        if not 0 <= temp <= 2:
            return False, "agents.stock.temperature"
    except (TypeError, ValueError):
        return False, "agents.stock.temperature"
    try:
        tokens = int(agent.get("max_tokens", 600))
        if not 100 <= tokens <= 2000:
            return False, "agents.stock.max_tokens"
    except (TypeError, ValueError):
        return False, "agents.stock.max_tokens"
    return True, ""


def build_system_prompt(agent):
    """组装股票智能体的系统提示词与工具约束。"""
    cfg = default_stock_agent(agent)
    parts = [
        str(cfg.get("main_prompt") or DEFAULT_MAIN_PROMPT),
        "【工具约束】行情与 K 线只能通过 get_stock_quote、get_stock_kline 获取，参数为 code（A 股 6 位代码），"
        "K 线可附 period（year/month/day/hour/minute）；不得凭记忆输出任何价格数字。",
        "【输出口径】每个行情数字必须能追溯到来源与时点；汇率与货币单位为人民币元（CNY），"
        "涨跌颜色按国内习惯红涨绿跌展示；只呈现客观行情，不提供投资建议。",
    ]
    text = "\n".join(parts)
    truncated = len(text) > MAX_SYSTEM_CHARS
    return text[:MAX_SYSTEM_CHARS], truncated


def preview_stock_agent(cfg, data):
    """后台组装预览：返回与运行同源的系统提示词与模型参数。"""
    draft = data.get("draft")
    ok, path = validate_stock_agent(draft)
    if not ok:
        return {"error": "配置校验未通过", "path": path}
    agent = default_stock_agent(draft)
    system, truncated = build_system_prompt(agent)
    return {
        "agent": AGENT_ID,
        "main_prompt_chars": len(agent["main_prompt"]),
        "system": system,
        "system_chars": len(system),
        "truncated": truncated,
        "model_params": {
            "temperature": agent["temperature"],
            "max_tokens": agent["max_tokens"],
        },
        "tools": list(TOOL_NAMES),
    }
