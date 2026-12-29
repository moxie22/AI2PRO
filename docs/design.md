# 设计规范

全站视觉以飞书管理后台为基准。设计令牌统一定义在 `selfhosted/public/ui.css`，页面只引用令牌与组件基线，不在页面内另写品牌色、文字色、边框色与圆角。新增页面从该文件取色取形，同类元素在各页面保持同一呈现。

## 视觉基准

- 纯白底、少文字、重界面与交互。管理后台各视图控制在一屏内，超出部分只在列表区域局部滚动。
- 主色为飞书蓝，中性色以 `#1f2329` 为正文轴，层级靠灰阶区分，不靠彩色堆叠。
- 图标统一线性风格，`stroke-width: 1.8`，线性端点圆角，尺寸随所在容器的 14 / 16 / 17 / 20px 阶梯。
- 正文 14px，辅助信息 12px，区块标题 16px，页面标题 18px，指标数字 26px。
- 状态通过颜色、圆点、标签同时表达，不只依赖颜色单独承载含义。

## 设计令牌

### 品牌色

| 令牌 | 色值 | 用途 |
|---|---|---|
| `--color-primary` | `#3370ff` | 主按钮、选中态、链接、强调文字 |
| `--color-primary-hover` | `#4e83fd` | 主按钮悬停、图标悬停 |
| `--color-primary-active` | `#245bdb` | 主按钮按下 |
| `--color-primary-bg` | `rgba(51,112,255,.1)` | 选中行底色、强调标签底色 |

### 中性色

| 令牌 | 色值 | 用途 |
|---|---|---|
| `--color-text` | `#1f2329` | 正文、标题、表格主字段 |
| `--color-text-secondary` | `#646a73` | 次级说明、表单标签、次要正文 |
| `--color-text-tertiary` | `#8f959e` | 辅助信息、占位符 |
| `--color-text-disabled` | `#bbbfc4` | 禁用态文字与图标 |
| `--color-border` | `#dee0e3` | 输入框、卡片、表格边框 |
| `--color-border-light` | `#eff0f1` | 分割线、区隔边框 |
| `--color-bg` | `#ffffff` | 页面、卡片、输入控件底色 |
| `--color-bg-layout` | `#f5f6f7` | 内容区、消息区底色 |
| `--color-bg-hover` | `rgba(31,35,41,.06)` | 行悬停、按钮悬停底色 |
| `--color-bg-active` | `rgba(31,35,41,.12)` | 行按下、按钮按下底色 |

### 语义色

| 令牌 | 色值 | 用途 |
|---|---|---|
| `--color-success` | `#2ea121` | 成功状态、在线圆点 |
| `--color-warning` | `#ff8800` | 警告状态、待处理标记 |
| `--color-danger` | `#f54a45` | 错误状态、删除操作、未读徽标 |

### 字体

字体类型共用两族，页面只引用令牌，不写字体名字面量。

| 令牌 | 取值 | 用途 |
|---|---|---|
| `--font-family` | `-apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif` | 全站正文、标题、按钮、标签 |
| `--font-mono` | `ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace` | 版本号、指标数字、参数、接口结果 |

字号只设五档，页面从令牌取值，不写字号字面量。层级靠字重与灰阶区分，不靠增加档位。

| 令牌 | 取值 | 用途 |
|---|---|---|
| `--font-size-aux` | `12px` | 辅助信息、表格、标签、次级说明 |
| `--font-size-body` | `14px` | 正文、按钮、表单、列表主字段 |
| `--font-size-section` | `16px` | 区块标题、品牌名、顶栏标题 |
| `--font-size-page` | `18px` | 页面标题 |
| `--font-size-metric` | `26px` | 指标数字（等宽字体） |

### 圆角

| 令牌 | 取值 | 用途 |
|---|---|---|
| `--radius-sm` | `4px` | 标签、气泡尖角、代码框 |
| `--radius` | `6px` | 按钮、输入框、分页项 |
| `--radius-lg` | `8px` | 卡片、面板、导航项 |
| `--radius-pill` | `999px` | 状态胶囊、筛选项 |

### 阴影

| 令牌 | 取值 | 用途 |
|---|---|---|
| `--shadow-card` | `0 1px 2px rgba(31,35,41,.06)` | 卡片轻微抬升 |
| `--shadow-pop` | `0 12px 32px -8px rgba(0,0,0,.12), 0 8px 24px rgba(0,0,0,.06)` | 弹层、悬浮面板 |

