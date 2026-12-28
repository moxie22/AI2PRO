# 技术方案：037 商品导购智能体

对应规格：specs/导购智能体/037-商品导购智能体/spec.md

## 改动文件

| 文件 | 动作 | 改动范围 |
|---|---|---|
| `selfhosted/services/product_guide_prompt.py` | 新增 | 导购智能体默认配置、主提示词、校验、系统提示词组装与后台预览 |
| `selfhosted/services/product_guide_service.py` | 新增 | 商品库只读检索、候选拼装、DeepSeek 对话调用、无匹配与失败兜底、会话记录 |
| `selfhosted/services/product_service.py` | 修改 | 增加 `POST /api/products/guide/chat`，只读商品库与本体数据 |
| `selfhosted/services/common.py` | 修改 | `DEFAULT_CONFIG.agents` 增加 `product_guide`，`merge_defaults` 补齐默认配置与入口 |
| `selfhosted/services/admin_service.py` | 修改 | 增加导购智能体配置校验、悬浮入口坐标与启用状态同步 |
| `selfhosted/services/chat_service.py` | 修改 | `/api/agent/defaults`、`/api/agent/preview` 支持 `product_guide` |
| `selfhosted/services/gateway.py` | 修改 | 导购公开接口放行与限流 |
| `frontend/src/views/admin/AgentView.vue` | 修改 | 智能体管理列表与配置卡增加第 5 个智能体，支持启停、提示词、参数和预览 |
| `frontend/public/widget.js` | 修改 | 首页增加商品导购悬浮入口，联动启停与其他智能体面板关闭 |
| `frontend/public/product_guide.js` | 新增 | 商品导购原生单文件对话浮层：多轮对话、推荐文字展示、示例问题、加载与错误提示 |
| `specs/导购智能体/037-商品导购智能体/plan.md` | 新增 | 本技术方案 |
| `specs/导购智能体/037-商品导购智能体/tasks.md` | 新增 | 实施任务拆分 |

## 接口变更

- 新增 `POST /api/products/guide/chat`
  - 请求：`{ message: string, history?: [{role:"user"|"assistant", content:string}], context_ids?: string[], visitor_id?: string }`
  - 响应：`{ ok: true, reply: string, products: [...], context_ids: string[], model_used: boolean, source: "商品中心商品库" }`
  - 只读商品库，不修改商品、治理、本体或导入数据。
- 智能体默认配置增加 `agents.product_guide`，`entries` 增加 `product_guide` 开关与 `pos.product_guide` 坐标。
- `/api/agent/defaults?agent=product_guide`、`/api/agent/preview` 的 `agent=product_guide` 支持导购智能体。

## 数据变更

- 运行配置 `config.json` 自动合并新增的 `agents.product_guide` 默认项，旧配置无需手工迁移。
- 商品库、商品治理、本体、导入、商品对外只读 API 数据表均不变。
- 导购会话写入现有 `visitor_session`、`chat_log`、`chat_trace`，使用 `scene=product_guide`、`intent=product_guide`，不改表结构。

## 实现要点

- 检索先由代码完成：读取商品中心 `_load_doc()` 与 `_normalize()`，将品牌、类目/品类路径、标准标题（未治理回退原标题）、属性名/属性值、商品名称拼成检索文本，按品牌、类目、属性、关键词命中的加权评分排序；已治理商品优先使用标准信息展示。
- 明确支持“随便推荐/不限/都行”时跳过追问并取有货商品；有明确条件但无命中时返回空候选，由模型如实说明未找到并建议放宽条件，不硬推。
- 支持 `context_ids` 保留上一轮候选商品，用于“第二款和第三款有什么区别”等追问对比。
- 大模型只接收代码筛出的候选列表（最多 8 件），系统提示词明确禁止引用候选外商品、禁止编造价格/库存/销量/评价；模型密钥复用 `DEEPSEEK_KEY`、`deepseek-chat`。
- 模型不可用时返回基于真实候选的兜底说明，并标记 `model_used=false`，不编造数据。
- 后台预览与运行共用同一份 `product_guide_prompt.build_system_prompt()`，保证预览和真实对话同源。
- 悬浮入口复用现有 `widget.js` 的位置保存、拖拽、启停控制机制；导购面板脚本按需加载，样式前缀 `pg-` 避免与客服/围棋/视频/股票冲突。

## 回退办法

- 将 `agents.product_guide.enabled` 置为 `false` 即可隐藏入口并拒绝运行；后台管理页仍保留配置。
- 代码回退：回退本次提交并重启 `selfhosted-product-1`、`selfhosted-admin-1`、`selfhosted-chat-1`、`selfhosted-gateway-1` 即可；导购仅新增只读查询与日志记录，不涉及商品数据迁移，无需回滚数据。