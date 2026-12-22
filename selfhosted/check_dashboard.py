# -*- coding: utf-8 -*-
"""规格 025 工作台一屏看板静态自检。不产截图，全部结构断言。

- 数据表：visitor_session / chat_log 两表 DDL 与字段
- 数据落库：visitlog 会话切分、落库、聚合；chat_core finish 落库；widget 上报
- 看板接口：admin_service / server 的 build_status 挂 dashboard
- 前端呈现：四看板 DOM、表达形式、旧 KPI 清零、跳转、SVG 折线图
- 版本基线：WORK1.0.1.7 两处一致
- 结构完整性：script/style 配对、id 引用、降级口径
"""
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
sys.path.insert(0, str(BASE))
import baseline

ok = 0
fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print("  ok  %s" % name)
    else:
        fail += 1
        print("FAIL  %s %s" % (name, detail))


def read(rel):
    return (BASE / rel).read_text(encoding="utf-8")


def main():
    print("== 数据表 ==")
    db = read("db.py")
    check("visitor_session 表", "CREATE TABLE IF NOT EXISTS visitor_session" in db)
    check("chat_log 表", "CREATE TABLE IF NOT EXISTS chat_log" in db)
    for f in ["session_id", "visitor_id", "entry", "started_at", "last_active_at", "request_count"]:
        check("会话字段 " + f, f in db)
    for f in ["asked_at", "question", "hit", "hit_source", "total_ms", "tool_calls"]:
        check("日志字段 " + f, f in db)

    print("== 数据落库 ==")
    vl = read("visitlog.py")
    check("30 分钟超时常量", "SESSION_TIMEOUT_MINUTES = 30" in vl)
    check("会话新建", "def ensure_session" in vl and "uuid.uuid4" in vl)
    check("会话复用", "request_count" in vl and "last_active_at" in vl)
    check("落库函数", "def log_chat" in vl)
    check("聚合函数", "def dashboard_stats" in vl)
    check("四块聚合键", all(k in vl for k in ["today_visitors", "hit_rate", "image_rate", "tools_enabled"]))
    check("MySQL 降级", "mysql_enabled" in vl)
    check("落库异常静默", vl.count("except Exception") >= 6)

    core = read("services/chat_core.py")
    check("chat_core 引入 visitlog", "import visitlog" in core)
    check("请求取访客标识", "visitor_id = str(data.get" in core)
    check("finish 落库", "visitlog.log_chat" in core)
    check("命中判据", "bool(hits)" in core)

    wj = read("public/widget.js")
    check("访客 ID 存储键", "VISITOR_KEY" in wj)
    check("UUID 生成", "randomUUID" in wj)
    check("请求带访客标识", "visitor_id: visitorId()" in wj)
    check("请求带入口", "entry: entryName()" in wj)

    print("== 看板接口 ==")
    ad = read("services/admin_service.py")
    sv = read("server.py")
    check("admin 挂 dashboard", "status[\"dashboard\"] = visitlog.dashboard_stats" in ad)
    check("server 兼容入口挂 dashboard", "status[\"dashboard\"] = visitlog.dashboard_stats" in sv)
    check("两处引入 visitlog", "import visitlog" in ad and "import visitlog" in sv)

    print("== 前端呈现 ==")
    ovh = read("public/admin/views/01-overview.html")
    ovj = read("public/admin/views/01-overview.js")
    ovc = read("public/admin/views/01-overview.css")
    for b in ["系统用户看板", "客服中心看板", "商品中心看板", "编排中心看板"]:
        check("看板块 " + b, b in ovh)
    check("四块卡片数", len(re.findall(r'class="card dash-card', ovh)) == 4)
    for old in ["kpiService", "kpiTools", "kpiConfig", "kpiUptime", "checkList", "catBars"]:
        check("旧 KPI 清零 " + old, ('id="' + old + '"') not in ovh)
    check("时钟保留", 'id="liveClock"' in ovh)
    for g in ["overview", "tools", "service"]:
        check("跳转 data-goto=" + g, ('data-goto="' + g + '"') in ovh)
    check("目标值 90%", "目标 ≥ 90%" in ovh)
    check("目标值 1 分钟", "目标 ≤ 1 分钟" in ovh)
    check("SVG 折线图", "createElementNS" in ovj and "<svg" not in ovj)
    check("达标色切换", "' ok'" in ovj and "' err'" in ovj)
    check("空值降级", "dbVal" in ovj and "暂无数据" in ovj)
    check("一屏 2×2 网格", "grid-template-columns:1fr 1fr" in ovc and "grid-template-rows:auto 1fr 1fr" in ovc)
    check("tick 改指 dbUptime", "dbUptime" in read("public/admin/app.js") and "kpiUptime" not in read("public/admin/app.js"))

    print("== 结构完整性 ==")
    ids = set(re.findall(r'id="([^"]+)"', ovh))
    refs = set(re.findall(r"\$\('([^']+)'\)", ovj))
    missing = sorted(refs - ids)
    check("前端 id 引用完整", not missing, str(missing))
    check("HTML 标签配对", ovh.count("<section") == ovh.count("</section>"))
    check("JS 体存在", "function renderOverview" in ovj)

    print("== 版本基线 ==")
    check("baseline WORK1.0.1.7", baseline.BASELINE["workspace"]["version"] == "1.0.1.7")
    check("版本基线.md 一致", "WORK1.0.1.7" in (ROOT / "docs" / "版本基线.md").read_text(encoding="utf-8"))
    check("design.md 四看板", "系统用户看板" in (ROOT / "docs" / "design.md").read_text(encoding="utf-8"))

    print("\n通过 %d，失败 %d" % (ok, fail))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
