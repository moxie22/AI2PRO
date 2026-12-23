# 025 商品导入

编号：027
所属模块：商品中台 / 商品导入
状态：待评审

## 背景

商品中台现有 Excel 导入由前端读取整份文件转 base64、直接塞进 `/api/products/import` 请求体，商品与导入记录落在代码目录下的运行态 JSON（`products.json`、`product_imports.json`）：

- 原文件不入库，导入后无法追溯当时上传的是哪份表。
- 没有预检步骤，表头写错、编码重复往往点完才知道。
- 运行态商品数据放代码目录，JSON 整份读写，商品量大时不适合作为长期主数据存储。
- 文件服务（规格 024）已具备上传、下载、去重与 MySQL `file` 元数据能力，可以承担原始 Excel 和商品图片存储。

本规格只负责商品中台第一块功能：通过 Excel 导入商品。列表、详情、只读 API、商品治理另立规格。

## 目标

- Excel 原文件先上传文件服务留档，商品导入以 `fileId` 为入口。
- 导入后的商品数据、属性、导入批次、行结果和失败明细全部落 MySQL，不再写入代码目录 JSON。
- 导入拆成「上传 → 预检预览 → 确认导入 → 查看结果」四步，预览不写业务数据，确认才落库。
- Excel 结构严格校验：表头必须匹配标准商品模板，不能随便上传任意 Excel 就解析。
- 支持 URL、文件服务地址、旧图片库 key、data URL 与 Excel 嵌入图片：统一转成图片引用；文件本体进文件服务，商品表只存引用。
- 导入只维护商品传入信息，不做导入审核；最新传入的商品信息就是标准。通过导入新增或实际更新的商品一律视为未治理，旧治理结果全部清空，后续由治理按最新数据一步生成最新结果。
- 导入结果和原文件可追溯：保存批次、行结果和错误明细，可查详情、失败明细并下载原文件。

## 范围

包含：

- 标准 Excel 模板下载（沿用现有模板，补充模板版本与填写约束）
- 文件服务支持 `.xlsx` 上传与 `product_import` 业务类型
- 商品导入严格模板校验：固定 6 个商品基础列表头 + 动态属性列（属性名做列名、属性值填在单元格），重复列/缺固定列拒绝；行级字段校验
- 商品导入预检接口（不写库，返回新增/更新/异常统计、行级错误与图片匹配结果）
- 商品导入确认接口（MySQL 事务写入商品、属性、批次、行结果、错误明细）
- 导入后治理结果失效规则：通过导入新增或实际更新的商品一律回到未治理，清空旧治理结果，等待治理按最新信息重新处理
- 商品图片处理：外链 URL、文件服务 URL、旧图片库 key、data URL 转存、Excel 嵌入图片解析与匹配
- 导入记录列表、详情、行结果、错误明细与原文件下载
- 商品库页导入弹窗：上传、预览、确认、结果、失败明细 CSV、导入记录
- MySQL 表扩展与迁移：`products`、`file`、`product_attrs`、`product_import_batch`、`product_import_error`、`product_import_item`
- 权限校验、文件大小/行数/字段长度限制、文件服务和数据库不可用提示

不包含：

- 自动把“类目”列挂载到本体类目：Excel 的“类目”只保留为原类目，治理时按最新数据重挂
- 导入审核、待审核队列、变更审批
- 多轮治理迭代状态：治理按最新商品信息一次生成最新结果
- 商品多图画廊：本期只存一张主图；需要多图时另立规格新增商品图片关联表
- 大批量异步导入、队列、断点续传：单次限制 5000 行，超过直接拒绝
- `.xls`、`.csv`：只支持 `.xlsx`
- 导入撤销/整批回滚
- ERP、供应商系统自动同步
- `products.example.json` 之外的其他 JSON 运行态商品存储

## 用户与入口

角色：运营/商品管理员（持有 `ADMIN_TOKEN`）。

入口：管理后台 → 商品中心 → 商品库 → 顶部「导入 Excel」按钮 → 打开导入弹窗。

弹窗顶部步骤条「1 上传文件 → 2 核对预览 → 3 完成导入」，右上角提供「导入记录」页签。

## 核心流程