## 组件基线

`ui.css` 提供 `ui-` 前缀的通用组件类，新增页面直接复用。老页面保留各自的私有类名，但色值、圆角、阴影必须来自令牌。

### 按钮

全站按钮统一使用 `.ui-btn` 单一体系：高度 30px、字号 12px、圆角 6px、文字不折行，禁止私有按钮类与内联尺寸覆盖。

| 类名 | 用途 |
|---|---|
| `.ui-btn` | 基础按钮，30px 高、12px 字、圆角 6px、水平垂直居中 |
| `.ui-btn-primary` | 主操作，蓝底白字；每个视图至多一个；悬停 `--color-primary-hover`，按下 `--color-primary-active` |
| `.ui-btn-secondary` | 次操作，主色描边 |
| `.ui-btn-other` | 普通操作，白底加 `--color-border` 边框；悬停边框转主色 |
| `.ui-btn-text` | 文字按钮，无边框底 |
| `.ui-btn-danger` | 删除等危险操作，危险色 |
| `.ui-btn-danger-plain` | 危险操作的描边样式 |
| `.ui-btn-icon` | 图标按钮，30×30，与基线等高 |
| `.ui-btn-link` | 表格与详情内的内联文字/图标操作，12px、不折行；`.danger` 表示危险操作 |

### 输入框

`.ui-input` 采用白底、`--color-border` 边框、圆角 6px、14px 文字。聚焦时边框转为主色并加 2px 半透明主色外圈。占位文字使用 `--color-text-tertiary`，禁用态使用 `--color-text-disabled`。

### 卡片

`.ui-card` 白底、`--color-border` 边框、圆角 8px、内边距 16px 18px。卡片标题 13px 加粗，卡片之间间距 14px。指标卡在卡片基线上追加悬停边框高亮，数字用等宽字体 26px。

### 标签

`.ui-tag` 圆角 4px、12px 文字、内边距 2px 8px。`.ui-tag-blue` 用主色浅底加主色文字，`.ui-tag-gray` 用浅底加次级文字，`.ui-tag-red` 用危险色浅底加危险色文字。筛选态胶囊标签使用 `--radius-pill`。

### 表格

表格是全站组件，类名定义在 `ui.css`，页面只引用 `.ui-table` 与内容原子类，不在页面内写表格私有样式。结构为四层：表格根 `.ui-table`、表头单元 `th`、数据行 `tbody tr`、数据单元 `td`。

| 层次 | 类 | 规范 |
|---|---|---|
| 表格根 | `.ui-table` | 100% 宽、边框折叠、正文 14px、仅横向分隔线 |
| 表头单元 | `.ui-table th` | `--color-bg-layout` 底、`--color-text-secondary` 文字、12px 加粗、不换行、下边框 |
| 数据行 | `.ui-table tbody tr` | 垂直对齐居中、悬停 `--color-bg-hover`；可点击行加 `.ui-table-row-click` 显示手型 |
| 数据单元 | `.ui-table td` | `--color-text` 文字、垂直居中、下边框 `--color-border-light` |

单元格内容由原子类表达，不写内联样式：

| 类 | 用途 |
|---|---|
| `.ui-table-main` | 主字段，加粗正文色 |
| `.ui-table-sub` | 副字段（编号等），12px 等宽次级色 |
| `.ui-table-thumb` | 缩略图，54×42、对象裁切、圆角、描边 |
| `.ui-table-tag` | 分类或状态，主色浅底加主色文字 |
| `.ui-table-ellipsis` | 单行超长截断，配合 `title` 属性显示全文 |
| `.ui-table-num` | 数值计数，等宽字体、主色 |
| `.ui-table-accent` | 强调内容，主色文字（本体可选值列） |
| `.ui-table-empty` | 无数据占位，居中、次级色 |

新增数据表格沿用这套接口，同类单元格在所有视图保持同一呈现。后台三张数据表（商品库列表、本体属性、商品详情参数）统一由 `.ui-table` 承载，不保留私有表格样式。

### 分页

