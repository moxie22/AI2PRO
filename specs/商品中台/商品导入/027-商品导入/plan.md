# 技术方案：商品导入

对应规格：specs/商品中台/商品导入/027-商品导入/spec.md

## 总体设计

```text
商品库页（导入弹窗）
   │ 1. 选择 .xlsx
   ▼
POST /api/file/upload（biz_type=product_import）
   │ 文件服务落盘 files/product_imports/<sha256>.xlsx + MySQL file 表
   ▼ 返回 fileId / url
POST /api/products/import/preview {fileId}
   │ 商品服务读取原文件 → 严格表头校验 + 行级校验 + 图片识别（不写业务数据）
   ▼ 返回统计 / 行级错误 / 图片匹配结果
用户确认（歧义图片可提交 imageBindings）
   ▼
POST /api/products/import {fileId, mode, imageBindings}
   │ 图片上传文件服务（biz_type=product）→ file_id / image_url
   │ 最新传入信息直接更新商品与 import 属性
   │ 若改动类目/标题/品牌属性 → 同步清空旧治理结果
   │ MySQL 单事务：products + product_attrs + 失效治理字段 + 批次/行结果/错误表
   ▼
商品库刷新 + 导入记录可追溯
   └─ 后续治理按最新商品信息一步生成最新类目/标题/属性结果
```

设计原则：
- 文件服务负责原始 Excel 与图片文件的磁盘存储及 MySQL `file` 元数据。
- 商品服务负责 Excel 严格校验、图片转存、商品/属性落 MySQL、治理结果失效、导入批次留痕。
- 商品导入不做审核；最新传入信息就是标准；治理不做多轮迭代，基于最新商品信息一步生成最新结果。
- 商品主数据不写代码目录 JSON；`products.example.json` 只作为初始化种子。
- MySQL 不可用时不降级 JSON，直接返回 503。

## 改动文件

| 文件 | 动作 | 改动范围 |
|---|---|---|
| `selfhosted/services/file_service.py` | 修改 | `BIZ_DIRS` 增加 `product_import: product_imports`；`ALLOWED_EXT` 增加 `.xlsx` 与 MIME；`product_import` 单文件 10MB 限制；非 `doc` 类型 `parse_status=none`；复用图片上传 `biz_type=product` |
| `selfhosted/db.py` | 修改 | DDL 扩展 `products`、`file.biz_type`；新增 `product_attrs`、`product_import_batch`、`product_import_error`、`product_import_item`；新增商品查询/upsert、import 属性替换、治理字段失效、批次/行结果/错误读写函数，事务支持 |
| `selfhosted/migrate.py` | 修改 | 幂等改表/建表；将现有商品 JSON 或旧 `products.attrs` 迁移到新结构与 `product_attrs`；不再把 JSON 作为运行态写入源 |
| `selfhosted/product_import.py`（或并入 `product_center.py`） | 新增 | Excel 文件级/行级严格校验、模板版本、属性解析、图片解析（drawing 锚点/嵌入图）、预检与确认导入流程、图片转存文件服务、批次号生成、治理结果失效与落库编排 |
| `selfhosted/product_center.py` | 修改 | 商品读写切换 MySQL 数据访问（列表/详情/治理同步适配），移除对运行态 `products.json` 的写入依赖 |
| `selfhosted/services/product_service.py` | 修改 | 新增 `POST /api/products/import/preview`、`GET /api/products/import/records`、`GET /api/products/import/records/detail`；改造 `POST /api/products/import` 支持 `{fileId, mode, imageBindings}`，旧 `{content}` 分支仅兼容并标记 deprecated |
| `frontend/src/components/ProductImportModal.vue` | 新增 | 导入弹窗：步骤条、上传、表头识别、预览统计与错误表、图片匹配与歧义归属选择、确认、结果与失败 CSV 导出、导入记录与详情 |
| `frontend/src/views/admin/ProductsView.vue` | 修改 | 用新导入弹窗替换旧 base64 直传逻辑；导入完成后刷新列表与统计 |
| `frontend/src/api.js` | 修改 | 新增 `uploadFile`、`importPreview`、`importFromFile`、`importRecords`、`importRecordDetail` |
| `.gitignore` | 修改 | 停止生成/忽略运行态 `products.json`、`product_imports.json`（保留示例文件） |
| `docs/版本基线.md`、`selfhosted/baseline.py`、`selfhosted/check_separation.py` | 修改 | 实现时推进版本：ITEM1.0.0.7→ITEM1.0.0.8、FRONT1.0.0.3→FRONT1.0.0.4，并同步断言 |

