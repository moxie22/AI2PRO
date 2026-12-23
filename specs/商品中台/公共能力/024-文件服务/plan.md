# 024 计划

## 技术选型

- 文件服务：新增第六个业务服务 `file`，复用 `services/` 的 HTTP 基类与共享模块，容器内运行，不引入新镜像。
- 存储：宿主机目录 + MySQL 元数据表，文件哈希命名，按业务类型分目录。
- 对外访问：图片与文档下载统一走网关 `/api/file/*` 转发，Caddy 只反代 `/api/*`。
- 文档解析：`pypdf` 处理 PDF，`python-docx` 处理 Word，纯 Python 依赖；由后台任务异步触发。
- 检索：复用 023 的 `embedding` 表与混合召回，`ref_type=doc` 承载文档切片。

## 阶段一 文件服务存储

- 新增 `file_service.py`：上传、下载、列表、删除四类接口，沿用现有 Handler 基类与口令校验。
- `common.py` 的 `SERVICE_PORTS` 与 `API_ROUTES` 增加 `file` 服务与 `/api/file` 前缀；`SERVICE_PORTS` 加 `FILE_PORT`。
- `db.py` 新增 `file`、`file_chunk` 两张表的 DDL 与读写函数，建表幂等。
- 文件落盘逻辑：哈希命名、分目录、拒绝路径穿越、重复哈希跳过写盘。
- 本地验证：四类接口、哈希去重、路径穿越拦截、元数据读写。

## 阶段二 文档解析切片

- 新增 `docparse.py`：PDF 用 pypdf 抽文本，Word 用 python-docx 抽段落与表格文本，输出纯文本。
- 文本切片：定长切分保留重叠，切片写入 `file_chunk` 表。
- 文档向量化：复用 `migrate.py` 的编码入口，新增 `doc` 类型的文本提取与 `ref_id` 规则（文件哈希＋切片序号）。
- 本地验证：一份 PDF、一份 Word 解析出文本、切片、编码，写入对应表。

## 阶段三 检索接入

- `rag.py` 的语义检索查询扩展到 `ref_type=doc`，文档切片与其他来源一同参与相似度排序。
- 命中文档切片时，上下文与观测字段带文件名、切片序号、来源标注 `doc`。
- 降级：`embedding` 不可用时文档切片不进语义路，字面检索不受影响。
- 本地验证：文档问答对命中、来源标注正确、降级路径无 500。

## 阶段四 商品图片增量接入

- 商品中心新增图片走文件服务，保存时上传并写入 URL；已有 data URL 读取路径不变。
- `_image_url` 兼容两种来源：文件服务 URL 与旧 data URL。
- 本地验证：新图走文件服务、旧图照常显示、商品接口结构不变。

## 阶段五 落地验证

- 生成文档评测集，写入规格目录。
- 本地跑命中率与延迟指标，静态自检全过。
- 文档更新：README、部署手册、版本基线、运维卡文件位置。
- 版本推进：`FLOW1.0.0.6`、`ITEM1.0.0.6`，两处一致。
- 提交推送 GitHub，核对远端 HEAD。
- 服务器上线：放行 WinRM 或远程桌面执行，建表、挂目录、装依赖、重建镜像、验收。

## 改动文件清单

- `selfhosted/services/file_service.py`（新增）
- `selfhosted/services/common.py`（路由与端口）
- `selfhosted/services/gateway.py`（转发，若走网关下载）
- `selfhosted/db.py`（两张新表与读写）
- `selfhosted/docparse.py`（新增，文档解析）
- `selfhosted/migrate.py`（doc 类型向量化入口）
- `selfhosted/rag.py`（文档切片参与检索）
- `selfhosted/products.py`（图片 URL 兼容）
- `selfhosted/requirements.txt`（pypdf、python-docx）
- `selfhosted/.env.example`（文件服务开关、目录、端口）
- `selfhosted/baseline.py`、`docs/版本基线.md`（版本推进）
- `selfhosted/docker-compose.yml`、`docker-compose.windows.yml`（file 服务与目录挂载）
- `selfhosted/Dockerfile`、`Dockerfile.windows`（新增文件、依赖）
- `selfhosted/verify_online.py`、`check_file.py`（验收与自检，check_file 新增）
- `docs/部署手册.md`、`README.md`、运维卡（文件目录与操作）
- `specs/商品中台/公共能力/024-文件服务/`（spec、plan、tasks、评测集）

## 回退办法

- `FILE_SERVICE=off`：商品新增图片退回 data URL，文件服务不参与链路。
- 文档检索不命中时，RAG 回退现有知识库、商品、本体三路，行为与 023 一致。
- 保留现有 `product_images` 表与 `_image_url` 的 data URL 分支，旧图永久可用。
- 新增两张表与文件目录不影响原有六张表，回滚时停用服务即可，数据保留。
