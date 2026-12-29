# 任务拆分：042 论文项目空间与工作台

- [x] 1. 新增 `paper_writer_prompt.py`：默认配置、校验、系统提示词组装、后台预览
- [x] 2. 接入 `common.py` / `admin_service.py` / `chat_service.py`：默认配置、entries、智能体默认值/预览、配置校验
- [x] 3. 新增 `paper_service.py`：JSON 原子持久化（`data/paper_writer.json`）+ 附件目录存储
- [x] 4. 实现项目 CRUD、8 阶段文档读写、版本列表/恢复、附件上传解析/下载/删除、Word 导出
- [x] 5. 在 `common.py` / `chat_service.py` 挂载 `/api/paper/*` 路由并透传登录用户
- [x] 6. 新增 `frontend/public/paper_writer.js`：论文工作台（项目、阶段导航、编辑保存、附件、版本、导出）
- [x] 7. 修改 `widget.js`：AI 中枢新增第 6 个「论文助手」气泡、懒加载、entries 显隐和互斥关闭
- [x] 8. 修改 `AgentView.vue`：论文助手启用/提示词/参数/预览
- [x] 9. 本地接口自测 + 前端构建，修复问题
- [x] 10. 部署线上并验证入口、项目、保存、版本、导出