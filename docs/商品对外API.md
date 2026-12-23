# 商品中台对外只读 API

规格：`specs/商品中台/商品对外API/028-商品对外API/spec.md`

商品中台对外开放商品读取能力，只提供 GET 查询，不提供新增、修改、删除、导入或治理写入。

## 基础信息

- 接口前缀：`/api/products/open`
- 请求方式：`GET`
- 返回格式：`application/json; charset=utf-8`
- 统一返回结构：

```json
{
  "code": 0,
  "message": "success",
  "data": {}
}
```

`code` 为 `0` 表示成功；失败时 HTTP 状态码与 `code` 一致，`data` 为 `null`，`message` 为错误说明。

## 鉴权

服务端环境变量 `PRODUCT_API_KEY` 留空时，只读接口可直接访问；配置后，请求需带以下任一请求头：

```http
X-API-Key: <你的 API Key>
```

或：

```http
Authorization: Bearer <你的 API Key>
```

未提供或 Key 错误返回 `401`。

## 接口列表

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/products/open` | 查看对外 API 基本信息与接口清单 |
| GET | `/api/products/open/products` | 分页查询商品列表 |
| GET | `/api/products/open/products/detail?id=` | 按商品编码查询单个商品详情，包含完整属性 |
| GET | `/api/products/open/products/batch?ids=` | 按商品编码批量查询，最多 100 个 |

## 商品列表

`GET /api/products/open/products`

### 查询参数

| 参数 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `page` | 否 | `1` | 页码，从 1 开始 |
| `size` | 否 | `20` | 每页条数，范围 1–100 |
| `q` | 否 | 空 | 关键词，匹配商品编码、名称、品牌、原始类目、标准类目、标题、标准标题和属性 |
| `brand` | 否 | 空 | 品牌精确筛选，不区分大小写 |
| `category` | 否 | 空 | 原始类目精确筛选，不区分大小写 |
| `categoryCode` | 否 | 空 | 标准类目编码精确筛选 |
| `bound` | 否 | `all` | 标准类目挂载状态：`all` 全部、`bound` 已挂类目、`unbound` 未挂类目 |
| `status` | 否 | `all` | 治理状态：`all` 全部、`unbound` 待挂类目、`partial` 待补属性、`done` 已治理 |

> 默认返回全部商品。商品治理过时，类目字段与 `attrs` 返回当前最新的治理结果；未治理商品返回导入时的原始类目和属性。`title` 始终是原始标题，`stdTitle` 是治理后的标准标题；接口不返回治理前历史快照。
| `updatedSince` | 否 | 空 | 更新时间下界（包含），格式 `YYYY-MM-DD` 或 `YYYY-MM-DD HH:MM:SS` |
| `updatedBefore` | 否 | 空 | 更新时间上界（包含），只填日期时按当天 23:59:59 计算 |
| `includeAttrs` | 否 | `0` | 传 `1` 时列表项同时返回完整属性数组；默认只返回属性数量 `attrCount` |

列表默认不返回属性明细；只要属性时请使用详情、批量接口，或把 `includeAttrs` 设为 `1`。

### 返回示例

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "id": "SKU1001",
        "name": "更新后的OPPO",
        "brand": "OPPO",
        "category": "手机通讯",
        "categoryCode": "",
        "categoryName": "",
        "categoryPath": "",
        "title": "OPPO 至尊版 · 轻巧便携 随身携带",
        "stdTitle": "",
        "image": "http://localhost:8000/api/file/download?id=1",
        "attrCount": 2,
        "createdAt": "",
        "updatedAt": "2026-12-22 10:00:00"
      }
    ],
    "total": 1007,
    "page": 1,
    "size": 20,
    "pages": 51
  }
}
```

商品字段说明：

| 字段 | 说明 |
|---|---|
| `id` | 商品编码 |
| `name` | 商品名称 |
| `brand` | 品牌 |
| `category` | 原始类目 |
| `categoryCode` / `categoryName` / `categoryPath` | 标准类目编码、名称、路径；未挂载时为空 |
| `title` | 原始标题 |
| `stdTitle` | 标准标题；未治理时为空 |
| `image` | 商品主图地址；原本是相对路径时会按调用地址补全为绝对地址 |
| `attrCount` | 属性数量（列表默认返回） |
| `attrs` | 属性数组 `[{"name":"属性名","value":"属性值"}]`；仅详情、批量或 `includeAttrs=1` 返回 |
| `createdAt` / `updatedAt` | 创建时间、更新时间 |

## 商品详情

`GET /api/products/open/products/detail?id=SKU1001`

| 参数 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 商品编码 |

返回单个商品对象，结构与列表项一致，固定包含完整 `attrs`，不包含 `attrCount`。商品不存在返回 `404`。

## 批量查询

`GET /api/products/open/products/batch?ids=SKU1001,SKU1002`

| 参数 | 必填 | 说明 |
|---|---|---|
| `ids` | 是 | 商品编码，多个用英文逗号分隔，最多 100 个；自动去重并保持传入顺序 |

返回示例：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "id": "SKU1001",
        "name": "更新后的OPPO",
        "brand": "OPPO",
        "category": "手机通讯",
        "categoryCode": "",
        "categoryName": "",
        "categoryPath": "",
        "title": "OPPO 至尊版 · 轻巧便携 随身携带",
        "stdTitle": "",
        "image": "http://localhost:8000/api/file/download?id=1",
        "createdAt": "",
        "updatedAt": "2026-12-22 10:00:00",
        "attrs": [
          {"name": "品牌", "value": "OPPO"}
        ]
      }
    ],
    "missing": ["SKU-NOT-EXIST"]
  }
}
```

## 编排中心工具

编排中心已注册并启用 `query_products` 工具，客服服务通过该工具读取商品信息：

- 传 `id`：按商品编码读取单个商品详情，返回完整的商品字段与属性。
- 传 `query`：按关键词查询；传 `category`：按类目关键词筛选；可同时传入。
- `limit`：最多返回条数，默认 5，最大 20。
- 返回字段：`id`、`name`、`brand`、`category`、`categoryCode`、`categoryName`、`categoryPath`、`title`、`stdTitle`、`attrs`；列表结果属性最多返回前 12 项。
- 工具不返回图片，避免 base64 图片占用模型上下文；已治理商品返回当前治理后的类目与属性，未治理商品返回导入原始数据。

## 调用示例

```bash
curl "http://localhost:8000/api/products/open/products?page=1&size=20&q=OPPO" \
  -H "X-API-Key: <你的 API Key>"

curl "http://localhost:8000/api/products/open/products/detail?id=SKU1001" \
  -H "X-API-Key: <你的 API Key>"

curl "http://localhost:8000/api/products/open/products/batch?ids=SKU1001,SKU1002" \
  -H "X-API-Key: <你的 API Key>"
```

本地直接调网关时端口为 `8100`；通过 Caddy 对外入口时端口按实际部署地址填写。

## 错误返回

| HTTP 状态码 | 场景 |
|---|---|
| `400` | 缺少必填参数、参数取值不合法、时间格式错误、批量编码超过 100 个 |
| `401` | 已配置 `PRODUCT_API_KEY`，但未提供或提供了错误的 Key |
| `404` | 接口路径不存在，或详情查询的商品编码不存在 |
| `500` | 服务内部错误 |