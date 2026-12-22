# 026 商品对外 API

编号：028
所属模块：商品中台 / 商品对外只读 API、编排中心 / query_products 工具
状态：待评审

## 背景

商品中台已有商品库和治理能力，但现有 `GET /api/products`、`GET /api/products/detail` 主要服务后台页面，接口契约没有区分“对外读取”和“后台管理”，也缺少面向外部系统的批量查询、按更新时间增量同步、标准错误返回和独立接口说明。外部业务系统接入时只能参考后台参数拼接口，字段含义和鉴权方式都不够稳定。

## 目标

- 商品中台提供一组独立、稳定、只读的商品读取 API，外部系统可以分页查询、查看详情和按编码批量读取商品。
- 列表默认返回全部商品，不按治理状态过滤；已治理商品返回当前最新的治理结果（标准类目、现行属性、标准标题），未治理商品返回导入时的原始数据；不返回治理前的历史快照。
- 编排中心现有 `query_products` 工具复用同一套对外只读商品读取能力，客服对话调用工具即可读取商品编码、品名、品牌、类目、标准类目、标题、标准标题与属性。
- 外部 API 使用统一返回信封和明确的错误码，字段只包含商品对外读取需要的商品信息与属性。
- 支持通过 `PRODUCT_API_KEY` 配置读取密钥；配置后必须携带 `X-API-Key` 或 `Authorization: Bearer`，未配置时只读开放。
- 商品图片返回可直接访问的绝对地址，便于外部系统展示。
- 提供可直接交接给外部系统的接口文档，不修改现有后台页面与写入接口的调用方式。

## 范围

包含：

- 对外只读 API：`GET /api/products/open`、`GET /api/products/open/products`、`GET /api/products/open/products/detail`、`GET /api/products/open/products/batch`。
- 列表支持分页、关键词、品牌、原始类目、标准类目、挂载状态、治理状态、更新时间范围筛选，以及可选返回属性明细。
- 详情和批量查询返回完整属性；批量最多 100 个商品编码。
- 网关透传 `X-API-Key`、`Authorization` 与转发地址头，响应 CORS 允许新增请求头。
- 配置项 `PRODUCT_API_KEY`，支持 `.env.example` 与容器编排环境注入。
- 对外接口文档 `docs/商品对外API.md`。
- 编排中心 `query_products` 工具接入对外只读商品读取逻辑，供客服对话按商品编码、关键词或类目查询商品。

不包含：

- 商品新增、修改、删除、导入、治理写入等任何写接口。
- API Key 管理页面、多租户、配额、限流、调用日志与计费。
- 价格、库存、订单等交易字段。
- 旧后台接口 `/api/products`、`/api/products/detail` 的返回结构改造。

## 验收清单

- [x] 未配置 `PRODUCT_API_KEY` 时，`GET /api/products/open/products` 可直接读取商品列表。
- [x] 配置 `PRODUCT_API_KEY` 后，未带 Key 或 Key 错误返回 401，带 `X-API-Key` 或 `Authorization: Bearer` 正确 Key 返回 200。
- [x] 列表支持 `page`、`size`、`q`、`brand`、`category`、`categoryCode`、`bound`、`status`、`updatedSince`、`updatedBefore`、`includeAttrs` 参数，分页数据与筛选结果正确。
- [x] 列表默认返回 `id`、`name`、`brand`、`category`、`categoryCode`、`categoryName`、`categoryPath`、`title`、`stdTitle`、`image`、`attrCount`、`createdAt`、`updatedAt`，`includeAttrs=1` 时返回 `attrs`。
- [x] 详情接口按商品编码返回包含完整 `attrs` 的商品对象；缺少 `id` 返回 400，商品不存在返回 404。
- [x] 批量接口支持英文逗号分隔的 `ids`，自动去重、保持顺序，返回 `items` 与 `missing`；空参数返回 400，超过 100 个返回 400。
- [x] 商品图片为 `/api/file/download?id=` 相对路径时，返回按请求 Host/协议补全后的绝对地址；经网关调用时使用外部访问地址。
- [x] 所有对外 API 使用统一返回结构 `{"code":0,"message":"success","data":...}`；参数或查询错误返回对应 HTTP 状态码与 `{"code":...,"message":...,"data":null}`。
- [x] 所有对外接口只响应 GET，不提供写方法；原有 `/api/products` 与 `/api/products/detail` 行为保持不变。
- [x] `docs/商品对外API.md` 包含鉴权、接口列表、参数、字段、调用示例和错误码。
- [x] 编排中心工具清单包含已启用的 `query_products`；客服服务执行该工具时可按商品编码、关键词或类目查询商品，返回包含 `stdTitle`、标准类目与属性在内的商品信息，已治理商品返回治理后结果，未治理商品返回原始数据。
- [x] 商品中心版本基线推进为 `ITEM1.0.0.9`，编排中心版本基线推进为 `FLOW1.0.0.7`，文档与断言一致。

## 依赖

- 依赖规格 023 商品中台的商品数据结构与只读查询能力。
- 依赖规格 027 商品导入后的最新商品数据与属性落库结果。
- `PRODUCT_API_KEY` 由部署环境提供；不写入仓库和文档示例。

## 开放问题

- 外部调用方是否需要按接口或调用方拆分多个 API Key，待后续接入时确认。
- 是否需要调用日志与限流，待外部接入规模明确后再评估。