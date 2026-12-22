# 030 商品主数据（SPU / SKU / 货源）

编号：030
所属模块：商品中心 / 商品主数据
状态：待开发

## 背景

当前商品中心用 `products` 一张表同时承载：

- SKU 级信息：系统 SKU、规格、图片、时间
- SPU 级信息：商品名称、品牌、原类目、本体类目、标准标题、治理状态
- 来源信息：系统 SPU、商品 ID、商品来源、供应商、供应商 SKU、上游 SPU、上游 SKU

现状在“一个系统 SKU 对应一个货源”的样例数据下可以运行，但存在以下问题：

- 同一 SPU 多个 SKU 会重复维护类目、标准标题、治理结果等公共字段
- 一个 SKU 将来对应多个供应商或多个平台货源时，`products` 里一行放不下
- 供应商 SKU、上游 SPU、上游 SKU、来源商品 ID 属于外部编码，不应长期放在商品主表
- `product_attrs` 同时存 SPU 公共属性和 SKU 销售属性，粒度混乱

## 目标

- 将商品主数据拆为 SPU、SKU、货源映射三层，职责清晰
- 动态属性区分 SPU 公共属性与 SKU 销售属性
- 保留现有导入、商品列表、商品详情、对外只读 API 的兼容
- 支持后续多 SKU、多货源、多供应商扩展

## 最终表结构

商品中心最终 8 张表：

1. `product_spu`：商品 SPU
2. `product_sku`：商品 SKU（由现 `products` 表演进）
3. `product_source`：SKU 货源与外部编码
4. `product_attr`：商品属性（区分 SPU / SKU）
5. `product_import_batch`：导入批次
6. `product_import_item`：导入商品行结果
7. `product_import_error`：导入错误明细
8. `ontology`：商品本体类目库

关系：

```
product_spu (系统SPU)
  1 ── n product_sku (系统SKU)
             1 ── n product_source (货源 / 供应商 / 外部编码)

product_spu 1 ── n product_attr (owner_type='spu')
product_sku 1 ── n product_attr (owner_type='sku')
```

`file`、`config` 为公共支撑表，不计入商品中心专用表。

### 1. product_spu

| 字段 | 类型 | 说明 |
|---|---|---|
| `spu_code` | VARCHAR(64) PK | 系统 SPU |
| `name` | VARCHAR(255) | 商品名称 / 款名 |
| `brand_name` | VARCHAR(255) | 品牌名称 |
| `origin_category` | VARCHAR(255) | 原类目 |
| `category_code` | VARCHAR(64) | 本体类目编码 |
| `category_name` | VARCHAR(255) | 本体类目名称 |
| `category_path` | VARCHAR(512) | 本体类目路径 |
| `std_title` | VARCHAR(1024) | 标准标题 |
| `title_status` | VARCHAR(32) | 标题状态 |
| `title_version` | INT | 标题版本，默认 0 |
| `main_image_file_id` | INT NULL | 主图文件 ID，关联 `file.id` |
| `main_image_url` | VARCHAR(1024) | 主图 URL |
| `created_at` | VARCHAR(32) | 创建时间 |
| `updated_at` | VARCHAR(32) | 更新时间 |

索引：

- PRIMARY KEY (`spu_code`)
- KEY `idx_spu_category_code` (`category_code`)

### 2. product_sku

| 字段 | 类型 | 说明 |
|---|---|---|
| `sku_code` | VARCHAR(64) PK | 系统 SKU，对应现 `products.id` |
| `spu_code` | VARCHAR(64) NOT NULL | 关联 `product_spu.spu_code` |
| `sku_name` | VARCHAR(255) | SKU 展示名，可为空 |
| `spec_name` | VARCHAR(255) | 规格名称，例如 `PH05黑色【升级款】` |
| `barcode` | VARCHAR(128) | UPC / 条形码 |
| `sale_unit` | VARCHAR(32) | 销售单位 |
| `image_file_id` | INT NULL | SKU 图文件 ID，关联 `file.id` |
| `image_url` | VARCHAR(1024) | SKU 图 URL |
| `created_at` | VARCHAR(32) | 创建时间 |
| `updated_at` | VARCHAR(32) | 更新时间 |

索引与约束：

- PRIMARY KEY (`sku_code`)
- KEY `idx_sku_spu_code` (`spu_code`)
- CONSTRAINT `fk_sku_spu` FOREIGN KEY (`spu_code`) REFERENCES `product_spu` (`spu_code`) ON DELETE RESTRICT

价格、库存、货期等交易字段不放入商品主数据表，后续另立 SKU 交易/库存表。

### 3. product_source

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | BIGINT AUTO_INCREMENT PK | 自增主键 |
| `sku_code` | VARCHAR(64) NOT NULL | 关联 `product_sku.sku_code` |
| `source` | VARCHAR(64) NOT NULL DEFAULT '' | 商品来源，如京东工业、震坤行、本地商品 |
| `source_product_id` | VARCHAR(64) NOT NULL DEFAULT '' | 来源商品 ID |
| `supplier` | VARCHAR(255) NOT NULL DEFAULT '' | 供应商 |
| `supplier_sku` | VARCHAR(128) NOT NULL DEFAULT '' | 供应商 SKU |
| `upstream_spu` | VARCHAR(128) NOT NULL DEFAULT '' | 上游 SPU |
| `upstream_sku` | VARCHAR(128) NOT NULL DEFAULT '' | 上游 SKU |
| `is_primary` | TINYINT NOT NULL DEFAULT 0 | 是否默认货源 |
| `updated_at` | VARCHAR(32) | 更新时间 |

