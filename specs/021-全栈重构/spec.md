# 021 全栈重构

## 背景

当前项目是单进程、单文件的朴素实现：一个 `server.py` 装下全部 API，四类数据用 JSON 文件读写，后台四个模块挤在一个 `admin.html`，部署靠单机脚本拉代码。跑通功能没有问题，但继续加人、加功能、加实例会遇到三处结构性障碍：

- 数据用文件读写。服务拆成多进程后，多个进程同时改一份 JSON 会写冲突、丢数据。
- 单文件后台。协作人并行改 `admin.html` 必然 Git 冲突，HTML、样式、脚本搅在一起难以拆分。
- 单机部署。密钥、配置、数据、代码混在一台机器上，换机、多实例、回滚都没有一致的做法。

标准项目把这四件事分开：数据库管数据、服务各自独立、前端按模块拆文件、容器统一打包。本次重构按这个方向推进，目标是让项目具备多服务、多人协作、可回滚的工程基础。

## 目标架构

四层，自下而上：

| 层 | 当前 | 目标 |
|---|---|---|
| 数据层 | 四类 JSON 文件读写 | MySQL 数据库存权威数据，Redis 缓存热点，统一数据访问模块 |
| 服务层 | 单进程 `server.py` | 四个独立服务：对话编排、知识检索、商品、后台管理 |
| 前端层 | 单文件 `admin.html` | 按视图拆文件，共用组件层与令牌 |
| 部署层 | 单机脚本拉代码 | 容器打包，运行态数据卷挂载，带版本核对的部署入口 |

## 迁移顺序

数据层 → 服务层 → 前端层 → 部署层。顺序不可颠倒，理由：

- 数据层必须先做。服务拆开后多进程共享数据，JSON 文件会写冲突；先把数据收进 MySQL，服务才敢拆。
- 服务层在前端之前。前端的数据接口由服务层提供，服务接口定死后前端才能安全拆文件。
- 部署层最后。容器要打包的是已经拆好的服务和前端，先容器化等于把单体装进容器，没有收益。

每一层本地实现、本地验证、保持对外接口不变，四层全部通过后一次性切换。切换前线上服务不动。

## 对外接口边界

重构全程保持以下接口的地址、请求参数、返回结构不变，前端与客服端零改动即可工作：

- 对话：`POST /api/chat`
- 客服配置：`GET|POST /api/config`
- 知识库：`GET|POST /api/kb`、`GET /api/kb/search`
- 本体：`GET /api/ontology/search`、`GET /api/ontology/list`
- 商品：`GET /api/products`、`GET /api/products/detail`
- 工具：`GET /api/tools`、`POST /api/tool/test`
- 状态与版本：`GET /api/status`、`GET /api/baseline`
- 页面：`/`、`/chat`、`/admin` 及静态资源路径

服务拆分后，这些路径由统一入口按路径转发到对应服务，调用方无感知。

## 运行时数据边界

遵守项目宪法，运行态数据只留服务器，不进仓库：

- MySQL 连接参数（地址、端口、库名、账号、口令）属运行态数据，走服务器环境变量，永不进仓库。
- 仓库只放建表脚本、数据导出模板与连接参数占位模板。
- 数据库从 JSON 迁移由一次性迁移脚本完成，脚本可重复执行且不覆盖已迁移数据。
- 密钥、口令、真实 IP 继续留在服务器环境变量与本地运维卡，不进数据库、不进仓库。

## 版本推进

按项目宪法，改哪个模块推进哪个模块。本次为架构级改动，影响全部四个模块，各层落地时推进该层实际触及的模块版本：

- 数据层四类数据分别归属客服配置、知识检索、商品、本体四个模块，四模块版本推进。
- 服务层拆成四个服务，对应四模块版本推进。
- 前端层拆后台视图，属工作台模块版本推进。
- 部署层属工作台模块版本推进。

每一层落地时以该模块当前版本为基准按进位规则推进，版本基线文档与代码常量两处一致。

## 数据层设计

MySQL 单库，库名与连接参数由环境变量提供，表结构：

| 表 | 主键 | 字段 | 来源 |
|---|---|---|---|
| config | key | value（JSON 文本） | config.json |
| kb | id | title、content | kb.json |
| products | id | name、brand、category、title、image、attrs（JSON 文本） | products.json |
| product_images | key | data_url（LONGTEXT） | products.json 顶层 images |
| ontology | category_code | payload（LONGTEXT） | ontology.json |

设计取向：

