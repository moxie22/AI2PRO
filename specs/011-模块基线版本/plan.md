# 011 模块基线版本 方案

## 权威源与同步路径

版本号唯一权威源定在仓库根 `版本基线.md`,人读与机器读都指向它。系统内用 `selfhosted/baseline.py` 承载同一份数据：一个字典定义四模块的模块名、前缀、当前版本，另有一个纯函数 `next_version` 实现十进制逐段进位。之所以把系统数据源放在 `.py` 文件,是因为现有自动更新脚本只同步 `selfhosted/*.py`,这样改版本后 push 即可自动上服务器,无需再次手动安装脚本。

`版本基线.md` 与 `baseline.py` 两处的版本值在本次迭代中保持一致。后续迭代以 `版本基线.md` 为准,协作者改版本时同步更新 `baseline.py`。

## 版本号进位

`next_version(prefix+version)` 的实现：去掉前缀，按 `.` 拆四段，从最右段起做十进制加一与进位（满 10 归 0 向左进 1），再拼回前缀。校验输入必须是「固定前缀 + 四段各 0–9 的数字」，不合法输入拒绝计算。

## 服务端接口

在 `server.py` 的 `do_GET` 增加只读路由 `/api/baseline`,导入 `baseline` 模块,返回四模块的模块名、前缀、版本号与迭代规则文本。不动配置数据结构与保存接口。MIME 沿用默认 JSON。

## 后台展示

在总览页 KPI 区之后加一张「模块版本基线」卡片，用等宽字体展示四行 `WORK1.0.0.1` 形式的版本号。页面加载时 `fetch('/api/baseline')` 填充，不在 HTML 里硬编码版本号。沿用现有 grid/card 样式与白底 antd 视觉，卡片放进现有 `.view-scroll` 局部滚动区，不破坏 100vh 一屏约束。

## README 入口

在 README 项目文档列表加入 `版本基线.md` 链接。

## 改动文件

- 新增 `版本基线.md`（仓库根，注意文件名为中文「版本」）
- 新增 `selfhosted/baseline.py`
- 修改 `selfhosted/server.py`（新增 `/api/baseline`）
- 修改 `selfhosted/public/admin.html`（总览加版本卡片 + fetch）
- 修改 `README.md`（加链接）
- 本规格三件套

## 风险与边界

- 自动更新白名单只含 `*.py` 与 public 下 html/js/css,`版本基线.md` 不会同步到服务器运行目录，不影响系统——系统数据源是 `baseline.py`,会随自动更新同步。
- `版本基线.md` 与 `baseline.py` 存在两处版本值，迭代时需同步改；已在 spec 中约定前者为准。
- 版本号展示为只读，不提供后台修改入口，避免运行态与仓库权威源分叉。
