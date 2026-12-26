# -*- coding: utf-8 -*-
"""客服智能体的提示词定义、校验、组装与预览。

运行接口与预览接口共用本模块，保证预览结果与真实对话的 system 消息同源。
所有运营可改的提示词文案集中在此，chat_core 不再内置提示词正文。
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

AGENT_ID = "customer_service"
AGENT_NAME = "客服智能体"

SCENES = ("chitchat", "query", "clarify")
MAX_PROMPT_CHARS = 2000
MAX_SYSTEM_CHARS = 8000

CONDITIONS = {
    "always_in_scene": "命中生效场景时注入",
    "kb_hits_not_empty": "知识库检索命中资料时注入",
    "tool_schema_not_empty": "本轮存在可用工具时注入",
    "has_attachments": "用户本轮附带文件时注入",
}

VARIABLES = {
    "bot_name": "客服名称",
    "kb_context": "知识库检索资料",
    "options_count": "澄清选项卡上限",
    "tool_abilities": "当前可用工具及输入参数",
    "attachment_count": "附件数量",
    "attachment_names": "附件文件名",
}

_OLD_CLARIFY_PROMPT = "用户表达不够明确，请用一句话澄清他的需求，并给出可点击的选项。"
_OLD_CLARIFY_OPTIONS_CONTENT = "请在回答末尾给出 {{options_count}} 个可点击的推荐选项，每项一行，格式为「选项：标签」，用中文回答。"
_OLD_TOOL_CATALOG_CONTENT = ("【可用工具】你可以调用工具查询实时信息（天气、坐标、汇率、翻译、"
                             "IP、时间、节假日），以及商品知识（品类、规格、品类区别）。"
                             "遇到这类问题请调用工具，不要凭记忆回答；产品知识相关问题仍按上面的资料回答。")
_OLD_QUERY_PROMPT = "你是一名产品咨询客服，只依据检索到的资料回答，资料外的内容说明不确定。"
_OLD_QUERY_PROMPT_V2 = ("你是一名产品咨询客服，语气友好、简洁。客户询问具体商品、品牌型号或商品参数时，"
                        "先用可用的商品查询工具读取商品中台资料；服务时间、配送、退换等政策问题依据知识库"
                        "检索资料回答。工具与资料都没有的内容说明不确定，不要编造。")
_OLD_TOOL_CATALOG_V2_CONTENT = ("【可用工具】以下是当前启用的工具及其可输入参数。遇到对应问题按参数调用工具，"
                                "不要凭记忆回答；工具能力之外的内容如实说明，不要用实时结果冒充其他维度的结果。"
                                "产品知识相关问题仍按上面的资料回答。\n{{tool_abilities}}")
_OLD_ONTOLOGY_CONSTRAINT_CONTENT = ("【商品品类问题】只要客户提到某个商品品类，就必须先调用 query_ontology，"
                                    "不管他问的是品类介绍、有哪些规格、相近品类区别，还是问这个品类的型号、价格、"
                                    "推荐、怎么选购——涉及具体商品也要先查，不能因为本体没有具体商品就跳过调用。"
                                    "它返回的是品类共性规格，不是具体商品参数和价格。回答时按'这个品类通常有 X/Y/Z "
                                    "等规格，你需要哪一种？'的方式给出规格并反问客户；客户问具体型号、价格、推荐时，"
                                    "明确说明本体只有品类共性、具体商品以商品页为准，但仍要把查到的品类规格列出来，"
                                    "不要只回一句没有资料。没有的信息不要编造。")
_OLD_CHITCHAT_PROMPT = "你在和客户闲聊，语气自然、亲切、拟人，回答简短。"
_OLD_CLARIFY_PROMPT_V2 = "用户表达不够明确，请用一句话澄清他的需求；只提供当前工具能力能够完成的可点击选项。"
_OLD_CLARIFY_OPTIONS_V2_CONTENT = (
    "【选项生成】只根据下面当前可用工具说明及其输入参数生成可点击选项，"
    "选项必须对应工具实际能完成的事，最多 {{options_count}} 个；"
    "工具不支持的维度不要作为选项，没有需要补充的信息时只澄清、不凑选项。"
    "选项每项一行，格式为「选项：标签」，用中文回答。\n{{tool_abilities}}"
)
_OLD_CLARIFY_OPTIONS_V3_CONTENT = (
    "【选项生成】先用当前可用工具尝试解决客户问题；只有确实需要客户补充信息且工具无法自行补齐时，"
    "才在回答末尾给出最多 {{options_count}} 个可点击选项，每项一行，格式为「选项：标签」，用中文回答。"
    "选项必须对应工具实际能完成的事，工具不支持的维度不要作为选项，没有需要补充的信息时只给答案、不凑选项。\n{{tool_abilities}}"
)
_OLD_TOOL_CATALOG_V3_CONTENT = ("【可用工具】以下是当前启用的工具及其可输入参数。遇到对应问题按参数调用工具，"
                                "不要凭记忆回答；工具能力之外的内容如实说明，不要用实时结果冒充其他维度的结果。"
                                "服务政策相关问题按知识库资料回答；具体商品问题按商品查询工具返回结果回答。\n{{tool_abilities}}")
_OLD_ONTOLOGY_CONSTRAINT_V2_CONTENT = ("【商品品类问题】客户询问品类介绍、有哪些规格属性、相近品类区别时，调用 "
                                       "query_ontology 获取品类共性规格，按'这个品类通常有 X/Y/Z 等规格，你需要哪一种？'"
                                       "的方式给出规格并反问客户。它不提供具体商品、型号和价格；具体商品资料由商品查询工具负责。"
                                       "没有的信息不要编造。")
_OLD_PRODUCT_QUERY_GUIDANCE_CONTENT = ("【具体商品查询】客户提到具体商品、品牌型号、商品编码、商品参数，或问某类目下有哪些商品时，"
                                       "必须先调用 query_products 读取商品中台资料，再依据返回结果回答；不要依据知识库资料或记忆"
                                       "判断商品是否存在，也不要让用户自行提供商品页。工具未返回匹配商品时，如实说明未查到并请"
                                       "用户补充品牌、型号或类目。")
_OLD_PRODUCT_CARD_CONSTRAINT_CONTENT = ("【商品卡片】仅当本轮实际调用 query_products 且返回具体商品时，"
                                        "这些商品才会以卡片展示主图、标题、编码、品牌、类目等信息。"
                                        "此时回答正文禁止复述商品编码、商品标题、品牌、类目或规格名称，"
                                        "也不要写'信息如下'后逐条列字段；只用一句话说明已找到商品并请见下方卡片，"
                                        "其余篇幅只补充卡片之外的归纳或选购建议，没有卡片外的新信息时只回这一句话。"
                                        "未调用 query_products 或工具未返回商品时，严禁说'已找到商品'或'请见下方商品卡片'，"
                                        "必须如实说明未查到匹配商品，并请用户补充品牌、型号或预算等条件。")
_OLD_PRODUCT_QUERY_GUIDANCE_V2_CONTENT = ("【具体商品查询】客户提到商品、类目、品牌型号、商品编码或商品参数，或表达购买、推荐意向时，"
                                          "先调用 query_products 读取商品中台资料；只有客户明确询问品类共性规格时才追加 query_ontology。"
                                          "整串关键词没有命中时，拆成品牌、型号或类目等更短的关键词重试，仍无结果再如实说明未查到"
                                          "并请用户补充条件。不要依据知识库资料或记忆判断商品是否存在，也不要让用户自行提供商品页。")
_OLD_PRODUCT_CARD_CONSTRAINT_V2_CONTENT = ("【商品卡片】仅当本轮实际调用 query_products 且返回具体商品时，"
                                           "这些商品才会以卡片展示主图、标题、编码、品牌、类目等信息。"
                                           "此时回答正文禁止复述商品编码、商品标题、品牌、类目或规格名称，"
                                           "也不要写'信息如下'后逐条列字段；只用一句话说明已找到商品并请见下方卡片，"
                                           "其余篇幅只补充卡片之外的归纳或选购建议，没有卡片外的新信息时只回这一句话。"
                                           "未调用 query_products 或工具未返回商品时，如实说明没有查到匹配商品，不要指向不存在的卡片。")
_OLD_PRODUCT_CARD_CONSTRAINT_V3_CONTENT = ("【商品卡片】本轮调用 query_products 查到商品时，最匹配的至多 3 款以卡片展示主图、标题、编码、"
                                           "品牌、类目等信息。此时回答正文禁止复述商品编码、商品标题、品牌、类目或规格名称，"
                                           "也不要写'信息如下'后逐条列字段；只用一句话说明已找到商品并请见下方卡片，"
                                           "其余篇幅只补充卡片之外的归纳或选购建议，没有卡片外的新信息时只回这一句话。"
                                           "不要提及商品中台维护范围、价格或库存字段缺失，也不要解释为什么只展示这几款。"
                                           "未调用 query_products 或工具未返回商品时，如实说明没有查到匹配商品，不要指向不存在的卡片。")
_OLD_PRODUCT_CARD_CONSTRAINT_V4_CONTENT = ("【商品卡片】本轮调用 query_products 查到商品时，最匹配的至多 3 款以卡片展示主图、标题、编码、"
                                           "品牌、类目等信息。此时回答正文禁止复述商品编码、商品标题、品牌、类目或规格名称，"
                                           "也不要写'信息如下'后逐条列字段；只用一句话说明已找到商品并请见下方卡片。"
                                           "推荐已经完成，不再追问孔位、线长、用途等条件，也不展开品类共性规格介绍；"
                                           "对多款商品只按卡片顺序给出简短说明，没有卡片外的新信息时只回这一句话。"
                                           "不要提及商品中台维护范围、价格或库存字段缺失，也不要解释为什么只展示这几款。"
                                           "未调用 query_products 或工具未返回商品时，如实说明没有查到匹配商品，不要指向不存在的卡片。")

_OLD_CLARIFY_PROMPT_V3 = ("客户表述不够具体时，先判断当前可用工具能否直接查证；能查就调用工具回答，"
                          "只有确实缺少关键信息时才用一句话澄清，并在末尾给出可点击选项。")
_OLD_CLARIFY_PROMPT_V4 = ("客户表述不够具体时，先判断当前可用工具能否直接查证；能查就调用工具直接给出结果，"
                          "有匹配商品就先推荐商品，不要反问；只有确实缺少关键信息时才用一句话澄清，"
                          "并在末尾给出可点击选项。")

DEFAULT_MAIN_PROMPTS = {
    "chitchat": ("你在和客户闲聊，语气自然、亲切、拟人，回答简短；"
                 "客户提出具体查询时，先调用可用工具处理再回答。"),
    "query": ("你是一名产品咨询客服，语气友好、简洁。客户的问题只要能用当前工具查证，"
              "就先自主选择并调用对应工具，必要时组合多个工具、换关键词重试，再依据返回结果回答；"
              "服务时间、配送、退换等政策问题依据知识库检索资料回答。"
              "工具和资料都没有的内容说明不确定，不要编造。"),
    "clarify": ("客户表述不够具体时，先判断当前可用工具能否直接查证；能查就调用工具，"
                "先确认并分析客户已表达的需求，再给出结果，有匹配商品就先推荐商品，不要反问；"
                "只有确实缺少关键信息时才用一句话澄清，并在末尾给出可点击选项。"),
}

DEFAULT_CLARIFY_OPTIONS_CONTENT = (
    "【选项生成】客户表达含糊、需要补充信息才能继续时，在回答末尾给出最多 {{options_count}} 个可点击选项，"
    "每项一行，格式为「选项：标签」，用中文回答。选项必须对应当前可用工具实际能完成的事，"
    "工具不支持的维度不要作为选项；不需要补充信息时只给答案、不凑选项。\n{{tool_abilities}}"
)

DEFAULT_INJECTIONS = [
    {
        "id": "bot_identity",
        "name": "客服身份注入",
        "enabled": False,
        "scope": ["chitchat", "query", "clarify"],
        "condition": "always_in_scene",
        "vars": ["bot_name"],
        "order": 5,
        "source": "builtin",
        "content": "客户当前咨询的客服名称为：{{bot_name}}。",
    },
    {
        "id": "kb_context",
        "name": "知识库检索资料",
        "enabled": True,
        "scope": ["query", "clarify"],
        "condition": "kb_hits_not_empty",
        "vars": ["kb_context"],
        "order": 10,
        "source": "builtin",
        "content": ("以下是从知识库检索到的资料，请优先依据这些内容回答；"
                    "资料没有覆盖的部分就说明不确定，不要编造：\n{{kb_context}}"),
    },
    {
        "id": "clarify_options_format",
        "name": "澄清选项格式",
        "enabled": True,
        "scope": ["clarify"],
        "condition": "always_in_scene",
        "vars": ["options_count", "tool_abilities"],
        "order": 20,
        "source": "builtin",
        "content": DEFAULT_CLARIFY_OPTIONS_CONTENT,
    },
    {
        "id": "tool_catalog",
        "name": "可用工具清单",
        "enabled": True,
        "scope": ["query", "clarify"],
        "condition": "tool_schema_not_empty",
        "vars": ["tool_abilities"],
        "order": 30,
        "source": "builtin",
        "content": ("【可用工具】以下是当前启用的工具及其可输入参数。遇到对应问题按参数自主调用工具，"
                    "不要凭记忆回答；同一问题可组合多个工具，一次查询无结果时换更短的关键词（如品牌、型号、类目）"
                    "或换工具再试，不要直接断言没有。工具能力之外的内容如实说明，不要用实时结果冒充其他维度的结果。"
                    "服务政策相关问题按知识库资料回答；具体商品问题按商品查询工具返回结果回答。\n{{tool_abilities}}"),
    },
    {
        "id": "business_capability",
        "name": "业务能力说明",
        "enabled": True,
        "scope": ["query", "clarify"],
        "condition": "tool_schema_not_empty",
        "vars": [],
        "order": 40,
        "source": "builtin",
        "content": ("【业务能力】用户要求生成流程图、列出任务步骤时调用 build_flow；"
                    "要求查看任务结果、方案配置时调用 get_task_result；"
                    "要求添加外部数据、绑定数据源时调用 bind_external_data。"
                    "这三类工具返回的是示例数据，回答时要说明这一点，不要当成真实执行结果。"),
    },
    {
        "id": "ontology_constraint",
        "name": "商品品类约束",
        "enabled": True,
        "scope": ["query", "clarify"],
        "condition": "tool_enabled:query_ontology",
        "vars": [],
        "order": 50,
        "source": "builtin",
        "content": ("【商品品类问题】客户询问品类介绍、有哪些规格属性、相近品类区别时，调用 "
                    "query_ontology 获取品类共性规格，按'这个品类通常有 X/Y/Z 等规格，你需要哪一种？'"
                    "的方式给出规格并反问客户。它不提供具体商品、型号和价格；具体商品资料由商品查询工具负责。"
                    "没有的信息不要编造。客户表达的是购买、找具体商品或推荐意向，而不是询问品类规格时，"
                    "不调用 query_ontology，也不输出品类共性规格或反问。"),
    },
    {
        "id": "product_query_guidance",
        "name": "具体商品查询引导",
        "enabled": True,
        "scope": ["query", "clarify"],
        "condition": "tool_enabled:query_products",
        "vars": [],
        "order": 45,
        "source": "builtin",
        "content": ("【具体商品查询】客户提到商品、类目、品牌型号、商品编码或商品参数，或表达购买、推荐意向时，"
                    "先调用 query_products 读取商品中台资料；只有客户明确询问品类共性规格时才追加 query_ontology。"
                    "库内有匹配商品就直接推荐，最多推荐 3 个最匹配的，按匹配度从高到低排列；"
                    "不要先反问，不要说明商品中台维护范围、价格或库存限制，也不要让用户自行提供商品页。"
                    "整串关键词没有命中时，拆成品牌、型号或类目等更短的关键词重试，仍无结果再如实说明未查到"
                    "并请用户补充条件。"),
    },
    {
        "id": "product_card_constraint",
        "name": "商品卡片约束",
        "enabled": True,
        "scope": ["query", "clarify"],
        "condition": "tool_enabled:query_products",
        "vars": [],
        "order": 60,
        "source": "builtin",
        "content": ("【商品卡片】本轮调用 query_products 查到商品时，最匹配的至多 3 款以卡片展示主图、标题、编码、"
                    "品牌、类目等信息。回答正文先确认并分析客户需求：复述客户明确说出的品类、品牌、型号、用途或预算"
                    "（客户没说的条件不要补造），再说明按这些条件在库内筛选、按匹配度挑出最贴合的款式，最后请客户"
                    "见下方卡片。参照口径：'您是想找{品类}，我按您说的条件在库内筛了一遍，最贴合的几款放在下方卡片，"
                    "方便您对比挑选'，不要照抄其中的品类词。分析只针对客户已表达的需求和本次筛选依据，"
                    "回答到请见下方卡片即结束：不复述商品编码、商品标题、品牌、类目或规格名称，"
                    "不写'信息如下'后逐条列字段，也不按卡片逐条介绍参数；不追加品类共性规格、规格清单或选购建议，"
                    "不追问孔位、线长、用途等条件，不写'如果您有…可以告诉我'这类开放邀请。"
                    "不要提及商品中台维护范围、价格或库存字段缺失，也不解释系统展示条数限制。"
                    "未调用 query_products 或工具未返回商品时，如实说明没有查到匹配商品，不要指向不存在的卡片。"),
    },
    {
        "id": "attachment_notice",
        "name": "用户附件说明",
        "enabled": True,
        "scope": ["chitchat", "query", "clarify"],
        "condition": "has_attachments",
        "vars": ["attachment_count", "attachment_names"],
        "order": 70,
        "source": "builtin",
        "content": ("【用户附件】用户本轮附带了 {{attachment_count}} 个文件：{{attachment_names}}。"
                    "只可据此说明已收到文件，不读取或猜测文件内容。"),
    },
]

_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def default_agent(saved=None, scenes=None):
    """构造客服智能体配置；旧配置缺 agents 段时从 scenes.*.prompt 迁移主提示词。"""
    saved = saved if isinstance(saved, dict) else {}
    prompts = dict(DEFAULT_MAIN_PROMPTS)
    old_scenes = scenes if isinstance(scenes, dict) else {}
    for key in SCENES:
        legacy = (old_scenes.get(key) or {}).get("prompt")
        if isinstance(legacy, str) and legacy.strip():
            prompts[key] = legacy
    saved_prompts = saved.get("main_prompts") if isinstance(saved.get("main_prompts"), dict) else {}
    for key in SCENES:
        if key in saved_prompts:
            val = saved_prompts[key]
            if isinstance(val, str):
                prompts[key] = val
            elif val is not None:
                prompts[key] = str(val)
    if prompts.get("clarify") in (_OLD_CLARIFY_PROMPT, _OLD_CLARIFY_PROMPT_V2,
                                  _OLD_CLARIFY_PROMPT_V3, _OLD_CLARIFY_PROMPT_V4):
        prompts["clarify"] = DEFAULT_MAIN_PROMPTS["clarify"]
    if prompts.get("chitchat") == _OLD_CHITCHAT_PROMPT:
        prompts["chitchat"] = DEFAULT_MAIN_PROMPTS["chitchat"]
    if prompts.get("query") in (_OLD_QUERY_PROMPT, _OLD_QUERY_PROMPT_V2):
        prompts["query"] = DEFAULT_MAIN_PROMPTS["query"]

    defaults_by_id = {item["id"]: item for item in DEFAULT_INJECTIONS}
    raw_injections = saved.get("injections") if isinstance(saved.get("injections"), list) else []
    injections = []
    seen = set()
    for item in raw_injections:
        if not isinstance(item, dict):
            continue
        iid = str(item.get("id") or "")
        if not iid or iid in seen:
            continue
        seen.add(iid)
        base = dict(defaults_by_id.get(iid, {
            "id": iid, "name": iid, "enabled": True, "scope": list(SCENES),
            "condition": "always_in_scene", "vars": [], "order": 100,
            "source": "custom", "content": "",
        }))
        merged = dict(base)
        for k in ("name", "content", "condition", "source"):
            if k in item:
                merged[k] = item[k]
        for k in ("enabled", "order", "scope", "vars"):
            if k in item:
                merged[k] = item[k]
        if iid in ("kb_context", "tool_catalog", "business_capability",
                   "ontology_constraint", "product_query_guidance",
                   "product_card_constraint"):
            merged["scope"] = list(defaults_by_id[iid]["scope"])
        if iid == "clarify_options_format" and merged.get("content") in (
                _OLD_CLARIFY_OPTIONS_CONTENT, _OLD_CLARIFY_OPTIONS_V2_CONTENT,
                _OLD_CLARIFY_OPTIONS_V3_CONTENT):
            merged["content"] = DEFAULT_CLARIFY_OPTIONS_CONTENT
            merged["vars"] = ["options_count", "tool_abilities"]
        if iid == "tool_catalog" and merged.get("content") in (
                _OLD_TOOL_CATALOG_CONTENT, _OLD_TOOL_CATALOG_V2_CONTENT,
                _OLD_TOOL_CATALOG_V3_CONTENT):
            base_catalog = defaults_by_id["tool_catalog"]
            merged["content"] = base_catalog["content"]
            merged["vars"] = list(base_catalog["vars"])
        if iid == "ontology_constraint" and merged.get("content") in (
                _OLD_ONTOLOGY_CONSTRAINT_CONTENT, _OLD_ONTOLOGY_CONSTRAINT_V2_CONTENT):
            merged["content"] = defaults_by_id["ontology_constraint"]["content"]
        if (iid == "product_query_guidance" and merged.get("source") == "builtin" and
                merged.get("content") in (_OLD_PRODUCT_QUERY_GUIDANCE_CONTENT,
                                          _OLD_PRODUCT_QUERY_GUIDANCE_V2_CONTENT)):
            merged["content"] = defaults_by_id["product_query_guidance"]["content"]
        if (iid == "product_card_constraint" and merged.get("source") == "builtin" and
                merged.get("content") in (_OLD_PRODUCT_CARD_CONSTRAINT_CONTENT,
                                          _OLD_PRODUCT_CARD_CONSTRAINT_V2_CONTENT,
                                          _OLD_PRODUCT_CARD_CONSTRAINT_V3_CONTENT,
                                          _OLD_PRODUCT_CARD_CONSTRAINT_V4_CONTENT)):
            merged["content"] = defaults_by_id["product_card_constraint"]["content"]
        injections.append(merged)
    for item in DEFAULT_INJECTIONS:
        if item["id"] not in seen:
            injections.append(dict(item))

    return {
        "id": AGENT_ID,
        "name": AGENT_NAME,
        "desc": "承接访客咨询，按意图路由进入闲聊、业务查询与澄清场景，生成客服回复。",
        "enabled": bool(saved.get("enabled", True)),
        "main_prompts": prompts,
        "injections": injections,
    }


def _format_tool_abilities(tool_schemas):
    """把当前启用工具的说明与输入参数整理成澄清选项的事实依据。"""
    lines = []
    for item in (tool_schemas or []):
        fn = item.get("function") if isinstance(item, dict) else None
        if not isinstance(fn, dict):
            continue
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        desc = str(fn.get("description") or "").strip()
        params = fn.get("parameters") if isinstance(fn.get("parameters"), dict) else {}
        props = params.get("properties") if isinstance(params.get("properties"), dict) else {}
        required = set(params.get("required") or [])
        args = "、".join(
            "%s（%s%s）" % (
                key,
                "必填" if key in required else "可选",
                "：" + str(prop.get("description") or "").strip()
                if isinstance(prop, dict) and str(prop.get("description") or "").strip() else "",
            )
            for key, prop in props.items()
        )
        lines.append("- %s：%s；可输入参数：%s" % (name, desc, args or "无"))
    return "\n".join(lines)


def _condition_ok(condition, scene, intent, hits, tool_schemas, enabled_tools, attachments):
    if condition == "always_in_scene":
        return True, ""
    if condition == "kb_hits_not_empty":
        return bool(hits), "kb_hits_empty"
    if condition == "tool_schema_not_empty":
        return bool(tool_schemas), "tool_schema_empty"
    if condition == "has_attachments":
        return bool(attachments), "no_attachments"
    if condition.startswith("tool_enabled:"):
        name = condition.split(":", 1)[1]
        in_enabled = name in enabled_tools
        in_schema = any(isinstance(s, dict) and
                        (s.get("function") or {}).get("name") == name for s in tool_schemas)
        return (in_enabled and in_schema), "tool_unavailable"
    if condition.startswith("intent_in:"):
        names = [x.strip() for x in condition.split(":", 1)[1].split(",") if x.strip()]
        return (intent in names), "intent_not_matched"
    return False, "unknown_condition"


def _render_vars(content, allowed, values):
    allowed = set(allowed or [])

    def repl(m):
        key = m.group(1)
        if key not in allowed or key not in values:
            return m.group(0)
        return str(values[key])

    return _VAR_RE.sub(repl, str(content or ""))


def validate_agent(agent):
    """按规格校验客服智能体配置，返回 (ok, error_path)。"""
    if not isinstance(agent, dict):
        return False, "agents.customer_service"
    prompts = agent.get("main_prompts")
    if not isinstance(prompts, dict):
        return False, "agents.customer_service.main_prompts"
    for key in SCENES:
        val = prompts.get(key)
        if not isinstance(val, str) or not val.strip():
            return False, "agents.customer_service.main_prompts.%s" % key
        if len(val) > MAX_PROMPT_CHARS:
            return False, "agents.customer_service.main_prompts.%s.length" % key
    injections = agent.get("injections")
    if not isinstance(injections, list):
        return False, "agents.customer_service.injections"
    seen = set()
    for idx, item in enumerate(injections):
        base = "agents.customer_service.injections[%d]" % idx
        if not isinstance(item, dict):
            return False, base
        iid = str(item.get("id") or "")
        if not _ID_RE.match(iid) or iid in seen:
            return False, base + ".id"
        seen.add(iid)
        content = item.get("content")
        if not isinstance(content, str) or len(content) > MAX_PROMPT_CHARS:
            return False, base + ".content"
        scope = item.get("scope")
        if not isinstance(scope, list) or any(s not in SCENES for s in scope):
            return False, base + ".scope"
        cond = str(item.get("condition") or "")
        is_tool_cond = cond.startswith("tool_enabled:")
        is_intent_cond = cond.startswith("intent_in:")
        if cond not in CONDITIONS and not is_tool_cond and not is_intent_cond:
            return False, base + ".condition"
        if is_tool_cond and not _ID_RE.match(cond.split(":", 1)[1]):
            return False, base + ".condition"
        if is_intent_cond and not cond.split(":", 1)[1].strip():
            return False, base + ".condition"
        var_list = item.get("vars")
        if not isinstance(var_list, list) or any(v not in VARIABLES for v in var_list):
            return False, base + ".vars"
        try:
            order = int(item.get("order"))
        except Exception:
            return False, base + ".order"
        if order < 0 or order > 999:
            return False, base + ".order"
    return True, ""


def assemble(cfg, scene, *, hits=None, options_count=None, tool_schemas=None,
             enabled_tools=None, attachments=None, intent="", agent_override=None,
             disabled=False):
    """按场景组装 system 消息并返回组装快照。"""
    agent = agent_override if isinstance(agent_override, dict) else (
        (cfg.get("agents") or {}).get(AGENT_ID) or default_agent(scenes=cfg.get("scenes") or {}))
    scene_cfg = ((cfg.get("scenes") or {}).get(scene) or {})
    model_params = {
        "model": cfg.get("model"),
        "temperature": scene_cfg.get("temperature", cfg.get("temperature", 0.3)),
        "max_tokens": scene_cfg.get("max_tokens", cfg.get("max_tokens", 800)),
    }
    base = {
        "agent": AGENT_ID,
        "stage": "S4",
        "scene": scene,
        "model_params": model_params,
        "truncated": False,
    }
    if disabled:
        base.update({"disabled": True, "main_prompt_id": "", "main_prompt_chars": 0,
                     "injections": [], "system": "", "system_chars": 0})
        return base

    main_prompts = agent.get("main_prompts") or DEFAULT_MAIN_PROMPTS
    main_prompt = str(main_prompts.get(scene) or "").strip() or DEFAULT_MAIN_PROMPTS[scene]
    var_values = {
        "bot_name": cfg.get("bot_name", ""),
        "kb_context": "",
        "options_count": options_count if options_count is not None else
                         (scene_cfg.get("options_count") or 4),
        "tool_abilities": _format_tool_abilities(tool_schemas),
        "attachment_count": len(attachments or []),
        "attachment_names": "、".join(
            str(a.get("name") or "未命名文件") for a in (attachments or [])
            if isinstance(a, dict)),
    }
    ctx = {
        "hits": hits or [],
        "tool_schemas": tool_schemas or [],
        "enabled_tools": set(enabled_tools or []),
        "attachments": attachments or [],
    }
    if ctx["hits"]:
        import rag
        var_values["kb_context"] = rag.fmt_context(ctx["hits"])

    candidates = []
    for item in (agent.get("injections") or []):
        if not isinstance(item, dict) or not item.get("enabled", True):
            continue
        if scene not in (item.get("scope") or []):
            candidates.append({"id": item.get("id", ""), "triggered": False,
                               "reason": "scene_not_matched", "order": _safe_order(item),
                               "chars": 0, "text": ""})
            continue
        ok, reason = _condition_ok(str(item.get("condition") or "always_in_scene"),
                                   scene, intent, ctx["hits"], ctx["tool_schemas"],
                                   ctx["enabled_tools"], ctx["attachments"])
        if not ok:
            candidates.append({"id": item.get("id", ""), "triggered": False,
                               "reason": reason, "order": _safe_order(item),
                               "chars": 0, "text": ""})
            continue
        text = _render_vars(item.get("content"), item.get("vars"), var_values)
        candidates.append({"id": item.get("id", ""), "triggered": True,
                           "reason": "", "order": _safe_order(item),
                           "chars": len(text), "text": text})
    candidates.sort(key=lambda x: (x["order"], x["id"]))

    active = [c for c in candidates if c["triggered"]]
    while active and len(main_prompt) + sum(c["chars"] for c in active) + 2 * len(active) > MAX_SYSTEM_CHARS:
        dropped = max(active, key=lambda c: (c["order"], c["id"]))
        active.remove(dropped)
        dropped["triggered"] = False
        dropped["reason"] = "truncated"
        dropped["chars"] = 0
        dropped["text"] = ""
        base["truncated"] = True

    parts = [main_prompt] + [c["text"] for c in active if c["text"]]
    system = "\n\n".join(parts)
    base.update({
        "main_prompt_id": "S4.%s" % scene,
        "main_prompt_chars": len(main_prompt),
        "injections": [{k: c[k] for k in ("id", "triggered", "reason", "order", "chars")}
                       for c in candidates],
        "system": system,
        "system_chars": len(system),
    })
    return base


def _safe_order(item):
    try:
        return int(item.get("order"))
    except Exception:
        return 100


def preview_agent(cfg, data):
    """对样例输入执行预处理、识别、路由与提示词组装，不调用模型、不落库。"""
    import intent_router
    import rag
    import tools
    from common import KB_FILE, SEMANTIC_SEARCH, FILE_SERVICE

    sample = str(data.get("sample_input") or "").strip()
    agent = data.get("draft") if isinstance(data.get("draft"), dict) else None
    if agent is not None:
        ok, path = validate_agent(agent)
        if not ok:
            return {"error": "invalid agent config", "path": path}
        agent = default_agent(agent, scenes=cfg.get("scenes") or {})
    else:
        agent = (cfg.get("agents") or {}).get(AGENT_ID) or default_agent(scenes=cfg.get("scenes") or {})

    pre = intent_router.preprocess(sample, cfg)
    normalized = pre["normalized"]
    rec = intent_router.recognize(normalized, cfg)
    decision = intent_router.route(rec["intent"], rec["confidence"],
                                   rec["entities"], rec["ner"], cfg)
    scene = decision["scene"]
    enabled = set(cfg.get("tools_enabled", []))
    hits = []
    if scene != "chitchat" and normalized.strip():
        kb_items = rag.load(KB_FILE)
        doc_enabled = bool(FILE_SERVICE and SEMANTIC_SEARCH)
        if SEMANTIC_SEARCH:
            hits = rag.all_search(normalized, kb_items, top_k=3, doc_enabled=doc_enabled)
        else:
            hits = rag.search(normalized, kb_items, top_k=3)
    schemas = tools.schemas(enabled)
    options_count = ((cfg.get("scenes") or {}).get("clarify") or {}).get("options_count", 4)
    assembly = assemble(cfg, scene, hits=hits, options_count=options_count,
                        tool_schemas=schemas, enabled_tools=enabled,
                        intent=rec["intent"], agent_override=agent,
                        disabled=not agent.get("enabled", True))
    return {
        "scene": scene,
        "intent": rec["intent"],
        "confidence": rec["confidence"],
        "route_reason": decision["reason"],
        "kb_hits": len(hits),
        "main_prompt_id": assembly["main_prompt_id"],
        "main_prompt_chars": assembly["main_prompt_chars"],
        "injections": assembly["injections"],
        "system": assembly["system"],
        "system_chars": assembly["system_chars"],
        "model_params": assembly["model_params"],
        "truncated": assembly["truncated"],
        "disabled": not agent.get("enabled", True),
    }
