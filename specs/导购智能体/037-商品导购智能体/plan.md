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
  - 响应：`{ ok: true, type: "recommend|clarify|compare|no_match|info", reply: string, products: [...], context_ids: string[], model_used: boolean, source: "商品中心商品库" }`
  - `products` 只返回最终推荐或对比的 3～5 款商品（按匹配度排名），每款包含 `rank`、`id`、`name`、`brand`、`category`、`title`、`imageUrl`、`attrs`、`reason`、`suitable`、`note`；不返回检索候选池。
  - 推荐轮回复只给简短引导语，前端用按匹配度排名的图文卡片承载品牌、名称、类目、关键属性、理由和适用场景，避免完整文字和卡片重复；点击卡片打开详情抽屉查看全部属性与注意事项，并通过卡片式选项继续追问（适合场景 / 优缺点 / 同类替代 / 选择另一款卡片对比），不向输入框回填长句。
- 模型按 JSON 协议返回类型、推荐商品 ID 与理由，后端按真实商品数据重排并封装商品卡片字段，避免模型直出内部字段；无图片时卡片显示“暂无图片”，不编造图片。
- 导购模型切换为 DeepSeek `deepseek-reasoner`，保留其 `reasoning_content` 作为深度思考过程；后端脱敏并截断后随响应返回 `thinking` 与 `thinking_ms`，前端在回复上方以默认折叠的“已深度思考（用时 X 秒）”展示，等待期间提示“正在深度思考并筛选商品…”。
  - 只读商品库，不修改商品、治理、本体或导入数据。
- 智能体默认配置增加 `agents.product_guide`，`entries` 增加 `product_guide` 开关与 `pos.product_guide` 坐标。
- `/api/agent/defaults?agent=product_guide`、`/api/agent/preview` 的 `agent=product_guide` 支持导购智能体。

## 数据变更

- 运行配置 `config.json` 自动合并新增的 `agents.product_guide` 默认项，旧配置无需手工迁移。
- 商品库、商品治理、本体、导入、商品对外只读 API 数据表均不变。
- 导购会话写入现有 `visitor_session`、`chat_log`、`chat_trace`，使用 `scene=product_guide`、`intent=product_guide`，不改表结构。

## 实现要点

- 检索先由代码完成：读取商品中心 `_load_doc()`、`_normalize()` 与 `_image_url()`，将品牌、类目/品类路径、标准标题（未治理回退原标题）、属性名/属性值、商品名称拼成检索文本；按品牌、类目、属性值、型号/规格关键词加权评分并设定最低匹配阈值，过滤弱相关候选，按得分从高到低排序。
- 明确支持“随便推荐/不限/都行”时跳过追问并取商品库通用候选；有明确条件但无命中时返回空候选，由模型如实说明未找到并建议放宽条件，不硬推。
- 支持 `context_ids` 保留上一轮推荐商品，用于“第二款和第三款有什么区别”等追问对比；用户先表达品类需求（如“我想买手机”）再回复“不限/都行/预算不限”时，把上一轮具体需求带入本轮检索，避免丢失品类条件返回全库无关商品。
- 面向用户的话术不出现“候选池、候选商品、本轮商品库、商品ID、匹配度排名”等内部词；界面不保留底部技术说明小字。
- 大模型只接收代码筛出的候选列表（最多 10 件），输出 JSON 协议；后端校验商品 ID 必须来自候选池，按候选匹配排名排序并只保留 3～5 款，渲染固定导购输出格式；图片取商品库真实图片链接。
- 模型不可用或未按 JSON 返回时，使用基于真实候选的确定性格式兜底，并标记 `model_used` 状态，不编造数据。
- 后台预览与运行共用同一份 `product_guide_prompt.build_system_prompt()`，保证预览和真实对话同源。
- 悬浮入口复用现有 `widget.js` 的位置保存、拖拽、启停控制机制；导购面板脚本按需加载，样式前缀 `pg-` 避免与客服/围棋/视频/股票冲突。

## 回退办法

- 将 `agents.product_guide.enabled` 置为 `false` 即可隐藏入口并拒绝运行；后台管理页仍保留配置。
- 代码回退：回退本次提交并重启 `selfhosted-product-1`、`selfhosted-admin-1`、`selfhosted-chat-1`、`selfhosted-gateway-1` 即可；导购仅新增只读查询与日志记录，不涉及商品数据迁移，无需回滚数据。