索引与约束：

- PRIMARY KEY (`id`)
- UNIQUE KEY `uk_source` (`sku_code`, `source`, `supplier`, `supplier_sku`)
- KEY `idx_source_product_id` (`source_product_id`)
- KEY `idx_supplier_sku` (`supplier_sku`)
- KEY `idx_upstream_sku` (`upstream_sku`)
- CONSTRAINT `fk_source_sku` FOREIGN KEY (`sku_code`) REFERENCES `product_sku` (`sku_code`) ON DELETE CASCADE

业务规则：

- 一个 SKU 可以有多条货源记录
- 一个 SKU 最多一条 `is_primary=1` 的默认货源，由代码层保证
- 导入时按唯一键 upsert，不新增字段即可扩展新货源

### 4. product_attr

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | BIGINT AUTO_INCREMENT PK | 自增主键 |
| `owner_type` | VARCHAR(8) NOT NULL | `spu` 或 `sku` |
| `owner_code` | VARCHAR(64) NOT NULL | 对应 `spu_code` 或 `sku_code` |
| `attr_name` | VARCHAR(255) NOT NULL | 属性名 |
| `attr_value` | TEXT NOT NULL | 属性值 |
| `source` | VARCHAR(16) NOT NULL DEFAULT '' | 已有 / 规则提取 / 模型提取 / Excel 导入 / 人工 |
| `sort_order` | INT NOT NULL DEFAULT 0 | 排序 |
| `updated_at` | VARCHAR(32) | 更新时间 |

索引与约束：

- PRIMARY KEY (`id`)
- UNIQUE KEY `uk_attr_owner` (`owner_type`, `owner_code`, `attr_name`)
- KEY `idx_attr_name` (`attr_name`)
- KEY `idx_attr_owner_code` (`owner_code`)

属性归属：

- SPU 公共属性：品牌、型号、材质、电池容量、屏幕尺寸等
- SKU 销售属性：颜色、尺寸等
- 导入的 `规格名称` 直接放 `product_sku.spec_name`，不再作为动态属性存储

### 5~7. 导入记录表

保留现有 `product_import_batch`、`product_import_item`、`product_import_error` 结构，将 `product_import_item.product_id` 语义对齐为 `sku_code`。

### 8. ontology

保留现有 `ontology`，继续承载本体类目与类目属性模板。

## 迁移方案

1. `products` 数据迁移为 `product_sku`：
   - `products.id` → `sku_code`
   - 按 `system_spu` 生成 `product_spu`；`system_spu` 为空的历史商品用 `sku_code` 兜底作为 `spu_code`
   - `products` 中 7 个来源字段迁到 `product_source`，每条 SKU 生成一条 `is_primary=1` 的货源记录；来源字段全空的旧商品不生成货源记录
2. 部分字段归属调整：
   - 商品名称、品牌、原类目、本体类目、标准标题、标题状态 → `product_spu`
   - 规格名称、条码、销售单位、SKU 图 → `product_sku`
3. `product_attrs` 迁移为 `product_attr`：
   - 品牌迁到 `product_spu.brand_name`，不再保留重复的品牌属性
   - `规格名称` 迁到 `product_sku.spec_name`
   - 其余属性按 SPU 公共属性 / SKU 销售属性分流
4. 旧 `product_images`（key/data_url 存根）不保留为最终主表，图片统一使用 `file` 表 + URL；后续如要多图画廊再新增 `product_image`
5. 列表、详情、导入接口切换为关联读取；过渡期可保留 `products` 旧字段作为只读投影，切换完成后再下线

## 接口与兼容

- 商品详情接口保持现有顶层字段兼容：`systemSpu`、`sourceProductId`、`source`、`supplier`、`supplierSku`、`upstreamSpu`、`upstreamSku` 默认取 `is_primary=1` 的货源
- 后续详情接口可增加 `spu`、`sku`、`sources[]` 结构；对外只读 API 按 028 版本策略演进
- Excel 导入模板保持现状的一行一个 SKU，多出的 7 个来源列映射写入 `product_source`

## 验收清单

- [ ] `product_spu`、`product_sku`、`product_source`、`product_attr` 建表完成
- [ ] 现有 1500 条商品迁移后，列表与详情展示不丢失
- [ ] 同一 SPU 多 SKU 不重复存品牌、类目、标准标题、治理结果
- [ ] 同一 SKU 可保存多条 `product_source`，并可指定默认货源
- [ ] 导入模板不变，导入后 SPU、SKU、货源正确落库
- [ ] 商品列表、详情页、对外只读 API 字段兼容
- [ ] 历史无来源商品详情页来源字段继续显示“—”

## 暂不包含

- 多图画廊 `product_image`
- 品牌主数据 `brand`、供应商主数据 `supplier`
- 价格、库存、货期等交易/库存表
- 治理任务流正式落库（当前仍按配置/状态存在 `config`）