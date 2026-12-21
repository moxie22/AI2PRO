# 023 计划

## 技术选型

- `bge-small-zh-v1.5` 的 ONNX 量化版（约 90MB），512 维，L2 归一化。
- 推理：`onnxruntime` CPU + `tokenizers`，封装为 `embedding.py`，对外只暴露 `encode(texts)`。
- 向量存储：MySQL `embedding` 表，向量以 512 个 float32 打包成 BLOB（2048 字节）。
- 相似度：应用层 numpy 点积。条目数数千，全量读出后批量点积，毫秒级。
- 融合：RRF，字面路与语义路各取 top_k=5，融合后取 top3。
- 依赖新增：`onnxruntime`、`numpy`、`tokenizers`（CPU 版，无 GPU 依赖）。

## 阶段一 embedding 模块

- 新建 `selfhosted/embedding.py`：加载 ONNX 模型与 tokenizer，提供 `encode(texts)` 返回归一化向量；模型路径与开关从环境变量读。
- 模型缺失或加载失败时 `available()` 返回 False，不抛异常到调用方。
- 单例加载，避免每次请求重读模型。
- 本地先下载 ONNX 模型验证编码效果，用标准句对测余弦相似度。

## 阶段二 向量存储

- `db.py` 的 `DDL` 增加 `embedding` 表建表语句；字段含 `ref_type`、`ref_id`、`model_version`、`vector`、`content_hash`，主键为 `ref_type + ref_id`。
- `db.py` 增加 `load_embeddings(ref_type, model_version)`、`save_embeddings(rows)`、`count_embeddings()`。
- 向量读写只走 `db.py`，其它模块不直接碰 SQL，与现有数据访问约定一致。
- `migrate.py` 增加建表与首次全量编码入口，本地与服务器各执行一次。

## 阶段三 混合检索接入

- `rag.py` 增加 `semantic_search(query, items, top_k)`：编码问题，与向量表做余弦相似度，按 `ref_id` 映射回条目。
- `rag.py` 增加 `hybrid_search(query, items, top_k)`：字面路与语义路各取 top_k，RRF 融合去重排序。
- `chat_core.py` 把 `rag.search` 改为 `rag.hybrid_search`，开关由 `SEMANTIC_SEARCH` 控制；`kb_hits` 增加 `source` 与 `semantic_score`。
- `kb_service.py` 的 `/api/kb/search` 同步接入混合检索，返回结构保持兼容。
- 开关关闭或语义不可用时回退 `rag.search`，`kb_source` 标注 `literal(fallback)`。

## 阶段四 落地验证

- 本地生成评测集（不少于 20 组问答对），跑命中率与延迟，结果写入规格目录。
- 本地下载模型，分段上传服务器 `C:\cs-bot\models\`，安装 CPU 依赖。
- 服务器执行建表与全量编码，先 `SEMANTIC_SEARCH=off` 回归现有断言，再开启验证语义命中。
- `deploy.py verify` 核对新版本，全量接口与对话验收。
- 文档更新：README、部署手册、启动操作指引、版本基线。
- 规格归档与 GitHub 提交推送。

## 改动文件清单

| 文件 | 动作 | 改动范围 |
|---|---|---|
| `selfhosted/embedding.py` | 新建 | 模型加载、编码、可用性检测 |
| `selfhosted/rag.py` | 修改 | 增加语义检索与混合召回，降级回退 |
| `selfhosted/db.py` | 修改 | embedding 表 DDL 与读写函数 |
| `selfhosted/migrate.py` | 修改 | 建表与全量编码入口 |
| `selfhosted/services/chat_core.py` | 修改 | 检索入口切换，观测字段扩展 |
| `selfhosted/services/kb_service.py` | 修改 | 知识库搜索接口接入混合检索 |
| `selfhosted/services/common.py` | 修改 | 新增开关与模型路径环境变量 |
| `selfhosted/baseline.py` | 修改 | FLOW 推进到 1.0.0.5 |
| `selfhosted/.env.example` | 修改 | 新增开关、模型路径、依赖说明 |
| `selfhosted/requirements.txt` | 修改 | 新增 CPU 依赖 |
| `selfhosted/verify_online.py` | 修改 | 增加语义检索与降级断言 |
| `docs/版本基线.md` | 修改 | FLOW 推进到 1.0.0.5 |
| `README.md`、`docs/部署手册.md`、`docs/启动操作指引.md` | 修改 | 向量检索部署与更新说明 |
| `specs/023-向量语义检索/*` | 新增 | 规格、计划、任务、评测集 |
| `C:\cs-bot\models\`（服务器运行态） | 新增 | ONNX 模型文件，不进仓库 |

## 回退办法

- 开关 `SEMANTIC_SEARCH=off`：立即回到字面检索，无需重启模型。
- 删除 `embedding` 表：不影响现有五张表与业务数据。
- 版本回退：`FLOW` 回退到上一版本号；其余模块未动，无需回退。
- 模型文件问题：删除或替换 `C:\cs-bot\models\`，系统自动降级字面检索。
