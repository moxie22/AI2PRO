# 任务清单：角色权限

对应规格：specs/系统管理/038-角色权限/spec.md
对应计划：specs/系统管理/038-角色权限/plan.md

## 任务

- [x] T1 `auth.py` 权限目录新增 `menu:roles` 及 `btn:roles:create/edit/delete`，并同步 `API_PERM_RULES`。
- [x] T2 `auth.py` 新增 `sys_role`、`sys_role_permission`、`sys_user_role` 建表，内置「系统管理员」角色，初始化账号绑定内置角色，存量用户权限迁移为个人角色。
- [x] T3 `auth.py` 权限来源改为角色聚合：`_user_perms`、`_user_out` 增补 `roles`，新增角色列表/新增/编辑/删除与用户分配角色逻辑及保护校验。
- [x] T4 `admin_service.py` 新增 `/api/roles` 四个方法、`/api/users/roles`，`/api/users`（POST）支持 `role_ids`，移除 `/api/permissions` 用户写接口；`gateway.py` 覆盖 `/api/roles` 敏感路径。
- [x] T5 前端 `api.js` 增补角色接口并移除旧用户权限接口；`PermissionTree.vue` 新增并按模块勾选权限。
- [x] T6 前端新增 `RolesView.vue`（列表、搜索、新建/编辑弹窗含权限勾选、站内删除确认），并在 `AdminView.vue`、`router.js`、`store.js` 注册角色管理与 `menu:roles` 权限。
- [x] T7 `UsersView.vue` 改造：列表角色列、分配角色弹窗、新建用户选角色、密码提示文案、站内删除确认。
- [x] T8 `PermissionsView.vue` 改造为按角色配置权限（权限树、空态文案、保存后重登处理）。
- [x] T9 系统管理基线推进 `SYST1.0.0.7` → `SYST1.0.0.8`，两处基线文件与检查断言一致。
- [ ] T10 构建前端并做运行验证：角色 CRUD、权限继承、用户分配角色、变更清会话、保护规则、既有权限回归；回填规格确认结论与任务勾选。（已完成前端构建与 SQLite 模拟 11 组后端逻辑用例；真实 MySQL / 浏览器联调待验收）

## 验收对应

| 任务 | 对应验收项 |
|---|---|
| T1 | 验收清单第 2、8 条 |
| T2 | 验收清单第 8、13 条 |
| T3 | 验收清单第 1、3、4、5、6、7、8 条 |
| T4 | 验收清单第 1、2、3、4、6、7 条 |
| T5 | 验收清单第 2 条 |
| T6 | 验收清单第 1、2、7、8、12 条 |
| T7 | 验收清单第 3、4、9、10、11 条 |
| T8 | 验收清单第 7、9、12 条 |
| T9 | 版本基线一致 |
| T10 | 验收清单第 1–13 条 |

## 完成标准

所有任务勾选完，验收清单逐条通过，代码与规格、计划、任务四样对齐。