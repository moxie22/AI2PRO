# 008 服务器自动更新 方案

## 方案

在仓库里新增 `selfhosted/auto_update.ps1`，作为定时检测脚本：
1. `git -C C:\cs-bot-repo fetch`，比对本地 HEAD 与 `origin/main`。
2. 无差异：写一行日志后退出，不动服务。
3. 有差异：`git pull --ff-only` → 调 `C:\cs-bot\update.ps1`（复用现有同步+重启逻辑，不重写文件清单）→ 记录结果到 `C:\cs-bot\autoupdate.log`。

服务器注册计划任务 `cs-autoupdate`，SYSTEM 权限、每 5 分钟触发、隐藏窗口，调用上述脚本。

## 一次性安装

用户在远程桌面 cmd 里执行一条命令：拉取仓库 → 注册计划任务 → 立即验证。此后无需人工更新。

## 改动文件

- 新增 `selfhosted/auto_update.ps1`
- 更新脚本 `C:\cs-bot\update.ps1` 不需要改，复用即可
- 本规格三件套

## 风险与边界

- 更新重启有约 3 秒空窗，可接受。
- 更新脚本失败会记日志，不影响下次检测。
- 计划任务以 SYSTEM 运行，需确认有权限执行 git 与重启 cs-bot 任务。
