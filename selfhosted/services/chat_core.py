# -*- coding: utf-8 -*-
"""对话编排核心：从 server.py 的 _handle_chat 原样抽取为纯函数。

业务逻辑不改，只把依赖注入为参数，方便对话服务独立调用：
- send(status, body) 由服务的响应方法提供
- load_config / call_model / tools / rag / kb 路径由 common 与本模块提供
"""
import json
import re
import time
import urllib.error

from common import (
    KB_FILE, DEEPSEEK_KEY, MAX_TOOL_ROUNDS, ORCHESTRATION_PROMPT,
    SEMANTIC_SEARCH, FILE_SERVICE, load_config, call_model,
)
import tools
import rag
import visitlog
import intent_router


def extract_options(text):
    """从模型回复末尾解析「选项：标签」行，返回 (去掉选项行的正文, [{label,value}])。
    模型生成的选项更贴合当前语境，优先于配置示例库。"""
    lines = str(text or "").split("\n")
    opts = []
    cut = len(lines)
    while cut > 0:
        m = re.match(r"^\s*选项\s*[:：]\s*(.+?)\s*$", lines[cut - 1])
        if not m or not m.group(1):
            break
        label = m.group(1).strip()
        if label not in [o["label"] for o in opts]:
            opts.append({"label": label, "value": label})
        cut -= 1
    if not opts:
        return str(text or ""), []
    opts.reverse()
    body = "\n".join(lines[:cut]).rstrip()
    return body, opts


_PHANTOM_CARD_RE = re.compile(
    r"(商品卡片|下方卡片|已为您找到|已找到符合|已找到该商品|已找到.*?商品)"
)


def strip_phantom_card_claims(text):
    """没有商品卡片产出时，移除声称已找到商品或指向卡片的句子。"""
    text = str(text or "")
    if not text or not _PHANTOM_CARD_RE.search(text):
        return text
    kept = [line for line in text.splitlines()
            if not _PHANTOM_CARD_RE.search(line)]
    return "\n".join(kept).strip()


