# 技术方案：商品中台

对应规格：specs/商品中台/总览/023-商品中台/spec.md

## 改动文件

| 文件 | 动作 | 改动范围 |
|---|---|---|
| `selfhosted/product_center.py` | 新增 | 商品存储、列表、详情、类目查询、Excel 模板与导入、类目推荐、属性提取、治理回填、编排工具查询入口 |
| `selfhosted/governance_center.py` | 新增 | 治理任务批次、类目专项、属性专项、属性合理性检测、商品标题治理与版本历史、运行态 tasks/reviews 存储 |
| `selfhosted/services/product_service.py` | 修改 | 重写商品服务路由：列表、详情、模板、类目、导入、治理预览/提取/回填，并挂载治理任务中心接口 |
| `selfhosted/tools.py` | 修改 | 新增编排工具 `query_products`，分类为商品中台 |
| `selfhosted/requirements.txt` | 修改 | 增加 `openpyxl>=3.1,<4` |
| `frontend/src/api.js` | 修改 | 增加商品导入、模板、类目、治理预览提取回填的接口封装 |
| `frontend/src/router.js` | 修改 | 增加商品详情路由 `/admin/products/:id` |
| `frontend/src/views/AdminView.vue` | 修改 | 详情路由下保持商品中心模块选中 |
| `frontend/src/views/admin/ProductsView.vue` | 修改 | 重写商品库列表页与商品详情页 |
| `frontend/src/views/admin/GovernanceView.vue` | 修改 | 改为统一治理工作台：顶部治理概览、一键治理/新建任务、四项专项治理入口卡片与右侧抽屉，内嵌治理批次与单品治理，不再拆分子页签；承载共享样式 |
| `frontend/src/components/GovManualPanel.vue` | 新增 | 原单品治理列表 + 治理工作台迁移为独立面板 |
| `frontend/src/components/GovTasksPanel.vue` | 新增 | 治理任务批次列表、新建批次弹窗、抽样验收弹窗、结果详情与回退/终止 |
| `frontend/src/components/GovCategoryPanel.vue` | 新增 | 类目专项治理统计、人审簿、采纳/驳回/改判/自动采纳/批量提交 |
| `frontend/src/components/GovAttrsPanel.vue` | 新增 | 属性专项治理筛选、补录/修正弹窗、批量采纳、重跑 AI 补缺、CSV 导出 |
| `frontend/src/components/GovAnomalyPanel.vue` | 新增 | 属性合理性检测统计、异常列表、采纳/修正/标记误报、导出清单 |
| `frontend/src/components/GovTitlesPanel.vue` | 新增 | 商品标题治理统计、三列对照、编辑候选、版本历史、采纳/回退 |
| `.gitignore` | 修改 | 忽略运行态商品数据 `products.json` 及治理运行态文件 |

