# 020 表格组件规范

## 背景

design.md 已把表格、分页列为原子组件，ui.css 也放了 `.ui-table`、`.ui-pager` 两个类，但没有成体系的组件接口。结果 admin.html 里同一张数据表的呈现各写各的：商品库用私有 `.prod-table`、`.pager`，本体浏览用 `.ont-table`，商品详情参数用 `.prod-attr-table`。三套表头底色、边框、字号、行高都不一样。新加一张表只能再抄一套私有样式，组件化无从谈起。

组件化的第一步选表格，因为它是后台出现最多、最容易被复制走样的元素。先把表格做成有明确接口的全站组件，再拿商品库列表当第一个样板接入，验证接口够用。

## 目标

把表格从"每处手写样式"变成"全站引用一个组件"：ui.css 提供一套 `.ui-table` 接口（表格根、表头、行、单元格、单元格内容原子类、空态），design.md 写明结构与用法，商品库列表改为引用这套类。只统一表达与结构，不改任何字段、数据、分页行为与事件。

## 范围

包含：

- `selfhosted/public/ui.css`：补齐 `.ui-table` 组件接口与单元格内容原子类，`.ui-pager` 补全每页条数与跳页控件。
- `selfhosted/public/admin.html`：商品库列表表格改为引用 `.ui-table` 组件类；分页改为引用 `.ui-pager`。
- `docs/design.md`：表格章节补组件结构、类名、单元格类型、对齐、状态、空态、分页接口。
- `docs/版本基线.md`、`selfhosted/baseline.py`：WORK 版本推进。

不包含：

- 令牌取值变更。
- 后端接口、字段、数据、分页算法、事件绑定。
- 驾驶舱、客服端、首页。

## 组件接口

表格由根、表头、行、单元格四层构成，单元格内容用原子类表达，不写内联样式。

| 层次 | 类 | 作用 |
|---|---|---|
| 表格根 | `.ui-table` | 100% 宽、边框折叠、正文字号、横向分隔线 |
| 表头单元 | `.ui-table th` | 浅底、次级色、12px 加粗、不换行 |
| 数据行 | `.ui-table tbody tr` | 鼠标手型、悬停底色；可点击行统一用 `.ui-table-row-click` |
| 数据单元 | `.ui-table td` | 正文色、垂直居中、横向分隔线 |

单元格内容原子类：

| 类 | 作用 |
|---|---|
| `.ui-table-main` | 主字段，加粗正文色 |
| `.ui-table-sub` | 副字段，12px 等宽次级色 |
| `.ui-table-thumb` | 缩略图，固定尺寸、圆角、裁切 |
| `.ui-table-tag` | 状态或分类，复用 `.ui-tag-blue` 配色 |
| `.ui-table-ellipsis` | 单行超长截断，配合 `title` 属性 |
| `.ui-table-num` | 数值，等宽字体 |
| `.ui-table-accent` | 强调内容，主色文字（本体可选值列使用） |

状态与空态：

| 类 | 作用 |
|---|---|
| `.ui-table tbody tr:hover` | 行悬停，浅底 |
| `.ui-table-row-click` | 可点击行，手型光标 |
| `.ui-table-empty` | 无数据占位行，居中次级色 |

分页接口沿用 `.ui-pager`：`.ui-pager-total` 总数、`.ui-pager-item` 页码（`.cur` 当前页）、`.ui-pager-ellipsis` 省略、`.ui-pager-size` 每页条数、`.ui-pager-jump` 跳页区。

## 落地约束

- 组件类全部定义在 ui.css，取令牌值；admin.html 只引用类，不在表格上写内联样式拼视觉。
- 商品库六列（主图、商品品名、品牌、类目、标题、动态属性）分别映射到原子类：缩略图、主字段加副字段、正文、标签、截断、数值。
- 分页控件由 `.pager` 换为 `.ui-pager`，保留全部 id、回调与每页条数选项。
- `renderPager` 是共用的分页函数，商品库、本体浏览、知识库、工具中心四个视图的容器（`prodPager`、`ontPager`、`kbPager`、`toolPager`）都调用它。切换组件时，四个容器 class 一并改为 `.ui-pager`，函数输出的类名改为 `ui-pager-*`。这是同一组件的全站统一：id、回调、页码窗口、每页条数选项、跳页逻辑全部不变，仅换类名，视觉与改造前一致。
- 改造前后逐字段比对：列名、列数、字段内容、点击行为、分页行为一致。
- 全站表格组件推广：本体浏览的属性表 `.ont-table`、商品详情的参数表 `.prod-attr-table` 同为数据表格，纳入同一组件。两套私有样式删除，渲染改用 `.ui-table`；本体可选值列原 `.ont-vals` 蓝色强调改用 `.ui-table-accent`。字段名、列数、单元格内容、展开行为不变。至此后台三张表（商品库、本体属性、详情参数）全部由 `.ui-table` 承载，私有表格样式清零。

## 功能不受影响的约束

- 所有 id 原样保留：`prodRows`、`prodEmpty`、`prodPager`、`prodTotal` 等。
- `tr.onclick` 打开商品详情的行为不变。
- 分页 `renderPager` 的参数、页码窗口、每页条数选项、跳页逻辑不变。
- 结构断言：id 全集不减少、事件函数仍在、script/style 配对、body 直系子元素不异常增长。

## 验收清单

- [ ] ui.css 定义 `.ui-table` 组件接口，含根、表头、行、单元格四类与六个内容原子类，全部取令牌值。
- [ ] ui.css 的 `.ui-pager` 补齐每页条数下拉与跳页控件，类名与接口表一致。
- [ ] design.md「表格」章节写明组件结构、类名、单元格类型、对齐、状态、空态、分页接口。
- [ ] admin.html 商品库列表不再使用 `.prod-table`、`.pager` 私有类，改用 `.ui-table`、`.ui-pager`。
- [ ] 商品库六列内容逐列映射到原子类，列名、列数、字段内容与改造前一致。
- [ ] `prodRows` 等 id 全集不减少，`openProduct` 点击行为、分页回调不变。
- [ ] 结构断言通过：script/style 配对、body 直系子元素不异常增长、无裸 JS 暴露。
- [ ] 本体属性表 `.ont-table`、商品详情参数表 `.prod-attr-table` 私有样式清零，改用 `.ui-table`。
- [ ] 本体可选值强调色由 `.ont-vals` 换成 `.ui-table-accent`，视觉一致。
- [ ] 版本 WORK1.0.0.9 推进为 WORK1.0.1.0，两处一致。

## 依赖

- 前置：ui.css 令牌体系、design.md 现有组件基线、规格 019 页面构件规范。
- 开放问题：无。

## 版本推进

本次改动主体是全局表格组件规范，落点在后台工作台，按宪法推进 WORK 模块：WORK1.0.0.8 → WORK1.0.0.9（商品库样板接入）→ WORK1.0.1.0（本体、详情参数表推广，全站表格样式统一），版本基线.md 与 baseline.py 两处一致。
