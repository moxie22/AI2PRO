# -*- coding: utf-8 -*-
"""规格 026 评测：预处理、意图阈值路由、选项数、命中率分母、留存清理。

用样本数据验证纯函数与统计口径，不依赖数据库与网络。
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "services"))

import intent_router as ir
from common import load_config

ok = 0


def check(name, cond, detail=""):
    global ok
    assert cond, "FAIL %s %s" % (name, detail)
    ok += 1
    print("  ok  %s" % name)


def cfg_with(**overrides):
    c = load_config()
    for k, v in overrides.items():
        c[k] = v
    return c


def main():
    cfg = load_config()

    print("== 预处理 ==")
    r = ir.preprocess("ＳＨＩＭＡＮＯ  24速", cfg)
    check("全半角归一化", "SHIMANO" in r["normalized"], r)
    check("空白归一化", "  " not in r["normalized"], r)
    pcfg = cfg_with(preprocessor={"enabled": True, "corrections": [{"from": "喜玛诺", "to": "禧玛诺"}],
                                  "aliases": [], "normalize_width": True, "normalize_space": True})
    r2 = ir.preprocess("喜玛诺 变速器", pcfg)
    check("纠错词典命中", "禧玛诺" in r2["normalized"] and
          any(x["type"] == "correction" for x in r2["rules"]), r2)

    print("== 意图与路由 ==")
    cases = [
        ("你好啊", "chitchat", "chitchat"),
        ("你们有什么商品推荐", "product_query", "query"),
        ("知识库里有退货政策吗", "knowledge_query", "query"),
        ("那个怎么样", "clarify", "clarify"),
        ("帮我查一下", "clarify", "clarify"),
    ]
    for text, want_intent, want_scene in cases:
        n = ir.preprocess(text, cfg)["normalized"]
        rec = ir.recognize(n, cfg)
        dec = ir.route(rec["intent"], rec["confidence"], rec["entities"], rec["ner"], cfg)
        check("路由 %s" % text, rec["intent"] == want_intent and dec["scene"] == want_scene,
              "intent=%s scene=%s" % (rec["intent"], dec["scene"]))

    print("== 阈值 ==")
    high = cfg_with(intent_classifier={"enabled": True, "threshold": 0.9,
                                       "intents": cfg["intent_classifier"]["intents"]})
    n = ir.preprocess("你好", high)["normalized"]
    rec = ir.recognize(n, high)
    dec = ir.route(rec["intent"], rec["confidence"], rec["entities"], rec["ner"], high)
    check("高阈值触发澄清", dec["scene"] == "clarify",
          "conf=%s scene=%s" % (rec["confidence"], dec["scene"]))

    print("== 澄清选项 ==")
    opts = ir.clarify_options("clarify", cfg, [])
    check("选项数 2-5", 2 <= len(opts) <= 5, len(opts))
    check("选项含 label/value", all("label" in o and "value" in o for o in opts))
    short = cfg_with(scenes=dict(cfg["scenes"], clarify=dict(cfg["scenes"]["clarify"], options_count=2)))
    check("选项数按配置", len(ir.clarify_options("clarify", short, [])) == 2)

    print("== 命中率分母口径 ==")
    # 模拟 chat_log 行：闲聊、商品(命中)、知识(未命中)、澄清、历史空场景(命中)
    rows = [
        {"scene": "chitchat", "intent": "chitchat", "hit": 0},
        {"scene": "query", "intent": "product_query", "hit": 1},
        {"scene": "query", "intent": "knowledge_query", "hit": 0},
        {"scene": "clarify", "intent": "clarify", "hit": 0},
        {"scene": "", "intent": "", "hit": 1},
    ]
    denom = [r for r in rows if r["intent"] in ("product_query", "knowledge_query")
             or (r["scene"] == "" and r["intent"] == "")]
    hits = [r for r in denom if r["hit"] == 1]
    rate = round(len(hits) / len(denom) * 100, 1)
    check("分母排除闲聊/澄清", len(denom) == 3, len(denom))
    check("命中率 66.7%", rate == 66.7, rate)
    check("历史空场景计入分母", any(r["scene"] == "" for r in denom))

    print("== 留存口径 ==")
    import visitlog
    max_rows, max_days = visitlog._retention(cfg)
    check("默认 10000 条", max_rows == 10000, max_rows)
    check("默认 90 天", max_days == 90, max_days)
    check("无 MySQL 时清理静默", visitlog.cleanup_traces(cfg) is None)

    print("\n规格 026 评测全部通过：%d 项断言" % ok)


if __name__ == "__main__":
    main()