1. 用户下载标准 Excel 模板并填写。
2. 前端校验扩展名与大小后，携带 `X-Admin-Token` 上传 `.xlsx` 到文件服务，业务类型 `product_import`。
3. 上传成功返回 `fileId`；前端调用预检接口，后端从文件服务读取原文件，执行文件级严格校验、行级校验、图片识别与匹配，返回统计、错误与图片匹配结果，不写 MySQL 业务表、不写商品数据。
4. 用户核对预览无误、必要时确认图片归属后点击「确认导入」；后端重新读取原文件并校验，有效行与图片写入，商品、属性、批次、行结果、错误明细在 MySQL 事务中落库。
5. 导入更新商品最新传入信息；通过导入新增或实际更新的商品同时清空全部旧治理结果，统一回到未治理状态。
6. 结果页展示新增、更新、失败数量；可导出失败行 CSV、刷新商品列表、继续导入。
7. 「导入记录」按时间展示历史批次，可看详情、行结果、失败明细并下载原文件。
8. 后续由商品治理基于最新商品信息一步生成最新类目、标题和属性治理结果并落库；导入不再另做审核流程。

## 功能需求

### FR-01 模板下载

- 沿用 `GET /api/products/template` 下载 `products_import_template.xlsx`。
- 第一张工作表为数据页，第 1 行固定 6 个基础列：商品编码、商品名称、品牌、类目、标题、商品图片；随后为 7 个选填来源保留列：系统SPU、商品ID、商品来源、供应商、供应商SKU、上游SPU、上游SKU；商品属性按列填写，属性名称作为列名放在来源保留列后面，本行商品的属性值填在对应单元格；「填写说明」放在第二张工作表。兼容旧版单列“属性”格式。
- 模板附「填写说明」页，只保留必要的填写提示：仅支持 `.xlsx`、单文件 ≤10MB、最多 5000 行数据、表头不可改名、商品编码必填且不重复、新增商品名称必填、其余列选填；来源保留列为选填。
- 兼容旧模板表头：`图片链接`、`主图`、`图片` 作为固定别名映射到「商品图片」字段；新下载模板统一使用「商品图片」列。
- 模板内标识模板版本（`PRODUCT_IMPORT_V1`），用于后续模板升级提示；本期校验以固定基础列表头 + 动态属性列为准。

### FR-02 上传文件到文件服务

- 文件服务新增业务类型 `product_import`，落盘目录 `files/product_imports/`，元数据沿用 MySQL `file` 表。
- 文件服务白名单新增 `.xlsx`，MIME 为 `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`。
- 上传接口 `POST /api/file/upload`，请求体 `{biz_type:"product_import", original_name, data:"<base64>"}`，需 `X-Admin-Token`。
- 单文件上限 10MB，超限返回 413/明确错误，不落盘。
- 相同内容按内容哈希去重，重复上传复用原文件记录并返回 `duplicated:true` 与已有 `fileId`。
- 非 `.xlsx` 返回 400；`FILE_SERVICE=off` 或文件服务不可用返回 503。

### FR-03 Excel 文件级严格校验

以下任一不满足，整份文件判失败，返回明确错误，不进入确认导入、不写任何数据：

- 文件为合法 `.xlsx`，非损坏、非加密、非空；大小 ≤10MB。
- 只读取第一张工作表；第 1 行必须是表头；必须存在至少 1 行非空数据。
- 表头按固定白名单和别名识别：
  - 基础固定列：`商品编码`（别名：`系统SKU`）、`商品名称`、`品牌`、`类目`、`标题`、`商品图片`（别名：`图片链接`、`主图`、`图片`）、`属性`。
  - 来源保留列：`系统SPU`、`商品ID`、`商品来源`、`供应商`、`供应商SKU`（别名：`供应商SKU编码`）、`上游SPU`、`上游SKU`。来源保留列全部选填，不是动态属性。
- 表头去除首尾空格后比对；忽略最右侧完全空白的列。前 6 个基础列必须齐全（商品编码、商品名称、品牌、类目、标题、商品图片）；其余非空表头按保留列识别，未命中的作为属性列（列名即属性名），也可选保留旧版“属性”单列。缺少基础列、重复表头（含标准名与别名同时出现，或两个同名属性列）整份拒绝并列出具体列名；某列有数据但第 1 行无列名也整份拒绝。
- 数据行数 ≤5000 行（不含表头）；超过直接整份拒绝，提示拆分文件，不截断导入。
- 空行跳过，不计入总行数。

