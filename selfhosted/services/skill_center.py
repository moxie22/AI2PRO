# -*- coding: utf-8 -*-
"""技能中心：tools 与提示词的可视化编排、编译、匹配与试运行。

技能以「有向流程图」表达：开始节点出发，经过工具节点与推理节点，最终到输出节点。
保存时校验图结构并编译为有序步骤；客服对话命中技能后，按编排结果扩展下发工具集合、
注入技能提示词，使智能体联动多个工具或凭自身能力解决用户问题。
配置随 cfg["skills"] 持久化到 config.json，与工具中心共用同一套工具目录。
"""
import re
import threading
import time

from common import load_config, save_config
import tools

SKILL_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
NODE_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
NODE_TYPES = ("start", "tool", "reason", "end")
FAIL_POLICIES = ("fallback_model", "stop")
MAX_SKILLS = 40
MAX_NODES = 24
MAX_EDGES = 32
MAX_PROMPT_CHARS = 2000
MAX_KEYWORDS = 30
_LOCK = threading.Lock()


def default_skills():
    """预置三组可联动多个工具中心的技能，默认停用，启用后参与客服应答。"""
    return [
        {
            "id": "product_consult",
            "name": "商品咨询技能",
            "description": "按品类共性规格与具体商品资料联动查询，给出选购建议并输出商品卡片。",
            "enabled": False,
            "priority": 30,
            "keywords": ["商品", "型号", "价格", "推荐", "选购", "品牌", "买", "多少钱", "哪款"],
            "prompt": ("先理解用户要解决的选购问题，再按编排步骤联动查询品类规格与具体商品；"
                       "有匹配商品时依据返回结果回答并给出选购建议，没有匹配时说明原因并请用户补充条件，不要编造参数。"),
            "nodes": [
                {"id": "n_start", "type": "start", "name": "接收咨询", "tool": "", "prompt": "",
                 "on_fail": "fallback_model", "x": 40, "y": 150},
                {"id": "n_ontology", "type": "tool", "name": "查品类规格", "tool": "query_ontology",
                 "prompt": "用户询问品类共性规格、属性或相近品类区别时使用。",
                 "on_fail": "fallback_model", "x": 250, "y": 60},
                {"id": "n_products", "type": "tool", "name": "查具体商品", "tool": "query_products",
                 "prompt": "用户提到具体商品、品牌型号、预算或推荐意向时使用；整串未命中时拆短关键词重试。",
                 "on_fail": "fallback_model", "x": 250, "y": 240},
                {"id": "n_end", "type": "end", "name": "汇总答复", "tool": "",
                 "prompt": "先说明已理解的需求，再结合查询结果给出选购建议；实际返回商品卡片时正文不复述编码与标题。",
                 "on_fail": "fallback_model", "x": 480, "y": 150},
            ],
            "edges": [
                {"id": "e1", "from": "n_start", "to": "n_ontology"},
                {"id": "e2", "from": "n_start", "to": "n_products"},
                {"id": "e3", "from": "n_ontology", "to": "n_end"},
                {"id": "e4", "from": "n_products", "to": "n_end"},
            ],
        },
        {
            "id": "weather_guide",
            "name": "天气出行技能",
            "description": "联动城市坐标与天气工具，回答实时天气并补充出行建议。",
            "enabled": False,
            "priority": 20,
            "keywords": ["天气", "气温", "下雨", "温度", "穿衣", "出行", "冷不冷", "热不热"],
            "prompt": ("先确认用户询问的城市与时间范围，按编排步骤调用天气相关工具获取实时数据；"
                       "数据不足时再补足坐标查询，回答时说明数据来源并给出简短出行建议。"),
            "nodes": [
                {"id": "n_start", "type": "start", "name": "接收询问", "tool": "", "prompt": "",
                 "on_fail": "fallback_model", "x": 40, "y": 150},
                {"id": "n_weather", "type": "tool", "name": "查询天气", "tool": "get_weather",
                 "prompt": "按城市名查询当前天气、温度与风力。",
                 "on_fail": "fallback_model", "x": 250, "y": 80},
                {"id": "n_coords", "type": "tool", "name": "核对城市坐标", "tool": "city_to_coords",
                 "prompt": "城市名模糊或天气工具未找到城市时调用。",
                 "on_fail": "fallback_model", "x": 250, "y": 240},
                {"id": "n_end", "type": "end", "name": "出行建议", "tool": "",
                 "prompt": "用一句话概括天气，再结合温度与降雨给出穿衣或出行提醒。",
                 "on_fail": "fallback_model", "x": 480, "y": 150},
            ],
            "edges": [
                {"id": "e1", "from": "n_start", "to": "n_weather"},
                {"id": "e2", "from": "n_start", "to": "n_coords"},
                {"id": "e3", "from": "n_weather", "to": "n_end"},
                {"id": "e4", "from": "n_coords", "to": "n_end"},
            ],
        },
        {
            "id": "info_lookup",
            "name": "即时信息技能",
            "description": "联动汇率、翻译、时间、节假日与 IP 查询工具，处理实时信息类问题。",
            "enabled": False,
            "priority": 10,
            "keywords": ["汇率", "兑换", "兑", "美元", "人民币", "欧元", "日元", "翻译",
                         "几点", "时间", "节假日", "放假", "ip地址", "ip归属"],
            "prompt": ("识别用户要查询的即时信息类型，调用对应工具获取真实结果；"
                       "不同维度的结果不要互相冒充，工具未覆盖的内容如实说明。"),
            "nodes": [
                {"id": "n_start", "type": "start", "name": "识别查询类型", "tool": "", "prompt": "",
                 "on_fail": "fallback_model", "x": 40, "y": 150},
                {"id": "n_finance", "type": "tool", "name": "汇率与翻译", "tool": "get_exchange_rate",
                 "prompt": "涉及货币换算时调用；文本翻译改用 translate_text。",
                 "on_fail": "fallback_model", "x": 250, "y": 60},
                {"id": "n_time", "type": "tool", "name": "时间与节假日", "tool": "get_current_time",
                 "prompt": "涉及当前时间或节假日时调用，节假日可追加 get_holidays。",
                 "on_fail": "fallback_model", "x": 250, "y": 240},
                {"id": "n_end", "type": "end", "name": "给出结论", "tool": "",
                 "prompt": "先给结果，再简要说明查询口径与单位，不编造工具未返回的信息。",
                 "on_fail": "fallback_model", "x": 480, "y": 150},
            ],
            "edges": [
                {"id": "e1", "from": "n_start", "to": "n_finance"},
                {"id": "e2", "from": "n_start", "to": "n_time"},
                {"id": "e3", "from": "n_finance", "to": "n_end"},
                {"id": "e4", "from": "n_time", "to": "n_end"},
            ],
        },
        {
            "id": "product_audit",
            "name": "商品审核技能",
            "description": "按《商品审核SOP》原文逐条执行字段、类目、不可售品类、属性、品牌、单位、违禁词与结论汇总，逐步记录执行依据。",
            "enabled": False,
            "priority": 40,
            "keywords": ["商品审核", "准入审核", "审核清单", "不可售品类", "违禁词", "审核报告"],
            "prompt": "按《商品审核SOP》原文执行准入审核，逐步调用对应核验工具并引用判断依据原文；只引用系统规则，不新增清单之外的规则。",
            "nodes": [
                {"id": "n_start", "type": "start", "name": "接收商品清单", "tool": "", "prompt": "",
                 "on_fail": "stop", "x": 30, "y": 150},
                {"id": "n_field", "type": "tool", "name": "字段核验", "tool": "tool_field_check",
                 "prompt": "按 SOP 步骤 1 逐项核验必填字段与价格，缺项标字段缺失后继续。",
                 "on_fail": "stop", "x": 180, "y": 40},
                {"id": "n_cat", "type": "tool", "name": "类目核验", "tool": "tool_category_check",
                 "prompt": "按 SOP 步骤 2 核验类目编码存在与类目完整路径一致。",
                 "on_fail": "stop", "x": 180, "y": 260},
                {"id": "n_unsell_rule", "type": "tool", "name": "不可售品类规则核验", "tool": "tool_unsellable_category_rule",
                 "prompt": "按 SOP 步骤 3-1 精确命中不可售品类清单并引用判断依据原文。",
                 "on_fail": "stop", "x": 360, "y": 40},
                {"id": "n_unsell_ai", "type": "tool", "name": "不可售品类语义核验", "tool": "tool_unsellable_category_semantic",
                 "prompt": "按 SOP 步骤 3-2 三条判据对候选做语义相似裁决，只裁决不新增规则。",
                 "on_fail": "fallback_model", "x": 360, "y": 260},
                {"id": "n_attr", "type": "tool", "name": "商品属性核验", "tool": "tool_attribute_check",
                 "prompt": "按 SOP 步骤 4 核验属性名命中类目挂载模板与属性值类型、值域。",
                 "on_fail": "stop", "x": 540, "y": 40},
                {"id": "n_brand", "type": "tool", "name": "品牌核验", "tool": "tool_brand_check",
                 "prompt": "按 SOP 步骤 5 核验不可售品牌清单与系统品牌库。",
                 "on_fail": "stop", "x": 540, "y": 260},
                {"id": "n_unit", "type": "tool", "name": "单位核验", "tool": "tool_unit_check",
                 "prompt": "按 SOP 步骤 6 核验销售单位是否命中系统单位库。",
                 "on_fail": "stop", "x": 720, "y": 40},
                {"id": "n_word", "type": "tool", "name": "违禁词核验", "tool": "tool_banned_word_check",
                 "prompt": "按 SOP 步骤 7 做词级精确命中与放行白名单核对，引用判断依据原文。",
                 "on_fail": "stop", "x": 720, "y": 260},
                {"id": "n_summary", "type": "tool", "name": "结论汇总", "tool": "tool_summary",
                 "prompt": "按 SOP 步骤 8 合并各步骤结论、说明、待治理与修改要求。",
                 "on_fail": "stop", "x": 900, "y": 150},
                {"id": "n_end", "type": "end", "name": "输出报告与明细", "tool": "",
                 "prompt": "按 SOP 模板输出审核结果报告与逐条审核明细。",
                 "on_fail": "stop", "x": 1080, "y": 150},
            ],
            "edges": [
                {"id": "e1", "from": "n_start", "to": "n_field"},
                {"id": "e2", "from": "n_start", "to": "n_cat"},
                {"id": "e3", "from": "n_field", "to": "n_unsell_rule"},
                {"id": "e4", "from": "n_cat", "to": "n_unsell_ai"},
                {"id": "e5", "from": "n_unsell_rule", "to": "n_attr"},
                {"id": "e6", "from": "n_unsell_ai", "to": "n_brand"},
                {"id": "e7", "from": "n_attr", "to": "n_unit"},
                {"id": "e8", "from": "n_brand", "to": "n_word"},
                {"id": "e9", "from": "n_unit", "to": "n_summary"},
                {"id": "e10", "from": "n_word", "to": "n_summary"},
                {"id": "e11", "from": "n_summary", "to": "n_end"},
            ],
        },
    ]


