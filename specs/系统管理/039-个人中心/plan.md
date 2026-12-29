# 技术方案：个人中心与账号自助

对应规格：specs/系统管理/039-个人中心/spec.md

## 改动文件

| 文件 | 动作 | 改动范围 |
|---|---|---|
| `selfhosted/services/auth.py` | 修改 | `sys_user` 新增 `avatar_file_id` 字段（新建表带列，旧库启动时自动补列）；用户查询与 `_user_out` 增补 `avatar_file_id`；新增 `update_own_profile`（本人改显示名称/头像）与 `change_own_password`（验证原密码、校验强度、清空全部会话） |
| `selfhosted/services/admin_service.py` | 修改 | 新增 `PUT /api/auth/profile`、`POST /api/auth/password`、`POST /api/auth/avatar`、`GET /api/auth/avatar`；头像上传/读取经文件服务内部调用，不放开文件服务通用接口权限 |
| `selfhosted/services/file_service.py` | 修改 | 新增 `avatar` 文件类型（存 `avatars/` 目录，仅 jpg/jpeg/png/webp，单张 ≤2MB） |
| `frontend/src/api.js` | 修改 | 新增 `updateProfile`、`changeOwnPassword`、`uploadAvatar`、`avatarBlob` |
| `frontend/src/store.js` | 修改 | 新增 `applyUser(user)` 同步 `store.user` 与 `store.perms` |
| `frontend/src/components/ProfileDialog.vue` | 新增 | 个人中心弹窗：头像上传/恢复默认、显示名称修改、账号信息只读展示、自助改密 |
| `frontend/src/views/AdminView.vue` | 修改 | 顶栏用户区改为可点击按钮，显示自定义头像或首字母头像，打开个人中心弹窗并按登录态拉取头像 |
| `specs/系统管理/039-个人中心/spec.md` | 修改 | 回填开放问题确认结论 |
| `docs/版本基线.md`、`selfhosted/baseline.py`、`selfhosted/services/baseline.py`、`selfhosted/check_separation.py`、`selfhosted/verify_online.py` | 修改 | 系统管理基线 `SYST1.0.0.8` → `SYST1.0.0.9`，同步断言 |

## 接口变更

| 方法 | 路径 | 说明 | 所需权限 |
|---|---|---|---|
| PUT | `/api/auth/profile` | 修改本人显示名称 `{display_name}` 或清空头像 `{avatar_file_id: null}` | 仅需登录 |
| POST | `/api/auth/password` | 本人修改密码 `{old_password, new_password}` | 仅需登录；原密码错误计入账号失败限流 |
| POST | `/api/auth/avatar` | 上传本人头像 `{original_name, data(base64)}`，服务端转存文件服务并回写 `avatar_file_id` | 仅需登录 |
| GET | `/api/auth/avatar` | 返回当前账号头像图片字节，未设置返回 404 | 仅需登录 |

- 登录、`/api/auth/me`、`/api/users` 返回的用户对象新增 `avatar_file_id`（整数或 `null`）。
- `POST /api/auth/password` 成功返回 `{ok: true, relogin: true}`；原密码正确但新密码不合规返回 400 与明确提示；原密码错误按账号计失败次数，达到阈值返回 429 与 `retry_after`。

## 数据变更

- `sys_user` 新增列：`avatar_file_id INT NULL DEFAULT NULL`。
  - 新建库：`sys_user` 建表 DDL 直接包含该列；
  - 已有库：`init_auth()` 执行 `SHOW COLUMNS FROM sys_user LIKE 'avatar_file_id'`，不存在时 `ALTER TABLE sys_user ADD COLUMN avatar_file_id INT NULL DEFAULT NULL`。
- 不新增表；头像文件复用 024 文件服务的 `file` 元数据表与磁盘目录 `avatars/`，库内只存文件 id。

## 实现要点

- **显示名称**：本人修改范围 1–32 个字符（去首尾空格，不能为空）；`PUT /api/auth/profile` 只接受 `display_name`、`avatar_file_id` 两个字段，其余字段忽略。
- **头像校验**：文件类型必须 jpg/jpeg/png/webp 且 ≤2MB（文件服务上传时校验扩展名与大小，`auth` 保存前用 `db.get_file_by_id` 校验 mime 与大小）；不接受 gif/svg。
- **头像读取**：`GET /api/auth/avatar` 从文件服务内部取当前登录账号头像文件的字节并回传图片类型；前端用带 Bearer 的 `fetch` 取 blob 后通过 `URL.createObjectURL` 显示，切换或关闭时释放旧对象 URL。
- **改密流程**：校验新密码强度（10–64 位且同时含字母和数字、弱口令拦截）→ 校验原密码 → 拒绝与原密码相同 → 更新 `password_hash` 并删除该账号全部 `sys_session` → 前端提示并跳登录页。原密码错误写入 `note_login_failure("user:<username>")` 与登录共用 5 分钟 10 次锁定。
- **网关权限**：`/api/auth/*` 属敏感路径，`PUT /api/auth/profile`、`POST /api/auth/password`、`GET/POST /api/auth/avatar` 不在 `API_PERM_RULES` 中，已登录即可访问；不新增权限码。
- **文件服务内部调用**：admin_service 通过 `http://<FILE_HOST>:<FILE_PORT>/api/file/upload` 与 `/api/file/download` 内部转发头像，不把 `/api/file/*` 放开给普通登录用户。

## 回退办法

- 回退本次提交并重启服务；`sys_user.avatar_file_id` 列保留不影响旧代码（旧代码不查该列），已上传头像文件保留在文件服务目录。