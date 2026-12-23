# 035 本体导入

编号：035
所属模块：商品中台 / 本体标准
状态：已上线
依赖：024 文件服务、034 商品治理后端

## 背景

034 商品治理、商品详情和客服品类检索都读取 MySQL `ontology` 表作为本地类目库和属性模板来源。目前本体数据只能通过脚本/手工导入，业务侧更新本体表后没有页面入口，存在两个问题：

- 线上 `ontology` 仍可能是旧版本（当前 3292 条，而业务源表有 5976 个类目、87,822 条属性模板）。
- 本体表更新后无法在后台看到改了什么、是否有类目/属性被删除、是否影响已挂类目的商品，也没有自动备份和回退能力。

本规格定义「本体标准页上传本体 Excel → 预检差异 → 确认整表更新」的完整链路。

## 目标

- 在本体标准页提供「导入本体」按钮，像商品导入一样支持选择/拖拽 `.xlsx`、预检、确认更新。
- 一份 Excel 内含类目池、属性池、单位池、品牌池、属性主数据，上传后解析并生成与当前线上本体的差异报告。
- 预检不写库；确认才在一个 MySQL 事务中整表替换 `ontology`，并自动备份旧本体、清 Redis 缓存、记录导入批次。
- 预检必须把“删除/变更的类目和属性模板”和“受影响商品数”明确展示，避免误覆盖。
- 支持查看导入记录、下载原文件、回滚到上一版本体。

## 范围

包含：

- 文件服务新增业务类型 `ontology_import`，只接受 `.xlsx`，单文件上限 30MB。
- 解析 Excel 工作表：
  - `A 类目池`：类目编码、一~四级、完整路径、建模深度
  - `B 属性池`：类目编码、属性名称、属性类型、必填档位、属性值、属性说明、属性代码
  - `C 单位池`、`D 品牌池`、`E 属性主数据`：用于计数与标准属性信息补充
- 预检接口：返回识别统计、类目/属性模板差异、错误行、告警、影响商品数。
- 确认接口：事务整表替换 `ontology`，写入导入批次与旧本体备份，清 Redis `cs:ontology`。
- 导入记录列表、详情、回滚接口。
- 前端本体标准页增加导入按钮和导入弹窗，展示上传、预检、确认、结果、导入记录。
- MySQL 新增 `ontology_import_batch`、`ontology_backup` 两张表；`ontology` 表结构保持 `id / category_code / payload` 不变。

不包含：

- 单个类目/单条属性的行级编辑、增量补丁导入：一期只做整表替换。
- 导入审核与多人审批。
- 本体版本管理独立页面：一期只保留导入批次与最近备份回滚。
- 修改商品主数据、自动重跑治理或自动改动已治理商品：本体更新只影响后续治理与展示，已落库商品结果不自动重算。
- `.xls` / `.csv`。

## 用户与入口

角色：运营/商品管理员（持有 `ADMIN_TOKEN`）。

入口：管理后台 → 编排中心 → 本体标准 → 顶部「导入本体」按钮 → 导入弹窗。

弹窗步骤：`1 上传文件 → 2 核对预检 → 3 更新结果`，右上角提供「导入记录」；导入记录内可下载原文件和回滚到该批次之前版本。

## 核心流程

1. 用户在本体标准页点击「导入本体」，选择或拖拽更新后的本体 Excel。
2. 前端校验扩展名与大小，携带 `X-Admin-Token` 上传到文件服务（`biz_type=ontology_import`），拿到 `fileId`。
3. 前端调用预检接口；后端从文件服务读取原文件并解析，对比线上 `ontology`，返回统计、差异、错误、告警和影响商品数，不写任何业务数据。
4. 用户核对预检；若存在阻断级错误则不允许确认；正常时点击「确认更新」。
5. 后端重新读取并校验原文件，在事务内：
   - 把当前 `ontology` 全量复制到 `ontology_backup`（带批次号）；
   - 清空 `ontology`，写入新本体每条类目的 payload；
   - 写入 `ontology_import_batch` 记录；
   - 提交后清除 Redis `cs:ontology` 缓存。
6. 返回结果：批次号、类目数、属性模板数、单位数、品牌数、新增/更新/删除类目数。本体标准列表、治理类目候选、属性模板立即读取新数据，无需重启服务。
7. 如果更新后发现异常，可在导入记录中对最近一次批次执行「回滚到更新前」，事务内用该批次备份恢复 `ontology`，清缓存并记录回滚状态。

## 数据映射

### 类目条目 payload

每个 `ontology` 行对应 `A 类目池` 一条：

```json
{
  "ontologyId": "01.01.001.0001",
  "name": "可重复使用耳塞",
  "categoryCode": "01.01.001.0001",
  "categoryPath": "个人防护>听力防护>耳塞>可重复使用耳塞",
  "synonyms": [],
  "terms": ["可重复使用耳塞", "耳塞", "听力防护"],
  "attrs": [],
  "exclusions": [],
  "disjointWith": [],
  "source": "本体导入：文件名",
  "modelingDepth": "已深化"
}
```

- `name` 取 `四级`，为空时取路径最后一段。
- 同一 `categoryCode` 已存在于旧本体时，保留旧的 `synonyms / terms / exclusions / disjointWith` 中已有内容；新类目按类目名、四级、三级生成去重 `terms`。
- `attrs` 来自 `B 属性池` 同 `类目编码` 的所有行，保持 Excel 顺序。

### 属性模板条目

```json
{
  "name": "材质",
  "attrCode": "STD-xxxx",
  "type": "单选",
  "required": false,
  "values": ["聚氨酯泡棉", "PVC 泡棉", "硅胶", "橡胶", "其他"],
  "examples": [],
  "unit": "",
  "note": "属性说明文本"
}
```

