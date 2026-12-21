# 020 任务

## 规格

- [x] 写 spec.md：背景、目标、范围、组件接口、落地约束、验收清单。
- [x] 写 plan.md：组件接口设计、商品库改造、逐字段比对、版本、验证。
- [x] 写 tasks.md：本文件。

## 组件基线（ui.css）

- [x] 补齐 `.ui-table` 组件接口：根、表头、行、可点击行、单元格。
- [x] 新增六个内容原子类：`.ui-table-main`、`.ui-table-sub`、`.ui-table-thumb`、`.ui-table-tag`、`.ui-table-ellipsis`、`.ui-table-num`。
- [x] 新增强调色原子类 `.ui-table-accent`（本体可选值列推广时补）。
- [x] 新增 `.ui-table-empty` 空态。
- [x] 补全 `.ui-pager` 分页：省略、每页条数、跳页区。
- [x] 所有样式值取令牌，不写死色值与字号字面量。

## 商品库接入（admin.html）

- [x] 静态表 `<table class="prod-table">` 改为 `.ui-table`，表头六列文本原样。
- [x] `loadProducts()` 六列单元格挂对应原子类。
- [x] 空态 `.prod-empty` 改为 `.ui-table-empty`。
- [x] 分页容器 `.pager` 改为 `.ui-pager`，`renderPager` 输出类名改为 `ui-pager-*`。
- [x] 删除内联 `.prod-table`、`.pager`、`.pg-*` 样式定义。
- [x] id、点击打开详情、分页回调、字段内容全部不变。

## 表格组件推广（admin.html）

- [x] 本体属性表 `.ont-table` 私有样式删除，渲染改用 `.ui-table`。
- [x] 本体可选值列 `.ont-vals` 改用 `.ui-table-accent`，蓝色强调保留。
- [x] 商品详情参数表 `.prod-attr-table` 私有样式删除，渲染改用 `.ui-table`。
- [x] 后台三张表全部接入 `.ui-table`，私有表格样式清零。

## 规范文档（design.md）

- [x] 「表格」章节补组件结构、类名、单元格类型、对齐、状态、空态、分页接口。
- [x] 原子类表补 `.ui-table-accent`，说明后台三张表统一由组件承载。

## 版本

- [x] 版本基线.md：WORK1.0.0.8 → WORK1.0.0.9 → WORK1.0.1.0。
- [x] baseline.py：WORK1.0.0.8 → WORK1.0.0.9 → WORK1.0.1.0。

## 验证

- [x] 静态断言：id 全集、事件函数、script/style 配对、body 直系子元素、`.ui-table`/`.ui-pager` 引入、私有类零残留。
- [x] 本地服务逐字节一致。
