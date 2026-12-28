# 任务清单：037 商品导购智能体

- [x] 新增 `product_guide_prompt.py`，定义默认配置、主提示词、校验、系统提示词组装与预览。
- [x] 新增 `product_guide_service.py`，实现只读商品检索、标准信息优先、上下文候选、DeepSeek 调用、兜底与会话日志。
- [x] `product_service.py` 接入 `POST /api/products/guide/chat`。
- [x] `common.py`、`admin_service.py`、`chat_service.py` 接入 `product_guide` 默认配置、校验、启停与预览。
- [x] `gateway.py` 放行导购公开接口并配置限流。
- [x] `AgentView.vue` 增加商品导购智能体配置与预览。
- [x] `widget.js` 增加第 5 个悬浮入口；新增 `product_guide.js` 对话浮层。
- [x] 本地后端单测、前端构建、线上部署与验证。
- [ ] Git 提交并推送远端。