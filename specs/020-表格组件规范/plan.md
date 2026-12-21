# 020 计划

## 组件接口设计（ui.css）

把现有 `.ui-table` 雏形补齐为完整组件，样式值全部取自令牌。

| 层次 | 类 | 关键样式（取自令牌） |
|---|---|---|
| 表格根 | `.ui-table` | width 100%、border-collapse collapse、字号 `--font-size-body`、仅横向分隔线 `--color-border-light` |
| 表头单元 | `.ui-table th` | 底色 `--color-bg-layout`、文字 `--color-text-secondary`、12px 加粗、white-space nowrap、下边框 |
| 数据行 | `.ui-table tbody tr` | hover 底色 `--color-bg-hover`、transition .15s |
| 可点击行 | `.ui-table-row-click` | cursor pointer |
| 数据单元 | `.ui-table td` | 文字 `--color-text`、vertical-align middle、下边框 `--color-border-light` |

单元格内容原子类：

| 类 | 关键样式 |
|---|---|
| `.ui-table-main` | 600 字重、`--color-text` |
| `.ui-table-sub` | 12px、`--font-mono`、`--color-text-tertiary` |
| `.ui-table-thumb` | 54×42、object-fit cover、`--radius-sm`、边框 `--color-border` |
| `.ui-table-tag` | 复用 `.ui-tag-blue` 浅底主色 |
| `.ui-table-ellipsis` | max-width、overflow hidden、text-overflow ellipsis、white-space nowrap |
| `.ui-table-num` | `--font-mono`、`--color-primary` |
| `.ui-table-empty` | padding 44px、居中、`--color-text-tertiary` |

分页在现有 `.ui-pager`、`.ui-pager-total`、`.ui-pager-item` 基础上补：`.ui-pager-ellipsis`、`.ui-pager-size`、`.ui-pager-jump`、`.ui-pager-jump-input`、`.ui-pager-jump-go`，全部与 admin.html 的 `renderPager` 输出类名对齐。

## 商品库表格改造

`admin.html` 商品库列表（`#view-products`）：

- 静态结构：`<table class="prod-table">` 改为 `<table class="ui-table">`，表头六列文本原样保留。
- JS 渲染 `loadProducts()`：6 个单元格分别挂原子类。
  - 主图：`ui-table-thumb`
  - 商品品名：`ui-table-main` + `ui-table-sub`（编号）
  - 品牌：纯文本
  - 类目：`ui-table-tag`
  - 标题：`ui-table-ellipsis`
  - 动态属性：`ui-table-num`
- 空态 `.prod-empty` 改为 `.ui-table-empty`。
- 分页容器 `.pager` 改为 `.ui-pager`；`renderPager` 输出的 `pg-*` 类名改为 `ui-pager-*` 类名（总数、页码、省略、每页条数、跳页）。
- 删去 admin.html 内联的 `.prod-table`、`.pager`、`.pg-*` 样式定义，视觉由 ui.css 组件承担。

## 逐字段比对

改造前后对照六列：主图来源 `it.image`、品名 `it.name`、编号 `it.id`、品牌 `it.brand`、类目 `it.category`、标题 `it.title`、动态属性 `it.attrCount`。字段名、列顺序、点击 `openProduct(it.id)` 不变。

## 版本

按宪法推进工作台：`WORK1.0.0.8` → `WORK1.0.0.9`，版本基线.md 与 baseline.py 两处一致。

## 验证

- 静态断言：id 全集不减少、事件函数仍在、`openProduct` 与 `renderPager` 调用不变、script/style 配对、body 直系子元素不异常增长、`.ui-table` 与 `.ui-pager` 已引入、`.prod-table` 私有类零残留。
- 本地服务返回与文件逐字节一致。
- 不产截图。