- `type` 保留 `单选 / 多选 / 数值 / 文本`。
- `required`：必填档位等于 `必填` 时为 true，其余 false。
- `values`：属性值用 `; / ；` 分隔且为枚举项时拆成数组；对象引用（`对象引用：...`）不拆枚举，记录 `ref` 字段。
- 数值型从属性值/属性说明中提取“单位引用 C单位池/单位 xxx”或 `单位 mm` 作为 `unit`；示例数写入 `examples`。
- 说明文字写入 `note`，不参与枚举匹配。
- `E 属性主数据` 用于补充属性类型、单位/对象引用和标准属性代码，不单独生成 `ontology` 行。

### 单位池、品牌池

- 读取 `C 单位池`、`D 品牌池` 用于统计展示和导入校验（单位/品牌编码重复提示）；一期不新建单位表/品牌表，不覆盖 `ontology` 之外的业务数据。

## 接口

所有接口前缀 `/api/products/ontology`（由网关按 `/api/products` 转发到 product 服务）。

### POST `/api/products/ontology/import/preview`

鉴权：`X-Admin-Token`。请求：`{ "fileId": 123 }`。

返回：

```json
{
  "ok": true,
  "filename": "商品治理结果.xlsx",
  "size": 8066344,
  "summary": {
    "categories": 5976,
    "attrs": 87822,
    "attrNames": 8870,
    "units": 282,
    "brands": 6270,
    "masterAttrs": 8936,
    "depths": {"已深化": 5266, "基础模板": 710}
  },
  "diff": {
    "added": 3000,
    "updated": 200,
    "unchanged": 2776,
    "removed": 500,
    "attrcountDelta": 20000,
    "removedSamples": [{"code": "...", "name": "..."}],
    "updatedSamples": [{"code": "...", "name": "...", "changes": ["属性模板"]}],
    "addedSamples": [{"code": "...", "name": "..."}]
  },
  "impact": {
    "productsTotal": 1500,
    "boundProducts": 1200,
    "boundToRemoved": 15,
    "boundToChanged": 80
  },
  "errors": [{"sheet": "B 属性池", "row": 100, "field": "类目编码", "msg": "类目编码不存在"}],
  "warnings": [{"sheet": "B 属性池", "row": 101, "msg": "..."}],
  "canCommit": true
}
```

- 阻断级错误（errors）：缺少 `A 类目池` / `B 属性池`、表头缺少关键列、类目编码为空/重复、属性行引用未知类目编码、属性名称为空、类目编码超过 64 字符等。
- `warnings` 不阻断：某类目无属性模板、属性值为空、对象引用行、重复属性说明等。
- `impact` 基于当前 `products` 的 `category_code` 统计：挂载类目在删除列表中的商品数、类目/模板发生变化的商品数；无商品数据时返回 0，不阻断。

### POST `/api/products/ontology/import/commit`

鉴权：`X-Admin-Token`。请求：`{ "fileId": 123 }`。

- 重新解析并校验；有阻断错误返回 400，不写库。
- 成功返回：`{ "ok": true, "batchNo": "ONT-YYYYMMDD-0001", "categoryCount": 5976, "attrCount": 87822, ... }`。

### GET `/api/products/ontology/import/records`

查询参数：`page`、`size`。返回批次列表：批次号、文件名、时间、类目数、属性数、新增/更新/删除数、状态。

### GET `/api/products/ontology/import/records/detail?id=ONT-...`

返回批次详情、差异摘要、错误明细、原文件信息。

### POST `/api/products/ontology/import/rollback`

鉴权：`X-Admin-Token`。请求：`{ "batchNo": "ONT-..." }`。

- 仅允许回滚“已更新且未被回滚”的批次；只允许回滚最近一个成功批次（避免跳过中间版本）；恢复该批次备份、清缓存、记录回滚状态。
- 返回 `{ "ok": true, "batchNo": "...", "restored": 3292 }`。

## MySQL 表

### ontology_import_batch

`id`、`batch_no`、`filename`、`file_id`、`file_hash`、`status`（已更新/已回滚/失败）、`category_count`、`attr_count`、`unit_count`、`brand_count`、`added_count`、`updated_count`、`removed_count`、`summary_json`、`created_at`、`rolled_back_at`。

### ontology_backup

`id`、`batch_no`、`category_code`、`payload`；`batch_no + category_code` 唯一。保存对该批次更新前的 `ontology` 全量副本，用于回滚。

## 权限与安全

- 预检、提交、记录、回滚均要求管理员 token；上传沿用文件服务鉴权。
- 限制 `.xlsx`、30MB、最多 10000 个类目、200000 条属性行。
- 不执行 Excel 公式/宏，只读取单元格值。
- 错误信息不回显服务器路径、数据库连接信息。
- 导入以事务覆盖；解析/写入失败不破坏现有 `ontology`。

## 验收标准

- [ ] 本体标准页有「导入本体」按钮，可上传 Excel 并看到预检结果。
- [ ] 预检不修改 `ontology`、`products` 和缓存；重复预检结果稳定。
- [ ] 确认更新后 `ontology` 条数、属性模板条数与 Excel 一致，Redis 缓存刷新，治理/详情立即读新本体。
- [ ] 差异正确展示新增/更新/删除类目及受影响商品数。
- [ ] 导入记录可查、原文件可下载、最近批次可回滚并恢复更新前数据。
- [ ] 非法文件、缺表、重复编码、未知类目引用被预检拦截并给出明确错误行。
- [ ] 商品库、治理工作台、商品详情接口字段保持兼容。