### FR-04 行级字段校验

- 商品编码：必填；去首尾空格；长度 1–64；不允许换行、控制字符和空白字符；文件内重复时首条有效，后续行记异常。
- 商品名称：新增商品时必填；更新商品时为空表示不修改；长度 ≤255。
- 品牌列：可为空；去首尾空格；长度 ≤255。品牌不入 `products` 基础字段，统一写入 `product_attrs` 属性「品牌」（`source=import`）。属性列中也写了品牌时，以属性列为准。
- 类目：可为空；长度 ≤255。
- 标题：可为空；长度 ≤1000。
- 来源保留列：均可为空；去首尾空格；`系统SPU`、`商品ID`、`商品来源` 长度 ≤64，`供应商` 长度 ≤255，`供应商SKU`、`上游SPU`、`上游SKU` 长度 ≤128；超长记行异常。
- 商品图片：可为空；长度 ≤1000；合法取值：`http://`/`https://` 外链、`/api/file/download?id=<正整数>` 文件服务地址、现有 `product_images` 中存在的旧图片库 key、`data:image/...;base64`。其他格式、文件服务 id 不存在、旧图片库 key 不存在或不支持的 data URL 记异常。
- 属性：可为空；非空时需能提取出“属性名:属性值”，支持中英文冒号、等号；多个属性可用分号、换行、逗号、顿号、竖线或空格分隔；空片段忽略，存在无法解析或属性名为空的片段时该行记异常，不再静默忽略。属性名长度 ≤255，属性值不超过 MySQL `TEXT` 可存上限（65535 字节），超出记行异常。
- 新增商品：商品编码 + 商品名称必填。
- 更新商品：该行至少要有一个非空可更新字段，否则记“无有效更新内容”。
- 库中已存在相同商品编码（包括整行内容与库中完全一致）均按「可更新」处理，不算异常；确认后按最新传入信息更新，不新增重复商品。
- 行级异常跳过该行，其余有效行继续导入；每行错误结构 `{row, field, msg}`，`row` 为 Excel 实际行号（表头为第 1 行）。

### FR-05 图片处理

图片文件统一由文件服务存储（`biz_type=product`，目录 `files/products/`），元数据存 MySQL `file` 表；`products` 不存二进制/base64：

- `products.image_file_id`：关联 `file.id`，用于文件服务图片。
- `products.image_url`：保存外链 URL 或旧图片库 key。
- 读取商品图片时：`image_file_id` 有值则返回 `/api/file/download?id=<id>`；否则返回 `image_url`。

支持四类来源：

1. **外链 URL**：`http://`、`https://` 开头，直接写入 `products.image_url`；外链失效由使用方承担，本期不做自动转存。
2. **文件服务 URL**：解析 `/api/file/download?id=<N>`，校验 `file.id=N` 存在后写入 `products.image_file_id=N`，清空 `image_url`。
3. **旧图片库 key**：存在于现有 `product_images` 映射时，写入 `products.image_url=key`，清空 `image_file_id`；新建/更新不新写图片库 key。
4. **data URL**：确认导入时解码，单张 ≤5MB，上传文件服务 `biz_type=product`，成功后将 `products.image_file_id` 指向新文件，清空 `image_url`；不把 base64 写入 MySQL 商品表。

Excel 嵌入图片（直接插入工作表的图片对象）：

- **必须放在对应商品行的「商品图片」列单元格内**：解析 xlsx 中的图片文件与 drawing 锚点，同时校验锚点行号对应商品行、锚点列号对应「商品图片」列（含表头别名列），才允许自动匹配；放在其他列或其他区域的图片视为 `unmatched`，不自动绑定。
- 支持 jpg/jpeg/png/webp/gif，单张 ≤5MB。
- 每行一张图：作为该商品主图上传文件服务，`products.image_file_id` 写新文件 id；同一图片按文件哈希去重。
- 每行多张图：本期只取第一张作为主图，其余图片忽略并在预览提示“仅保留首张主图”。
- 整个文件只有一张嵌入图且只有 1 条有效商品行：直接绑定该商品。
- 存在多行商品但悬浮图片无法定位到具体行：预检返回 `ambiguous`，要求用户在预览中选择归属商品后才可确认导入；未选择则该图片不入库并提示。
- 图片锚点落在无商品编码/异常行：返回 `unmatched` 错误，不静默绑定。
- 预检不落盘图片；确认导入时完成图片上传与绑定，图片上传失败的行按行异常处理，其余有效行继续。
- 商品图片字段为空且没有嵌入图时：新增商品 `image_file_id=NULL`、`image_url=''`；更新商品不覆盖原图。
- 更新商品时本次解析出新图片：以新图片覆盖，并按新图片来源类型同步设置 `image_file_id`/`image_url`，不能出现旧 `image_file_id` 覆盖新 `image_url` 的情况。

