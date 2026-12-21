# AI2PRO

自建 AI 客服项目，代码唯一账本为本仓库。基于 DeepSeek 做对话编排，带工具调用、商品本体检索和运营后台。

## 项目文档

- [项目宪法](docs/项目宪法.md)：所有开发的最高优先级约束，开工前先读。
- [协作对接指南](docs/协作对接指南.md)：协作接入、分支、提交、合并、验收流程。
- [模块版本基线](docs/版本基线.md)：各模块的当前版本号与迭代规则，开工先对齐。
- [设计规范](docs/design.md)：全站视觉基准、设计令牌、组件基线与接入规范。
- [前端工程](frontend/)：Vue 3 + Vite 独立前端，本地构建产出 `dist`，与后端各自独立部署。
- [规格目录](specs/README.md)：每个功能的规格、计划、任务。
- [部署手册](docs/部署手册.md)：在自有服务器上从零部署与更新。
- [启动操作指引](docs/启动操作指引.md)：正式启动、本地开发验证、前端改动生效、代码更新、回滚入口。
- [教学实验](learning-lab/)：早期的 Agent 开发练习脚本，非运行代码。

## 代码结构

项目为标准多服务结构，自下而上分四层：

| 层 | 目录文件 | 职责 |
|---|---|---|
| 部署层 | `selfhosted/Caddyfile`、`setup_caddy.ps1`、`Dockerfile.windows`、`docker-compose.windows.yml`、`deploy.py` | Caddy 对外单入口、容器打包、启动、版本核对与回滚 |
| 前端层 | `frontend/` | Vue 3 + Vite 独立工程，构建产出 `dist`，Caddy 静态托管 |
| 服务层 | `selfhosted/services/` | 纯 API 网关加五个独立服务，网关宿主机 8100，只响应 `/api/*`；含文件服务 |
| 数据层 | `selfhosted/db.py`、`migrate.py` | MySQL 权威数据、Redis 缓存、JSON 迁移、向量表与语义编码、文件与切片元数据 |

`selfhosted/public/` 与 `admin_view.py` 保留作回滚源，不参与新链路。悬浮客服 `widget.js` 是对外嵌入组件，保持原生单文件形态，作为静态资源交给 Caddy 服务，不进 Vue 构建。

跨层共享的业务模块放在 `selfhosted/` 根目录：

- `tools.py`：8 个外部工具注册表，供对话编排调用。
- `rag.py`：知识库与文档检索，字面与语义混合召回，语义不可用时回退字面。
- `embedding.py`：本地 bge-small-zh-v1.5 ONNX 编码，CPU 推理，512 维。
- `docparse.py`：PDF 用 pypdf、Word 用 python-docx 抽取文本并定长切片。
- `file_service.py`（在 `services/`）：文件上传下载与后台文档解析任务。
- `eval_semantic.py`、`eval_doc.py`：语义与文档检索评测，算命中率与检索延迟。
- `ontology_tool.py`：商品本体检索。
- `products.py`：商品数据读取，兼容文件服务 URL 与存量 data URL。
- `baseline.py`：模块版本基线，与 `docs/版本基线.md` 一致。

`server.py` 是重构前的单体入口，作为回滚开关保留，不参与容器运行。

## 运行方式

对外只有 8000 一个入口，由 Caddy 监听：静态页面走 `frontend/dist`，`/api/*` 反代到后端网关（宿主机 8100）。浏览器与第三方嵌入方看到的地址与拆分前完全一致。四个业务服务只在容器网络内互访。

| 路径 | 用途 | 承接方 |
|---|---|---|
| `/` | 视频首页 | Caddy 静态 → Vue 首页 |
| `/chat` | 访客对话页 | Caddy 静态 → Vue 对话页 |
| `/admin` | 运营后台，视图直达路径为 `/admin/{视图名}` | Caddy 回退 `index.html`，Vue 路由接管 |
| `/api/*` | 后端接口 | Caddy 反代 → 网关 8100 |

前端改动走本地构建：`cd frontend && npm install && npm run build` 产出 `dist`，把 `dist` 内容更新到服务器 `C:\cs-bot\web\dist` 即生效，Caddy 无需重启。后端改动走 `update_service.py` 单服务重启。两边互不牵连。

## 数据库连接

MySQL 存权威数据，Redis 缓存本体、商品图库、配置三个热点。连接参数齐全才启用 MySQL，缺任一参数自动回退 JSON 文件读取，服务不因缺库而中断。Redis 连接失败时静默降级直读，缓存只是加速项。

连接参数写在 `selfhosted/.env`（本地）或服务器环境变量（线上），`.env` 已排除出仓库。五个 MySQL 参数齐全才生效：

| 参数 | 说明 |
|---|---|
| `MYSQL_HOST` | 数据库地址 |
| `MYSQL_PORT` | 端口，默认 3306 |
| `MYSQL_USER` | 账号 |
| `MYSQL_PASSWORD` | 口令 |
| `MYSQL_DB` | 库名，本项目用 `cs_bot` |

Redis 参数：`REDIS_HOST`、`REDIS_PORT`（默认 6379）、`REDIS_DB`，密码 `REDIS_PASSWORD` 可空。连接参数模板见 `selfhosted/.env.example`。

首次连库要先把四类 JSON 迁进 MySQL，执行 `cd selfhosted && python migrate.py`，脚本幂等可重复执行，JSON 源文件只读不改、保留作回滚源。迁移后核对表行数：`config` 6、`kb` 8、`products` 1000、`product_images` 15、`ontology` 3292。

切换连接无需改代码：配齐参数后重启服务，服务启动时读取环境变量。要确认是否走库，在 `selfhosted` 目录执行 `python -c "import db; print(db.mysql_enabled())"`，输出 `True` 即连库、`False` 即回退 JSON；回退模式下把这些参数留空即可。

## 协作人连接线上数据库

线上 MySQL 装在服务器宿主机，对协作人开放独立账号，对 `cs_bot` 库有读写权限，不影响应用自身的连接账号。连接三要素：

| 项 | 说明 |
|---|---|
| 地址 | 服务器公网 IP 的 3306 端口 |
| 账号 | 找负责人申请，一人一个独立账号 |
| 口令 | 负责人通过安全渠道单独提供，不进仓库、不写文档 |

连接前需由负责人在两处放行 3306 并限定来源 IP：云厂商安全组（入方向，来源填协作人公网 IP/32）与服务器防火墙（入站规则，作用域填同一 IP）。协作人把自己的公网 IP 发给负责人即可，不要开放给所有来源。

拿到账号后用任意 MySQL 客户端连接：

```
mysql -h <服务器公网IP> -P 3306 -u <账号> -p cs_bot
```

或填进图形客户端（Navicat、DBeaver 等）：主机 `<服务器公网IP>`、端口 `3306`、库 `cs_bot`、账号与口令用负责人给的。中文数据需选 `utf8mb4` 字符集。连接后可读四类表：`config`、`kb`、`products`、`product_images`、`ontology`。

账号权限限定在 `cs_bot` 库内，可读写数据，不能建表、不能碰其它库。口令泄露或人员变动时，负责人撤销账号重建即可。

部署步骤、更新流程、版本核对与回滚操作见[部署手册](docs/部署手册.md)。