分页是全站组件，类名定义在 `ui.css`，统一用 `.ui-pager`。分页栏右对齐，页码项 32×32px、圆角 6px、边框 `--color-border`。当前页蓝底白字，悬停边框转主色，禁用态透明度 .4。页号、每页条数选择器、跳页控件保持同一高度，总数信息靠左。页码省略用 `.ui-pager-ellipsis`，每页条数用 `.ui-pager-size`，跳页区用 `.ui-pager-jump`。分页 `renderPager` 为共用函数，所有列表视图的分页容器统一引用 `.ui-pager`。

### 状态点

圆点 8px；在线为 `--color-success` 加 3px 半透明同色外圈，离线为 `--color-danger` 加同款外圈，未知为 `--color-text-tertiary` 无外圈。文字说明与圆点并列。

### 开关

复选框与开关使用 `accent-color: var(--color-primary)`，尺寸随文字行高，鼠标指针为手型。

### 消息气泡

客服消息圆角 10px，机器人气泡白底加 `--color-border-light` 边框、左上尖角，用户气泡蓝底白字、右上尖角。消息区底色 `--color-bg-layout`，输入区白底加顶部分割线。

### 标准控件清单

全站重复控件收敛到 `ui.css` 与 `frontend/src/components/` 下的标准实现，页面只引用标准类或标准组件，不另起私有外壳。

| 控件 | 标准实现 | 收敛的重复实现 |
|---|---|---|
| 操作交互栏 | `dash/ActionBar.vue` | 页面内自建按钮栏 |
| 表格 | `.ui-table`、`.ui-table-wrap`、`.ui-table-main/sub/tag/num` | `.gt-table`、`.pim-table`、`.gv-table` |
| 筛选交互栏 | `components/FilterCard.vue`、`.ui-filter-row` | `.gt-filter`、页面内自建筛选行 |
| 分页 | `components/Pager.vue`、`.ui-pager` | `.gt-pager`、`.gv-report-pager` |
| 右侧抽屉 | `dash/DrawerPanel.vue` | 页面内自建抽屉 |
| 模态框 | `components/ModalDialog.vue`、`.ui-modal*`、`.ui-close-btn` | `.gt-modal*`、`.gv-modal*`、`.pim-modal*`、`.pim-submask` |
| 状态标签 | `.ui-tag`、`.ui-tag-blue/green/orange/red/gray`、`.ui-tag-pill`、`.ui-tag-dot` | `.gt-pill`、`.pim-pill`、`.gv-badge`、`.tag`、`.status-pill` |
| 空状态 | `.ui-empty`、`.ui-empty-card`、`.ui-empty-sm` | `.gt-empty`、`.pim-empty`、`.gv-empty`、`.kb-empty`、`.pd-empty` |
| 指标卡 | `.ui-stats`、`.ui-stat`、`.ui-stat-label/num/sub/dot`（含 `.clickable`、`.active`、`.ok` 态） | `.gt-stat*`、`.pim-stat*`、`.gv-stat`、`.gv-sum-item`、`.gv-sum-label`、`.stat-card` |
| 提示条 | `.ui-alert`、`.ui-alert-error/info/warn/ok` | `.gt-note`、`.gt-error`、`.pim-alert`、`.pim-note`、`.gv-note`、`.cl-hint` |
| 表单控件 | `.ui-input`、`.ui-select`、`.ui-textarea`、`.ui-check`、`.ui-switch`、`.ui-form-row`、`.ui-form-field` | `.gt-input/select/check/form-row/field`、`.gv-input/select/field`、`.pim-select` |
| 链接按钮 | `.ui-link-btn` | `.gt-link-btn`、`.pim-link-btn`、`.gv-link` |
| 卡片容器 | `.ui-card`、`.ui-card-head`、`.ui-panel-stack`、`.ui-section-title` | `.gt-card`、`.pim-card`、`.gv-config-card`、`.gt-panel` |

按钮命名以 `.ui-btn-default` 为准，`.ui-btn-other` 保留为兼容别名。标签状态别名 `ok`、`warn`、`danger`、`info`、`muted` 供动态 `:class` 使用，视觉与对应 `.ui-tag-*` 一致。表单裸标签兜底样式与 `.ui-input` 取同一组令牌，筛选行控件统一 30px 高、12px 字号、6px 间距。页面专有结构（步骤条、差异对比、导入拖拽区）保留各自私有类名，样式值仍取自令牌。

