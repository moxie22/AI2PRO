# 008 服务器自动更新 任务清单

- [x] 1. 规格三件套写齐（spec/plan/tasks）。
- [x] 2. 编写 selfhosted/auto_update.ps1：fetch 比对、无差异退出、有差异 pull+调 update.ps1、日志。
- [x] 3. 编写一次性安装命令（拉仓库 + 注册 cs-autoupdate 计划任务）。
- [x] 4. 推 GitHub 账本（commit 9b5316b）。
- [ ] 5. 用户在远程桌面执行一次安装命令。
- [ ] 6. 验证：模拟一次 push，确认 5 分钟内自动同步，日志有记录。
