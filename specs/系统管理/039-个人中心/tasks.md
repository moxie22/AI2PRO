# 任务清单：个人中心与账号自助

对应规格：specs/系统管理/039-个人中心/spec.md
对应计划：specs/系统管理/039-个人中心/plan.md

## 任务

- [x] T1 `auth.py`：`sys_user` 新增 `avatar_file_id`（DDL + 旧库自动补列），用户查询与 `_user_out` 增补该字段。
- [x] T2 `auth.py`：新增 `update_own_profile`、`change_own_password`（原密码校验、强度校验、禁止与原密码相同、清全部会话）。
- [x] T3 `admin_service.py`：新增 `PUT /api/auth/profile`、`POST /api/auth/password`、`POST /api/auth/avatar`、`GET /api/auth/avatar`；原密码错误接入登录失败限流。
- [x] T4 `file_service.py`：新增 `avatar` 类型（`avatars/` 目录、仅 jpg/jpeg/png/webp、≤2MB）。
- [x] T5 前端 `api.js`、`store.js`：增补个人资料/改密/头像接口与 `applyUser`。
- [x] T6 前端新增 `ProfileDialog.vue`：头像上传与恢复默认、显示名称修改、账号信息只读、自助改密。
- [x] T7 `AdminView.vue` 顶栏用户区改为可点击按钮，展示自定义头像或首字母头像，接入个人中心弹窗。
- [x] T8 系统管理基线推进 `SYST1.0.0.8` → `SYST1.0.0.9`，三处基线文件与检查断言一致。
- [ ] T9 构建前端并做运行验证：个人资料修改、头像上传/恢复、改密校验与清会话、限流、无角色账号可用、既有功能回归；回填规格确认结论与任务勾选。（已完成前端构建与 SQLite 模拟 13 组后端逻辑用例；真实文件服务/MySQL/浏览器联调待验收）

## 验收对应

| 任务 | 对应验收项 |
|---|---|
| T1 | 验收清单第 6 条 |
| T2 | 验收清单第 3、4、7、8、9 条 |
| T3 | 验收清单第 1、3、4、6、7、8、9、10 条 |
| T4 | 验收清单第 4、6 条 |
| T5 | 验收清单第 1、3、4、11 条 |
| T6 | 验收清单第 2、3、4、5、7、9 条 |
| T7 | 验收清单第 1、2、4、5 条 |
| T8 | 版本基线一致 |
| T9 | 验收清单第 1–11 条 |

## 完成标准

所有任务勾选完，验收清单逐条通过，代码与规格、计划、任务四样对齐。