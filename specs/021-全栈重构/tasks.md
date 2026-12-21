# 021 任务

## 规格

- [x] 写 spec.md：背景、目标架构、迁移顺序、对外接口边界、运行时数据边界、版本推进、回滚方式、验收口径。
- [x] 写 plan.md：四层阶段的落地步骤与切换条件。
- [x] 写 tasks.md：本文件。

## 阶段一 数据层

- [x] 新建 db.py：MySQL 连接、建表、四类数据读写函数，连接参数缺失时回退 JSON。
- [x] 新建 requirements.txt：pymysql 依赖。
- [x] 新建 migrate.py：JSON 到 MySQL 的一次性迁移，可重复执行、不覆盖已有数据。
- [x] 改造 server.py 的 config 读写走 db.py，保留 JSON 回滚开关。
- [x] 改造 rag.py 的知识库读写走 db.py，保留 JSON 回滚开关。
- [x] 改造 products.py 的商品与图库读取走 db.py，保留 JSON 回滚开关。
- [x] 改造 ontology_tool.py 的本体读取走 db.py，保留 JSON 回滚开关。
- [x] 回退模式数据完整性：四类数据条目数正确（config 6 / kb 8 / products 1000 / ontology 3292）。
- [x] 对外接口实测：config、kb、products、ontology、status、baseline 返回结构与改造前一致。
- [x] 三模块版本推进（CHAT1.0.0.5 / ITEM1.0.0.4 / FLOW1.0.0.2），版本基线两处一致。
- [x] 新建缓存层：db.py 内 Redis 三件套（get/set/del），连接失败静默降级直读。
- [x] 缓存接入三个热点：本体、商品图库、客服配置；知识库不缓存。
- [x] 写操作与迁移后主动失效对应缓存键。
- [x] 缓存逻辑单测：命中、空值、失效三条路径通过；Redis 离线时结果不变。
- [x] 真实 MySQL 与 Redis 实例下的迁移、缓存命中与接口验证。本地便携版 MySQL 8.0.36（3307）+ Redis 3.0.504（6379）实测：四类数据迁移入库条数一致（6/8/1000+15/3292）、JSON 源与库内逐条比对一致、三个热点缓存键命中、写操作后缓存失效一致性通过、全接口返回结构与回退模式一致。
- [x] 修复两个仅在真实 MySQL 暴露的 DDL 问题：products.attrs 去掉 TEXT 列默认值（MySQL 8 禁止）；ontology 主键由 category_code 改为自增 id（源数据 101 个编码重复，原主键会撞车丢数据），编码降为普通索引，3292 条全保留。

## 阶段二 服务层

- [x] 新建 services/common.py：HTTP 响应基类、配置读写、路径路由映射、网关转发，业务模块经 sys.path 注入共享。
- [x] 拆出四个独立服务：chat_service(8101) 对话编排、kb_service(8102) 知识检索、product_service(8103) 商品、admin_service(8104) 后台管理；各只监听 127.0.0.1、只处理本服务路由。
- [x] 对话编排逻辑抽为 services/chat_core.py 纯函数，与 server.py 的 _handle_chat 逐字对齐。
- [x] 新建 services/gateway.py 统一网关(8000)：静态资源自处理（含 Range/no-store），/api/* 按路径转发四服务，保留 method/body/headers/query。
- [x] 新建 services/run_all.py 一键起五进程，Ctrl+C 统一关闭。
- [x] 单体 server.py 原样保留作回滚开关，未改一字。
- [x] 本地验证：四服务直连 200、网关十接口全通；拆分后 9 接口响应与单体逐字节一致；鉴权 401、chat 无 key 降级、视频 Range 206、带 token 写操作均与单体一致；status 字段结构一致。真实 MySQL+Redis 环境下验证。
- [x] 四模块版本推进（WORK1.0.1.1 / CHAT1.0.0.6 / ITEM1.0.0.5 / FLOW1.0.0.3），版本基线两处一致。

## 阶段三 前端层

- [x] admin.html 按视图拆成独立文件：外壳 shell.html、7 个 views/*.html、独立 style.css 与 app.js；build_admin.py 为可重复构建器，admin.html 原文件保留作回滚源。
- [x] 抽出共用组件层与令牌：令牌与组件类仍由 ui.css 承担，后台私有样式独立成 style.css 继续引用 ui.css 令牌，无内联 style 改动。
- [x] 入口按视图加载，路径不变：admin_view.py 按视图组装返回，网关 /admin 与 /admin.html 组装输出与单体逐字节一致；ADMIN_SHELL=off 回滚单体。
- [x] 结构断言与交互验证：check_stage3.py 42 项静态断言 + HTTP 16 项断言全通过（id/data-* 全集、关键函数、script/style 配对、body 直系子元素、逐字节、目录穿越拦截）。
- [x] 版本推进工作台模块 WORK1.0.1.2，版本基线两处一致。

## 阶段四 部署层

- [x] 编写 Dockerfile 与各服务启动命令：一个镜像五个角色，compose 的 command 指定 gateway/chat/kb/product/admin；业务服务 SERVICE_BIND 可配，网关按服务名转发。
- [x] 密钥与配置通过环境变量与运行态数据卷注入：.env 注入 DEEPSEEK_KEY/ADMIN_TOKEN/MySQL/Redis；data/ 与视频只读卷挂载；.dockerignore 排除运行态 JSON、视频、密钥、本地脚本。
- [x] 编写带版本核对与回滚的部署入口 deploy.py：up/verify/status/rollback 四个动作，部署后请求 /api/baseline 与 baseline.py 期望版本核对，不一致自动 compose down 回滚，--no-rollback 与 --dry-run 演练开关。
- [x] 单机脚本保留为可切换方式：server.py、启动客服.bat、run_all.py 原样保留，ADMIN_SHELL=off 与 compose down 均可切回单机。
- [x] 本地验证：本机无 Docker，check_stage4.py 63 项静态/逻辑断言（镜像边界、编排、密钥边界、版本核对四路、回滚两路）；五进程接口实测 10 接口，9 个逐字节一致，/api/status 仅动态值不同结构一致；deploy.py verify 真实 HTTP 核对通过。
- [x] 版本推进工作台模块 WORK1.0.1.3，版本基线两处一致。

## 服务器实跑与切换（2026-12-21）

- [x] 服务器实跑：ECS Windows Server 2022 无 Docker，手工装 Docker Engine 27.3.1 + Compose v2.29.7；Containers 功能需重启加载。
- [x] Windows 容器适配：Docker Hub 超时，改 mcr 的 nanoserver:ltsc2022 + 复制 Python 运行时；新增 Dockerfile.windows 与 docker-compose.windows.yml；镜像 cs-bot:local 构建成功。
- [x] 容器实测：五服务全部 Up，deploy.py verify 版本核对通过（四模块一致）；9 接口与单体逐字节一致；公网 9 项端到端全过。
- [x] 切换启动方式：cs-bot 计划任务动作由 start.bat 改为 start_container.bat（BootTrigger 开机自启保留）；单机 start.bat 与回滚脚本 switch_to_mono.ps1 保留，可一键退回。
- [x] 全部部署文件已推 GitHub（HEAD 332b522 起为 Windows 容器版）。

## 切换

- [ ] 四层全部本地验证通过后，一次性在服务器切换。
