# 008 服务器自动更新 方案

## 方案

在仓库里维护 `selfhosted/auto_update.ps1`，作为定时检测脚本：
1. `git rev-parse HEAD` 取本地 HEAD，`git ls-remote origin refs/heads/main` 取 GitHub 权威 SHA（不依赖本地 `origin/main` ref 是否被 fetch 更新）。
2. 无差异：写 `NO CHANGE` 后退出，不动服务。
3. 有差异：`git pull --ff-only` → 逐文件同步代码到 `C:\cs-bot`（py 全部 + public 下 html/js/css）→ 重启 `cs-bot` → 全程写 `C:\cs-bot\autoupdate.log`。

服务器注册计划任务 `cs-autoupdate`，SYSTEM 权限、每 5 分钟触发，调用上述脚本。

## 首次验证失败的根因与修复（2026-12-18）

- 现象：日志只有一条 `NO CHANGE`，推送探针后线上始终未同步。
- 根因：安装命令里 `New-ScheduledTaskTrigger -Once -At ... -RepetitionInterval 5min` 缺少 `-RepetitionDuration`，Windows 将其当作只触发一次的任务，手动触发那次之后再没运行。
- 修复：安装命令补 `-RepetitionDuration (New-TimeSpan -Days 3650)`；脚本改为自包含（不再依赖 `update.ps1`、不依赖 fetch 更新远端 ref），并把 CHECK / PULL / SYNC / SERVICE / ERROR 每步写进日志，下次异常可直接读日志定位。
- 同步白名单刻意避开 `hero.mp4`、`*.jpg`、`earth.gif`、`data\`、`start.bat`：大视频与运行态数据不进仓库，也不被覆盖。

## 一次性安装

用户在远程桌面 cmd 里执行一条命令：拉取最新脚本 → 注册计划任务（带重复持续时间）→ 立即验证。此后代码改动无需人工更新；视频等大文件仍需手动投放。

## 改动文件

- `selfhosted/auto_update.ps1`（自包含版）
- 本规格三件套

## 风险与边界

- 更新重启有约 3 秒空窗，可接受。
- 更新脚本失败会记日志，不影响下次检测。
- 计划任务以 SYSTEM 运行，需确认有权限执行 git 与重启 cs-bot 任务。
