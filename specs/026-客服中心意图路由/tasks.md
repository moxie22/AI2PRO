# 026 客服中心意图路由与对话管理 任务清单

## T1 数据层

- [ ] T1.1 db.py 新增 `chat_trace` 表，字段按规格数据模型，加索引
- [ ] T1.2 db.py `chat_log` DDL 增加 `scene`、`intent`，`init_db()` 对旧表幂等补列
- [ ] T1.3 common.py 与 server.py 两处 `DEFAULT_CONFIG` 扩展七个顶层对象，内置意图去掉订单
- [ ] T1.4 load_config() 对新字段补默认值，旧配置自动升级

## T2 后端链路

- [ ] T2.1 新增 `services/intent_router.py`：preprocess / recognize / route / clarify_options
- [ ] T2.2 chat_core.py 请求体接 `input_source`、`selected_option`
- [ ] T2.3 chat_core.py 四步链路：预处理 → 识别 → 路由 → 场景执行
- [ ] T2.4 闲聊场景用 `scenes.chitchat` 参数，不检索、不传工具
- [ ] T2.5 业务查询场景复用 RAG 与工具，使用 `scenes.query` 参数
- [ ] T2.6 澄清场景输出选项，不输出业务卡片
- [ ] T2.7 finish() 落 `chat_log` 的 scene/intent，另落 `chat_trace`，失败静默
- [ ] T2.8 `/api/chat` 响应新增 `route` 对象，原字段不变

## T3 链路记录与接口

- [ ] T3.1 visitlog.py 新增 `log_trace` 与留存清理（10,000 条 / 90 天，先清理后写入）
- [ ] T3.2 visitlog.py 新增 `list_conversations`、`conversation_detail`，不要求口令
- [ ] T3.3 dashboard_stats 命中率分母收窄为 `product_query`、`knowledge_query`
- [ ] T3.4 common.py API_ROUTES 增加两个对话管理路径 → admin 服务
- [ ] T3.5 admin_service.py 增加两个 GET 接口，配置保存扩展新字段与范围校验
- [ ] T3.6 server.py 回滚入口同步上述接口与配置保存
- [ ] T3.7 chat_service.py 确认委托 chat_core，无重复实现

## T4 前端配置画布

- [ ] T4.1 ServiceView.vue 改为控件化配置画布，复用 useDragResize('service-config')
- [ ] T4.2 六个配置控件：基础参数、场景参数、预处理器、实体识别器、意图分类器、NER
- [ ] T4.3 编辑入口隐藏，编辑态才显示边框/把手，PX 吸附与 12px 间距
- [ ] T4.4 控件内部 ResizeObserver 自适应，配置值与布局分离
- [ ] T4.5 AdminView.vue 保存配置时带上六个新顶层对象

## T5 对话管理页

- [ ] T5.1 新增 ConversationView.vue：筛选、列表、分页、六节点详情
- [ ] T5.2 store.js 注册 conversations 视图与模块映射，AdminView 加导航
- [ ] T5.3 api.js 增加两个对话管理接口，不传口令

## T6 语音与选项卡

- [ ] T6.1 widget.js 麦克风按钮 + Web Speech API 转写回填，不支持时禁用
- [ ] T6.2 widget.js 渲染选项卡，点击以 value 发送并带 selected_option
- [ ] T6.3 ChatView.vue 同步语音输入、选项卡、visitor_id/entry/input_source

## T7 版本与自检

- [ ] T7.1 baseline.py 与 docs/版本基线.md 客服中心 CHAT1.0.0.8，check_separation 断言同步
- [ ] T7.2 新增 check_conversation.py 结构自检，全过
- [ ] T7.3 新增 eval_conversation.py 规则与口径评测，全过
- [ ] T7.4 既有四个自检全过，npm run build 通过
- [ ] T7.5 本地起服务验证四步链路、配置画布、对话管理、语音降级

## 任务依赖

T1 → T2 → T3 → T4/T5/T6（可并行）→ T7。