### FR-06 导入预检

- 接口 `POST /api/products/import/preview`，需 `X-Admin-Token`，请求体 `{fileId}`。
- 后端经文件服务读取原文件，校验文件记录存在且 `biz_type=product_import`、扩展名 `.xlsx`、大小 ≤10MB。
- 执行 FR-03 文件级校验、FR-04 行级校验、FR-05 图片识别，不写 MySQL 商品/属性/批次/行结果/错误数据，不写图片文件。
- 返回：`{ok, fileId, filename, size, templateVersion, totalRows, creatable, updatable, invalidRows, errorTotal, headers, errors, sample, images, imageBindingRequired}`。
- `totalRows = creatable + updatable + invalidRows`，不含空行；`errorTotal` 为错误消息总数，`invalidRows` 为异常行数。
- `headers` 给出 `matched`、`unknown`、`missing`、`duplicated`；`errors` 最多返回前 50 条并给出 `errorTotal`；`sample` 最多前 10 条；`images` 列出每张识别到的图片索引、文件名、锚点行、匹配到的商品编码、状态（`matched`/`ambiguous`/`unmatched`）。
- 文件级校验失败返回 `400 {ok:false, error, details}`，不返回可导入预览。

### FR-07 确认导入

- 接口 `POST /api/products/import`，需 `X-Admin-Token`，请求体 `{fileId, mode:"upsert", imageBindings:[{imageIndex, productId}]}`；`imageBindings` 仅用于预检提示 `ambiguous` 的图片人工归属，引用不存在的图片索引或商品行返回 400；`mode` 仅支持 `upsert`，其他值返回 400。
- 后端重新读取同一 `fileId` 并执行全部校验，不信任前端预览结果。
- 有效行按商品编码在 MySQL `products` 中 upsert；最新传入信息就是标准，新增和更新均直接落库，不做导入审核：
  - 新增商品：初始化治理字段为空；写入基础字段、来源保留字段与 `source=import` 属性。
  - 更新商品：基础字段 `name`、`category`、`title` 仅非空单元格覆盖；空白单元格不覆盖原值；来源保留字段 `system_spu`、`source_product_id`、`source`、`supplier`、`supplier_sku`、`upstream_spu`、`upstream_sku` 仅非空单元格覆盖；图片按 FR-05 处理；`updated_at` 刷新，`created_at` 保持。
- 品牌/属性更新规则：
  - 属性列有值：解析为完整属性集；若其中没有「品牌」且品牌列有值，则追加「品牌」；确认导入时用该属性集替换该商品的 `source=import` 属性（先删旧的 `source=import` 属性再插入，不动其他来源属性）。
  - 属性列为空、品牌列有值：只新增/更新「品牌」这一条 `source=import` 属性，保留其他属性不变。
  - 属性列和品牌列都为空：不修改属性。
- 更新商品不直接写入治理字段（`category_code`、`category_name`、`category_path`、`std_title`、`title_status`、`title_version`）；是否清空旧治理结果按 FR-08 判断。
- 图片：按 FR-05 处理，先上传图片到文件服务，再将引用写入 `products.image_file_id`/`image_url`；图片处理失败的行计入行异常并跳过该行。确认阶段因图片失败等新增的异常也要写入错误表并计入最终失败数。
- 单事务写入：商品 upsert、属性替换/更新、治理结果失效、批次记录、行结果、失败明细必须同一事务提交；任一步失败整体回滚，返回明确错误，不产生半成品商品。
- 行结果写入 `product_import_item`：每个非空数据行一条，`action` 取值 `create` / `update` / `failed`（失败行 `product_id` 可为空）。
- 返回：`{ok, importId, fileId, filename, fileUrl, total, created, updated, failed, status, errorTotal, errors}`；`total = created + updated + failed`；`status` 规则：
  - `success`：`failed=0`
  - `partial`：`failed>0` 且 `created+updated>0`
  - `failed`：`failed>0` 且 `created+updated=0`
