# 任务清单：商品中台

对应规格：specs/商品中台/总览/023-商品中台/spec.md
对应计划：specs/商品中台/总览/023-商品中台/plan.md

## 任务

- [x] T1 新建 `selfhosted/product_center.py`，实现商品存储、列表、详情与类目查询
- [x] T2 实现标准 Excel 模板生成与导入解析，按商品编码新增或更新
- [x] T3 实现本体类目推荐与规则属性提取、大模型兜底提取
- [x] T4 实现治理回填：挂本体类目并合并写回属性
- [x] T5 实现编排工具查询入口与 `query_products` 工具注册
- [x] T6 重写 `selfhosted/services/product_service.py` 商品服务全部路由与写操作鉴权
- [x] T7 在 `requirements.txt` 增加 `openpyxl` 并在本机安装
- [x] T8 前端 `api.js` 增加商品导入、类目、治理相关接口封装
- [x] T9 前端路由增加商品详情页 `/admin/products/:id`，`AdminView` 保持商品中心选中
- [x] T10 重写 `ProductsView.vue`：商品库列表、Excel 模板下载与导入、商品详情页
- [x] T11 重写 `GovernanceView.vue`：治理列表筛选、治理工作台、单项与批量回填
- [x] T12 运行配置启用 `query_products` 工具，`.gitignore` 忽略 `selfhosted/data/products.json`
- [x] T13 重启后端，接口与页面实测验收
- [x] T14 推进并同步模块版本基线：商品中心 ITEM1.0.0.6、编排中心 FLOW1.0.0.5、前端 FRONT1.0.0.2
- [x] T15 治理页按产品化视角重构：状态概览卡、彩色状态胶囊、筛选区与操作区分离、工作台两步式布局

## 验收对应

| 任务 | 对应验收项 |
|---|---|
| T1 | 验收清单第 3 条 |
| T2 | 验收清单第 1、2 条 |
| T3 | 验收清单第 7、8 条 |
| T4 | 验收清单第 7 条 |
| T5 | 验收清单第 5 条 |
| T6 | 验收清单第 2、5、7 条 |
| T7 | 依赖项 |
| T8 | 验收清单第 2、3、6、7 条 |
| T9 | 验收清单第 4 条 |
| T10 | 验收清单第 1、2、3、4 条 |
| T11 | 验收清单第 6、7、8 条 |
| T12 | 验收清单第 5 条 |
| T13 | 验收清单第 1 至 8 条 |
| T14 | 验收清单第 5 条 |
| T15 | 验收清单第 6、7 条 |
| T16 | 治理中心后端 `governance_center.py`：治理任务批次（新建/执行/抽样判定/验收落库/回退/终止）、类目专项、属性专项、属性合理性检测、标题治理与版本历史、运行态 reviews/tasks 存储；`product_service.py` 增加对应接口 |
| T17 | 治理页统一重构：`GovernanceView.vue` 改为统一治理工作台（概览 + 一键治理 + 专项入口卡片 + 右侧抽屉 + 内嵌任务批次与单品治理），原单品治理迁移到 `GovManualPanel.vue`；新增 `GovTasksPanel.vue`、`GovCategoryPanel.vue`、`GovAttrsPanel.vue`、`GovAnomalyPanel.vue`、`GovTitlesPanel.vue`；`api.js` 封装全部治理接口 |
| T18 | 验收清单第 9 至 12 条（治理批次、抽样验收、类目专项、属性专项） |
| T19 | 验收清单第 13、14 条（属性合理性检测、商品标题治理） |
| T20 | 验收清单第 15 条：版本基线推进 ITEM1.0.0.7 / FRONT1.0.0.3 与规格文档同步 |

## 完成标准

所有任务勾选完，验收清单逐条通过，代码与规格、计划、任务四样对齐。