# 026 客服中心意图路由与对话管理 实施计划

## 实施顺序

按“数据 → 后端链路 → 接口 → 前端 → 自检”推进，每步可独立验证。所有实现以 `spec.md` 评审通过版本为准，不增加规格外功能。

1. 数据层：`chat_trace` 新表、`chat_log` 增加 `scene`/`intent` 列、配置默认值扩展
2. 后端链路：预处理器、意图识别、实体识别器、NER、路由、三场景执行
3. 接口层：`/api/chat` 响应扩展、对话管理只读接口、`/api/config` 保存扩展字段与范围校验
4. 前端：客服配置控件化画布、对话管理页、语音输入与选项卡
5. 版本推进、文档更新、自检归档

## 数据层

### 建表与迁移（`selfhosted/db.py`）

- `DDL` 新增 `chat_trace`，字段按 spec「数据模型」章：`session_id`、`visitor_id`、`turn_index`、`raw_input`、`normalized_input`、`input_source`、`intent`、`intent_confidence`、`entities_json`、`ner_json`、`route_scene`、`route_reason`、`scene_params_json`、`rag_hits_json`、`tool_calls_json`、`reply`、`options_json`、`selected_option`、`trace_json`、`total_ms`、`created_at`。
- `chat_log` 的 `CREATE TABLE` 增加 `scene`、`intent` 两列；`init_db()` 对已存在的旧表用 `ALTER TABLE ... ADD COLUMN` 幂等补列（重复列异常静默忽略）。
- 索引：`idx_trace_session`、`idx_trace_visitor`、`idx_trace_created`、`idx_log_scene_intent`。

### 配置默认值（`selfhosted/services/common.py`、`selfhosted/server.py` 两处）

- `DEFAULT_CONFIG` 新增：`scenes`、`preprocessor`、`entity_recognizer`、`intent_classifier`、`ner`、`voice`、`conversation_retention`。
- 内置意图仅：闲聊、商品查询、业务知识查询、澄清；不含订单查询。
- 默认闲聊 `temperature=2.0`；业务查询继承全局 `0.3`；澄清 `options_count=4`、`max_rounds=3`。
- 留存默认 `max_rows=10000`、`max_days=90`。
- `load_config()` 对缺失的新顶层对象补默认值，旧配置自动升级，不要求手工迁移。

## 后端链路

### 新增识别模块（`selfhosted/services/intent_router.py`）

纯函数、确定性规则，不额外调用模型、不引入新依赖：

- `preprocess(raw, cfg)`：按纠错词典、别名映射、全半角/空白归一化生成 `normalized_input` 与命中规则明细；原文始终保留。
- `recognize(normalized, cfg)`：意图分类（示例词/别名命中 + 优先级 + 置信度）、业务实体识别（词典/别名/正则）、通用命名实体识别（类型关键词 + 数字/时间正则），返回 `intent`、`confidence`、`entities`、`ner`、`matched`。
- `route(intent, confidence, entities, ner, cfg)`：低于阈值或关键实体缺失或显式 `clarify` → `clarify`；闲聊 → `chitchat`；商品/知识 → `query`；未知 → `clarify`。
- `clarify_options(intent, cfg)`：从配置候选答案或意图示例取 2–5 个选项，生成失败兜底 1 个“重新描述问题”。

### 对话编排（`selfhosted/services/chat_core.py`）

- 请求体新增 `input_source`（默认 `text`）、`selected_option`（可空）。
- 四步顺序固定：预处理 → 识别 → 路由 → 场景执行。
- 闲聊：使用 `scenes.chitchat` 参数覆盖 `call_model` 的温度/最大输出与场景提示词；不检索知识库、不传工具定义。
- 业务查询：复用现有 RAG 检索与工具调用；使用 `scenes.query` 参数。
- 澄清：使用 `scenes.clarify` 参数，调用模型生成一句澄清问题，附 `options`；不输出业务卡片。
- `finish()` 落 `chat_log` 时写入 `scene`/`intent`；另落一条 `chat_trace` 完整链路；失败静默不影响回复。
- 响应新增 `route` 对象：`{ scene, intent, confidence, entities, ner, reason, options, selected_option }`；原 `reply`/`tool_calls`/`kb_hits`/`trace`/`cards` 保持不变。

### 链路记录（`selfhosted/visitlog.py`）

- `log_trace(...)`：写 `chat_trace`；写入前按 `conversation_retention` 清理最旧记录（超过条数或超过天数任一条件）。
- `list_conversations(params)`：按时间、访客、会话、场景、意图、关键词筛选，分页返回列表；只查询、不要求口令。
- `conversation_detail(trace_id)`：返回单轮六节点详情；只查询、不要求口令。
- MySQL 不可用时返回明确的不可用标记，不返回空数据冒充正常。

## 接口层