- 文件级校验失败返回 400，不创建批次；确认阶段的行级失败仍创建批次并返回上述结果结构。

### FR-08 导入后的治理结果失效与衔接

- **最新传入信息为标准**：导入只更新商品传入信息和 `source=import` 属性，不直接产出治理结果，也没有审核环节。
- **导入即回到未治理**：
  - 导入新增的商品：治理字段默认空，状态为未治理。
  - 已存在商品且本次导入有任意实际变化（名称、类目、标题、图片、品牌/属性、来源保留字段任一变化）：更新最新传入信息后，清空该商品全部旧治理结果，回到未治理：
    - 清空 `category_code`、`category_name`、`category_path`
    - 清空 `std_title`、`title_status`，`title_version` 重置为 0
    - 删除该商品所有 `source != 'import'` 的治理来源属性，保留导入属性
  - 已存在商品且整行所有可更新字段、属性、图片都与当前值一致：不算实际更新，不改商品、不清空治理结果。
- **治理一步到位**：治理动作以商品当前最新数据为输入，一次生成最新类目、标准标题和标准属性并直接写入最终结果；不保留多轮治理过程状态。若之后再次导入产生实际变化，商品再次回到未治理，下次治理直接以最新数据覆盖生成最新结果。
- **治理审核通过条件**：商品虽然导入后统一回到未治理，但治理时如果最新传入信息完整、符合本体要求且没有问题，可直接审核通过并一步写入最终治理结果，不需要额外补录；传入信息不完整或存在问题时，先走治理补齐/重挂，再审核通过。
- 导入模块只负责更新传入信息与清空旧治理结果，不自动执行类目映射、标题生成、属性提取等治理逻辑，也不执行治理审核；是否在导入完成后自动触发治理由开放问题确认。

### FR-09 导入记录

- 导入批次写入 MySQL `product_import_batch`，行结果写入 `product_import_item`，失败明细写入 `product_import_error`（全部保存，不截断；接口按需限制展示）。
- 批次号 `IMP-YYYYMMDD-NNNN`，唯一约束；按天递增，冲突重试。
- 接口 `GET /api/products/import/records?page=1&size=10`：按时间倒序分页返回导入批次列表与总数；每条包含总数、新增、更新、失败、状态。
- 接口 `GET /api/products/import/records/detail?id=IMP-...`：返回批次详情、行结果统计与错误明细（错误明细最多 500 条，同时返回 `errorTotal`）。
- 记录中的原文件通过 `GET /api/file/download?id=<fileId>` 下载；原文件被删除时批次记录仍可查，`file_id` 置空，按批次保存的 `filename` 展示，下载提示文件不存在。
- 列表展示：时间、文件名、总数/新增/更新/失败、状态、操作（查看详情、下载原文件）。

### FR-10 权限与异常处理

- 上传、预检、确认导入均校验 `X-Admin-Token`；缺失或错误返回 401，前端提示先填写管理员口令。
- 文件服务不可用返回 503；MySQL 不可用返回 503，不降级写 JSON。
- Excel 损坏、加密、无工作表、表头不合规、超过 5000 行均返回明确错误且不写数据。
- 旧版 `POST /api/products/import {filename, content}` 兼容保留一个迭代并标记 deprecated，仅用于回退，不再写 JSON 商品文件。

## 界面设计

- 导入弹窗宽度约 760px，顶部步骤条 + 右上角「导入记录」切换。
- 第一步：模板下载、文件选择/拖拽、约束说明、已选文件信息、「开始校验」。
- 第二步：表格列识别结果（已识别列/缺少固定列/重复列）、统计卡（总行数/可新增/可更新/异常行）、异常表、图片匹配表（行号/图片文件名/匹配商品/状态；歧义图片可选择归属商品）；按钮「返回重选」「确认导入」。
- 第三步：结果摘要（新增/更新/失败）、失败明细与「导出失败明细 CSV」、「完成」「继续导入」。
- 导入记录：分页表格 + 详情弹窗（统计、行结果与错误表）+「下载原文件」。
- 未填口令时统一提示填写管理员口令，不发送写请求。

## 接口汇总

