# 技术方案：043 写作记录与AI改写

编号：043
对应规格：`spec.md`

## 改动范围

- 后端：`paper_service.py` 增加章节、术语、版本、写作时间线、AI 改写接口；`paper_writer_prompt.py` 增加写作改写系统约束
- 前端：`frontend/public/paper_writer.js` 的「写作记录」阶段实现章节大纲、正文编辑、AI 改写面板、对比应用、版本与写作时间线、术语表
- 复用 042 的项目空间、附件、版本、导出能力

## 核心流程

1. 章节 CRUD 与排序：`/api/paper/chapters`；保存章节正文更新字数、状态并写写作日志与版本。
2. 术语表：`/api/paper/terms`；改写时作为锁定项。
3. AI 改写：`POST /api/paper/ai/rewrite`，参数：`project_id/chapter_id/text/action/strength/tone/target_words/discipline/custom_requirement/lock_terms`。
   - 读取项目上下文：题目、专业、导师、任务书/开题/指导记录（截断）、当前章节上下文、术语表。
   - 按动作构造中文提示词：学术润色 / 降重式改写 / 精简压缩 / 扩写论证 / 逻辑重组 / 中英互译与英文润色。
   - 调用 `deepseek-reasoner`（沿用 `DEEPSEEK_KEY`），解析 `content` 与 `reasoning_content`，脱敏后返回 `result/thinking/thinking_ms/model_name`。
   - 超长文本（>2500 字）按段落分段处理，返回 `segments` 与合并结果；失败返回明确错误且不覆盖原文。
   - 服务端校验锁定术语、数字、引用标记（`[1]` / `(Author, 2024)` 等）是否保留，返回 `checks.warnings`。
4. 前端应用动作：替换选区 / 插入光标 / 另存版本 / 复制 / 放弃；应用时调用保存章节接口并记录 action。
5. 版本记录：查看、基础对比、恢复；恢复追加新版本并写写作日志。

## 约束

- 不自动覆盖正文，必须用户确认应用。
- 模型只基于选中文本、章节与项目上下文改写，禁止编造文献/数据，不承诺查重或降 AI 率。
- 思考过程折叠展示并脱敏，不暴露系统提示词与内部字段。
- 改写失败/空结果保留原文；长文不静默截断。

## 任务拆分

- [x] 1. `paper_service.py` 实现章节 CRUD、术语 CRUD、写作日志接口
- [x] 2. 实现 `/api/paper/ai/rewrite`：上下文读取、提示词、模型调用、分段处理、锁定校验、思考脱敏
- [x] 3. `paper_writer.js` 实现写作阶段：章节大纲/进度、正文编辑、上传解析导入正文
- [x] 4. 实现 AI 改写面板：动作/强度/语气/目标字数/自定义要求、术语锁定、对比展示、应用/插入/另存/放弃
- [x] 5. 实现版本列表/对比/恢复、写作时间线、术语表管理
- [x] 6. 本地自测改写、锁定校验、版本恢复；构建部署并线上验证