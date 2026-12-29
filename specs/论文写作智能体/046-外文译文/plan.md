# 技术方案：046 外文译文 AI 助手

编号：046
对应规格：`spec.md`

## 改动范围

- 后端：`selfhosted/services/paper_service.py`
  - `_STAGE_AI_ACTIONS["translation"]` 接入 5 个动作：`translate_en_zh`、`translate_zh_en`、`translation_polish`、`translation_term_check`、`translation_from_attachment`
  - 新增 `_ai_translation` 独立处理翻译阶段：来源优先级、附件解析校验、语言/方向判断、分段翻译合并、结果校验与版本动作返回
  - 新增翻译辅助：`_normalize_translation_text`、`_translation_lang`、`_term_pairs`、`_target_term`、`_term_in_text`、`_translation_term_report`、`_extract_formula_tokens`、`_translation_result_checks`
  - 长段切分优化：新增 `_split_long_part`，`_split_segments` 超长单段优先在句子/词边界切分，避免英文单词被截断
  - 术语规则：读取项目术语表，按目标语言双向匹配 term→replacement；按词边界匹配英文大小写不敏感；术语缺失/未按指定译法/术语表为空时写入 `checks.warnings`
  - 保留规则：检查数字/百分比/年份、引用标记 `[1]` 与 `(Author, 2024)`、公式符号（`$...$`、LaTeX、等式、复杂度）、段落数量；丢失或合并给出警告
  - 术语统一检查：服务端确定性核对 + 大模型生成四部分报告；提示词禁止 Markdown 表格，`_normalize_stage_text` 清理偶发 Markdown 表格分隔行
  - 长文处理：单次上限 30000 字符，超出返回 413 并提示分段；分段失败返回 502 且不覆盖原文；返回 `segments` 与实际分段统计
  - 版本动作：翻译/附件译文返回 `translation_ai`，润色返回 `translation_polish`，术语检查返回 `translation_term_check`
- 前端：`frontend/public/paper_writer.js`、`frontend/public/widget.js`
  - 外文译文阶段右侧 AI 面板：5 个动作按钮、翻译风格、翻译方向（附件模式）、保留段落/引用/数字公式/术语锁定勾选
  - 本次原文/待处理译文输入框 + 「取左侧选中段落」按钮；未填原文时自动读取左侧选中范围
  - 附件来源下拉列出已解析/无法提取文本状态；无附件时提示上传
  - 结果区：思考折叠、来源上下文、译文校验提示、翻译设置与核对卡片（分段数/选项/术语命中/段落变化）、术语核对卡片、可编辑预览
  - 术语检查报告只读展示，仅支持复制/放弃；翻译与润色支持替换/追加/另存/复制/放弃
  - 应用时版本 action 使用服务端 `version_action`；`widget.js` 版本参数更新为 `20261229i`
- 文档：046 `spec.md`、`plan.md`、`tasks.md`

## 接口与参数

`POST /api/paper/ai/stage`，`stage="translation"`：

- `action`: `translate_en_zh | translate_zh_en | translation_polish | translation_term_check | translation_from_attachment`
- `text`: 本次输入/左侧选中段落（选填）
- `use_attachment_id`: 外文译文阶段附件 ID（选填；附件模式未指定时取第一个可解析附件）
- `instruction`: 补充要求（选填）
- `translation_style`: `academic | literal | concise`
- `preserve_format / preserve_citations / preserve_numbers / lock_terms`: 布尔，默认 true
- `direction`: `auto | en_zh | zh_en`（仅附件模式）

返回：`result / thinking / thinking_ms / model_name / context_notes / checks / word_before / word_after / segments / version_action`

`checks.translation`：方向、风格、分段数、段落前后数量、术语命中/未命中、数字/引用/公式缺失、选项快照。
`checks.term_check`：目标语言、术语总数、已按指定译法使用数量、未匹配列表。

## 实测记录（2026-12-29）

- 本地模拟测试 `test_046_local.py` 全部通过：英译中、中译英、润色、术语检查、附件译文、2 段长文合并、无术语表警告、选项关闭、空来源/无附件/未解析附件/超长 413/模型失败 502 等分支。
- 线上真实 `deepseek-reasoner` 验收 `verify_046_online.py` 全部通过：英译中约 1.6s、中译英约 1.5s、润色约 2.9s、术语检查约 5.3s、附件译文约 2.8s、4748 字符长文分 3 段约 17.3s；术语命中、数字/引用/公式、段落与版本持久化均正常，临时项目已清理。
- 页面验收（402×569 窄屏）：附件生成译文结果卡片与预览正常、替换正文保存生成 `translation_ai` 版本、左侧选中段落带入并仅翻译该段、术语检查报告只读展示及选项/方向/附件来源交互正常；临时项目已清理，用户原项目未改动。