def tool_names():
    return set(t["name"] for t in tools.catalog())


def get_skills(cfg=None):
    cfg = cfg if isinstance(cfg, dict) else load_config()
    saved = cfg.get("skills")
    if not isinstance(saved, list):
        return default_skills()
    items = [normalize_skill(s) for s in saved if isinstance(s, dict)]
    known = {s["id"] for s in items}
    # 旧配置自动补齐内置技能，保证技能中心始终可见
    for s in default_skills():
        if s["id"] not in known:
            items.append(normalize_skill(s))
    return items


def normalize_skill(skill):
    """补齐默认字段并规整节点坐标，避免旧配置或手工编辑缺字段。"""
    s = dict(skill or {})
    s["id"] = str(s.get("id") or "")
    s["name"] = str(s.get("name") or s["id"])[:80]
    s["description"] = str(s.get("description") or "")[:300]
    s["enabled"] = bool(s.get("enabled", False))
    try:
        s["priority"] = max(0, min(999, int(s.get("priority", 10))))
    except (TypeError, ValueError):
        s["priority"] = 10
    kws = s.get("keywords")
    if isinstance(kws, str):
        kws = re.split(r"[,，\n]+", kws)
    s["keywords"] = [str(k).strip()[:40] for k in (kws or []) if str(k).strip()][:MAX_KEYWORDS]
    s["prompt"] = str(s.get("prompt") or "")[:MAX_PROMPT_CHARS]
    nodes = []
    for idx, n in enumerate(s.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        node = {
            "id": str(n.get("id") or ("n%d" % (idx + 1)))[:40],
            "type": str(n.get("type") or "reason"),
            "name": str(n.get("name") or "")[:60],
            "tool": str(n.get("tool") or "")[:80],
            "prompt": str(n.get("prompt") or "")[:MAX_PROMPT_CHARS],
            "on_fail": str(n.get("on_fail") or "fallback_model"),
        }
        try:
            node["x"] = max(0, min(4000, int(n.get("x", 40 + idx * 180))))
            node["y"] = max(0, min(3000, int(n.get("y", 120))))
        except (TypeError, ValueError):
            node["x"], node["y"] = 40 + idx * 180, 120
        nodes.append(node)
    s["nodes"] = nodes
    edges = []
    for idx, e in enumerate(s.get("edges") or []):
        if not isinstance(e, dict):
            continue
        edges.append({
            "id": str(e.get("id") or ("e%d" % (idx + 1)))[:40],
            "from": str(e.get("from") or ""),
            "to": str(e.get("to") or ""),
        })
    s["edges"] = edges
    return s


def validate_skill(skill, known_tools=None):
    """校验技能定义与流程图结构，返回 (是否通过, 错误说明)。"""
    s = normalize_skill(skill)
    known = tool_names() if known_tools is None else set(known_tools)
    if not SKILL_ID_RE.match(s["id"]):
        return False, "技能标识须以小写字母开头，仅含小写字母、数字与下划线"
    if not s["name"].strip():
        return False, "技能名称不能为空"
    if len(s["prompt"]) > MAX_PROMPT_CHARS:
        return False, "技能提示词超过 %d 字" % MAX_PROMPT_CHARS
    nodes = s["nodes"]
    if not nodes or len(nodes) > MAX_NODES:
        return False, "节点数量须在 1 至 %d 之间" % MAX_NODES
    by_id = {}
    for n in nodes:
        if not NODE_ID_RE.match(n["id"]) or n["id"] in by_id:
            return False, "节点标识非法或重复：" + n["id"]
        if n["type"] not in NODE_TYPES:
            return False, "未知节点类型：" + n["type"]
        if n["on_fail"] not in FAIL_POLICIES:
            return False, "未知失败处理方式：" + n["on_fail"]
        if n["type"] == "tool" and n["tool"] not in known:
            return False, "工具节点绑定了不存在的工具：" + n["tool"]
        if n["type"] in ("reason", "end") and not n["prompt"].strip():
            return False, "节点提示词不能为空：" + n["name"]
        by_id[n["id"]] = n
    starts = [n for n in nodes if n["type"] == "start"]
    ends = [n for n in nodes if n["type"] == "end"]
    if len(starts) != 1:
        return False, "编排图须有且仅有一个开始节点"
    if not ends:
        return False, "编排图至少需要一个输出节点"
    if len(s["edges"]) > MAX_EDGES:
        return False, "连线数量超过 %d 条" % MAX_EDGES
    out_deg = {nid: 0 for nid in by_id}
    in_deg = {nid: 0 for nid in by_id}
    adj = {nid: [] for nid in by_id}
    seen_edges = set()
    for e in s["edges"]:
        a, b = e["from"], e["to"]
        if a not in by_id or b not in by_id or a == b:
            return False, "连线端点不存在或指向自身"
        if (a, b) in seen_edges:
            return False, "存在重复连线"
        seen_edges.add((a, b))
        adj[a].append(b)
        out_deg[a] += 1
        in_deg[b] += 1
    if any(out_deg[n["id"]] == 0 for n in nodes if n["type"] in ("start", "tool", "reason")):
        return False, "存在未连接后续步骤的节点"
    if any(in_deg[n["id"]] == 0 for n in nodes if n["type"] != "start"):
        return False, "存在未接入编排的节点"
    # 从开始节点做拓扑排序，同时检出环与不可达节点
    indeg = dict(in_deg)
    queue = [starts[0]["id"]]
    order = []
    while queue:
        nid = queue.pop(0)
        order.append(nid)
        for nxt in adj[nid]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(nodes):
        return False, "编排图存在环路或不可达节点"
    return True, ""


def compile_graph(skill):
    """把可视化编排图编译为有序执行步骤与工具清单。"""
    s = normalize_skill(skill)
    by_id = {n["id"]: n for n in s["nodes"]}
    adj = {nid: [] for nid in by_id}
    for e in s["edges"]:
        adj[e["from"]].append(e["to"])
    start = next(n["id"] for n in s["nodes"] if n["type"] == "start")
    indeg = {n["id"]: 0 for n in s["nodes"]}
    for e in s["edges"]:
        indeg[e["to"]] += 1
    queue = [start]
    order = []
    while queue:
        nid = queue.pop(0)
        order.append(nid)
        for nxt in adj[nid]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    steps = []
    used_tools = []
    for idx, nid in enumerate(order, 1):
        n = by_id[nid]
        step = {
            "order": idx,
            "node_id": nid,
            "type": n["type"],
            "name": n["name"],
            "tool": n["tool"],
            "prompt": n["prompt"],
            "on_fail": n["on_fail"],
        }
        steps.append(step)
        if n["type"] == "tool" and n["tool"] not in used_tools:
            used_tools.append(n["tool"])
    return {"steps": steps, "tools": used_tools, "step_count": len(steps)}


def build_prompt_block(skill, compiled=None):
    """把技能编排编译为注入系统消息的提示词块；预览与真实对话共用。"""
    s = normalize_skill(skill)
    cp = compiled or compile_graph(s)
    lines = ["【技能编排：%s】" % s["name"]]
    if s["description"]:
        lines.append("技能目标：" + s["description"])
    if s["prompt"]:
        lines.append("技能要求：" + s["prompt"])
    lines.append("按以下编排步骤联动工具或自身能力解决问题：")
    for st in cp["steps"]:
        t = st["type"]
        if t == "tool":
            extra = ("；失败处理：" + ("转为自身分析补答" if st["on_fail"] == "fallback_model" else "停止并说明"))
            lines.append("%d. 工具节点「%s」：按用户问题调用 %s%s%s" % (
                st["order"], st["name"], st["tool"],
                ("；" + st["prompt"]) if st["prompt"] else "", extra))
        elif t == "reason":
            lines.append("%d. 推理节点「%s」：%s" % (st["order"], st["name"], st["prompt"]))
        elif t == "end":
            lines.append("%d. 输出节点「%s」：%s" % (st["order"], st["name"], st["prompt"]))
    lines.append("约束：优先按编排联动多个工具，工具未覆盖的部分凭自身能力补充；不得编造工具未返回的结果。")
    return "\n".join(lines)


def match_skill(text, skills):
    """按关键词命中数与优先级选出最匹配的启用技能。"""
    q = str(text or "").strip().lower()
    if not q:
        return None, {"matched": False, "reason": "empty_input"}
    best = None
    best_score = None
    fallback = None
    for raw in skills:
        s = normalize_skill(raw)
        if not s["enabled"]:
            continue
        hits = sum(1 for k in s["keywords"] if k.lower() in q)
        if hits:
            score = (s["priority"], hits)
            if best_score is None or score > best_score:
                best, best_score = s, score
        elif not s["keywords"] and fallback is None:
            fallback = s
    if best:
        return best, {"matched": True, "reason": "keyword_hit", "keyword_hits": best_score[1]}
    if fallback:
        return fallback, {"matched": True, "reason": "fallback"}
    return None, {"matched": False, "reason": "no_skill_matched"}


def save_skill(skill, skill_id=None):
    """新增或更新一个技能，返回 (状态码, 结果体)。"""
    with _LOCK:
        cfg = load_config()
        items = get_skills(cfg)
        s = normalize_skill(skill)
        if skill_id is not None:
            s["id"] = str(skill_id)
        ok, err = validate_skill(s)
        if not ok:
            return 400, {"error": err}
        if len(items) >= MAX_SKILLS and not any(x["id"] == s["id"] for x in items):
            return 400, {"error": "技能数量达到上限 %d" % MAX_SKILLS}
        found = False
        for i, old in enumerate(items):
            if old["id"] == s["id"]:
                items[i] = s
                found = True
                break
        if not found:
            items.append(s)
        cfg["skills"] = items
        save_config(cfg)
        return 200, {"ok": True, "skill": s, "created": not found,
                     "compiled": compile_graph(s)}


def delete_skill(skill_id):
    with _LOCK:
        cfg = load_config()
        items = get_skills(cfg)
        left = [x for x in items if x["id"] != skill_id]
        if len(left) == len(items):
            return 404, {"error": "技能不存在"}
        cfg["skills"] = left
        save_config(cfg)
        return 200, {"ok": True, "deleted": skill_id}


def preview_skill(skill, sample_input=""):
    """试运行编排：返回命中结果、有序步骤、下发工具与系统提示词片段，不调用模型。"""
    s = normalize_skill(skill)
    ok, err = validate_skill(s)
    if not ok:
        return 400, {"error": err}
    cp = compile_graph(s)
    matched, reason = match_skill(sample_input, [dict(s, enabled=True)])
    known = tool_names()
    missing = [t for t in cp["tools"] if t not in known]
    return 200, {
        "ok": True,
        "skill_id": s["id"],
        "skill_name": s["name"],
        "enabled": s["enabled"],
        "sample_input": str(sample_input or ""),
        "matched": matched is not None,
        "match_reason": reason.get("reason", ""),
        "steps": cp["steps"],
        "tools": cp["tools"],
        "missing_tools": missing,
        "prompt_block": build_prompt_block(s, cp),
        "prompt_chars": len(build_prompt_block(s, cp)),
    }


USAGE_CACHE_PREFIX = "cs:skill:usage_stats:"
USAGE_CACHE_TTL = 60


def usage_stats(limit=1000):
    """从对话链路日志统计技能命中次数与最近调用记录；生成列索引 + Redis 缓存 60 秒避免全表扫描。"""
    lim = int(max(1, min(5000, limit)))
    try:
        import db
        if not db.mysql_enabled():
            return {"items": [], "total_calls": 0}
        client = db._redis()
        ck = USAGE_CACHE_PREFIX + str(lim)
        if client is not None:
            raw = client.get(ck)
            if raw is not None:
                return db._unpack(raw)
        conn = db._connect()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT `skill_id`, "
                    "JSON_UNQUOTE(JSON_EXTRACT(`trace_json`,'$.skill.name')), "
                    "LEFT(`raw_input`,300), `created_at`, "
                    "JSON_EXTRACT(`trace_json`,'$.skill.tools'), "
                    "JSON_EXTRACT(`trace_json`,'$.skill.steps') "
                    "FROM `chat_trace` WHERE `skill_id` IS NOT NULL AND `skill_id`<>'' "
                    "ORDER BY `id` DESC LIMIT %s",
                    (int(max(1, min(5000, limit))),))
                rows = cur.fetchall()
        finally:
            conn.close()
    except Exception:
        return {"items": [], "total_calls": 0}
    import json

    def _jload(raw, default):
        try:
            val = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            return default
        return val if val is not None else default

    counts = {}
    records = []
    for sid, sname, question, created_at, tools_raw, steps_raw in rows:
        sid = str(sid or "")
        if not sid:
            continue
        sname = str(sname or sid)
        item = counts.setdefault(sid, {"id": sid, "name": sname,
                                       "call_count": 0, "last_called_at": None})
        item["call_count"] += 1
        stamp = str(created_at or "")
        if not item["last_called_at"]:
            item["last_called_at"] = stamp
        if len(records) < 50:
            steps = _jload(steps_raw, [])
            if not isinstance(steps, list):
                steps = []
            records.append({
                "skill_id": sid,
                "skill_name": sname,
                "time": stamp,
                "question": str(question or "")[:300],
                "tools": _jload(tools_raw, []),
                "steps": [s.get("name") for s in steps if isinstance(s, dict)],
            })
    out = {"items": sorted(counts.values(), key=lambda x: -x["call_count"]),
           "total_calls": sum(x["call_count"] for x in counts.values()),
           "records": records}
    try:
        if client is not None:
            client.set(ck, db._pack(out), ex=USAGE_CACHE_TTL)
    except Exception:
        pass
    return out
