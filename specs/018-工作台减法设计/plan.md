# 018 计划

## 驾驶舱结构（改后）

```
dash
├─ dash-head   标题 + 实时时钟
├─ dash-kpis   四个 KPI 卡：标签 + 数值（无图标/环/副文案/进度条）
└─ dash-body   一行两列：配置检查清单 | 工具分类分布
```

删除项：底部 `dash-quick` 四个按钮、运行快照卡、接口自检卡。

## KPI 卡收敛

四张卡统一结构，只保留两行：

| 卡 | 标签 | 数值 id | 状态色 |
|---|---|---|---|
| 服务状态 | 服务状态 | kpiService | 在线 ok / 待命 err |
| 已启用工具 | 已启用工具 | kpiTools | 正文色 |
| 配置完成度 | 配置完成度 | kpiConfig | 正文色 |
| 运行时长 | 运行时长 | kpiUptime | 正文色 |

删掉副文案元素：`kpiKey`（模型通道）、`kpiToolsTotal`（共 N 个已封装）、`lastUpdate`（配置更新）；删掉进度条 `kpiConfigBar`；删掉四色图标 `.kic` 与环形 `.ring`。

布局：`dash-body` 由 `grid-template-rows:1fr 1fr` 改为 `1fr`，两个信息卡一行两列平分高度。

## JS 同步清理（防止空引用）

| 删除的 DOM | 必须同步移除的 JS |
|---|---|
| kpiKey / kpiToolsTotal / lastUpdate / kpiConfigBar | renderOverview 中对应 4 行赋值 |
| .ring ×4 | setRing 函数 + renderOverview 中 3 处调用 |
| 运行快照 11 行 | renderSystem 函数 + loadAll 中调用 |
| 接口自检卡 | selfTest 函数 + showView 自触发 + selfTestBtn 绑定 + state.selfTested |

保留：kpiService/kpiTools/kpiConfig/kpiUptime 赋值、tick 运行时长刷新、checkList/catBars 渲染、data-goto 全局绑定、左侧导航与全部配置保存逻辑。

## CSS 清理

删除只服务于被删 DOM 的规则：`.kpi-top`、`.kpi .kic`、`.kpi .kic svg`、`.kpi .ksub`、`.kpi .bar`、`.ring` 系列、`.tint-*` 系列、`.dash-quick` 系列、`.kv-table`、`.ep-row`。保留 `.testing`（本体/知识库/工具页加载态仍在用）。

## 版本

按宪法推进工作台：`WORK1.0.0.2` → `WORK1.0.0.3`，`版本基线.md` 与 `baseline.py` 两处一致。

## 验证

- 静态断言：待删标识符归零、保留标识符仍在、标签配对、无空引用赋值。
- 本地服务返回 admin.html 与文件逐字节一致。
- 不产截图，只做 DOM/状态断言。