## 数据库设计

### products（扩展现有表）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | VARCHAR(64) PK | 商品编码 |
| `name` | VARCHAR(255) | 商品名称 |
| `category` | VARCHAR(255) | 原类目 |
| `title` | TEXT | 原始标题 |
| `image_file_id` | INT NULL | 外键 → `file.id`，文件服务商品主图 |
| `image_url` | VARCHAR(1024) | 外链图片 / 旧图片库 key |
| `category_code` | VARCHAR(64) | 本体类目编码，索引 |
| `category_name` | VARCHAR(255) | 本体类目名称 |
| `category_path` | VARCHAR(512) | 本体类目路径 |
| `std_title` | VARCHAR(1024) | 标准标题 |
| `title_status` | VARCHAR(32) | 标题治理状态 |
| `title_version` | INT DEFAULT 0 | 标题版本号 |
| `created_at` | VARCHAR(32) | 创建时间 |
| `updated_at` | VARCHAR(32) | 更新时间 |

旧列 `brand`、`attrs`、`image` 保留兼容但不作为新逻辑写入源。

### product_attrs（新增）

`id` BIGINT AUTO_INCREMENT PK、`product_id` VARCHAR(64)、`attr_name` VARCHAR(255)、`attr_value` TEXT、`source` VARCHAR(16)、`sort_order` INT、`updated_at` VARCHAR(32)；唯一约束 `(product_id, attr_name)`；索引 `idx_attr_name(attr_name)`；外键 `product_id → products.id ON DELETE CASCADE`。

品牌不作为 `products` 基础字段：导入时品牌列写入 `product_attrs` 中 `attr_name=品牌`（`source=import`），迁移时把现有 `products.brand` 拆入属性表；对外接口原 `brand` 字段由属性「品牌」派生。

### product_import_batch（新增）

`id` BIGINT AUTO_INCREMENT PK、`batch_no` VARCHAR(32) UNIQUE、`file_id` INT、`filename` VARCHAR(255)、`file_hash` VARCHAR(64)、`mode` VARCHAR(16)、`total` INT、`created` INT、`updated` INT、`failed` INT、`status` VARCHAR(16)、`error_total` INT、`created_at` VARCHAR(32)；索引 `idx_created_at(created_at)`。

### product_import_item（新增）

`id` BIGINT AUTO_INCREMENT PK、`batch_id` BIGINT、`product_id` VARCHAR(64) NULL、`action` VARCHAR(16)（`create`/`update`/`failed`）、`row_no` INT；索引 `batch_id`、`product_id`；外键 `batch_id → product_import_batch.id ON DELETE CASCADE`、`product_id → products.id ON DELETE SET NULL`。

### product_import_error（新增）

`id` BIGINT AUTO_INCREMENT PK、`batch_id` BIGINT、`row_no` INT、`field` VARCHAR(64)、`message` VARCHAR(500)；索引 `idx_import_error_batch(batch_id)`；外键 `batch_id → product_import_batch.id ON DELETE CASCADE`。

## 接口契约

### 1. 上传 Excel（扩展规格 024）

`POST /api/file/upload`，Header `X-Admin-Token`。