## 接口变更

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/products` | 商品列表，参数 `page`、`size`、`q`、`bound`、`status`；返回行包含 `categoryCode`、`categoryName`、`categoryPath`、`attrCount`、`missingRequired`、`govStatus` |
| GET | `/api/products/detail?id=` | 商品详情，返回 `found`、`item`、`ontology`、`missingRequired` |
| GET | `/api/products/template` | 下载标准 Excel 导入模板（xlsx） |
| GET | `/api/products/categories?q=&limit=` | 本体类目检索，供治理选择器使用 |
| GET | `/api/products/governance/stats?q=` | 商品治理概览，按当前关键词范围返回全部、待挂类目、待补属性、已治理数量 |
| POST | `/api/products/import` | Excel 导入，请求体 `{filename, content}`，`content` 为 xlsx 的 base64；需 `X-Admin-Token` |
| POST | `/api/products/governance/preview` | 治理预览，请求体 `{ids, use_llm}`，返回类目候选与属性提取结果 |
| POST | `/api/products/governance/extract` | 指定本体类目重新提取属性，请求体 `{id, categoryCode, use_llm}` |
| POST | `/api/products/governance/apply` | 确认回填，请求体 `{items:[{id, categoryCode, attrs}]}`；需 `X-Admin-Token` |
| GET | `/api/products/governance/tasks?status=&q=&page=&size=` | 治理批次列表与状态统计 |
| GET | `/api/products/governance/tasks/detail?id=` | 批次详情（结果候选、样本、快照数量、日志） |
| POST | `/api/products/governance/tasks/create` | 新建治理批次；需口令 |
| POST | `/api/products/governance/tasks/run` | 开始执行批次，生成类目/属性/标题候选与验收样本；需口令 |
| POST | `/api/products/governance/tasks/judge` | 样本人工判定（合格/不合格/说明）；需口令 |
| POST | `/api/products/governance/tasks/accept` | 验收通过并落库（合格率≥95%且无未判定）；需口令 |
| POST | `/api/products/governance/tasks/rollback` | 整批回退并恢复快照；需口令 |
| POST | `/api/products/governance/tasks/terminate` | 终止待执行/待验收批次；需口令 |
| GET | `/api/products/governance/category?bucket=&review=&q=&page=&size=` | 类目专项治理人审簿与统计 |
| POST | `/api/products/governance/category/review` | 采纳建议/驳回/改判/撤销；需口令 |
| POST | `/api/products/governance/category/auto_accept` | 自动采纳高置信度候选为待提交；需口令 |
| POST | `/api/products/governance/category/commit` | 批量提交已采纳/改判类目落库；需口令 |
| GET | `/api/products/governance/attrs?route=&source=&q=&page=&size=` | 属性专项治理明细与统计 |
| POST | `/api/products/governance/attrs/fill` | 人工补录/修正属性值（来源记人工）；需口令 |
| POST | `/api/products/governance/attrs/rerun_ai` | 缺失属性重跑 DeepSeek 兜底；需口令 |
| GET | `/api/products/governance/anomalies?type=&severity=&status=&q=&page=&size=` | 属性合理性检测异常列表与统计 |
| POST | `/api/products/governance/anomalies/action` | 采纳建议/填写修正值/标记误报；需口令 |
| GET | `/api/products/governance/titles?status=&q=&page=&size=` | 商品标题治理列表与统计 |
| POST | `/api/products/governance/titles/generate` | 批量生成标题候选（不生效，不需口令） |
| POST | `/api/products/governance/titles/adopt` | 采纳/编辑候选并生效（保留原始标题与历史）；需口令 |
| POST | `/api/products/governance/titles/rollback` | 回退上一版标题；需口令 |

## 数据变更

- 运行态数据文件为 `selfhosted/data/products.json`，文件不存在时读取 `selfhosted/data/products.example.json`，首次写操作时把当前数据整份写入 `products.json`。
- 商品记录沿用原有字段 `id`、`name`、`brand`、`category`、`title`、`image`、`attrs`，新增可选字段 `categoryCode`、`categoryName`、`categoryPath`、`updatedAt`，以及标题治理字段 `stdTitle`、`titleStatus`、`titleVersion`、`titleHistory`、`titleUpdatedAt`；属性项增加 `source` 标记来源。
- 治理运行态新增 `selfhosted/data/governance_tasks.json`（批次、结果、样本、快照、日志）与 `governance_reviews.json`（类目审核、异常处理留痕），均被 git 忽略。
- 旧 `products.py` 与 `server.py` 保持不动，不改 MySQL 表结构，不迁移旧数据。

## 实现要点

- 存储层每次请求按文件读取，写入时整份回写；示例数据可直接兼容。
- Excel 导入按表头别名识别列，首张工作表，空行跳过，文件内重复编码计入失败，属性单元格按 `属性名:属性值;属性名:属性值` 解析；单次上限 5000 行。
- 类目推荐按本体品类名称、同义词、术语在商品名称/原类目/标题中的命中加权，再叠加分词重叠度，返回前 3 个候选及置信度。
- 属性提取规则顺序：已有属性按标准名对齐、已有属性名包含对齐、枚举值最长匹配（多值类型拼接）、示例命中、带单位数值正则、属性名后就近取值；模型兜底只补规则未提取出的缺失属性，校验枚举合法性，失败时降级为规则结果。
- 治理回填按属性名合并，已有属性原位替换，新属性追加，空值不写入；类目编码必须在当前本体数据中存在。
- 治理任务执行同步生成候选：类目按置信度分自动采纳（≥85%）/待确认；属性只对已挂类目或本批次自动采纳类目的商品提取；标题按品牌+名称+属性拼装并自检；样本从产生候选的商品按抽样比例抽取（上限 50），初判合格；验收落库仅应用自动采纳类目、属性候选与自检通过标题，并保存受影响商品快照用于整批回退。
- 类目专项治理解耦复核与落库：审核判定先记 `governance_reviews.json`，批量提交后才调用 `governance_apply` 挂类目；改判目标必须存在于本体标准库。
- 属性合理性检测规则：负数值范围、可度量属性纯数字缺单位、模糊描述（约/左右/上下须搭配数字，避免「预约」误报）、超长描述、极端数值、高置信度类目错配；处理动作写入留痕并保留处理时快照，已修正项仍可在列表与统计中追溯。
- 商品标题原始字段 `title` 永不覆盖，标准标题写入 `stdTitle` 并维护版本历史；编辑候选时自检营销词与属性表外英文/数字词。
- 写操作统一校验 `X-Admin-Token` 与 `ADMIN_TOKEN` 一致；导入与治理接口经网关 `/api/products` 前缀转发到商品服务。
- 编排工具直接调用核心模块查询函数，返回精简字段，不包含 base64 图片，避免占用模型上下文。

## 版本推进

- 首版：商品中心 `ITEM1.0.0.5` → `ITEM1.0.0.6`；编排中心 `FLOW1.0.0.4` → `FLOW1.0.0.5`（新增工具 `query_products`）；前端 `FRONT1.0.0.1` → `FRONT1.0.0.2`
- 治理任务中心补齐：商品中心 `ITEM1.0.0.6` → `ITEM1.0.0.7`；前端 `FRONT1.0.0.2` → `FRONT1.0.0.3`；编排中心不变
- 同步更新 `docs/版本基线.md`、`selfhosted/baseline.py`、`selfhosted/check_separation.py` 的期望值

## 回退办法

- 代码回退：恢复 `product_service.py`、`tools.py`、`api.js`、`router.js`、`AdminView.vue`、`ProductsView.vue`、`GovernanceView.vue` 至上一提交，删除 `product_center.py`、`governance_center.py` 与五个治理面板组件。
- 数据回退：删除运行态 `selfhosted/data/products.json`、`governance_tasks.json`、`governance_reviews.json` 后自动回退到 `products.example.json` 的 1000 条示例数据。
- 服务恢复：重启后端五个服务（`python services\run_all.py`）即可加载旧代码。