## 后台布局

- 侧栏固定 216px 宽、白底、右侧 `--color-border-light` 边框，模块导航与页面导航两级呈现。选中页使用主色浅底加主色文字，选中模块图标使用主色。两级导航不显示折叠箭头，子页面随模块切换展开。
- 顶栏高 60px、白底、底部 `--color-border-light` 边框，左侧只放当前模块版本号徽标（等宽字体版本号，主色文字、浅底胶囊），右侧为口令与保存等操作。顶栏不放模块名与页面标题：模块名由面包屑表达、页面名由左侧导航高亮表达，在顶栏再写一次都是冗余表达。顶栏不显示服务在线状态。
- 内容区占满剩余高度，视图切换只显示当前视图；视图内部 `overflow: hidden`，滚动交给 `.view-scroll` 或 `.list-scroll`。
- 工作台驾驶舱整屏不滚动：顶部只留靠右的时钟，下方以 2×2 网格排布系统用户看板、客服中心看板、商品中心看板、编排中心看板四块，各块等高占满剩余高度，超出内容仅在块内滚动。驾驶舱不设内容区标题：当前位置由左侧导航显示，内容本身已自明，重复标题属冗余。
- 驾驶舱遵循减法表达：同一事实只呈现一次，不设底部快捷入口、运行快照表与接口自检卡。卡片表达形式限定为大数字、进度条、折线图、状态点四类：数值用等宽字体加粗，并列数值以竖线分隔；进度条底层灰轨、填充层主色；活跃趋势用内联 SVG 折线图，横轴日期、纵轴访客数，7 个数据点带圆点标记，不引入第三方图表库。
- 状态色仅用于四处：服务状态的在线与待命、知识命中率达标与否、应答耗时达标与否、模型就绪与否。其余数值一律正文色。服务状态、工具配置、配置就绪三卡保留点击跳转，分别指向总览、工具中心、客服配置。
- 工具栏固定在视图顶部，列表与卡片区在中部滚动，分页栏固定在底部。
- 工作台、客服中心、商品中心、编排中心四个模块共用这一布局骨架，不另起一套间距。

## 页面构件

除驾驶舱外的功能视图统一由五个构件组成：面包屑、页面顶部、筛选区域、表单区域、按钮区域。构件类定义在 `ui.css`，页面只引用类，不写内联样式拼布局。同类元素在所有视图保持同一位置、同一对齐、同一间距。

### 面包屑

置于页面顶部，只显示当前所属模块一级，如商品库显示「商品中心」。12px `--color-text-tertiary`，对应 `.ui-crumb`。模块名用 `.ui-crumb-link` 渲染为可点击链接，悬停转主色，点击回到该模块首个视图。面包屑行同时承载该页的附属信息：计数用 `.ui-count` 靠右，标签用 `.ui-tag`，操作按钮用 `.ui-actions` 靠右。面包屑只承载向上导航，不重复当前页面名；商品详情延续模块一级面包屑，具体商品由数据标题标识，不再叠加「商品库」中间级与返回按钮两个同指向入口。

### 页面顶部

页面名不设独立标题行：当前页面由左侧导航高亮表达，页面内不重复书写页面名。顶部只保留一行面包屑，需要时在其右侧挂计数、标签或操作按钮。这样页面名全页只出现一次（左侧导航）；驾驶舱内容自明，连面包屑也省去。数据型标题（如商品详情的商品名）标识具体对象而非页面位置，用 `.ui-page-title` 保留，不属于重复。

### 筛选区域

位于页面顶部与内容区之间，容纳搜索输入、分类 chips 与计数信息，flex 左对齐、可换行，底部留 14px 间距。对应 `.ui-filter`，搜索输入固定 240px，靠右计数用 `.ui-filter-count`。筛选区内输入与按钮统一 34px 高、同字号，保证视觉对齐。筛选区只放筛选控件，不混入新增、保存等页面级操作按钮。

### 按钮区域

页面级操作按钮统一放入 `.ui-actions`，右对齐、按钮间距 8px。每个页面至多一个主按钮，次要按钮排在左侧，危险操作单独标记。操作按钮不散落在筛选区或标题文字中。全站按钮只用 `.ui-btn` 一套，不保留私有 `.btn` 系列；顶栏、筛选区、按钮区与 JS 动态生成的按钮一律采用同一体系，保存按钮的待保存提示用 `.ui-btn-primary.hot`。

