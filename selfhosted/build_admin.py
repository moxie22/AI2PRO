# -*- coding: utf-8 -*-
"""后台前端拆分构建器（规格 021 阶段三）。

把单体 admin.html 精确切分为：
  public/admin/shell.html        外壳（含三个占位标记）
  public/admin/style.css         后台私有样式（令牌仍引用 ui.css）
  public/admin/app.js            全部脚本逻辑
  public/admin/views/*.html      7 个视图片段，各自成文件

网关 /admin 读取外壳与片段按视图组装后返回。构建器保证：
  assemble(shell, style, views, script) 逐字节等于原 admin.html。

这是一个可重复运行的构建工具；admin.html 原文件保留作回滚源，不被改写。
"""
import sys
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent / "public"
SOURCE = PUBLIC / "admin.html"
OUT = PUBLIC / "admin"

S_STYLE = "{{CS_STYLE}}"
S_VIEWS = "{{CS_VIEWS}}"
S_SCRIPT = "{{CS_SCRIPT}}"

# 视图切分标记：注释行即片段起点，顺序即组装顺序
VIEW_MARKS = [
    "01-overview.html", "    <!-- 工作台驾驶舱 -->",
    "02-service.html", "    <!-- 客服配置：基础配置 + 模型参数合并 -->",
    "03-products.html", "    <!-- 商品库：列表态与详情态 -->",
    "04-governance.html", "    <!-- 商品治理（占位） -->",
    "05-ontology.html", "    <!-- 本体标准 -->",
    "06-kb.html", "    <!-- 知识库 RAG -->",
    "07-tools.html", "    <!-- 工具中心 -->",
]


def only_index(s, needle, start=0):
    i = s.find(needle, start)
    if i < 0:
        raise AssertionError("missing marker: " + needle[:40])
    if s.find(needle, i + 1) >= 0:
        raise AssertionError("marker not unique: " + needle[:40])
    return i


def split_source(src):
    style_open = "<style>\n"
    script_open = "<script>\n"
    views_end_mark = "  </main>"

    style_start = only_index(src, style_open) + len(style_open)
    style_end = only_index(src, "</style>", style_start)
    script_start = only_index(src, script_open) + 0 + len(script_open)
    script_end = only_index(src, "</script>", script_start)
    views_start = only_index(src, VIEW_MARKS[1])
    views_end = only_index(src, views_end_mark, views_start)

    style = src[style_start:style_end]
    script = src[script_start:script_end]
    views = src[views_start:views_end]

    shell = (
        src[:style_start] + S_STYLE
        + src[style_end:views_start] + S_VIEWS
        + src[views_end:script_start] + S_SCRIPT
        + src[script_end:]
    )
    return shell, style, script, views


def split_views(views):
    starts = []
    for name, mark in zip(VIEW_MARKS[0::2], VIEW_MARKS[1::2]):
        i = only_index(views, mark)
        starts.append((name, i))
    parts = []
    for idx, (name, i) in enumerate(starts):
        end = starts[idx + 1][1] if idx + 1 < len(starts) else len(views)
        parts.append((name, views[i:end]))
    return parts


def assemble(shell, style, script, view_parts):
    views = "".join(content for _, content in view_parts)
    return (shell.replace(S_STYLE, style)
                 .replace(S_VIEWS, views)
                 .replace(S_SCRIPT, script))


def main():
    src = SOURCE.read_text(encoding="utf-8")
    shell, style, script, views = split_source(src)
    view_parts = split_views(views)

    # 逐字节自校验：组装结果必须等于原文件
    assert assemble(shell, style, script, view_parts) == src, "assemble != source"

    (OUT / "views").mkdir(parents=True, exist_ok=True)
    (OUT / "shell.html").write_text(shell, encoding="utf-8", newline="")
    (OUT / "style.css").write_text(style, encoding="utf-8", newline="")
    (OUT / "app.js").write_text(script, encoding="utf-8", newline="")
    for name, content in view_parts:
        (OUT / "views" / name).write_text(content, encoding="utf-8", newline="")

    print("admin split ok: %d views, assemble == source (%d bytes)" % (
        len(view_parts), len(src.encode("utf-8"))))
    for name, content in view_parts:
        print("  %-20s %5d bytes" % (name, len(content.encode("utf-8"))))


if __name__ == "__main__":
    main()