| 方法 | 路径 | 说明 | 口令 |
|---|---|---|---|
| GET | `/api/products/template` | 下载 Excel 模板（沿用） | 否 |
| POST | `/api/file/upload` | 上传 `.xlsx`（`product_import`）或图片（`product`）（扩展/沿用） | 是 |
| GET | `/api/file/download?id=` | 下载原文件/图片（沿用） | 否 |
| POST | `/api/products/import/preview` | 严格预检，返回统计、错误与图片匹配 | 是 |
| POST | `/api/products/import` | 按 `fileId` 确认导入（MySQL 事务，同步失效旧治理结果） | 是 |
| GET | `/api/products/import/records` | 导入批次分页列表 | 否 |
| GET | `/api/products/import/records/detail?id=` | 导入批次详情与错误 | 否 |

## 数据库设计

### 扩展 `file`

- 将 `biz_type` 从 `VARCHAR(16)` 扩展为 `VARCHAR(32)`，以容纳 `product_import`。
- 其余字段不变；原 Excel 通过 `biz_type=product_import` 关联，商品图片通过 `biz_type=product` 关联。

### 扩展 `products`

原表字段 `id, name, category, title, brand, attrs, image` 中，`brand`、`attrs`、`image` 仅作为旧数据兼容列保留，不再作为新逻辑写入源；新增/迁移后的字段如下：

- 主键：`id` VARCHAR(64) 商品编码
- 基础字段：`name`、`category`、`title`
- 来源字段：`system_spu` VARCHAR(64)、`source_product_id` VARCHAR(64)、`source` VARCHAR(64)、`supplier` VARCHAR(255)、`supplier_sku` VARCHAR(128)、`upstream_spu` VARCHAR(128)、`upstream_sku` VARCHAR(128)，均默认空字符串
- 图片字段：`image_file_id` INT NULL（外键 → `file.id`，ON DELETE SET NULL）、`image_url` VARCHAR(1024)
- 治理字段：`category_code`、`category_name`、`category_path`、`std_title`、`title_status`、`title_version`（默认 0）
- 追溯字段：`created_at`、`updated_at`（格式 `YYYY-MM-DD HH:MM:SS`）
- **`brand` 不再作为商品基础字段**：迁移时把原 `products.brand` 转为 `product_attrs` 的属性「品牌」；对外接口原 `brand` 返回值可从属性「品牌」派生以保持兼容
- 索引：`idx_products_category_code(category_code)`、`idx_products_image_file(image_file_id)`

### 新增 `product_attrs`

`id` BIGINT 自增主键、`product_id` VARCHAR(64)（外键 → `products.id`，ON DELETE CASCADE）、`attr_name` VARCHAR(255)、`attr_value` TEXT、`source` VARCHAR(16)、`sort_order` INT、`updated_at` VARCHAR(32)；唯一约束 `(product_id, attr_name)`；索引 `idx_attr_name(attr_name)`。品牌作为普通属性保存在本表，例如 `attr_name=品牌`、`attr_value=OPPO`、`source=import`。

### 新增 `product_import_batch`

`id` BIGINT 自增主键、`batch_no` VARCHAR(32) 唯一、`file_id` INT NULL（外键 → `file.id`，ON DELETE SET NULL）、`filename`、`file_hash`、`mode`、`total`、`created`、`updated`、`failed`、`status`、`error_total`、`created_at`；索引 `idx_import_created_at(created_at)`、`idx_import_file(file_id)`。

### 新增 `product_import_item`

`id` BIGINT 自增主键、`batch_id` BIGINT（外键 → `product_import_batch.id`，ON DELETE CASCADE）、`product_id` VARCHAR(64) NULL（外键 → `products.id`，ON DELETE SET NULL）、`action`（`create`/`update`/`failed`）、`row_no`；索引 `batch_id`、`product_id`。

### 新增 `product_import_error`

`id` BIGINT 自增主键、`batch_id` BIGINT（外键 → `product_import_batch.id`，ON DELETE CASCADE）、`row_no` INT、`field` VARCHAR(64)、`message` VARCHAR(500)；索引 `batch_id`。错误明细通过 `batch_id` 关联批次，不使用 `batch_no`。

### 迁移规则