### 表单区域

表单类视图主体用 `.ui-form` 网格，两列 `.c2`、一列 `.c1`，字段间距 14px。每个字段用 `.ui-field`，label 在上、12px 次级色、600 字重，控件在下，间距 6px。控件复用 `.ui-input` 与表单基线，不写死宽度。

## 客服界面

`/chat` 页面与悬浮客服组件共用消息气泡、链路展开区、输入区规范。链路详情用等宽字体展示参数与返回，折叠标题 12px 次级文字，展开态边框转浅、底色 `--color-bg`。悬浮面板白底，外框用 `--color-border-light` 1px 实体边框配单层柔阴影，圆角 10px。面板设 `overflow:hidden`，头部、消息区、输入区等内部区块统一裁剪到圆角内，不得让直角背景顶破外框产生交叠锯齿。面板在 300×360px 与 420px 视口边界之间可拖拉缩放，缩放手柄保持八向，位置记忆沿用 localStorage。

面板头部同样白底，底部 1px `--color-border-light` 细边框与消息区分隔，不使用整条主色蓝底。头部遵循最小信息原则：只呈现对话对象名称与收起按钮，名称用 `--color-text`、收起按钮用 `--color-text-secondary`；不堆头像、在线状态、绿点等装饰——用户只需要知道对话对象是谁。主色只出现在入口按钮、用户气泡、发送按钮等功能性位置，头部不做蓝色色块。

悬浮客服入口按钮与首页静音按钮同属玻璃控件，共用一套参数：圆形、白色 1px 描边、`rgba(0,0,0,.38)` 半透明底、`backdrop-filter: blur(4px)`、白色线性图标（stroke-width 1.8）、悬停底色加深至 `rgba(0,0,0,.55)`、按下缩放至 .94。两者仅尺寸不同：静音按钮 40×40px，客服入口 52×52px。玻璃控件不套用白底组件基线。

## 首页特例

`/` 为纯视频首页，视频铺满视口、默认静音循环播放，页面只保留客服悬浮按钮与静音按钮。静音按钮为深色半透明玻璃样式，尺寸 40×40px，圆形，白色线性图标；该按钮不套用白底组件基线，其余视觉仍遵循令牌中的字体与图标规范。

## 接入方式

- 页面 `<head>` 引入 `<link rel="stylesheet" href="/ui.css">`，令牌随页面加载即可用。
- 颜色、圆角、阴影、字体引用 `var(--color-*)`、`var(--radius*)`、`var(--shadow-*)`、`var(--font-*)`，字号引用 `var(--font-size-*)` 五档令牌，不写十六进制色值与字号字面量。老页面已有的 `var(--brand)`、`var(--line)`、`--ant-*` 兼容别名由 `ui.css` 指向同一令牌，继续沿用；新页面优先使用 `var(--color-*)` 语义令牌。
- 新组件优先使用 `ui-` 前缀基线类；页面专有结构可保留私有类名，但样式值取自令牌。
- 悬浮窗等脚本注入样式同样使用 `var(--color-*)`，并为变量提供与令牌一致的默认值兜底。
- 不在页面内新增 `:root` 色值定义。同名变量由 `ui.css` 统一提供。
- 服务端静态路由与接口保持不动，样式改动通过刷新页面生效。

## 新增页面约束

- 页面信息密度按一屏设计，列表局部滚动，分页固定底部。
- 交互元素包含悬停、按下、禁用三种状态，状态色取自令牌。
- 图标使用线性风格，尺寸与文字阶梯匹配。
- 从已有页面复制代码时，同时清理被复制页面残留的私有色值。
- 提交前按页面自检逐项确认，结果与对应规格编号一并写进提交说明。

## 页面自检

- 色值检索：页面中不存在 `--ant-color-primary`、`#1677ff`、`#4096ff`、`#0958d9` 等旧主色字面量。
- 令牌引用：主色、正文、边框、圆角均通过 `var()` 引用令牌。
- 结构检查：script/style 开闭标签配对，body 直系子元素数量与改动前一致，注入标记唯一。
- 功能回归：页面切换、输入提交、列表分页、悬浮窗缩放保持可用。
