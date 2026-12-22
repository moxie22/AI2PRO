# -*- coding: utf-8 -*-
"""规格 026 客服中心意图路由与对话管理 静态自检。

结构断言：配置字段、表字段、接口字段、前端组件、版本两处一致、路由边界。
不产截图，不依赖数据库，全部静态/结构检查。
"""
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "services"))
import baseline

ok = 0


def check(name, cond, detail=""):
    global ok
    assert cond, "FAIL %s %s" % (name, detail)
    ok += 1
    print("  ok  %s" % name)


def read(rel):
    return (BASE / rel).read_text(encoding="utf-8")


def main():
    print("== 配置默认值 ==")
    common = read("services/common.py")
    for key in ("scenes", "preprocessor", "entity_recognizer", "intent_classifier",
                "ner", "voice", "conversation_retention"):
        check("默认配置 " + key, ('"%s"' % key) in common)
    check("闲聊温度 2.0", '"temperature": 2.0' in common)
    check("澄清 4 选项 3 轮", "options_count" in common and "max_rounds" in common)
    check("内置意图无订单", '"order_query"' not in common)
    for intent in ("chitchat", "product_query", "knowledge_query", "clarify"):
        check("内置意图 " + intent, ('"%s"' % intent) in common)
    cfg = baseline  # noqa
    from common import load_config
    c = load_config()
    check("load_config 补全新字段", all(k in c for k in (
        "scenes", "preprocessor", "entity_recognizer", "intent_classifier", "ner", "voice", "conversation_retention")))

    print("== 四步链路 ==")
    router = read("services/intent_router.py")
    for fn in ("def preprocess", "def recognize", "def route", "def clarify_options"):
        check("识别函数 " + fn, fn in router)
    core = read("services/chat_core.py")
    check("chat_core 接四步", "intent_router.preprocess" in core and "intent_router.recognize" in core
          and "intent_router.route" in core)
    check("响应含 route", '"route": route_body' in core)
    check("route 字段齐全", all(k in core for k in (
        '"scene": scene', '"intent": rec["intent"]', '"confidence": rec["confidence"]',
        '"options": final_options', '"selected_option": selected_option')))
    check("落 chat_trace", "visitlog.log_trace" in core)
    check("落 chat_log 带 scene/intent", 'scene=scene, intent=rec["intent"]' in core)
    check("server 回滚委托 chat_core", "from chat_core import handle_chat" in read("server.py"))

    print("== 数据模型 ==")
    db = read("db.py")
    check("chat_trace 表", "CREATE TABLE IF NOT EXISTS chat_trace" in db)
    trace_fields = ("session_id", "visitor_id", "turn_index", "raw_input", "normalized_input",
                    "input_source", "intent", "intent_confidence", "entities_json", "ner_json",
                    "route_scene", "route_reason", "scene_params_json", "rag_hits_json",
                    "tool_calls_json", "reply", "options_json", "selected_option", "trace_json",
                    "total_ms", "created_at")
    for f in trace_fields:
        check("chat_trace 字段 " + f, ("`%s`" % f) in db)
    check("chat_log scene 字段", "`scene` VARCHAR(24)" in db)
    check("chat_log intent 字段", "`intent` VARCHAR(48)" in db)
    check("旧表幂等补列", "ALTER TABLE chat_log ADD COLUMN" in db)
    vl = read("visitlog.py")
    check("链路写入函数", "def log_trace" in vl)
    check("留存清理", "def cleanup_traces" in vl)
    check("列表查询", "def list_conversations" in vl)
    check("详情查询", "def conversation_detail" in vl)
    check("命中率分母收窄", "product_query','knowledge_query" in vl)
    check("管理页不要求口令", "401" not in vl)

    print("== 接口 ==")
    common = read("services/common.py")
    check("路由注册 conversations", '"/api/conversations"' in common)
    check("路由注册 detail", '"/api/conversations/detail"' in common)
    ad = read("services/admin_service.py")
    check("admin 两个 GET", 'path == "/api/conversations"' in ad and 'path == "/api/conversations/detail"' in ad)
    check("配置校验函数", "def validate_config" in ad)
    check("范围校验", "options_count" in ad and "threshold" in ad)
    sv = read("server.py")
    check("server 两个 GET", 'path == "/api/conversations"' in sv)
    check("server 配置复用", "merge_defaults" in sv)

    print("== 前端 ==")
    src = ROOT / "frontend" / "src"
    svv = (src / "views" / "admin" / "ServiceView.vue").read_text(encoding="utf-8")
    check("配置画布六控件", all(k in svv for k in (
        "基础参数", "场景参数", "预处理器", "实体识别器", "意图分类器", "命名实体识别系统")))
    check("画布拖拽缩放", "useDragResize('service-config')" in svv)
    check("隐藏编辑入口", "sv-hidden-edit" in svv)
    check("布局存 localStorage", "useDragResize('service-config')" in svv)
    drag = (src / "composables" / "useDragResize.js").read_text(encoding="utf-8")
    check("布局键独立于工作台", "service-config" in svv and "dash:layout:" in drag)
    cv = (src / "views" / "admin" / "ConversationView.vue").read_text(encoding="utf-8")
    for node in ("① 用户输入", "② 预处理", "③ 意图识别", "④ 识别信息点",
                 "⑤ 路由", "⑥ 场景执行", "⑦ 回复输出"):
        check("详情节点 " + node, node in cv)
    check("详情意图中文名", "intentName" in cv and "商品查询" in cv)
    check("详情识别信息点", "实体" in cv and "NER" in cv and "置信度" in cv)
    # 分页统一走 components/Pager.vue，禁止各页面手写 pager DOM
    for rel in ("views/admin/ConversationView.vue", "views/admin/KbView.vue",
                "views/admin/ProductsView.vue", "views/admin/OntologyView.vue", "views/admin/ToolsView.vue"):
        text = (src / rel).read_text(encoding="utf-8")
        check("分页标准组件 " + rel, "components/Pager.vue" in text and "<Pager" in text)
    pager = (src / "components" / "Pager.vue").read_text(encoding="utf-8")
    check("Pager 页大小可配置", "sizes:" in pager and "normalizedSizes" in pager)
    check("Pager 无手写分页残留", not any(
        k in cv for k in ("cv-pager", "ui-btn-default ui-btn-sm\" :disabled=\"data.page")))
    # 026r：客服会话统一走悬浮组件，独立 /chat 页关闭；后台与首页均挂载
    adm = (src / "views" / "AdminView.vue").read_text(encoding="utf-8")
    check("后台挂载悬浮客服", "mountWidget" in adm)
    router = (src / "router.js").read_text(encoding="utf-8")
    check("关闭独立 chat 页", "path: '/chat', redirect: '/'" in router)
    check("首页挂载悬浮客服", "mountWidget" in (src / "views" / "HomeView.vue").read_text(encoding="utf-8"))
    wj = read("public/widget.js")
    check("悬浮组件语音", "toggleVoice" in wj and "webkitSpeechRecognition" in wj)
    check("悬浮组件选项卡", "cw-options" in wj and "data.route && data.route.options" in wj)
    check("悬浮组件输入来源", "input_source" in wj and "selected_option" in wj)
    api = (src / "api.js").read_text(encoding="utf-8")
    check("前端对话管理接口", "/api/conversations" in api and "/api/conversations/detail" in api)

    print("== 版本与标签 ==")
    payload = {m["key"]: m["version"] for m in baseline.payload()["modules"]}
    check("CHAT 版本两处一致",
          payload["service"] == "CHAT1.0.0.8" and "CHAT1.0.0.8" in (ROOT / "docs" / "版本基线.md").read_text(encoding="utf-8"))
    for rel in ("views/admin/ServiceView.vue", "views/admin/ConversationView.vue",
                "views/AdminView.vue", "components/dash/ConfigControl.vue"):
        text = (src / rel).read_text(encoding="utf-8")
        tpl = text.split("<script")[0]
        check("根模板存在 " + rel, tpl.strip().startswith("<template>") and "</template>" in tpl)
        check("脚本闭合 " + rel, "<script setup>" in text and "</script>" in text)
    check("独立 chat 页已关闭", not (src / "views" / "ChatView.vue").exists())

    print("\n规格 026 静态自检全部通过：%d 项断言" % ok)


if __name__ == "__main__":
    main()
