# 017 计划

## 样式方案

沿用飞书克制语言，头部三段统一浅色：

| 元素 | 现状 | 改为 |
|---|---|---|
| `.cw-head` | 整条主色蓝底 + 白字 | 白底 `#fff` + 1px 底部细边框 + 正文深色 |
| `.cw-avatar` | 半透明白底圆 + 白字（`rgba(255,255,255,.22)`） | 主色浅底 `var(--color-primary-bg)` + 主色字 |
| `.cw-name` | 白字、15px 粗 | 正文色 `var(--color-text,#1f2329)`，其余不变 |
| `.cw-online` | 白字、opacity .85 | 次级色 `var(--color-text-secondary,#646a73)`，绿点保留 |
| `.cw-close` | 白字、hover 白透 | 次级色、hover 浅灰底 |

主色仍保留在入口按钮、用户气泡、发送按钮、链路标题等，头部不再是蓝色块。

## 不动清单

- `cw-msgs` / `cw-foot` / `cw-bubble` / `cw-card` / `cw-trace` 等样式。
- 所有 JS 交互函数与结构。
- `selfhosted/` 运行时路径、自动更新白名单。

## 版本

按宪法推进客服中心：`CHAT1.0.0.3` → `CHAT1.0.0.4`，`版本基线.md` 与 `baseline.py` 两处一致。

## 验证

- 跑 `baseline.py` 自测确认进位。
- widget.js 结构断言：CSS 花括号配对、入口标记唯一、玻璃参数仍在、交互函数存在、头部无蓝底残留。
- 本地服务强刷后确认返回的 widget.js 与文件逐字节一致。
