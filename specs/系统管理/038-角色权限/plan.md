# 技术方案：角色权限

对应规格：specs/系统管理/038-角色权限/spec.md

## 改动文件

| 文件 | 动作 | 改动范围 |
|---|---|---|
| `selfhosted/services/auth.py` | 修改 | 权限目录新增角色管理菜单与按钮；新增 `sys_role`、`sys_role_permission`、`sys_user_role` 建表；预置内置「系统管理员」角色与存量权限迁移；权限来源改为“用户 → 角色 → 权限码”；新增角色 CRUD、用户分配角色；保留初始化账号保护与变更后清会话 |
| `selfhosted/services/admin_service.py` | 修改 | 新增 `/api/roles`（GET/POST/PUT/DELETE）与 `/api/users/roles`（POST）路由；`POST /api/users` 支持 `role_ids`；移除按用户勾权限的 `/api/permissions`（GET/POST）；返回受影响用户名列表 |
| `selfhosted/services/gateway.py` | 修改 | `is_sensitive` 覆盖 `/api/roles` |
| `selfhosted/services/common.py` | 修改 | `API_ROUTES` 新增 `/api/roles` → admin 服务 |
| `frontend/src/api.js` | 修改 | 新增 `roles`、`createRole`、`updateRole`、`saveRolePermissions`、`deleteRole`、`assignUserRoles`，移除 `userPermissions`、`savePermissions` |
| `frontend/src/components/PermissionTree.vue` | 新增 | 按模块展示菜单与按钮权限勾选树（模块全选/取消、勾选计数），供角色管理与权限管理复用 |
| `frontend/src/views/admin/RolesView.vue` | 新增 | 角色管理页：列表、搜索、新建/编辑角色弹窗（含权限勾选与模块全选）、删除确认弹窗 |
| `frontend/src/views/admin/UsersView.vue` | 修改 | 列表新增「角色」列；新增「分配角色」弹窗；新建用户可选角色；重置密码提示改为 10–64 位且含字母和数字；删除改用站内确认弹窗；移除跳转权限管理页的「分配权限」按钮 |
| `frontend/src/views/admin/PermissionsView.vue` | 修改 | 配置对象由用户改为角色：选择角色 → 权限树勾选 → 保存；修正空态文案；保存后按受影响用户提示并处理当前账号重登 |
| `frontend/src/router.js`、`frontend/src/store.js`、`frontend/src/views/AdminView.vue` | 修改 | 注册 `roles` 视图、`menu:roles` 权限映射与侧栏「系统管理 → 角色管理」菜单 |
| `specs/系统管理/038-角色权限/spec.md` | 修改 | 按确认版更新开放问题结论与权限项数量（48 → 52 项） |
| `docs/版本基线.md`、`selfhosted/baseline.py`、`selfhosted/services/baseline.py`、`selfhosted/check_separation.py`、`selfhosted/verify_online.py` | 修改 | 系统管理基线 `SYST1.0.0.7` → `SYST1.0.0.8`，同步断言 |

## 接口变更

| 方法 | 路径 | 说明 | 所需权限 |
|---|---|---|---|
| GET | `/api/roles` | 角色列表，含每角色 `permissions` 与 `user_count` | `menu:roles` / `menu:users` / `menu:permissions`（任一） |
| POST | `/api/roles` | 新建角色 `{name, description, permissions}` | `btn:roles:create` |
| PUT | `/api/roles` | 编辑角色 `{id, name?, description?, permissions?}` | `btn:roles:edit` |
| POST | `/api/roles/permissions` | 权限管理页保存角色权限 `{id, permissions}` | `btn:permissions:save` |
| DELETE | `/api/roles?id=` | 删除角色（内置角色不可删） | `btn:roles:delete` |
| POST | `/api/users/roles` | 给用户分配角色 `{id, role_ids: [...]}` | `btn:users:edit` |
| POST | `/api/users` | 新增 `role_ids` 可选字段 | `btn:users:create` |
| GET/POST | `/api/permissions` | 移除按用户读写权限码的两个接口 | — |

`/api/auth/me`、`/api/users` 返回的用户对象新增 `roles: [{id,name,description,is_builtin}]`；`permissions` 字段结构不变，值为所挂角色权限的并集。

`GET /api/roles` 返回 `{items: [{id,name,description,is_builtin,permissions,user_count,created_at,updated_at}], total}`。写接口成功返回 `{ok: true, ..., affected_users: [...]}`，`affected_users` 为因权限变化被清会话的用户名。

## 数据变更

新增三张表（`CREATE TABLE IF NOT EXISTS`，随 `auth.init_auth()` 执行）：

- `sys_role`：`id`、`name`（唯一）、`description`、`is_builtin`、`created_at`、`updated_at`
- `sys_role_permission`：`role_id`、`perm_code`、`created_at`（主键 `role_id + perm_code`）
- `sys_user_role`：`user_id`、`role_id`、`created_at`（主键 `user_id + role_id`）

保留旧表 `sys_user_permission` 不删，作为回退兼容数据。`init_auth()` 幂等执行以下初始化：

1. 预置内置角色「系统管理员」（`is_builtin = 1`），补齐权限目录全部权限码；初始化账号 `moxie22`、`zkk-bot` 绑定该角色。
2. 对尚无角色的存量用户，若 `sys_user_permission` 有权限记录，自动生成角色「`{username} 的原权限`」并复制其权限、绑定给该用户；无权限的用户保持无角色。

`grant_init_permissions()` 改为：为内置角色补齐权限目录中新增的权限码，并确保初始化账号绑定内置角色。

## 实现要点

- **权限判定**：`_user_perms` 改为按 `sys_user_role → sys_role_permission` 聚合去重；仍过滤到 `ALL_PERMS`。路由、按钮、网关接口的校验代码与权限码不变。
- **权限目录**：系统管理模块新增菜单 `menu:roles`（角色管理）与按钮 `btn:roles:create`、`btn:roles:edit`、`btn:roles:delete`；目录共 13 个菜单、39 个按钮、52 项权限。
- **内置角色保护**：不可删除、不可改名称、权限不得被改到不含任何系统管理模块权限；初始化账号不可停用、不可删除。删除普通角色会解除绑定并清空相关用户的会话。
- **角色分配**：`POST /api/users/roles` 校验用户存在、角色 ID 均存在后整表替换 `sys_user_role` 并清空该用户会话；`POST /api/users` 的 `role_ids` 走同样校验。
- **前端权限树**：抽成 `PermissionTree.vue`，用 `v-model` 接收权限码数组；角色管理弹窗与权限管理页共用，勾选/模块全选/清空逻辑组件内完成。
- **前端重登处理**：写接口返回的 `affected_users` 含当前登录用户名时，提示「当前账号权限已更新，请重新登录」并跳转 `/login`；否则提示「需重新登录生效」。
- **页面细节**：密码输入框 placeholder 与后端一致「10–64 位，需同时包含字母和数字」；删除确认使用 `ModalDialog` 站内弹窗；权限管理空态改「请选择角色，勾选该角色可访问的菜单与按钮权限。」。
- **目录归属**：角色管理页放在 `frontend/src/views/admin/RolesView.vue`，样式沿用统一构件与令牌，不新增全站样式。

## 回退办法

- 代码回退本次提交并重启 gateway/admin 两个服务即可回到用户直授权限版本。
- 旧表 `sys_user_permission` 不删除、不参与新权限判定，仅继续为初始化账号补全，回退旧版本后仍可登录；新增的三张表保留不影响旧代码。
- 角色权限变更会清空受影响用户会话，回退后用户重新登录即可恢复。