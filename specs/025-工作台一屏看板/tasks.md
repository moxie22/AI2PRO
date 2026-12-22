# 025 工作台一屏看板 任务清单

## T1 访客标识与数据落库

- [ ] T1.1 widget.js 生成 UUID 存 localStorage，/api/chat 请求带 visitor_id 与 entry
- [ ] T1.2 db.py 新增 visitor_session、chat_log 两表，加入 init_db 幂等建表
- [ ] T1.3 新增 visitlog.py：ensure_session（30 分钟超时切分）、log_chat、dashboard_stats
- [ ] T1.4 chat_core.py finish 阶段落库，取现有 total_ms/kb_log/kb_source/calls_log，失败不影响应答

## T2 看板聚合接口

- [ ] T2.1 admin_service.build_status 新增 dashboard 字段，调用 dashboard_stats
- [ ] T2.2 聚合失败降级为 `—`，不抛错
- [ ] T2.3 server.py build_status 同步（兼容入口）

## T3 四看板前端呈现

- [ ] T3.1 01-overview.html 四看板结构，每块卡片对应分解目标
- [ ] T3.2 01-overview.css 一屏四块布局，沿用灰阶规范，目标值达标与否用状态色
- [ ] T3.3 01-overview.js renderOverview 渲染四块，删除原 KPI 与检查清单、工具分布的 DOM 及渲染赋值
- [ ] T3.4 命中率、应答耗时卡片显示数值与目标值（90% / 1 分钟），达标色切换
- [ ] T3.5 活跃趋势内联 SVG 折线图（7 点带圆点），无第三方库
- [ ] T3.6 服务状态、工具配置、配置就绪三卡保留 data-goto 跳转

## T4 版本与文档

- [ ] T4.1 baseline.py 版本 1.0.1.7
- [ ] T4.2 docs/版本基线.md 工作台版本 WORK1.0.1.7
- [ ] T4.3 docs/design.md 补四看板一屏规范
- [ ] T4.4 规格归档

## T5 自检与验收

- [ ] T5.1 新增 check_dashboard.py 结构自检，全过
- [ ] T5.2 新增 eval_dashboard.py 公式与会话切分评测，全过
- [ ] T5.3 降级断言通过

## 任务依赖

T1 → T2 → T3 → T4 → T5，逐步推进。