```json
{"biz_type": "product_import", "original_name": "商品导入20261222.xlsx", "data": "<xlsx base64>"}
```

返回沿用文件服务结构：`{ok, duplicated, file:{id, biz_type, original_name, size, content_hash, parse_status}, url}`。

### 2. 导入预检

`POST /api/products/import/preview`，Header `X-Admin-Token`，请求 `{"fileId": 12}`。

成功返回：

```json
{
  "ok": true,
  "fileId": 12,
  "filename": "商品导入20261222.xlsx",
  "size": 58213,
  "templateVersion": "PRODUCT_IMPORT_V1",
  "totalRows": 120,
  "creatable": 80,
  "updatable": 38,
  "invalidRows": 2,
  "errorTotal": 2,
  "headers": {
    "matched": ["商品编码", "商品名称", "品牌", "类目", "标题", "商品图片", "属性"],
    "unknown": [],
    "missing": [],
    "duplicated": []
  },
  "errors": [{"row": 5, "field": "id", "msg": "商品编码为空"}],
  "sample": [{"row": 2, "id": "SKU2001", "name": "示例商品A", "action": "create"}],
  "images": [
    {"imageIndex": 0, "filename": "image1.png", "anchorRow": 2, "productId": "SKU2001", "status": "matched"},
    {"imageIndex": 1, "filename": "image2.png", "anchorRow": 3, "productId": "", "status": "ambiguous"}
  ],
  "imageBindingRequired": true
}
```

文件级错误返回 `400 {ok:false, error, details}`；401 未授权；404 文件不存在；413 超过 10MB/行数；503 文件服务或数据库不可用。

### 3. 确认导入

`POST /api/products/import`，Header `X-Admin-Token`。

```json
{
  "fileId": 12,
  "mode": "upsert",
  "imageBindings": [{"imageIndex": 1, "productId": "SKU2002"}]
}
```

返回：

```json
{
  "ok": true,
  "importId": "IMP-20261222-0001",
  "fileId": 12,
  "filename": "商品导入20261222.xlsx",
  "fileUrl": "/api/file/download?id=12",
  "total": 120,
  "created": 80,
  "updated": 38,
  "failed": 2,
  "status": "partial",
  "errorTotal": 2,
  "errors": [{"row": 5, "field": "id", "msg": "商品编码为空"}]
}
```

### 4. 导入记录

- `GET /api/products/import/records?page=1&size=10` → `{items, total, page, size}`
- `GET /api/products/import/records/detail?id=IMP-20261222-0001` → 批次详情 + 错误明细（`errors` 最多 500 条，附 `errorTotal`）

## 实现要点

- **严格表头校验**：固定 6 个基础列（商品编码、商品名称、品牌、类目、标题、商品图片）必须齐全；其余非空表头作为动态属性列，列名即属性名、单元格值为属性值；旧版单列“属性”继续兼容。缺少固定列、重复表头、有数据无列名均文件级拒绝；只读第一张表，表头必须在第 1 行。
- **预览与确认复用同一解析函数**：`parse_import_workbook()` 返回 `{ok, fileError, headers, totalRows, creatable, updatable, invalidRows, errors, errorTotal, sample, parsedRows, images}`；确认导入重新解析并再次执行全部校验。
- **行级校验**：空行跳过；商品编码必填/≤64/无空白字符/文件内唯一；新增需商品名称；更新需至少一个非空字段且空单元格不覆盖；属性片段解析失败、属性名超长或属性值超 TEXT 上限记异常；字段长度限制按规格。
- **治理结果失效**：
  - 先读取更新前商品基础字段、图片引用与 `source=import` 属性（含品牌）做比较。
  - 导入新增商品：治理字段默认空，直接为未治理。
  - 已存在商品且本次导入任意可更新字段、属性或图片有实际变化：更新后清空 `category_code/category_name/category_path`、`std_title/title_status`，`title_version=0`，并删除该商品 `source != 'import'` 的 `product_attrs`，保留导入属性，统一回到未治理。
  - 整行所有可更新字段、属性、图片都与当前值一致：不算实际更新，不改商品、不清空治理结果。
  - 导入不执行类目映射、标题生成、属性提取与治理审核；后续治理按最新商品信息一步生成最终结果，若传入信息完整且无问题可直接审核通过并落库，不完整则先补齐/重挂再通过。
