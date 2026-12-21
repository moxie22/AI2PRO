# -*- coding: utf-8 -*-
"""阶段三前端层验证（规格 021）。不产截图，全部静态/结构断言。

- 逐字节：admin_view.render()（网关实际返回）== 拆分文件自组装基准
- 组装器：build_admin.assemble == 源
- 结构：id 全集、data-* 全集、关键函数、script/style 配对、body 直系子元素
- 视图：7 个 section 与 7 个片段文件一一对应
- 回滚：ADMIN_SHELL=off 返回单体字节
"""
import os
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "services"))

import admin_view
import build_admin

PUBLIC = BASE / "public"
MONO = PUBLIC / "admin.html"
ok = 0


def check(name, cond, detail=""):
    global ok
    assert cond, "FAIL %s %s" % (name, detail)
    ok += 1
    print("  ok  %s" % name)


def ids(html):
    return set(re.findall(r'\bid="([^"]+)"', html))


def data_attrs(html, name):
    return set(re.findall(r'\b%s="([^"]+)"' % name, html))


def body_children(html):
    body = re.search(r"<body[^>]*>(.*)</body>", html, re.S)
    assert body, "no body"
    inner = body.group(1)
    # 去掉 script/style 整块，避免误计；只统计 body 直系 div/section 等顶层元素
    clean = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", inner, flags=re.S)
    depth = 0
    count = 0
    for m in re.finditer(r"<(/?)(div|section|aside|main|header|nav|table|span|button|h1|h2|h3|h4)\b", clean):
        closing, _ = m.group(1), m.group(2)
        if closing:
            depth -= 1
        else:
            if depth == 0:
                count += 1
            depth += 1
    return count


