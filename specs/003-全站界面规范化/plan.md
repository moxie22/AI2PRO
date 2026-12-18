# 技术方案：全站界面规范化

对应规格：specs/003-全站界面规范化/spec.md

## 改动文件

| 文件 | 动作 | 改动范围 |
|---|---|---|
| selfhosted/public/ui.css | 新增 | 全站设计变量与通用组件样式（按钮、输入、卡片、气泡、悬浮面板） |
| selfhosted/public/widget.js | 新增 | 悬浮客服组件逻辑：渲染、展开收起、发消息、未读角标 |
| selfhosted/public/home.html | 修改 | 引入 ui.css、widget.js，挂载悬浮客服，视觉对齐 antd |
| selfhosted/public/index.html | 修改 | 引入 ui.css、widget.js，整页对话区视觉对齐 antd，挂载悬浮客服 |
| selfhosted/public/admin.html | 修改 | 顶部引入 ui.css 覆盖变量，按钮、输入、卡片对齐 antd 规范，功能不动 |
| selfhosted/server.py | 修改 | _send_file 的 Content-Type 映射补 .css、.js |
| selfhosted/部署手册.md | 修改 | 静态资源说明补 ui.css、widget.js；验证步骤补悬浮客服 |
| 服务器 update.ps1 | 修改 | 同步清单新增 ui.css、widget.js |

## 接口变更

无。悬浮面板复用 `/api/chat` 与 `/api/config`，字段不变。

## 数据变更

无。悬浮面板对话历史只存浏览器内存，不落运行态数据。

## 实现要点

- 设计变量集中在 ui.css 的 `:root`，三页共享，改一处全站生效。
- 悬浮组件用原生 JS 创建 DOM，挂载到 `body`，不改动各页原有结构；通过 `window.ChatWidget.mount()` 调用，传客服名等可选参数。
- 悬浮面板与整页对话各自维护 history，互不干扰；都走同一 `/api/chat`。
- widget.js 内禁止出现 `</script>` 字面量，避免提前闭合；用 `textContent` 写入用户与回复文本，防注入。
- 后台保持深色驾驶舱的功能与布局，仅用 ui.css 覆盖主色、圆角、字体、按钮、输入框至 antd 规范，减少改动面、保住既有验收。
- 结构自检三项：body 直系子元素数量、script/style 配对、注入标记唯一；用 DOM 断言验证悬浮组件挂载点存在且唯一。

## 回退办法

- 代码回退：GitHub 上一版 commit，服务器 update.ps1 拉取回退版本后重启。
- 组件单独回退：删除 home.html / index.html 中 widget.js 引用即可退回原页面，ui.css 仅影响视觉可单独移除。
- 运行数据 start.bat、config.json、kb.json、ontology.json 全程不动，回退不影响。
