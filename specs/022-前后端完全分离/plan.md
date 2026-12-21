# 022 计划

## 技术选型

- Vue 3 + Vite 6 + vue-router 4，纯前端构建，不引入 UI 框架（沿用现有 `ui.css` 飞书设计令牌与组件类）。
- 三个静态入口合并为一个 SPA：`/`、`/chat`、`/admin/{view}` 由 vue-router 分发；`widget.js` 保持独立原生脚本。
- Caddy 2 Windows 版单文件，监听 8000：静态走 `dist`，`/api/*` 反代到后端网关宿主机新端口 8100。

## 阶段一 前端工程

- 顶层建 `frontend/`：package.json、vite.config.js、index.html、src/main.js、src/router.js。
- `src/styles/ui.css` 从 `selfhosted/public/ui.css` 复制（设计令牌原样保留）。
- 三个页面组件：`HomeView`（视频首页）、`ChatView`（对话页）、`AdminView`（后台外壳）。
- 后台 7 个视图组件放 `src/views/`，逐个迁移现有 HTML 结构、交互逻辑、API 调用。
- 全局状态：把原 `app.js` 的 `state`、token 持久化、toast、loadAll 迁到 Vue 的 composable 或 Pinia。
- 构建产物 `frontend/dist`，在 `.gitignore` 排除 `node_modules/` 与 `dist/`。

## 阶段二 后端纯 API 化

- 网关 `services/gateway.py`：删掉 `_static` 静态服务分支，只保留 `/api/*` 转发；`PORT` 默认改 8100。
- `selfhosted/server.py` 单体入口不动（保留回滚）。
- `admin_view.py` 与 `public/admin/` 保留作回滚源，不参与新链路。
- compose 两个文件：gateway 宿主机映射从 `8000:8000` 改 `8100:8000`，其余服务不变。

## 阶段三 反向代理

- `Caddyfile`：`:8000` 站点，`handle /api/*` 反代 `127.0.0.1:8100`，其余走 `root * C:\cs-bot\web\dist` + `try_files {path} /index.html` 支持 history 路由。
- 服务器下载 Caddy 到 `C:\cs-bot\caddy\caddy.exe`，注册开机自启（计划任务），Caddyfile 放同目录。
- `index.html`、`ui.css`、`widget.js`、视频与图片等静态资源进 `dist`。

## 阶段四 切换与验证

- 本地构建 `dist`，逐字节核对关键资源，上传服务器 `C:\cs-bot\web\dist`。
- 切换顺序：先起 Caddy（8000）→ 停旧网关宿主机映射 / 改映射 8100 → 验证 `/api/*` 经 Caddy 可达 → 全量接口与页面验收。
- 若失败：停 Caddy、网关映射改回 8000，即回到原链路。

## 改动文件清单

- 新增 `frontend/` 全部文件、`specs/022/*`
- 改 `selfhosted/services/gateway.py`、`selfhosted/docker-compose.yml`、`selfhosted/docker-compose.windows.yml`
- 改 `selfhosted/baseline.py`（加 FRONT 模块）
- 改 `.gitignore`（node_modules、dist）
- 改 `README.md`、`docs/部署手册.md`、`docs/启动操作指引.md`
- 改 `selfhosted/check_stage3.py`、`check_stage4.py`（断言按新结构）

## 回退办法

- 前端：停 Caddy，网关映射回 8000，恢复原直出。
- 后端服务：单服务 `update_service.py` 回滚或容器镜像回滚。
- 版本：FRONT 模块回退到上一版本号。
