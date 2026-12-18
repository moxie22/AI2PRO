# 技术方案：商品库页面

对应规格：specs/013-商品库页面/spec.md

## 改动文件

| 文件 | 动作 | 改动范围 |
|---|---|---|
| `selfhosted/products.py` | 新增 | 商品数据读取、关键词检索、分页、详情查询，纯函数便于自测 |
| `selfhosted/data/products.example.json` | 新增 | 示例商品数据模板，覆盖多类目和不同动态属性项 |
| `selfhosted/server.py` | 修改 | 增加两个只读接口 |
| `selfhosted/public/admin.html` | 修改 | 替换商品库占位视图为列表态、详情态两块结构，补样式和交互逻辑 |
| `版本基线.md` | 修改 | 商品中心版本推进一位 |
| `selfhosted/baseline.py` | 修改 | 商品中心版本与基线文件一致 |

## 接口变更

| 接口 | 方法 | 参数 | 返回 |
|---|---|---|---|
| `/api/products` | GET | `page`、`size`、`q` | `items`（当前页商品，含固定字段）、`total`、`page`、`size`、`pages` |
| `/api/products/detail` | GET | `id`（商品编码） | 单个商品完整字段，含动态属性数组 |

两个接口只读，不要求管理口令，与 `/api/ontology/list`、`/api/status` 一致。

参数边界：`page` 小于 1 按 1 处理，越界时收敛到最后一页；`size` 限定在现有分页档位；`q` 为空返回全部；`id` 不存在时返回明确空结果而非报错。关键词匹配商品品名、品牌、类目三个字段。

## 数据变更

运行态新增 `selfhosted/data/products.json`，只留在服务器，不进仓库。服务端在文件不存在时回退读取仓库内的 `products.example.json`，自动更新同步代码后页面立即有数据，无需人工放文件。

商品记录字段：

| 字段 | 含义 |
|---|---|
| `id` | 商品编码 |
| `name` | 商品品名 |
| `brand` | 品牌 |
| `category` | 类目 |
| `title` | 标题 |
| `image` | 主图地址 |
| `attrs` | 动态属性数组，元素为 `name`、`value` |

`attrs` 与本体数据里的 `attrs`（属性定义，含 `type`、`unit`、`values`、`required`）是不同对象，不复用本体字段。真实数据接入时按此结构替换运行态文件，接口和页面不改。

## 实现要点

- 后台 `#view-products` 内用列表态、详情态两个子面板切换，复用现有 `showView()` 视图机制，不新增路由。返回列表只切换子面板状态，保留状态对象里的关键词、页码和每页条数。
- 列表工具栏用 `ui-input`、`ui-btn`，表格用 `ui-table`，分页复用现有 `renderPager()`，保证与其他视图分页完全一致。
- 详情页按 design.md 的卡片和表格规范：主图区、固定字段卡片、动态属性表格。动态属性按 `attrs` 长度渲染行数，为空显示空状态文案。
- 图片加载失败或地址为空时用统一占位样式处理，不出现破图图标。
- 色值、圆角、字体、阴影只引用 `ui.css` 令牌，页面内不新增 `:root`；商品治理视图保持不动。
- `products.py` 会被 `auto_update.ps1` 白名单同步，`products.example.json` 随推送到达，服务端回退读取即可上线。
- 往 admin.html 插入代码块后按项目宪法做结构自检：body 直系子元素数量、script/style 标签配对、注入标记唯一。
- 模块版本按 specs/011 规则把 `ITEM1.0.0.1` 推进为 `ITEM1.0.0.2`，两处值保持一致。

## 回退办法

改动都在版本仓库内，按文件单独回退。移除两个接口和 `products.py` 后，商品库视图可临时还原为占位页。运行态 `products.json` 不存在时自动回退示例模板，不产生脏数据。配置、知识库、本体和工具数据不受触碰，无需迁移。服务端代码改动需重启服务生效，界面改动刷新页面即可。
