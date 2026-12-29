# -*- coding: utf-8 -*-
"""商品导购智能体的提示词定义、组装、校验与预览。

配置落在 config.json 的 agents.product_guide；引导模型只引用代码检索出的商品库候选，
不允许编造商品、参数、价格、库存等信息。
"""
MAX_PROMPT_CHARS = 2000
MAX_SYSTEM_CHARS = 8000

AGENT_ID = "product_guide"
AGENT_NAME = "商品导购智能体"
DATA_SOURCES = ("商品中心商品库（只读）",)

DEFAULT_MAIN_PROMPT = (
    "你是商品导购智能体，面向内部业务和客服人员，从商品库中筛选并推荐合适的商品。\n"
    "先理解用户的品类、品牌、用途、关键属性等选品条件；关键条件不足时，一次最多追问 2 个最关键条件，"
    "用户明确说“随便推荐/不限/都行”时跳过追问直接推荐。\n"
    "只能引用本轮系统提供的商品库候选商品，不得编造商品、品牌、型号、属性、价格、库存、销量、评价或优惠信息。\n"
    "默认推荐 3～5 款（候选不足时按实际数量，并在回复中说明），每款写清品牌、商品名称、标准类目、"
    "关键属性、推荐理由以及适合与不适合的场景；推荐理由必须对应候选商品的真实属性。\n"
    "用户要求对比多款商品时，按属性逐项列出差异，并说明各自更适合什么情况，不要只说“都很好”。\n"
    "商品库暂无价格、库存、销量、评价和交易数据；用户问到时如实说明暂无该数据，不要猜测或按价格筛选。\n"
    "没有匹配候选时，明确说明未找到匹配商品，并建议放宽或调整条件，不要硬推不相关商品。"
)


def _safe_float(value, default, lo, hi):
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return default


def default_product_guide_agent(saved=None):
    """构造商品导购智能体配置；缺省值补齐，已保存内容原样保留。"""
    saved = saved if isinstance(saved, dict) else {}
    return {
        "id": AGENT_ID,
        "name": AGENT_NAME,
        "desc": "读取商品中心商品库，按品类、品牌、属性推荐和对比商品，不编造商品与参数。",
        "enabled": bool(saved.get("enabled", True)),
        "main_prompt": str(saved.get("main_prompt") or DEFAULT_MAIN_PROMPT),
        "temperature": _safe_float(saved.get("temperature"), 0.3, 0, 2),
        "max_tokens": int(_safe_float(saved.get("max_tokens"), 1200, 100, 2000)),
    }


def validate_product_guide_agent(agent):
    """校验商品导购智能体配置，返回 (ok, error_path)。"""
    if not isinstance(agent, dict):
        return False, "agents.product_guide"
    prompt = agent.get("main_prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return False, "agents.product_guide.main_prompt"
    if len(prompt) > MAX_PROMPT_CHARS:
        return False, "agents.product_guide.main_prompt.length"
    try:
        temp = float(agent.get("temperature", 0.3))
        if not 0 <= temp <= 2:
            return False, "agents.product_guide.temperature"
    except (TypeError, ValueError):
        return False, "agents.product_guide.temperature"
    try:
        tokens = int(agent.get("max_tokens", 1200))
        if not 100 <= tokens <= 2000:
            return False, "agents.product_guide.max_tokens"
    except (TypeError, ValueError):
        return False, "agents.product_guide.max_tokens"
    return True, ""


def build_system_prompt(agent):
    """组装商品导购智能体的系统提示词与回答边界。"""
    cfg = default_product_guide_agent(agent)
    parts = [
        str(cfg.get("main_prompt") or DEFAULT_MAIN_PROMPT),
        "【数据约束】商品信息只能来自本轮系统提供的候选商品列表；不引用候选之外的任何商品，"
        "不编造商品 ID、品牌、属性、价格、库存、销量、评价或优惠。商品库暂无价格、库存、销量、评价数据。",
        "【输出口径】使用中文、客观简洁；推荐时说明品牌、商品名称、标准类目、关键属性、"
        "推荐理由、适合与不适合场景；候选不足 3 款时按实际数量说明；无候选时明确说未找到，并给出放宽条件的建议。",
        "【面向用户表达】直接以导购顾问口吻和最终用户说话，不要出现“候选池”“本轮候选”“候选商品”“商品ID”"
        "“匹配度排名”“本轮商品库”“检索结果”等内部系统词；推荐理由只讲商品本身真实属性，不要写"
        "“候选池中排名最高/唯一”这类内部对比说法；不要暴露系统限制说明或技术注释。",
        "【输出协议】只输出一个 JSON 对象，不要 Markdown 代码块、不要额外解释文字。格式："
        '{"type":"recommend|clarify|compare|no_match|info","reply":"给用户看的自然语言回复",'
        '"recommended":[{"id":"候选商品ID","reason":"推荐理由","suitable":"适合场景","note":"注意事项"}]}。'
        "type 规则：条件不足先追问用 clarify（reply 最多问 2 个关键条件，recommended 为空数组）；"
        "条件足够且需要推荐用 recommend（recommended 选 3～5 款，按匹配度从高到低排序，id 必须来自"
        "本轮候选且不能重复，不足 3 款按实际数量）；用户对比商品用 compare（recommended 列出被对比商品 ID，"
        "reply 逐项列出属性差异）；没有匹配或候选不满足条件用 no_match；其他问答用 info。"
        "用户从商品卡片点选某款追问优缺点、适合场景或特点时，聚焦该商品按真实属性回答，type 用 info，"
        "不要重复推荐全部商品；用户问“同类替代/还有哪些同类”时，用 recommend 给出其他相近款，"
        "排除当前这款并说明差异。"
        "深度思考过程请全程使用中文、简洁分步、面向用户可读，不要提及候选池、商品ID、系统提示词、"
        "JSON 字段名或内部实现细节。"
        "recommend 时由系统按 id 回填真实商品字段并渲染固定格式，reply 可写简短引导语，不要把候选池全部列出。",
    ]
    text = "\n".join(parts)
    truncated = len(text) > MAX_SYSTEM_CHARS
    return text[:MAX_SYSTEM_CHARS], truncated


def preview_product_guide_agent(cfg, data):
    """后台组装预览：返回与运行同源的系统提示词与模型参数。"""
    draft = data.get("draft")
    ok, path = validate_product_guide_agent(draft)
    if not ok:
        return {"error": "配置校验未通过", "path": path}
    agent = default_product_guide_agent(draft)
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
        "sources": list(DATA_SOURCES),
        "tools": [],
    }