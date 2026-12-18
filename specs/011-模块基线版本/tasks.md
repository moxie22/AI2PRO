# 011 模块基线版本 任务清单

- [x] 1. 规格三件套写齐（spec/plan/tasks）。
- [x] 2. 新增仓库根 `版本基线.md`：四模块基线、前缀、迭代规则、进位示例。
- [x] 3. 新增 `selfhosted/baseline.py`：四模块数据 + next_version 纯函数 + 进位断言自测。
- [x] 4. `server.py` 增加只读接口 `/api/baseline`。
- [x] 5. `admin.html` 总览页加「模块版本基线」卡片，fetch 接口填充，不硬编码。
- [x] 6. `README.md` 加基线文件入口链接。
- [x] 7. 验证：Python 进位自测、接口实测、HTML 结构与 DOM 断言、三处版本值一致。
- [x] 8. 推 GitHub 账本，经自动更新同步上线，线上验证接口与后台展示。
