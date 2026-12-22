# 025 工作台一屏看板 实施计划

## 实施顺序

按"先数据、后接口、再呈现"推进，每步可独立验证。

1. 访客标识与会话、对话日志落库（数据层）
2. 看板聚合接口（接口层）
3. 四看板前端呈现（呈现层）
4. 版本推进、文档更新、自检归档

## 数据层

### 访客标识

- 改 `selfhosted/public/widget.js`：首次访问生成 UUID 存 localStorage，每次 `/api/chat` 请求体带 `visitor_id` 与 `entry`。
- ID 生成用 `crypto.randomUUID()`，兼容旧浏览器用降级随机串。

### 建表

- 改 `selfhosted/db.py`：新增 `visitor_session`、`chat_log` 两张表，加入 `init_db()` 建表清单，幂等。
- 表结构按 spec.md「数据模型」章。

### 会话与对话落库

- 新增 `selfhosted/visitlog.py`：封装
  - `ensure_session(visitor_id, entry)`：查最近会话，间隔超 30 分钟则新建，否则复用并更新 last_active_at、request_count。
  - `log_chat(session_id, visitor_id, question, hit, hit_source, total_ms, tool_calls)`：写 chat_log。
  - `dashboard_stats()`：聚合四看板数据，返回 spec 中 dashboard 对象。
- 改 `selfhosted/services/chat_core.py`：在 `finish` 阶段调用 visitlog 落库，取现有 `total_ms`、`kb_log`、`kb_source`、`calls_log`。落库用 try/except 包裹，失败不影响应答。
- 会话入参从请求体取 `visitor_id`、`entry`，缺失用占位值。

## 接口层

- 改 `selfhosted/services/admin_service.py`：`build_status()` 新增 `dashboard` 字段，调用 `visitlog.dashboard_stats()`。
- 聚合失败时 `dashboard` 各卡片返回 `—`，不抛错。
- 同步改 `selfhosted/server.py` 的 `build_status()`（若仍作为兼容入口保留）。

## 呈现层

- 改 `selfhosted/public/admin/views/01-overview.html`：四看板结构，每块含对应卡片。
- 改 `selfhosted/public/admin/views/01-overview.css`：一屏四块布局，每块内卡片网格；沿用 018 灰阶规范，状态色仅在目标值达标与否处使用。
- 改 `selfhosted/public/admin/views/01-overview.js`：`renderOverview` 读取 `dashboard` 渲染四块；删除原四个 KPI 与检查清单、工具分布的 DOM 及渲染赋值（含 setRing、renderSystem 等旧标识符清零）。
- 命中率、应答耗时卡片同时显示数值与目标值（90% / 1 分钟），并按达标与否切换绿 / 红填充色。
- 服务状态、工具配置、配置就绪三卡保留 `data-goto` 跳转（overview / tools / service）。
- 活跃趋势用内联 SVG 折线图绘制，7 个数据点带圆点标记，无第三方库。

## 版本与文档

- 改 `selfhosted/baseline.py`：`workspace.version` 为 `1.0.1.7`。
- 改 `docs/版本基线.md`：工作台版本行为 `WORK1.0.1.7`。
- 改 `docs/design.md`：后台布局章节补四看板一屏规范。
- 归档规格目录 `specs/025-工作台一屏看板/`。

## 自检与验收

- 新增 `selfhosted/check_dashboard.py`：结构断言（表字段、接口字段、前端 id、版本两处一致、标签配对、降级返回），本地全过。
- 新增 `selfhosted/eval_dashboard.py`：用样本数据验证会话切分（30 分钟边界）、命中率与耗时公式、覆盖率公式。
- 关键断言：
  - 会话切分：间隔 35 分钟生成两个会话，20 分钟归为同一会话。
  - 命中率：`命中提问数 ÷ 总提问数 × 100%`，与 chat_log 一致。
  - 应答耗时：`耗时总和 ÷ 应答轮次`，与 chat_log 一致。
  - 降级：数据源异常时卡片显示 `—`，页面其余功能正常。

## 改动文件清单

| 文件 | 改动 |
|---|---|
| `selfhosted/public/widget.js` | 访客 ID 生成与上报 |
| `selfhosted/db.py` | 新增两张表 |
| `selfhosted/visitlog.py` | 新增：会话、落库、聚合 |
| `selfhosted/services/chat_core.py` | finish 阶段落库 |
| `selfhosted/services/admin_service.py` | build_status 扩展 dashboard |
| `selfhosted/server.py` | build_status 同步（兼容入口） |
| `selfhosted/public/admin/views/01-overview.html` | 四看板结构 |
| `selfhosted/public/admin/views/01-overview.css` | 一屏四块布局 |
| `selfhosted/public/admin/views/01-overview.js` | 四看板渲染 |
| `selfhosted/baseline.py` | 版本推进 |
| `docs/版本基线.md` | 版本推进 |
| `docs/design.md` | 布局规范 |
| `selfhosted/check_dashboard.py` | 新增自检 |
| `selfhosted/eval_dashboard.py` | 新增评测 |