def handle_chat(data, send):
    """处理一次 /api/chat 请求。send 为 (status, body) -> None 的响应回调。"""
    if not DEEPSEEK_KEY:
        send(500, {"error": "server DEEPSEEK_KEY not set"})
        return
    cfg = load_config()
    messages = data.get("messages", [])
    visitor_id = str(data.get("visitor_id", "") or "")
    entry = str(data.get("entry", "") or "")
    session_id = visitlog.ensure_session(visitor_id, entry)
    if not isinstance(messages, list) or not messages:
        send(400, {"error": "messages required"})
        return

    enabled = set(cfg.get("tools_enabled", []))

    last_user = ""
    for m in reversed(messages):
        if isinstance(m, dict) and m.get("role") == "user":
            last_user = str(m.get("content", ""))
            break
    input_source = str(data.get("input_source", "text") or "text")
    selected_option = str(data.get("selected_option", "") or "")
    attachments = []
    for m in reversed(messages):
        if isinstance(m, dict) and m.get("role") == "user":
            atts = m.get("attachments")
            if isinstance(atts, list):
                attachments = [
                    {"fileId": a.get("fileId"), "name": str(a.get("name") or ""),
                     "size": a.get("size"), "mime": str(a.get("mime") or ""),
                     "url": str(a.get("url") or "")}
                    for a in atts if isinstance(a, dict)
                ][:9]
            break

    # ---- ① 预处理 → ② 识别 → ③ 路由 ----
    pre = intent_router.preprocess(last_user, cfg)
    normalized = pre["normalized"]
    rec = intent_router.recognize(normalized, cfg)
    decision = intent_router.route(rec["intent"], rec["confidence"],
                                   rec["entities"], rec["ner"], cfg)
    scene = decision["scene"]
    scene_cfg = ((cfg.get("scenes") or {}).get(
        "chitchat" if scene == "chitchat" else "clarify" if scene == "clarify" else "query") or {})
    scene_hit = dict(cfg)
    scene_hit["temperature"] = scene_cfg.get("temperature", cfg.get("temperature", 0.3))
    scene_hit["max_tokens"] = scene_cfg.get("max_tokens", cfg.get("max_tokens", 800))
    scene_prompt = str(scene_cfg.get("prompt") or ORCHESTRATION_PROMPT)

    # 闲聊/澄清不检索知识库、不传工具；业务查询沿用原检索与工具链路
    kb_items = rag.load(KB_FILE)
    semantic_used = False
    doc_enabled = bool(FILE_SERVICE and SEMANTIC_SEARCH)
    if scene == "query" and normalized.strip():
        if SEMANTIC_SEARCH:
            hits = rag.all_search(normalized, kb_items, top_k=3, doc_enabled=doc_enabled)
            semantic_used = any(h.get("source") in ("semantic", "both") for h in hits)
        else:
            hits = rag.search(normalized, kb_items, top_k=3)
    else:
        hits = []
    if hits:
        system = (scene_prompt
                  + "\n\n以下是从知识库检索到的资料，请优先依据这些内容回答；"
                  "资料没有覆盖的部分就说明不确定，不要编造：\n"
                  + rag.fmt_context(hits))
        kb_source = "知识库"
    else:
        system = scene_prompt
        kb_source = "无"
    if SEMANTIC_SEARCH and not semantic_used:
        kb_source = "literal(fallback)"
    if scene == "clarify":
        options = intent_router.clarify_options(rec["intent"], cfg, rec["matched"])
        system += ("\n\n请在回答末尾给出 %d 个可点击的推荐选项，每项一行，"
                   "格式为「选项：标签」，用中文回答：" % len(options))
    else:
        options = []
    schemas = tools.schemas(enabled) if scene == "query" else []
    if schemas:
        system += ("\n\n【可用工具】你可以调用工具查询实时信息（天气、坐标、汇率、翻译、"
                   "IP、时间、节假日），以及商品知识（品类、规格、品类区别）。"
                   "遇到这类问题请调用工具，不要凭记忆回答；产品知识相关问题仍按上面的资料回答。"
                   "\n\n【业务能力】用户要求生成流程图、列出任务步骤时调用 build_flow；"
                   "要求查看任务结果、方案配置时调用 get_task_result；"
                   "要求添加外部数据、绑定数据源时调用 bind_external_data。"
                   "这三类工具返回的是示例数据，回答时要说明这一点，不要当成真实执行结果。")
        if "query_ontology" in enabled:
            system += ("\n\n【商品品类问题】只要客户提到某个商品品类，就必须先调用 query_ontology，"
                       "不管他问的是品类介绍、有哪些规格、相近品类区别，还是问这个品类的型号、价格、"
                       "推荐、怎么选购——涉及具体商品也要先查，不能因为本体没有具体商品就跳过调用。"
                       "它返回的是品类共性规格，不是具体商品参数和价格。回答时按'这个品类通常有 X/Y/Z "
                       "等规格，你需要哪一种？'的方式给出规格并反问客户；客户问具体型号、价格、推荐时，"
                       "明确说明本体只有品类共性、具体商品以商品页为准，但仍要把查到的品类规格列出来，"
                       "不要只回一句没有资料。没有的信息不要编造。")
    if "query_products" in enabled and schemas:
        system += ("\n\n【商品卡片】仅当本轮实际调用 query_products 且返回具体商品时，"
                   "这些商品才会以卡片展示主图、标题、编码、品牌、类目等信息。"
                   "此时回答正文禁止复述商品编码、商品标题、品牌、类目或规格名称，"
                   "也不要写'信息如下'后逐条列字段；只用一句话说明已找到商品并请见下方卡片，"
                   "其余篇幅只补充卡片之外的归纳或选购建议，没有卡片外的新信息时只回这一句话。"
                   "未调用 query_products 或工具未返回商品时，严禁说'已找到商品'或'请见下方商品卡片'，"
                   "必须如实说明未查到匹配商品，并请用户补充品牌、型号或预算等条件。")
    if attachments:
        names = "、".join(a["name"] or "未命名文件" for a in attachments)
        system += ("\n\n【用户附件】用户本轮附带了 %d 个文件：%s。"
                   "只可据此说明已收到文件，不读取或猜测文件内容。" % (len(attachments), names))
    full = [{"role": "system", "content": system}] + list(messages)

    calls_log = []
    collected_cards = []
    kb_log = [{"id": h.get("id"), "title": h.get("title"), "score": h.get("score"),
               "source": h.get("source"), "semantic_score": h.get("semantic_score"),
               "rrf_score": h.get("rrf_score"), "file_name": h.get("file_name"),
               "chunk_index": h.get("chunk_index")}
              for h in hits]
    trace_rounds = []
    usage_total = {"prompt": 0, "completion": 0, "total": 0}
    usage_known = False
    req_started = time.time()

    def finish(reply, status=200):
        total_ms = round((time.time() - req_started) * 1000)
        trace = {
            "total_ms": total_ms,
            "rounds": trace_rounds,
            "usage": usage_total if usage_known else
                     {"prompt": None, "completion": None, "total": None,
                      "note": "接口未提供 token 用量"},
        }
        if attachments:
            trace["attachments"] = attachments
        # 澄清场景：优先用模型在回复末尾生成的「选项：xx」，更贴合当前语境；
        # 解析不到再回退到配置示例库。选项行从回复正文中剥离，前端改以按钮呈现。
        if scene == "clarify":
            clean_reply, parsed = extract_options(reply)
            if parsed:
                reply = clean_reply
                final_options = parsed
            else:
                final_options = options
        else:
            final_options = []
        # 没有实际商品卡片时，剔除模型凭空宣称已找到商品或指向卡片的句子
        if not collected_cards:
            reply = strip_phantom_card_claims(reply)
            if not reply.strip():
                reply = "暂时没有查到匹配的具体商品，请补充品牌、型号或预算等条件。"
        # 落库只服务统计看板与对话管理，失败静默忽略，不影响应答
        visitlog.log_chat(session_id, visitor_id, last_user, bool(hits),
                          kb_source, total_ms, calls_log, scene=scene, intent=rec["intent"])
        visitlog.log_trace(
            session_id=session_id, visitor_id=visitor_id,
            raw_input=last_user, normalized_input=normalized, input_source=input_source,
            intent=rec["intent"], intent_confidence=rec["confidence"],
            entities=rec["entities"], ner=rec["ner"],
            route_scene=scene, route_reason=decision["reason"],
            scene_params=scene_cfg, rag_hits=kb_log, tool_calls=calls_log,
            reply=reply, options=final_options, selected_option=selected_option,
            trace=trace, total_ms=total_ms, preprocessor_rules=pre["rules"], cfg=cfg,
            attachments=attachments)
        route_body = {
            "scene": scene, "intent": rec["intent"], "confidence": rec["confidence"],
            "entities": rec["entities"], "ner": rec["ner"],
            "reason": decision["reason"], "options": final_options,
            "selected_option": selected_option,
        }
        body = {"reply": reply, "tool_calls": calls_log,
                "kb_source": kb_source, "kb_hits": kb_log, "trace": trace,
                "cards": collected_cards, "route": route_body}
        send(status, body)

    try:
        for round_i in range(MAX_TOOL_ROUNDS):
            round_started = time.time()
            input_snapshot = [
                {"role": m.get("role", ""), "content": m.get("content", "")}
                for m in full
            ]
            assistant, usage, model_ms = call_model(full, schemas, scene_hit)
            tool_calls = assistant.get("tool_calls") or []

            if usage.get("total") is not None:
                usage_known = True
                for k in ("prompt", "completion", "total"):
                    usage_total[k] = (usage_total[k] or 0) + (usage[k] or 0)

            tool_logs = []
            if not tool_calls:
                reply = assistant.get("content") or ""
                trace_rounds.append({
                    "round": round_i + 1,
                    "input": input_snapshot,
                    "output": reply,
                    "tool_calls": [],
                    "model_ms": model_ms,
                    "round_ms": round((time.time() - round_started) * 1000),
                })
                finish(reply)
                return

            full.append({
                "role": "assistant",
                "content": assistant.get("content") or "",
                "tool_calls": tool_calls,
            })
            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                try:
                    params = json.loads(fn.get("arguments") or "{}")
                except Exception:
                    params = {}
                tool_started = time.time()
                result = tools.execute(name, params)
                tool_ms = round((time.time() - tool_started) * 1000)
                if isinstance(result, dict) and result.get("ok"):
                    data = result.get("data") if isinstance(result.get("data"), dict) else {}
                    card = data.get("card") or result.get("card")
                    if isinstance(card, dict) and card.get("type") and len(collected_cards) < 4:
                        collected_cards.append(card)
                    for c in (data.get("cards") or result.get("cards") or []):
                        if isinstance(c, dict) and c.get("type") and len(collected_cards) < 4:
                            collected_cards.append(c)
                calls_log.append({"name": name, "params": params, "result": result})
                tool_logs.append({"name": name, "params": params,
                                  "result": result, "ms": tool_ms})
                print("  [tool round %d] %s %s -> %s" % (
                    round_i + 1, name, json.dumps(params, ensure_ascii=False),
                    "OK" if result.get("ok") else result.get("error")))
                full.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", ""),
                    "content": json.dumps(result, ensure_ascii=False),
                })
            trace_rounds.append({
                "round": round_i + 1,
                "input": input_snapshot,
                "output": assistant.get("content") or "",
                "tool_calls": tool_logs,
                "model_ms": model_ms,
                "round_ms": round((time.time() - round_started) * 1000),
            })
        finish("抱歉，这个问题调用工具次数过多，请换个说法再试。")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:300]
        send(502, {"error": "model api error " + str(e.code), "detail": detail})
    except Exception as e:
        send(502, {"error": "model api failed", "detail": str(e)[:300]})
