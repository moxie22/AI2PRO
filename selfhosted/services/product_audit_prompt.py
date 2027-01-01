# -*- coding: utf-8 -*-
"""商品审核智能体配置、提示词组装、预览与 AI 语义裁决。

规则类步骤由 tools 确定性执行并逐条引用规则原文；AI 仅参与步骤 3-2 不可售品类语义相似判断，
且候选与判断依据原文由规则层提供，模型不得自行增设清单之外的规则。
"""
import json
import os
import re
import urllib.error
import urllib.request

from pathlib import Path

SOP_FILE = Path(__file__).resolve().parent / "audit_data" / "商品审核SOP.md"
MAX_PROMPT_CHARS = 24000
MAX_SYSTEM_CHARS = 32000
AGENT_ID = "product_audit"
AGENT_NAME = "商品审核智能体"
DATA_SOURCES = ("商品治理结果（类目池/属性池/单位池/品牌池）", "违禁词与不可售品牌品类清单", "商品审核SOP全文")


def full_sop():
    """读取《商品审核SOP》原文，作为系统提示词上下文直接提供给模型，不做缩写。"""
    try:
        return SOP_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


FULL_SOP = full_sop()
DEFAULT_MAIN_PROMPT = FULL_SOP

SEMANTIC_OUTPUT = (
    "只输出 JSON 对象：{\"decisions\":[{\"id\":1,\"hit\":true,\"criteria\":[\"①\"],\"reason\":\"一句话\"}]}，不要代码块与其他文字。"
)


def semantic_system():
    return ("以下是《商品审核SOP》全文，作为本次判定的系统提示词上下文，严格按原文执行，不新增规则：\n\n"
            + FULL_SOP + "\n\n"
            + "本次仅执行步骤 3-2 的语义裁决：按 SOP 步骤 3-2 三条判据判断候选是否高度相似，"
              "任一判据成立输出 true，三项均不成立输出 false；例词仅作为同词出现，不按字面相似扩大命中范围。\n"
            + SEMANTIC_OUTPUT)


def _safe_float(value, default, lo, hi):
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return default


def default_product_audit_agent(saved=None):
    saved = saved if isinstance(saved, dict) else {}
    prompt = str(saved.get("main_prompt") or "")
    # 旧配置保存的是缩写版提示词，自动升级为完整 SOP 原文；用户自行扩充的完整版本保留
    if not prompt or ("示例一" not in prompt and len(prompt) < 6000):
        prompt = DEFAULT_MAIN_PROMPT
    return {
        "id": AGENT_ID,
        "name": AGENT_NAME,
        "desc": "按《商品审核SOP》原文执行准入审核，输出报告与明细。",
        "enabled": bool(saved.get("enabled", True)),
        "main_prompt": prompt,
        "temperature": _safe_float(saved.get("temperature"), 0.1, 0, 2),
        "max_tokens": int(_safe_float(saved.get("max_tokens"), 800, 100, 2000)),
    }


def validate_product_audit_agent(agent):
    if not isinstance(agent, dict):
        return False, "agents.product_audit"
    prompt = agent.get("main_prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return False, "agents.product_audit.main_prompt"
    if len(prompt) > MAX_PROMPT_CHARS:
        return False, "agents.product_audit.main_prompt.length"
    try:
        temp = float(agent.get("temperature", 0.1))
        if not 0 <= temp <= 2:
            return False, "agents.product_audit.temperature"
    except (TypeError, ValueError):
        return False, "agents.product_audit.temperature"
    try:
        tokens = int(agent.get("max_tokens", 800))
        if not 100 <= tokens <= 2000:
            return False, "agents.product_audit.max_tokens"
    except (TypeError, ValueError):
        return False, "agents.product_audit.max_tokens"
    return True, ""


def build_system_prompt(agent):
    cfg = default_product_audit_agent(agent)
    rules_block = (
        "\n\n【执行方式】系统按 SOP 原文调用确定性工具完成规则比对，"
        "并逐条提供规则原文、命中词、命中字段、放行保护词与待治理项；"
        "SOP 中标注为 AI 语义判断的环节，由规则层召回候选证据后交模型裁决。\n"
        "【证据口径】只引用系统规则原文与清单数据，不得凭记忆补规则；规则原文查不到的写明缺哪一项。\n"
        "【输出口径】按 SOP 输出模板给出汇总行与逐条商品段：结论、步骤结论、类目、品牌、销售单位、命中、放行、说明、待治理、修改要求。"
    )
    text = str(cfg["main_prompt"]) + rules_block
    truncated = len(text) > MAX_SYSTEM_CHARS
    return text[:MAX_SYSTEM_CHARS], truncated


def preview_product_audit_agent(cfg, data):
    draft = data.get("draft")
    ok, path = validate_product_audit_agent(draft)
    if not ok:
        return {"error": "配置校验未通过", "path": path}
    agent = default_product_audit_agent(draft)
    system, truncated = build_system_prompt(agent)
    return {
        "agent": AGENT_ID,
        "sop_included": FULL_SOP in system,
        "sop_chars": len(FULL_SOP),
        "main_prompt_chars": len(agent["main_prompt"]),
        "system": system,
        "system_chars": len(system),
        "truncated": truncated,
        "model_params": {"temperature": agent["temperature"], "max_tokens": agent["max_tokens"]},
        "sources": list(DATA_SOURCES),
        "tools": ["tool_field_check", "tool_category_check", "tool_unsellable_category_rule",
                  "tool_unsellable_category_semantic", "tool_attribute_check", "tool_brand_check",
                  "tool_unit_check", "tool_banned_word_check", "tool_summary"],
    }


def semantic_adjudicate_batch(items, agent=None):
    """批量裁决步骤 3-2 语义候选。items = [{"id":int,"product":dict,"candidates":[...]}]。

    返回 {id: bool}；模型不可用时返回空字典，由规则层按 SOP 判据确定性兜底。
    """
    if not items:
        return {}
    key = os.environ.get("DEEPSEEK_KEY", "").strip()
    if not key:
        return {}
    model = os.environ.get("DEEPSEEK_AUDIT_MODEL", "deepseek-chat").strip() or "deepseek-chat"
    lines = []
    for it in items:
        p = it["product"]
        c = it["candidates"][0]
        lines.append(json.dumps({
            "id": it["id"],
            "不可售品类": c["category"],
            "判断依据原文": str(c["basis"])[:260],
            "候选证据": c["reasons"],
            "类目完整路径": str(p.get("类目完整路径") or ""),
            "类目名": str(p.get("类目名称") or ""),
            "商品标题": str(p.get("商品标题") or ""),
            "商品详情": str(p.get("商品详情") or "")[:200],
            "属性值": str(p.get("属性值") or "")[:200],
        }, ensure_ascii=False))
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": semantic_system()},
            {"role": "user", "content": "逐条判断下列候选是否命中任一判据：\n" + "\n".join(lines)},
        ],
        "temperature": 0,
        "max_tokens": 900,
        "stream": False,
    }
    from common import tls_context
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60, context=tls_context()) as resp:
            raw = json.loads(resp.read().decode("utf-8", "replace"))
        text = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            return {}
        decisions = json.loads(m.group(0)).get("decisions") or []
        out = {}
        for d in decisions:
            if isinstance(d, dict) and d.get("id") is not None:
                out[int(d["id"])] = bool(d.get("hit"))
        return out
    except Exception:
        return {}