- DDL 纳入 `db.py`，迁移纳入 `migrate.py`，幂等执行。
- `products.example.json` 仅作为首次初始化演示数据种子，不再作为运行态写入文件；`products.json`、`product_imports.json` 不再生成。
- 旧 `products` 表已有数据迁移到新字段：旧 `image` 复制到 `image_url`；旧 `attrs` 拆分迁移到 `product_attrs`；原 `products.brand` 迁移为属性「品牌」后不再作为基础字段写入。
- 旧列 `products.brand`、`products.attrs`、`products.image` 迁移后保留，待所有功能切换完成后再另立迁移清理。
- 原文件：文件服务磁盘 `files/product_imports/<sha256>.xlsx` + MySQL `file` 表；商品图片：`files/products/<sha256>.<ext>` + MySQL `file` 表。

## 验收清单

- [ ] 文件服务支持 `.xlsx` 与 `product_import` 业务类型，原文件落盘 `files/product_imports/`；非 `.xlsx`、超过 10MB 被拒绝；重复上传复用 `fileId`。
- [ ] 随机/非标准工作表：缺少固定列、重复表头、无数据行、超过 5000 行均整份拒绝且不写任何数据；标准模板（6 个固定列 + 属性列）可正常预检；旧版单列“属性”仍兼容。
- [ ] 行级校验覆盖空商品编码、文件内重复编码、新增缺商品名称、更新无有效字段、属性格式错误、属性长度超限、字段超长；异常行跳过、有效行可导入。
- [ ] 预检不写 MySQL 商品/属性/批次/行结果/错误数据，不写图片文件；返回统计、错误和图片匹配结果。
- [ ] 确认导入在 MySQL 单事务写入商品、属性、批次、行结果、错误明细；失败整体回滚。
- [ ] 所有商品重复导入直接按最新传入信息更新，无需导入审核；空单元格不覆盖原值。
- [ ] 导入新增或实际更新的商品，统一清空类目/标题治理字段并删除治理来源属性，状态回到未治理；整行无实际变化的商品不清空治理结果。
- [ ] 导入后商品治理基于最新商品信息一次生成最新类目、标题和属性结果并落库；再次导入改动治理依据后旧治理结果再次失效。
- [ ] Excel 外链 URL 写入 `products.image_url`；文件服务 URL 解析为 `products.image_file_id`；data URL 解码上传文件服务后只存 `image_file_id`；更新图片时不会残留旧引用。
- [ ] 品牌列和属性列按规则写入/更新 `product_attrs`；属性列品牌优先于品牌列；属性为空时只更新/新增品牌，不覆盖其他属性。
- [ ] Excel 嵌入单张图片能按锚点行匹配商品并上传文件服务，`products.image_file_id` 指向新文件；无锚点歧义时预检提示并支持手动选择归属。
- [ ] 导入批次列表、详情、行结果、失败明细与下载原文件可用；删除原文件后记录仍可查、下载有提示。
- [ ] 商品库页导入弹窗完成上传 → 预览 → 确认 → 结果流程，支持失败 CSV 导出、商品列表刷新、导入记录查看。
- [ ] 未填口令返回 401；文件服务或 MySQL 不可用返回 503 且不写 JSON 兜底。
- [ ] 数据库迁移脚本可重复执行，旧商品与属性迁移成功；规格 022/024 校验通过，版本基线按实现时规则推进并同步文档。

## 参数与限制

| 项目 | 默认值 | 说明 |
|---|---|---|
| 支持格式 | `.xlsx` | `.xls`/`.csv` 不支持 |
| 文件大小 | 10MB | 超过拒绝 |
| 数据行数 | 5000 行 | 不含表头，超过整份拒绝 |
| 模板列 | 固定 6 个基础列 + 动态属性列 | 缺基础列/重复列整份拒绝；旧版“属性”列兼容 |
| 属性填写 | 属性名做列名，属性值填本行单元格 | 空单元格忽略；属性值超长记行异常 |
| 预检错误展示 | 前 50 条 | 页面结果前 200 条；错误表全量入库 |
| 导入记录分页 | 10 条/页 | 可选 10/20/50 |

## 开放问题

- 外链图片是否需要“导入时自动下载转存文件服务”的可选开关，待负责人确认。
- 导入记录和原文件保留周期、清理策略待负责人确认。
- 导入改动治理依据导致旧治理结果失效后，是导入完成自动触发一次治理，还是等用户在商品治理模块手动执行：当前设计只失效、不自动触发，待负责人确认。