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
    check("标准按钮栏（编辑入口不再隐藏）", "ActionBar" in svv and "sv-hidden-edit" not in svv)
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

    print("== 026r2 交互规范 ==")
    # 统一按钮层：主/辅/其他/危险四级样式
    ui = (src / "styles" / "ui.css").read_text(encoding="utf-8")
    for cls in (".ui-btn-primary", ".ui-btn-secondary", ".ui-btn-other", ".ui-btn-danger-plain"):
        check("按钮分级样式 " + cls, cls in ui)
    ab = (src / "components" / "dash" / "ActionBar.vue").read_text(encoding="utf-8")
    check("ActionBar 返回上级", "back" in ab and "backView" in ab and "cs-goto" in ab)
    check("ActionBar 时钟", "showClock" in ab and "setInterval" in ab and "星期" in ab)
    check("ActionBar 按钮分级映射", all(k in ab for k in ("primary", "secondary", "other", "danger-plain")))
    drawer = (src / "components" / "dash" / "DrawerPanel.vue").read_text(encoding="utf-8")
    check("右侧抽屉组件", "dr-mask" in drawer and "translateX(100%)" in drawer and "teleport" in drawer)
    # 工作台：时钟 + 看板整体可缩放 + 最小尺寸约束
    ov = (src / "views" / "admin" / "OverviewView.vue").read_text(encoding="utf-8")
    check("工作台顶部时钟", "showClock" in ov and "欢迎进入工作台" in ov)
    check("工作台四看板", all(k in ov for k in ("系统用户看板", "客服中心看板", "商品中心看板", "编排中心看板")))
    check("看板整体可缩放", "onBoardPointer" in ov and "board-resize" in ov and "boardSizes" in ov)
    check("看板缩放不裁切控件", "minBoardHeight" in ov and "maxBottom" in ov)
    check("看板尺寸持久化", "dash:board-size" in ov)
    # 客服配置：默认值兜底 + 字典抽屉
    check("场景参数默认值", "SCENE_DEFAULTS" in svv and "SCENE_DEFAULTS[k]" in svv)
    check("意图列表默认值", "INTENT_DEFAULTS" in svv and "clf.value.intents" in svv)
    check("字典一行摘要+抽屉", "dictSummary" in svv and "df-summary" in svv and "openDrawer" in svv)
    check("抽屉编辑六类字典", all(k in svv for k in ("corrections", "aliases", "dict", "regex", "type_map", "intents")))
    check("客服配置保存走标准栏", "cs-save-config" in svv and "onBarAction" in svv)
    check("AdminView 监听保存事件", "cs-save-config" in adm)
    # 对话管理卡片化
    check("对话管理卡片化", "cv-card" in cv and "cv-filter-card" in cv and "cv-table-card" in cv)
    # 全局移除面包屑，改用标准返回按钮
    for rel in ("views/admin/ConversationView.vue", "views/admin/KbView.vue", "views/admin/OntologyView.vue",
                "views/admin/ProductsView.vue", "views/admin/ToolsView.vue", "views/admin/GovernanceView.vue"):
        text = (src / rel).read_text(encoding="utf-8")
        check("无面包屑 " + rel, "ui-crumb" not in text)
        check("标准返回按钮 " + rel, "ActionBar" in text and "back" in text)

    print("== 026r4 字体规范与按钮栏位置 ==")
    import re as _re
    check("字号五档变量齐全",
          all(("--font-size-" + k + ":") in ui for k in ("aux", "body", "section", "page", "metric")))
    check("字体族走规范变量", "--font-family:" in ui and "font-family:var(--font-family)" in ui.replace(" ", ""))
    # ui.css 中除 :root 定义行外，不应再有裸 px 字号
    body_css = "\n".join(ln for ln in ui.splitlines() if not _re.match(r"\s*--font-size-", ln))
    check("ui.css 无硬编码字号", not _re.search(r"font-size:[ ]*[0-9]+px", body_css))
    # 全站 .vue 不得再有硬编码字号（用不含反斜杠的正则，避免转义丢失）
    hard = []
    for vf in list((src / "views").rglob("*.vue")) + list((src / "components").rglob("*.vue")):
        txt = vf.read_text(encoding="utf-8")
        if _re.search(r"font-size:[ ]*[0-9]+px", txt):
            hard.append(str(vf.relative_to(src)))
    check("全站页面无硬编码字号", not hard)
    if hard:
        print("   遗留硬编码字号文件:", hard)
    check("统一页面内边距变量",
          all(("--page-pad-" + k + ":") in ui for k in ("x", "top", "bottom")))
    ac = (src / "styles" / "admin.css").read_text(encoding="utf-8")
    check("view-scroll 用统一内边距", "padding:var(--page-pad-top) var(--page-pad-x) var(--page-pad-bottom)" in ac)
    for rel, sel in (("views/admin/OverviewView.vue", ".dash-screen"),
                     ("views/admin/ConversationView.vue", ".cv-wrap"),
                     ("views/admin/ServiceView.vue", ".sv-wrap")):
        t = (src / rel).read_text(encoding="utf-8")
        check("页面内边距统一 " + rel,
              sel in t and "padding:var(--page-pad-top) var(--page-pad-x) var(--page-pad-bottom)" in t)

    print("== 026r5 页面底色统一 ==")
    ac = (src / "styles" / "admin.css").read_text(encoding="utf-8")
    check("body底色走规范灰底", "background:var(--color-bg-layout)" in ac and "body{" in ac)
    check("body非白底", "body{font-family:var(--font-family);background:var(--bg)" not in ac)
    # 三页内容区不得显式白底（继承 body 灰底）
    for rel, sel in (("views/admin/OverviewView.vue", ".dash-screen"),
                     ("views/admin/ConversationView.vue", ".cv-wrap"),
                     ("views/admin/ServiceView.vue", ".sv-wrap")):
        t=(src/rel).read_text(encoding="utf-8")
        line=[l for l in t.splitlines() if sel in l and "{" in l]
        check("内容区不显式白底 "+rel, all("background:var(--color-bg)" not in l and "#fff" not in l.lower() for l in line))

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
