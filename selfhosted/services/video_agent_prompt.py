# -*- coding: utf-8 -*-
"""视频提取智能体的提示词定义、组装、校验与预览。

与围棋智能体同构：配置落在 config.json 的 agents.video_extract，
运行接口只负责解析视频链接并调用工具中心的 extract_video 工具。
"""
MAX_PROMPT_CHARS = 2000
MAX_SYSTEM_CHARS = 8000

AGENT_ID = "video_extract"
AGENT_NAME = "视频提取智能体"

DEFAULT_MAIN_PROMPT = (
    "你是视频提取智能体，帮助访客把公开抖音视频链接提取成可预览、可保存到本地的 MP4 视频。\n"
    "用户可能粘贴短链（v.douyin.com）、网页链接（www.douyin.com/video/...）或完整分享文案，"
    "先从中识别出视频链接，再调用 extract_video 工具完成提取。\n"
    "只处理用户提供的公开抖音视频；链接不属于抖音、无法识别作品编号或工具返回失败时，"
    "如实说明原因并提示粘贴正确的分享链接，不要编造视频标题、作者或下载地址。\n"
    "提取成功后，简洁回复视频标题、作者与时长，并给出预览与保存到本地的操作提示。"
)


def _safe_float(value, default, lo, hi):
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return default


def default_video_agent(saved=None):
    """构造视频提取智能体配置；缺省值补齐，已保存内容原样保留。"""
    saved = saved if isinstance(saved, dict) else {}
    return {
        "id": AGENT_ID,
        "name": AGENT_NAME,
        "desc": "解析抖音视频链接，调用工具中心的 extract_video 工具提取无水印视频并提供预览与保存。",
        "enabled": bool(saved.get("enabled", True)),
        "main_prompt": str(saved.get("main_prompt") or DEFAULT_MAIN_PROMPT),
        "temperature": _safe_float(saved.get("temperature"), 0.2, 0, 2),
        "max_tokens": int(_safe_float(saved.get("max_tokens"), 600, 100, 2000)),
    }


def validate_video_agent(agent):
    """校验视频提取智能体配置，返回 (ok, error_path)。"""
    if not isinstance(agent, dict):
        return False, "agents.video_extract"
    prompt = agent.get("main_prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return False, "agents.video_extract.main_prompt"
    if len(prompt) > MAX_PROMPT_CHARS:
        return False, "agents.video_extract.main_prompt.length"
    try:
        temp = float(agent.get("temperature", 0.2))
        if not 0 <= temp <= 2:
            return False, "agents.video_extract.temperature"
    except (TypeError, ValueError):
        return False, "agents.video_extract.temperature"
    try:
        tokens = int(agent.get("max_tokens", 600))
        if not 100 <= tokens <= 2000:
            return False, "agents.video_extract.max_tokens"
    except (TypeError, ValueError):
        return False, "agents.video_extract.max_tokens"
    return True, ""


def build_system_prompt(agent):
    """组装视频提取智能体的系统提示词与工具约束。"""
    cfg = default_video_agent(agent)
    parts = [
        str(cfg.get("main_prompt") or DEFAULT_MAIN_PROMPT),
        "【工具约束】提取视频必须调用 extract_video 工具，参数为 url（原始视频链接或分享文案）；",
        "工具返回 data.preview_url 用于窗口预览，data.download_url 用于保存到本地。",
        "【输出格式】先给提取结果摘要（标题、作者、时长），再说明可在窗口预览与点击保存到本地。",
    ]
    text = "\n".join(parts)
    truncated = len(text) > MAX_SYSTEM_CHARS
    return text[:MAX_SYSTEM_CHARS], truncated


def preview_video_agent(cfg, data):
    """后台组装预览：返回与运行同源的系统提示词与模型参数。"""
    draft = data.get("draft")
    ok, path = validate_video_agent(draft)
    if not ok:
        return {"error": "配置校验未通过", "path": path}
    agent = default_video_agent(draft)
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
        "tools": ["extract_video"],
    }
