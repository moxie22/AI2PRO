# 任务清单：037 商品导购智能体

- [x] 新增 `product_guide_prompt.py`，定义默认配置、主提示词、校验、系统提示词组装与预览。
- [x] 新增 `product_guide_service.py`，实现只读商品检索、标准信息优先、上下文候选、DeepSeek 调用、兜底与会话日志。
- [x] `product_service.py` 接入 `POST /api/products/guide/chat`。
- [x] `common.py`、`admin_service.py`、`chat_service.py` 接入 `product_guide` 默认配置、校验、启停与预览。
- [x] `gateway.py` 放行导购公开接口并配置限流。
- [x] `AgentView.vue` 增加商品导购智能体配置与预览。
- [x] `widget.js` 增加第 5 个悬浮入口；新增 `product_guide.js` 对话浮层。
- [x] 本地后端单测、前端构建、线上部署与验证。
- [x] 修正导购输出：模型 JSON 协议 + 后端按规格模板渲染格式；推荐结果带商品图片、按匹配度排名仅展示 3～5 款，不暴露候选池；优化检索阈值与候选过滤。
- [x] 修正“我想买手机→不限”上下文继承上一轮品类条件，清理内部筛选话术与面板底部技术注释。
- [x] 推荐结果改为简短引导语 + 排名图文卡片，点击卡片打开商品详情抽屉，并以卡片式追问选项继续了解或选择另一款对比。
- [x] 导购模型切换为 DeepSeek `deepseek-reasoner`，后端采集并脱敏思考过程，前端以折叠的“已深度思考（用时 X 秒）”展示。
- [x] Git 提交并推送远端。