- **图片处理**：
  - 单元格 URL/data URL：外链写 `image_url`；文件服务 URL 解析为 `image_file_id`；data URL 解码 ≤5MB 上传文件服务 `biz_type=product`，写 `image_file_id`；非法格式记行异常。
  - 嵌入图片：当前运行环境未安装 Pillow，`openpyxl` 不会加载图片对象，因此直接解压 xlsx 解析 `xl/drawings` 锚点与 `xl/media` 图片；要求锚点的 `from.row` 对应商品数据行且 `from.col` 落在「商品图片」列，否则标记 `unmatched` 不自动绑定（兼容 OneCellAnchor/TwoCellAnchor/绝对锚点），记录 `imageIndex/filename/row/productId/status`；同行多图只保留首张并提示忽略，整文件单图且仅一个有效行时直接绑定。
  - 预检只识别不落盘；确认时按行上传图片并去重（文件服务按哈希复用）；歧义图片必须由 `imageBindings` 指定归属，否则跳过并提示。
  - 每行只保留一张主图（首张）；更新商品时若没有新图不覆盖原图；写入新图时清理另一种图片字段的旧引用。
- **MySQL 写入事务**：图片上传在数据库事务前完成；事务内依次处理商品 upsert、替换 `source=import` 属性、治理字段失效、插入 `product_import_batch`、写入 `product_import_item` 和 `product_import_error`；任一步失败回滚。上传后的图片文件保留（哈希去重，可重试复用）。
- **批次号**：`IMP-YYYYMMDD-NNNN`，按当天已有序号递增，唯一索引冲突时重试。
- **迁移**：`db.init_db()` 幂等扩表；迁移脚本把旧 `products` 表（或 `products.example.json` 首次种子）迁移到新字段，旧 `attrs` 拆到 `product_attrs`；不修改原 `products.example.json` 作为只读种子。
- **`product_center` 适配**：列表/详情/治理所需的数据访问改为 `db` 模块提供的 MySQL 查询与写入接口；治理运行态文件后续另立规格迁移。
- **前端**：上传前检查扩展名 `.xlsx` 与大小 10MB；无口令统一提示；预览展示表头问题/统计/错误/图片匹配；歧义图片提供下拉选择商品编码；失败明细 CSV 前端生成并下载。
- **兼容**：旧 `POST /api/products/import {filename, content}` 保留一个迭代且标记 deprecated，内部走新解析但需 MySQL 落库；不写运行态 JSON。

## 版本推进

- 实现完成后：商品中心 `ITEM1.0.0.7` → `ITEM1.0.0.8`；前端 `FRONT1.0.0.3` → `FRONT1.0.0.4`。
- 同步更新 `docs/版本基线.md`、`selfhosted/baseline.py`、`selfhosted/check_separation.py`，运行 `baseline.py`、`check_separation.py`、`check_file.py` 通过。

## 回退办法

- 代码回退：恢复 `file_service.py`、`db.py`、`migrate.py`、`product_center.py`、`product_service.py`、`ProductsView.vue`、`api.js` 至实现前提交，删除新增导入模块与 `ProductImportModal.vue`。
- 数据回退：导入记录、行结果与错误表按批次号清理；商品按批次在 `product_import_item` 中记录的新增/更新行回退，或恢复数据库备份；原始 Excel 与图片文件保留在文件服务，可按需清理。
- 功能兜底：关闭入口并保留旧版 `content` 接口一个迭代；数据库不可用时接口明确 503，不降级 JSON。