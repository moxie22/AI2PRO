# 019 计划

## 构件类设计（ui.css）

| 构件 | 类 | 关键样式（取自令牌） |
|---|---|---|
| 页面顶部 | `.ui-page-head` | flex 两端对齐，底部 `--color-border-light`，内边距，flex:0 0 auto |
| 面包屑 | `.ui-crumb` | 12px `--color-text-tertiary`，分隔符用 `/`，末段 `--color-text-secondary` |
| 标题 | `.ui-page-title` | 18px `--font-size-page`，650 字重 |
| 计数 | `.ui-count` | 12px `--color-text-tertiary`，等宽，紧随标题 |
| 筛选区 | `.ui-filter` | flex wrap，gap 10px，`--color-bg-layout` 浅底或白底，底部留白 |
| 筛选计数 | `.ui-filter-count` | margin-left:auto，12px 次级等宽 |
| 按钮区 | `.ui-actions` | flex，gap 8px，右对齐 |
| 表单区 | `.ui-form` | grid，列间距 14px，行间距 14px；`.c2` 两列 / `.c1` 一列 |
| 表单字段 | `.ui-field` | label 12px 次级在上，控件在下，间距 6px |

## 各视图目标结构

```
视图
├─ ui-page-head        面包屑 + 标题 + 计数/按钮区
├─ ui-filter           搜索输入 + 分类 chips + 计数
├─ 内容区              表格 / 卡片列表 / 表单（局部滚动）
└─ pager               分页固定底部
```

| 视图 | 面包屑 | 标题 | 计数 | 按钮区 | 筛选区 |
|---|---|---|---|---|---|
| 客服配置 | 客服中心 / 客服配置 | 客服配置 | — | 保存配置（顶栏保留） | — |
| 商品库 | 商品中心 / 商品库 | 商品库 | prodTotal | — | prodSearch |
| 商品治理 | 商品中心 / 商品治理 | 商品治理 | — | — | — |
| 本体标准 | 编排中心 / 本体标准 | 本体标准 | ontTotal | — | ontSearch |
| 知识库 | 编排中心 / 知识库 | 知识库 | kbTotal | 新增一条 / 保存 | kbQuery |
| 工具中心 | 编排中心 / 工具中心 | 工具中心 | toolCount | — | toolSearch + chips |

## 内联 style 清理

逐条核对 16 处内联 style，归入对应构件的移除；仅保留无法用构件表达的个别最小样式（如 flex 容器方向）。

## 版本

按宪法推进工作台：`WORK1.0.0.3` → `WORK1.0.0.4`，`版本基线.md` 与 `baseline.py` 两处一致。

## 验证

- 静态断言：id 全集不减少、事件函数仍在、script/style 配对、div 开闭配对、内联 style 计数下降、构件类已引入。
- 本地服务返回与文件逐字节一致。
- 不产截图。
