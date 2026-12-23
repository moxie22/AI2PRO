# 技术方案：商品对外 API

对应规格：specs/商品中台/商品对外API/028-商品对外API/spec.md

## 改动文件

| 文件 | 动作 | 改动范围 |
|---|---|---|
| `selfhosted/product_open_api.py` | 新增 | 对外只读 API 的参数解析、筛选、详情、批量、返回结构、错误类型以及编排工具 `query_products` 的查询逻辑；复用 `product_center` 的商品读取与图片解析 |
| `selfhosted/tools.py` | 修改 | `run_query_products` 改调 `product_open_api.tool_query`，工具说明补充治理后类目/属性与标准标题 |
| `selfhosted/services/product_service.py` | 修改 | 新增 `/api/products/open/*` GET 路由、可选 `PRODUCT_API_KEY` 鉴权、统一信封响应、图片绝对地址补全 |
| `selfhosted/services/gateway.py` | 修改 | 转发 `X-API-Key`、`Authorization`、`X-Forwarded-Proto`，补充 `X-Forwarded-Host`，CORS 允许新增请求头 |
| `selfhosted/services/common.py` | 修改 | 业务服务 CORS 允许 `X-API-Key`、`Authorization` |
| `selfhosted/.env.example` | 修改 | 增加 `PRODUCT_API_KEY` 配置说明 |
| `selfhosted/docker-compose.yml`、`selfhosted/docker-compose.windows.yml` | 修改 | product 服务注入 `PRODUCT_API_KEY` |
| `docs/商品对外API.md` | 新增 | 对外接口文档 |
| `specs/商品中台/商品对外API/028-商品对外API/spec.md`、`plan.md`、`tasks.md` | 新增 | 本次功能规格、方案与任务 |
| `docs/版本基线.md`、`selfhosted/baseline.py`、`selfhosted/check_file.py`、`selfhosted/check_separation.py`、`selfhosted/verify_online.py` | 修改 | 商品中心基线 `ITEM1.0.0.8` → `ITEM1.0.0.9`、编排中心 `FLOW1.0.0.6` → `FLOW1.0.0.7`，并同步断言 |

## 接口变更

新增只读接口前缀 `/api/products/open`：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/products/open` | 对外 API 基本信息与接口清单 |
| GET | `/api/products/open/products` | 分页查询商品列表 |
| GET | `/api/products/open/products/detail?id=` | 查询单个商品详情，含完整属性 |
| GET | `/api/products/open/products/batch?ids=` | 批量查询商品，最多 100 个 |

统一成功返回：

```json
{"code": 0, "message": "success", "data": {}}
```

统一失败返回 HTTP 状态码与对应 `code`，`data` 为 `null`。

列表字段：`id`、`name`、`brand`、`category`、`categoryCode`、`categoryName`、`categoryPath`、`title`、`stdTitle`、`image`、`attrCount`、`createdAt`、`updatedAt`。`includeAttrs=1` 时用 `attrs` 替代 `attrCount`；详情与批量固定返回 `attrs`，每项只保留 `name`、`value`。

## 数据变更

无数据库结构变更，不新增表；直接读取现有商品与属性数据。

## 实现要点

- `product_open_api.py` 不直接连库，复用 `product_center._load_doc()` 与 `_normalize()`，保证对外读取与后台看到的是同一份最新商品数据。
- 参数校验在模块内抛出 `ApiError`，服务层统一转换为 HTTP 状态码，避免异常栈泄露。
- 过滤顺序：关键词、品牌、原始类目、标准类目编码、类目挂载状态、治理状态、更新时间范围，再计算分页。
- `updatedSince` / `updatedBefore` 支持 `YYYY-MM-DD` 与 `YYYY-MM-DD HH:MM:SS`；只填日期时，下界取 `00:00:00`，上界取 `23:59:59`。
- 鉴权：`PRODUCT_API_KEY` 从环境变量实时读取；配置后只校验对外前缀，不影响后台写接口的 `X-Admin-Token` 逻辑。
- 图片地址：商品主图为 `/api/file/download?id=` 等相对路径时，根据 `X-Forwarded-Host`/`Host` 与 `X-Forwarded-Proto`（默认 `http`）补全协议和域名；`http(s)` 与 `data:` 地址原样返回。
- 网关保留现有转发逻辑，只增加必要请求头透传；不改变旧接口路径和响应。
- 编排工具 `query_products` 复用 `product_open_api.tool_query`，与对外 API 读取同一份商品数据和字段口径，不在工具返回中携带图片（避免 base64 图片撑大模型上下文），默认属性截取前 12 项；商品不存在时返回空结果与提示。

## 回退办法

- 回退 `product_service.py`、`gateway.py`、`common.py` 三处改动并重启网关和商品服务，`/api/products/open/*` 即失效；原 `/api/products`、`/api/products/detail` 不受影响。
- `PRODUCT_API_KEY` 为可选环境变量，清空即可回到未启用 Key 的只读状态。
- 无数据迁移，无运行态数据需要恢复。