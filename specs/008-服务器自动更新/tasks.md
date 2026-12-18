# 008 服务器自动更新 任务清单

- [x] 1. 规格三件套写齐（spec/plan/tasks）。
- [x] 2. 编写 selfhosted/auto_update.ps1：fetch 比对、无差异退出、有差异 pull+调 update.ps1、日志。
- [x] 3. 编写一次性安装命令（拉仓库 + 注册 cs-autoupdate 计划任务）。
- [x] 4. 推 GitHub 账本（commit 9b5316b）。
- [x] 5. 用户在远程桌面执行一次安装命令（State Ready，LastTaskResult 0，NextRunTime +5min，重复触发器生效）。
- [x] 6. 验证：010 后台改动为天然探针，线上从旧版自动同步到 010（22:57 抓到），四模块/7页/占位齐全，hero.mp4 与静音按钮未被覆盖，服务 9/9 工具、本体 3292。
- [x] 7. 修复 auto_update.ps1：由 git SHA 早退改为文件内容幂等比对，规避「仓库已 pull 到最新但服务目录仍是旧文件」时 NO CHANGE 跳过同步，账本 ccbaf327。