- 本体检索逻辑不变，仍整表加载进内存做原有的 bigram 检索，只把数据源从文件换成数据库。
- 商品图库的图片是 base64 长文本，用 LONGTEXT 字段；本体整条 JSON 同样用 LONGTEXT。
- 商品图库单独成表，避免每条商品重复存图片数据。
- 数据访问统一收进 `db.py`，其它模块只调用数据访问函数，不直接碰 SQL。
- 数据库驱动用 pymysql，纯 Python 实现、无需编译；依赖写入 requirements.txt，本地与服务器各装一份。
- 连接用环境变量：MYSQL_HOST、MYSQL_PORT、MYSQL_USER、MYSQL_PASSWORD、MYSQL_DB；缺任一参数时自动回退 JSON 文件，保证没配库也能跑。

## 服务层设计

单进程 `server.py` 拆为四个独立服务加一层网关，对外地址不变：

| 进程 | 端口 | 承载接口 | 归属模块 |
|---|---|---|---|
| chat_service | 8101 | /api/chat、/api/tools、/api/tool/test | 客服中心 CHAT |
| kb_service | 8102 | /api/kb、/api/kb/search、/api/ontology/search、/api/ontology/list | 编排中心 FLOW |
| product_service | 8103 | /api/products、/api/products/detail | 商品中心 ITEM |
| admin_service | 8104 | /api/config、/api/status、/api/baseline | 工作台 WORK |
| gateway | 8000 | 静态资源自处理，/api/* 按路径转发四服务 | 接入层 |

设计取向：

- 四个业务服务只监听 127.0.0.1，由网关唯一对外，调用方只认 8000。
- 业务数据模块（db/rag/products/ontology_tool/tools）保持独立共享，服务层只做路由与编排，不重复实现业务逻辑。
- 对话编排逻辑抽为纯函数 chat_core.py，与单体 server.py 的 _handle_chat 逐字对齐，保证两套入口行为一致。
- 网关转发保留 method、body、X-Admin-Token 头与 query；静态资源（含视频 Range、no-store）由网关直接处理，逻辑与单体一致。
- 单体 server.py 原样保留作回滚开关，切换时启动哪套由部署层控制；服务拆分后对外接口地址、参数、返回结构零改动。

## 前端层设计

按视图把单体 admin.html 物理拆成独立文件，协作人改不同视图互不冲突：

| 文件 | 内容 |
|---|---|
| public/admin/shell.html | 外壳：head、侧栏、顶栏、toast，含三个占位标记 |
| public/admin/style.css | 后台私有样式，继续引用 ui.css 令牌与组件类 |
| public/admin/app.js | 全部脚本逻辑，原样抽出 |
| public/admin/views/*.html | 7 个视图片段：工作台、客服配置、商品库、商品治理、本体标准、知识库、工具中心 |

- 构建器 build_admin.py 精确切分，自校验「组装结果逐字节等于原 admin.html」；可重复运行。
- 组装器 admin_view.py 读取外壳与片段按视图组装，按 (size, mtime) 缓存；网关 /admin 与 /admin.html 调用它，对外字节与拆分前完全一致，前端零改动。
- 回滚：原 admin.html 保留，ADMIN_SHELL=off 时网关直接返回单体文件。
- 拆分源文件按白名单路径放行（/admin/shell.html、/admin/style.css、/admin/app.js、/admin/views/*.html），防目录穿越。
- 验收靠静态断言与逐字节对比，不产截图：id 与 data-* 全集、关键函数、标签配对、body 直系子元素数量、组装字节一致。

## 缓存设计

Redis 作缓存层，MySQL 是唯一权威数据源，缓存只加速读、不存权威数据。

缓存范围（按读写特征取舍）：

| 数据 | 是否缓存 | 理由 |
|---|---|---|
| 本体 | 缓存 | 6MB、只读、每次对话都要加载，重复读库反序列化浪费最大 |
| 商品图库 | 缓存 | 672KB base64 长文本，列表每条展开都要用 |
| 客服配置 | 缓存 | 每次请求都读，写配置时主动失效 |
| 知识库 | 不缓存 | 仅 8 条，读库开销比缓存一跳还小，缓存无收益 |

读取路径：先查缓存，命中直接返回；未命中查权威数据源、写入缓存、返回。写入路径：先写权威数据源，再删除对应缓存键。缓存只加在 MySQL 模式，JSON 回退模式不接缓存。

降级约束：Redis 连接参数缺失或连接失败时，静默跳过缓存直接读权威数据源，服务不因缓存故障中断。缓存是加速项，不是依赖项。

连接参数：REDIS_HOST、REDIS_PORT、REDIS_PASSWORD、REDIS_DB；密码可空。缓存键统一前缀 `cs:`，配置、本体、商品图库各一个键。

## 部署层设计

容器打包拆分后的服务与前端，密钥与运行态数据不进镜像：

| 文件 | 作用 |
|---|---|
| Dockerfile | 一个镜像五个角色，python:3.13-slim，依赖独立层；镜像只放代码与前端 html/css/js，视频与图片由卷挂载 |
| docker-compose.yml | gateway 映射 8000，四业务服务只在同一网络内互访；.env 注入密钥与连接参数；data/ 与视频只读卷；MySQL/Redis 走 infra profile 可选 |
| .dockerignore | 排除 .env、运行态 JSON、视频图片、本地脚本与缓存，只放行 *.example.json 模板 |
| .env.example | 密钥与连接参数占位模板，不含真实值 |
| deploy.py | 带版本核对的部署入口：up 部署后核对 /api/baseline，不一致自动回滚；verify/status/rollback；dry-run 演练 |

设计取向：

- 服务监听地址 SERVICE_BIND 与网关转发目标 <NAME>_HOST 均可配：本地默认 127.0.0.1 零回归，容器里业务服务绑 0.0.0.0、网关按服务名转发。
- MySQL/Redis 连接参数缺失时回退 JSON 直读，与单机行为一致；infra profile 可一键起容器化数据库。
- 部署入口的期望版本取自 baseline.py 权威基线，与 /api/baseline 逐模块比对；核对失败触发 compose down 回滚到单机。
- 回滚路径两条：ADMIN_SHELL=off 切回单体 admin.html；compose down 停容器切回单机脚本。server.py、启动客服.bat、run_all.py 原样保留。

## Windows 容器适配（ECS 实跑）

目标服务器是 Windows Server 2022，与 Linux 容器不兼容，落地时做如下适配：

- Docker Engine 27.3.1（静态包手工安装）+ Compose v2.29.7（GitHub release 下载）；Containers 功能安装后需重启加载。
- Docker Hub 在本服务器超时，Python 官方 Linux/Windows 镜像均拉不到；基础镜像改用 mcr.microsoft.com 的 nanoserver:ltsc2022（305MB），servercore 大层下载反复卡死，弃用。
- Python 运行时由构建上下文 winruntime/（宿主机 Python312 复制）COPY 进镜像，pip 依赖从 pypi 安装；winruntime 不进仓库。
- 新增 Dockerfile.windows 与 docker-compose.windows.yml，与 Linux 版等价；Windows 容器不支持单文件 bind mount，public 整目录挂载；所有路径用正斜杠，command 用 python.exe 完整路径。
- 启动方式：cs-bot 计划任务动作改为 start_container.bat（compose up -d，PORT=8000），BootTrigger 开机自启保留；switch_to_mono.ps1 一键回滚到单机单体。
- 实跑验收：五服务 Up、deploy.py 版本核对通过、9 接口与单体逐字节一致、公网 9 项端到端全过。

## 回滚方式

每层独立可回滚：

- 数据层：迁移脚本只新增数据库、不删原 JSON；保留 JSON 作为回滚源，回滚时清空连接环境变量切回文件读取。
- 服务层：保留单体 `server.py` 作为可切换入口，服务拆分后单体入口不删，切换开关控制走哪套。
- 前端层：拆出的视图文件与单文件后台并存，入口切换开关控制加载哪套。
- 部署层：容器与单机脚本并存，部署入口选择其一。

## 验收口径

- 对外接口逐个实测：地址、参数、返回结构与重构前一致。
- 数据完整性：迁移前后条目数、字段值逐条比对一致。
- 结构断言：标签配对、关键 id 与函数保留、静态资源可访问。
- 连接参数缺失时自动回退 JSON，服务不因缺库而崩。
- 缓存命中与未命中两条路径返回数据一致；Redis 离线时读取结果不变。
- 版本自测通过，版本基线两处一致。
- 每层验证在本地完成，不产截图。

## 依赖

- 前置：规格 019 页面构件规范、规格 020 表格组件规范、项目宪法。
- 运行依赖：本地与服务器各装一份 MySQL、Redis 与对应驱动；本地验证需要可用的 MySQL 实例，Redis 可缺（缺失时降级直读）。
- 开放问题：无。
