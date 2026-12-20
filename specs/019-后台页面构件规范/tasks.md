# 019 任务

- [x] T1 编写规格三件套（spec / plan / tasks）
- [x] T2 ui.css 新增五个构件类（page-head / crumb / filter / actions / form / count），全部取令牌
- [x] T3 design.md 新增「页面构件」章节，定义五构件结构、位置、对齐、用法
- [x] T4 六个视图套用统一页面顶部：面包屑 + 标题 + 计数/按钮区，标题写法统一
- [x] T5 筛选区统一 ui-filter，计数统一 ui-filter-count；按钮区统一 ui-actions
- [x] T6 表单区统一 ui-form，知识库 RAG 标签改令牌标签
- [x] T7 清理 16 处内联 style，保留必要最小内联（降至 4，均为 JS 动态 display/进度宽度）
- [x] T8 推进 WORK1.0.0.3 → 1.0.0.4，两处一致
- [x] T9 静态断言 + 本地服务一致性校验，不产截图

## 构件落地深化（复核追加）

- [x] T10 六个视图面包屑去当前级重复，上级改成 `.ui-crumb-link` 可点击；详情态面包屑同步并绑定返回列表
- [x] T11 `data-goto` 改事件委托，支持动态生成的面包屑链接；新增 `data-action="prod-list"` 委托
- [x] T12 删除老 `.btn/.btn-ghost/.btn-primary` CSS，全站 9 处按钮统一 `.ui-btn` 体系（含 2 处 JS 动态按钮），hot 动画对齐 `.ui-btn-primary.hot`
- [x] T13 ui.css 筛选区输入与按钮统一 34px 高、同字号
- [x] T14 推进 WORK1.0.0.4 → 1.0.0.5，两处一致
- [x] T15 静态断言：老按钮类零残留、面包屑可点无重复、id 全集/函数/标签/事件委托全过

## 页面名去重（复核追加）

- [x] T16 删除顶栏 `#pageTitle` 元素与 showView 赋值，顶栏只留模块版本徽标与操作
- [x] T17 删除驾驶舱 `.dash-head` 页面名标题，只留靠右时钟；清理无用 CSS
- [x] T18 design.md 顶栏规范与驾驶舱规范同步去重表达
- [x] T19 推进 WORK1.0.0.5 → 1.0.0.6，两处一致
- [x] T20 静态断言：驾驶舱仅 1 次、pageTitle 引用归零、时钟保留、id/函数/标签/导航全过

## 页面名去重推广到全站（复核追加）

- [x] T21 六个功能视图删除 `.ui-page-head` 页面名标题行，页面名只在左侧导航出现一次
- [x] T22 计数 prodTotal/ontTotal 移到面包屑行靠右；知识库 RAG 标签与按钮区移到面包屑行
- [x] T23 ui.css 加 `.ui-crumb > .ui-count` 靠右规则
- [x] T24 design.md 面包屑与页面顶部章节改为去重规范，版本 WORK1.0.0.6 → 1.0.0.7 两处一致
- [x] T25 静态断言：静态标题归零、6 面包屑可点、id 全集/函数/标签/详情保留全过
- [x] T26 顶栏删 `#versionModule` 节点与 `renderVersion` 赋值，只留版本号，模块名由面包屑承担
- [x] T27 详情态删面包屑"商品库"中间级与 `.prod-back` 返回按钮，只留"商品中心"一级 + 商品名标题；清理 `data-action="prod-list"` 委托、`.prod-back` CSS 与标题左缩进
- [x] T28 design.md 顶栏/面包屑规范同步去重；版本 WORK1.0.0.7 → 1.0.0.8 两处一致
- [x] T29 静态断言：versionModule/prod-back/prod-list 引用归零、id 全集/函数/标签/委托全过

## 验收对应

| 任务 | 验收项 |
|---|---|
| T2/T3 | 规范落地、令牌引用、无写死色值 |
| T4/T5/T6/T7 | 六视图结构一致、内联 style 下降、计数与色值不再拼凑 |
| T8 | 版本两处一致、自测进位 |
| T9 | 断言通过、功能 id 与事件零丢失 |
