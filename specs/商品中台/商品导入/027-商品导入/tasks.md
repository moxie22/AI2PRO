# 任务清单：商品导入

对应规格：specs/商品中台/商品导入/027-商品导入/spec.md
对应方案：specs/商品中台/商品导入/027-商品导入/plan.md

| 编号 | 任务 | 产出 | 状态 |
|---|---|---|---|
| T01 | 扩展文件服务：新增 `.xlsx` 白名单与 MIME、`product_import` 业务类型目录 `product_imports/`、单文件 10MB 限制、非 doc 类型 `parse_status=none` | `selfhosted/services/file_service.py` | 已完成（本地未提交） |
| T02 | MySQL 表结构：扩展 `products` 字段与 `file.biz_type`，新增 `product_attrs`、`product_import_batch`、`product_import_error`、`product_import_item`；实现商品 upsert、import 属性替换、治理字段失效、批次/行结果/错误读写与事务 | `selfhosted/db.py` | 已完成（线上已建表，待提交代码） |
| T03 | 数据迁移：幂等建表/改表，旧 `products`/`attrs` 与示例种子迁移到新结构，停止运行态 `products.json`/`product_imports.json` 写入 | `selfhosted/migrate.py` | 已完成（线上已迁移，待提交代码） |
| T04 | Excel 严格解析与校验：固定 6 个基础列 + 动态属性列（列名=属性名、单元格=属性值）、兼容旧版“属性”列、缺固定列/重复列/有数据无列名拒绝、5000 行/10MB 上限、行级字段与属性校验（含属性长度）、预检摘要结构 | `selfhosted/product_import.py` | 已完成（本地未提交；属性列已改为宽表列格式） |
| T05 | 图片处理：URL/文件服务地址/旧图片库 key/data URL 解析与转存；按 `image_file_id`/`image_url` 写入并清理旧引用；Excel 嵌入图片 drawing 锚点解析、按行匹配商品、歧义标记、预检与确认时上传文件服务 | `selfhosted/product_import.py` | 已完成（本地未提交；嵌入图用 zip+drawing XML 解析，不依赖 Pillow） |
| T06 | 商品服务路由：新增 `POST /api/products/import/preview`、导入记录列表/详情；改造 `POST /api/products/import` 支持 `fileId/mode/imageBindings`，最新传入信息直接落库，并保留旧 `content` 兼容 | `selfhosted/services/product_service.py` | 已完成（本地未提交） |
| T07 | 商品中心读写切换到 MySQL：列表、详情、治理等依赖的数据访问改为数据库，不读写运行态 `products.json` | `selfhosted/product_center.py` | 已完成（本地未提交） |
| T08 | 前端接口封装：上传文件、导入预检、按文件 ID 导入、导入记录列表与详情 | `frontend/src/api.js` | 已完成（本地未提交） |
| T09 | 新建导入弹窗组件：步骤条、模板下载、文件校验、表头识别、预览统计与错误表、图片匹配/歧义归属选择、确认导入、结果与失败 CSV、导入记录与详情 | `frontend/src/components/ProductImportModal.vue` | 已完成（本地未提交） |
| T10 | 商品库页接入导入弹窗，替换旧 base64 直传；导入完成后刷新商品列表与统计 | `frontend/src/views/admin/ProductsView.vue` | 已完成（本地未提交） |
| T11 | 版本与忽略项：`ITEM1.0.0.8` / `FRONT1.0.0.4`，同步文档与断言；确认运行态 JSON 不再生成 | `docs/版本基线.md`、`baseline.py`、`check_separation.py`、`.gitignore` | 已完成（本地未提交） |
| T12 | 验证：文件上传/去重/限大小、严格表头拒绝、行级错误、图片 URL/data URL/嵌入图匹配；导入新增/实际更新商品统一回到未治理并清空治理结果、无变化行不清空；MySQL 事务回滚、导入记录、服务不可用降级、前端构建与页面走查 | 测试记录 | 已完成：独立测试 MySQL(3307)/本地文件服务/本地六服务完成端到端联调，覆盖上传去重、预检统计与错误、data URL/外链/嵌入图、新增/更新/无变化/失败行、治理字段与属性清空/保留、导入记录与原文件下载、表头错误不建批次、401/404/400 校验；页面走查完成并修复导入弹窗 `v-model` 绑定问题（改为 `:visible` + `@update:visible`） |