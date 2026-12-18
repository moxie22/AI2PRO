# 006 后台呈现优化 实施计划

## 阶段一：规格

已完成 spec.md / plan.md / tasks.md。

## 阶段二：后端

1. `ontology_tool.py` 增加 `paginate(page, size, q)`：返回 `{total, page, size, items}`，item 含完整标准字段；q 用现有召回逻辑过滤，空 q 按原顺序。
2. `server.py` 新增 `/api/ontology/list?page=&size=&q=` 只读接口；status 的 ontology 保持 count/ready。
3. `server.py` 将回答口径固化为编排常量 `ORCHESTRATION_PROMPT`；`/api/chat` 拼 system 时不再读 `cfg["system_prompt"]` / `cfg["knowledge"]`，有知识库命中则拼检索内容，无命中用编排常量；工具与本体触发口径保留在编排内。
4. `DEFAULT_CONFIG` 移除 `system_prompt` / `knowledge`；`build_status` 检查项移除这两项；`do_POST /api/config` 保存时忽略已移除字段。

## 阶段三：前端

1. 删除侧栏 `AGENT CS CONSOLE` 行。
2. 删除"知识资料"导航、视图与快捷入口卡片。
3. 新增"本体标准"导航与视图：搜索框、表格（品类/编码/属性数/来源）、行点击展开详情（别名、属性表、排除项、来源文件）、分页控件；新增渲染与翻页逻辑，自检接口加 `/api/ontology/list`。
4. 知识条目列表分页：新增 `kbPage` / `kbSize` 状态与分页控件，渲染按当前页切片；新增/删除后回到正确页。
5. 工具中心分页：新增 `toolPage` / `toolSize` 状态与分页控件，过滤后按当前页切片；分类/搜索切换重置页码。

## 阶段四：验证与部署

1. 语法与结构自检、DOM 断言、本地接口实测。
2. 同步 SHA-256 账本克隆、提交推送。
3. 服务器 update.ps1 拉取重启，线上验证本体分页、三页面、接口自检、真实对话。
