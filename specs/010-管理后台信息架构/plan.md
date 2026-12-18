# 010 管理后台信息架构 方案

## 方案

在 `selfhosted/public/admin.html` 单文件内完成导航重构与页面归并，不引入框架、不引 CDN、不改后端。

### 导航结构

侧栏改为两级：四个二级模块常驻，每个模块下挂三级页面。用 `data-module` 标记模块、`data-view` 标记页面、`data-title` 标记顶栏标题。点击模块展开/收起其三级项，并自动切到该模块第一个页面；点击三级项切换视图。展开态存内存，不做持久化。

### 页面归并

- 系统状态：`view-system` 的「运行快照」与「接口自检」两块 DOM 移入 `view-overview`，`renderSystem()`、`selfTest()` 逻辑保留，进入总览时触发自检。删除独立 `view-system` 与菜单项。
- 客服配置：新建 `view-service`，把 `view-basic` 的字段与预览、`view-model` 的模型参数合并进同一 `grid`；删除两个旧视图。`FIELDS` 不变，保存逻辑不变，一次写入全部字段。
- 商品占位：新建 `view-products`、`view-governance`，用统一的空状态组件（图标 + 名称 + 「尚未开放」），不接任何接口。
- 编排中心：本体标准、知识库、工具中心三个视图 DOM 与 JS 原样保留，只改菜单归属。

### 一屏约束

沿用现有 `.app/.main/.view` 100vh 骨架；总览并入系统状态后内容变长，仍用 `.view-scroll` 局部滚动；卡片内部列表继续用 `.list-scroll`。占位页用居中空状态，一屏内可完整呈现。

## 改动文件

- `selfhosted/public/admin.html`（导航与页面结构重构）
- 本规格三件套

## 风险与边界

- 视图 id 变化：旧 `basic`/`model`/`system` 移除，新增 `service`/`products`/`governance`；驾驶舱快捷入口的 `data-goto` 需同步指向新 id，否则点击失效。
- `data-goto` 跳转逻辑需从「按 view 找菜单项点击」改为「同时展开所属模块 + 激活页面」，避免跨模块跳转落在折叠状态。
- 自检接口清单不变，`selfTest` 触发时机从进入系统状态页改为进入总览页。