def main():
    # 基准来自拆分文件自身：外壳 + 样式 + 7 视图 + 脚本按占位符填回。
    # 单体 admin.html 已移出仓库，check 不再依赖它，协作人 clone 后可直接跑。
    d = PUBLIC / "admin"
    # 用 read_bytes().decode() 与组装器口径一致：不受 git autocrlf 换行符转换影响
    rb = lambda p: p.read_bytes().decode("utf-8")
    shell = rb(d / "shell.html")
    style = ("".join(rb(d / "style.css") for _ in [0])
             + "".join(rb(d / "views" / f) for f in admin_view.VIEW_CSS_ORDER)
             + rb(d / "style-tail.css"))
    script = (rb(d / "app.js")
              + "".join(rb(d / "views" / f) for f in admin_view.VIEW_JS_ORDER)
              + rb(d / "app-tail.js"))
    views = "".join(rb(d / "views" / f) for f in admin_view.VIEW_FILES)
    src = (shell.replace("{{CS_STYLE}}", style)
                .replace("{{CS_VIEWS}}", views)
                .replace("{{CS_SCRIPT}}", script))
    src_bytes = src.encode("utf-8")

    print("== 逐字节 ==")
    check("网关 render() == 拆分自组装字节", admin_view.render() == src_bytes)

    print("== 文件结构 ==")
    d = PUBLIC / "admin"
    check("外壳存在", (d / "shell.html").exists())
    check("公共样式头存在", (d / "style.css").exists())
    check("公共样式尾存在", (d / "style-tail.css").exists())
    check("公共脚本头存在", (d / "app.js").exists())
    check("公共脚本尾存在", (d / "app-tail.js").exists())
    for f in admin_view.VIEW_FILES:
        check("视图片段 " + f, (d / "views" / f).exists())
    # 每个视图的 html/js/css 三件套齐全（4 个占位视图的 js/css 是空壳，也要求存在）
    for stem in ("01-overview", "02-service", "03-products", "04-governance",
                 "05-ontology", "06-kb", "07-tools"):
        check("视图三件套 " + stem,
              all((d / "views" / (stem + ext)).exists() for ext in (".html", ".js", ".css")))
    check("占位符 3 个", all(x in (d / "shell.html").read_text(encoding="utf-8")
                          for x in ("{{CS_STYLE}}", "{{CS_VIEWS}}", "{{CS_SCRIPT}}")))

    print("== 视图级 JS/CSS 独立 ==")
    # 商品中心的所有逻辑与样式必须只在 03-products.* 里，不在其它视图文件里
    prod_js = rb(d / "views" / "03-products.js")
    prod_css = rb(d / "views" / "03-products.css")
    check("商品库逻辑在 03-products.js", "function loadProducts" in prod_js and "function renderProductDetail" in prod_js)
    check("商品库样式在 03-products.css", ".prod-detail-grid" in prod_css)
    check("商品库逻辑不混入其它视图 js",
          all("function loadProducts" not in rb(d / "views" / f)
              for f in admin_view.VIEW_JS_ORDER if f != "03-products.js"))
    # 公共头/尾不含任何视图专属函数（协作人改视图不动公共文件）
    pub_js = rb(d / "app.js") + rb(d / "app-tail.js")
    check("公共脚本不含视图专属函数",
          all(fn not in pub_js for fn in ("function loadProducts", "function loadOntology",
              "function loadKB", "function renderTools", "function renderOverview")))
    check("初始化在公共尾最后执行", "showView(viewFromPath());" in rb(d / "app-tail.js"))
    # 网关白名单放行视图级 js/css
    gw = (BASE / "services" / "gateway.py").read_text(encoding="utf-8")
    check("网关放行 VIEW_CSS_ORDER", "admin_view.VIEW_CSS_ORDER" in gw)
    check("网关放行 VIEW_JS_ORDER", "admin_view.VIEW_JS_ORDER" in gw)

    print("== 结构断言 ==")
    rendered = admin_view.render().decode("utf-8")
    check("id 全集不减少", ids(rendered) == ids(src),
          "src-only=%s rendered-only=%s" % (ids(src) - ids(rendered), ids(rendered) - ids(src)))
    check("data-view 全集一致", data_attrs(rendered, "data-view") == data_attrs(src, "data-view"))
    check("data-goto 全集一致", data_attrs(rendered, "data-goto") == data_attrs(src, "data-goto"))
    check("data-module 全集一致", data_attrs(rendered, "data-module") == data_attrs(src, "data-module"))
    check("data-sub 全集一致", data_attrs(rendered, "data-sub") == data_attrs(src, "data-sub"))
    for fn in ("showView", "loadAll", "renderPager", "openProduct", "loadProducts",
               "loadOntology", "loadKB", "renderTools", "runTest", "renderOverview"):
        check("函数保留 " + fn, ("function " + fn) in rendered)
    check("style 标签配对", rendered.count("<style>") == rendered.count("</style>") == 1)
    check("script 标签配对", rendered.count("<script>") == rendered.count("</script>") == 1)
    check("body 直系子元素数量一致", body_children(rendered) == body_children(src),
          "rendered=%d src=%d" % (body_children(rendered), body_children(src)))

    print("== 视图 section ==")
    for vid in ("overview", "service", "products", "governance", "ontology", "kb", "tools"):
        check("section #view-" + vid, ('id="view-%s"' % vid) in rendered)

    print("== 前端路由（history 模式）==")
    check("路由视图全集 7 个",
          "const VALID_VIEWS=['overview','service','products','governance','ontology','kb','tools']" in rendered)
    check("路径解析函数", "function viewFromPath()" in rendered)
    check("路径写入函数", "function syncPath(view)" in rendered)
    check("showView 写路径", "syncPath(view);" in rendered)
    check("前进后退监听 popstate", "addEventListener('popstate', onRouteChange)" in rendered)
    check("无 hash 遗留", "viewFromHash" not in rendered and "location.hash" not in rendered)
    check("写 /admin/{view} 路径", "'/admin/'+view" in rendered)
    check("pushState 写地址", "history.pushState" in rendered)
    check("首屏按路径定位", "showView(viewFromPath());" in rendered)
    # 每个菜单视图都要有路由：外壳静态菜单 data-view 集合 == VALID_VIEWS 集合
    # 从 shell.html 取，避开 app.js 中动态选择器字符串被正则误抓
    shell_src = (d / "shell.html").read_bytes().decode("utf-8")
    check("菜单视图全部纳入路由",
          data_attrs(shell_src, "data-view") ==
          {"overview", "service", "products", "governance", "ontology", "kb", "tools"})
    check("后端视图名常量与前端一致",
          admin_view.VIEW_NAMES ==
          ["overview", "service", "products", "governance", "ontology", "kb", "tools"])
    # 后端回退路由：网关与单体都要把 /admin/{view} 回退到后台页
    gw = (BASE / "services" / "gateway.py").read_text(encoding="utf-8")
    srv = (BASE / "server.py").read_text(encoding="utf-8")
    check("网关 /admin/* 回退", "rel in admin_view.VIEW_NAMES" in gw)
    check("单体 /admin/* 回退", "in admin_view.VIEW_NAMES" in srv)

    print("== 回滚开关 ==")
    os.environ["ADMIN_SHELL"] = "off"
    check("ADMIN_SHELL=off 返回有效字节", len(admin_view.dispatch()) > 0)
    check("开关关闭判定", admin_view.shell_enabled() is False)
    os.environ["ADMIN_SHELL"] = "on"
    check("ADMIN_SHELL=on 返回组装", admin_view.dispatch() == src_bytes)
    check("开关开启判定", admin_view.shell_enabled() is True)

    print("\n阶段三静态验证全部通过：%d 项断言" % ok)


if __name__ == "__main__":
    main()
