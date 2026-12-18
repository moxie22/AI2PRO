# 007 运营台面增强 实施计划

## 阶段一：规格

已完成 spec.md / plan.md / tasks.md。

## 阶段二：后台布局与分页（admin.html）

1. 布局骨架：`.app{height:100vh;overflow:hidden}`、`.main{height:100vh;overflow:hidden}`、`.view{height:calc(100vh - 64px);overflow:hidden;display:none}`；`.view.active{display:flex;flex-direction:column}`；可滚动内容包一层 `.view-scroll{flex:1;min-height:0;overflow:auto;padding:...}`。
2. 三处分页区本体列表、知识条目、工具网格放入可滚动区，分页栏贴在卡片底部不随内容滚。
3. `renderPager` 重写为 Ant Design 风格：上一页「‹」、页码按钮、下一页「›」、每页条数下拉、跳页输入（含确认按钮）、总数文案；当前页高亮、边界禁用。三处调用签名保持一致。

## 阶段三：驾驶舱增强（admin.html）

1. KPI 区重排：服务状态、工具启用、配置进度、本体品类四张卡保留数值，增加环形/条形可视化与状态灯。
2. 工具分布改为带百分比与进度条的行；检查清单用状态灯与文字双通道。
3. 总览用两列栅格，左侧 KPI + 分布，右侧快照与快捷入口，压缩纵向占用以适配一屏；不新增后端字段。

## 阶段四：悬浮窗缩放（widget.js）

1. `.cw-panel` 增加 8 个 resize 手柄（n/s/e/w + ne/nw/se/sw），CSS 定位与光标样式。
2. 统一 `startResize(e,dir)`：取面板初始 rect，`setPointerCapture`，`pointermove` 按方向计算新宽高并夹取最小 300×360、视口上下左右留 16px，`pointerup` 保存宽高到 localStorage。
3. mount 时读取已存尺寸应用到面板；面板显示/隐藏不影响尺寸；移动端触摸走同一套 pointer 事件。
4. 手柄不拦截消息区滚动与按钮点击。

## 阶段五：验证与部署

1. `node --check widget.js`、admin.html 结构自检（script/style 配对、body 子元素无异常增长）、DOM 断言（一屏高度、分页元素、resize 手柄数量）、本地接口实测。
2. 同步 SHA-256 账本克隆，提交推送。
3. 服务器拉取重启，线上验证三页面与缩放交互。