- `selfhosted/services/common.py`：`API_ROUTES` 增加 `/api/conversations`、`/api/conversations/detail` → admin 服务。
- `selfhosted/services/admin_service.py`：增加两个 GET 接口；`POST /api/config` 保存全部新字段并对温度、token、阈值、选项数、最大轮数做范围校验；不要求对话管理口令。
- `selfhosted/server.py`（回滚入口）：同步配置默认值、两个 GET 接口、配置保存扩展；`_handle_chat` 委托 `chat_core.handle_chat` 保持单一链路实现。
- `selfhosted/services/chat_service.py`：确认 `/api/chat` 仍委托 `chat_core.handle_chat`，不重复实现。

## 指标口径

- `visitlog.dashboard_stats()` 命中率分母改为 `product_query`、`knowledge_query` 两类轮次（历史 `scene`/`intent` 为空的行按旧口径计入分母），分子为其中 `hit=1` 的轮次；目标 90% 不变。
- 服务量与应答耗时仍按全部 `chat_log` 轮次统计，不随分母收窄改变。

## 前端

### 客服配置控件化画布（`frontend/src/views/admin/ServiceView.vue`）

- 复用 `useDragResize('service-config')` 与 12px 间距、6px PX 吸附、编辑态参考线。
- 六个配置控件：基础参数、场景参数、预处理器、实体识别器、意图分类器、命名实体识别系统。
- 编辑入口隐藏：画布角标 hover 才出现，点击进入编辑态；编辑态才显示虚线边框、⠿ 把手、右下角缩放把手。
- 控件内部用 `ResizeObserver` 自适应：紧凑时字段纵向滚动，不裁切、不溢出。
- 配置值走 `store.cfg` 与“保存配置”；布局只存 localStorage，重置布局不影响配置值。

### 对话管理页（`frontend/src/views/admin/ConversationView.vue`）

- 路由 `/admin/conversations`，加入 `AdminView` 客服中心导航与 `VALID_VIEWS`/`VIEW_MODULE`。
- 筛选：时间范围、访客 ID、会话 ID、场景、意图、关键词；分页 10/20/50。
- 列表字段按 spec；点击行展开六节点链路详情，trace 折叠展示，不声称模型思维链。
- 不读取管理口令，直接请求接口。

### 语音输入与选项卡

- `selfhosted/public/widget.js` 与 `frontend/src/views/ChatView.vue`：输入框旁加麦克风按钮，Web Speech API `zh-CN`，转写回填输入框可编辑再发送；不支持/拒绝授权时禁用并提示。
- 两处均渲染 `route.options` 选项卡；点击以 `value` 作为新一轮用户输入发送，请求体带 `selected_option`。
- `ChatView.vue` 的请求体补 `visitor_id`、`entry`、`input_source`，与 widget 口径一致。

## 版本与文档

- `selfhosted/baseline.py`：客服中心版本 `1.0.0.7` → `1.0.0.8`。
- `docs/版本基线.md`：CHAT 版本同步；`check_separation.py` 基线断言同步。
- 规格目录补齐 `plan.md`、`tasks.md`、`评测结果.json`。

## 自检与验收

- 新增 `selfhosted/check_conversation.py`：结构断言（配置字段、新表字段、路由字段、前端组件、版本两处一致、Dockerfile COPY 完整、标签配对）。
- 新增 `selfhosted/eval_conversation.py`：用样本数据验证预处理归一化、意图阈值路由、澄清选项数、命中率分母收窄、留存清理顺序。
- 既有自检 `check_dashboard.py`/`check_file.py`/`check_separation.py`/`check_semantic.py` 全过；`npm run build` 通过。
- 本地起服务验证：四步链路落库、配置画布拖拽缩放、对话管理页筛选详情、语音按钮降级。

## 改动文件清单

| 文件 | 改动 |
|---|---|
| `selfhosted/db.py` | `chat_trace` 新表、`chat_log` 补列、幂等迁移 |
| `selfhosted/services/common.py` | 配置默认值、API 路由 |
| `selfhosted/services/intent_router.py` | 新增：预处理/识别/路由/选项 |
| `selfhosted/services/chat_core.py` | 四步链路、route 响应、链路落库 |
| `selfhosted/services/chat_service.py` | 确认委托，无重复实现 |
| `selfhosted/visitlog.py` | 链路落库、清理、对话管理查询、命中率分母 |
| `selfhosted/services/admin_service.py` | 对话管理接口、配置保存扩展与校验 |
| `selfhosted/server.py` | 回滚入口同步 |
| `selfhosted/public/widget.js` | 语音输入、选项卡、输入来源 |
| `frontend/src/views/admin/ServiceView.vue` | 控件化配置画布 |
| `frontend/src/views/admin/ConversationView.vue` | 新增：对话管理页 |
| `frontend/src/views/AdminView.vue` | 导航与组件映射 |
| `frontend/src/views/ChatView.vue` | 语音输入、选项卡、访客标识 |
| `frontend/src/store.js` | 视图注册 |
| `frontend/src/api.js` | 对话管理接口 |
| `selfhosted/baseline.py` / `docs/版本基线.md` | 版本推进 |
| `selfhosted/check_conversation.py` / `eval_conversation.py` | 新增自检与评测 |
