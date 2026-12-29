# 技术方案：042 论文项目空间与工作台

编号：042
对应规格：`spec.md`

## 改动范围

- 新增后端：`selfhosted/services/paper_writer_prompt.py`、`selfhosted/services/paper_service.py`
- 修改后端：`common.py`（默认配置/入口/路由）、`admin_service.py`（配置校验）、`chat_service.py`（智能体默认值/预览/论文接口挂载）、`gateway.py`（如有限流需要）
- 修改前端：`frontend/public/widget.js`（第 6 个 AI 中枢入口）、新增 `frontend/public/paper_writer.js`（独立论文工作台）、`frontend/src/views/admin/AgentView.vue`
- 存储：`selfhosted/data/paper_writer.json`（JSON 原子写入，线程锁保护）；结构包含 `projects`（每项内嵌 `stages` / `chapters` / `attachments` / `versions` / `terms` / `writing_logs`），接口形态与多表设计一致；附件二进制落在 `selfhosted/data/paper_files/<project_id>/`，元数据存 JSON。

## 数据设计

- `paper_project`：id、user_name、title、major、advisor、start_date、end_date、description、deleted、created_at、updated_at
- `paper_stage`：project_id、stage_key、content、status、updated_at（唯一键 project_id + stage_key）
- `paper_chapter`：project_id、title、sort_order、target_words、content、status、updated_at
- `paper_attachment`：project_id、stage_key、filename、mime、size、rel_path、text_content、created_at
- `paper_version`：project_id、stage_key、chapter_id、version_no、content、source、action、note、created_at
- `paper_term`：project_id、term、replacement、note、created_at
- `paper_writing_log`：project_id、chapter_id、chapter_title、action、delta_words、word_count、note、created_at

当前实现采用单文件 JSON 持久化（首次调用自动创建），不依赖 MySQL，避免与商品中台表结构耦合；对外接口形态保持一致。

## 接口设计（经网关 `/api/paper/*`，登录态校验，按 X-Auth-User 隔离）

- `GET /api/paper/projects` 项目列表；`POST /api/paper/projects` 新建；`PUT /api/paper/projects` 更新；`DELETE /api/paper/projects?id=` 软删除
- `GET /api/paper/stage?project_id=&stage=` 读取阶段文档；`POST /api/paper/stage` 保存阶段文档（自动生成版本）
- `GET /api/paper/versions?project_id=&stage=&chapter_id=`；`POST /api/paper/versions/restore`
- `GET /api/paper/attachments?project_id=&stage=`；`POST /api/paper/attachments`（base64 上传并解析正文）；`DELETE /api/paper/attachments?id=`；`GET /api/paper/attachments/download?id=`（鉴权下载）
- `POST /api/paper/export` 导出当前阶段/章节为 .docx（python-docx，缺失时返回明确错误）
- 043 使用：`GET/POST/PUT/DELETE /api/paper/chapters`、`/api/paper/terms`、`/api/paper/writing-log`、`/api/paper/ai/rewrite`

## 智能体接入

- `agents.paper_writer`：id/name/desc/enabled/main_prompt/temperature/max_tokens，默认启用，沿用 `/api/config` 保存与 `/api/agent/defaults`、`/api/agent/preview`。
- `entries.paper_writer` 由启用状态归一控制；`widget.js` 增加第 6 个气泡「论文助手」，懒加载 `paper_writer.js`。
- 后台 `AgentView.vue` 增加论文助手配置表单与预览。

## 风险与回退

- 不修改商品中心数据表和接口；论文接口独立 `/api/paper/*`。
- 文档/附件体积限制：正文保存限制 500KB；附件单文件 10MB，仅 Word/PDF/TXT。
- 部署后先验证 `/api/paper/projects` 登录后可访问，再验证 AI 中枢第 6 入口和后台智能体列表。
- 回退：从 `widget.js` 隐藏论文入口并停用 `agents.paper_writer` 即可；新表不影响旧业务。