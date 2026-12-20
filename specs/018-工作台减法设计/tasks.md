# 018 任务

- [x] T1 编写规格三件套（spec / plan / tasks）
- [x] T2 删除底部快捷入口 `dash-quick` 四个按钮（D1）
- [x] T3 删除「运行快照」卡与「接口自检」卡（D2/D3）
- [x] T4 四个 KPI 卡去彩色图标/环形/副文案/进度条，只留标签+数值，状态色仅用于服务状态（D4/D5）
- [x] T5 `dash-body` 改一行两列（D6）
- [x] T6 清理 JS：renderOverview 4 行副文案赋值、setRing 及调用、renderSystem 及调用、selfTest 全链路、state.selfTested
- [x] T7 清理 CSS：kpi-top/kic/ksub/bar/ring/tint-*/dash-quick/kv-table/ep-row；保留 testing
- [x] T8 design.md 后台布局章节补驾驶舱减法规范
- [x] T9 推进 WORK1.0.0.2 → 1.0.0.3，两处一致
- [x] T10 静态断言：待删标识符全净、保留标识符全在、script/style 配对、div 99/99、布局已改；baseline 自测通过；本地服务已停，按偏好未起服务

## 验收对应

| 任务 | 验收项 |
|---|---|
| T2/T3/T4/T5 | 驾驶舱一屏、四灰阶 KPI、两信息卡、无重复与装饰 |
| T6/T7 | 功能不受影响、无空引用、样式无冗余 |
| T8 | 规范落地 |
| T9 | 版本两处一致、自测进位 |
| T10 | 结构断言通过、服务返回与文件一致 |
