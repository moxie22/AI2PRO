# 022 任务

## 规格
- [x] spec.md 编写并自审（对外路径零改动、范围清晰、验收可判定）
- [x] plan.md 技术方案
- [x] tasks.md 步骤拆分

## 阶段一 前端工程
- [x] 建 `frontend/` 骨架：package.json、vite.config.js、index.html、src/main.js、src/router.js
- [x] 迁移 `ui.css` 到 `src/styles/ui.css`（逐字节一致）
- [x] 实现 HomeView 首页（视频 + 静音按钮）
- [x] 实现 ChatView 对话页（消息、观测链路、发送）
- [x] 实现 AdminView 外壳（侧边栏、顶栏、版本、口令、7 视图路由）
- [x] 迁移 7 个视图组件：overview / service / products / governance / ontology / kb / tools
- [x] 迁移全局状态与 API 层（token、loadAll、toast、12 个接口封装）
- [x] 本地 `npm run build` 成功产出 dist

## 阶段二 后端纯 API 化
- [x] `gateway.py` 去静态服务分支，默认只留 `/api/*` 转发，PORT 默认 8100，保留回滚开关
- [x] 两个 compose 文件 gateway 宿主机映射改 8100:8000
- [x] `baseline.py` 加 FRONT 模块 FRONT1.0.0.1
- [x] `.gitignore` 排除 node_modules、dist

## 阶段三 反向代理
- [x] 写 Caddyfile（静态 + /api 反代 8100 + history 回退）
- [x] 写 setup_caddy.ps1（下载、校验、开机自启）
- [x] 静态资源（widget.js、视频、图片）并入 dist（用服务器现有线上资源）

## 阶段四 切换与验证
- [x] 本地构建并逐字节核对关键资源（widget.js、earth.gif、ui.css 令牌）
- [x] 上传 dist 到服务器 `C:\cs-bot\web\dist`
- [x] 切换 Caddy / 网关端口（网关 8100，Caddy 8000 开机自启，配置校验通过）
- [x] 12 个 API + 首页 + 对话页 + 7 后台视图全量验收（verify_online.py 30 项全过）
- [x] 客服对话实测（POST /api/chat 200，带观测链路）、数据库读写实测（幂等回写 200，表行数完整）
- [x] `deploy.py verify` 版本核对通过（含 FRONT 模块）
- [x] 文档更新（README、部署手册、启动操作指引、协作对接指南、版本基线）
- [x] 提交推送 GitHub，核对远端 HEAD（a301c99，全新 clone 核对一致）
- [x] 静态自检脚本 check_separation.py（74 项断言）全部通过
