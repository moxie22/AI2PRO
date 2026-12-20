# 016 实施方案

## 改动文件

| 文件 | 改动 |
|---|---|
| `selfhosted/public/widget.js` | 入口按钮 CSS、精细图标 SVG、面板边框 |
| `docs/design.md` | 客服界面章节补入口玻璃质感规范 |
| `docs/版本基线.md` | CHAT 版本推进 |
| `selfhosted/baseline.py` | CHAT 版本推进，两处一致 |

## 入口按钮样式

基准取自首页静音按钮，参数对齐：

- 尺寸 52×52px 圆形（比静音按钮 40px 略大，作为主入口）。
- `1px solid rgba(255,255,255,.55)` 白色细描边。
- 背景 `rgba(0,0,0,.38)`，`backdrop-filter: blur(4px)`。
- 白色线性图标，stroke-width 1.8，圆角端点。
- 悬停背景加深至 `rgba(0,0,0,.55)`，按下 `scale(.94)`。
- 阴影保留但减弱，避免玻璃质感被厚阴影破坏。
- 徽标角标沿用，位置随新尺寸微调。

入口图标换用更精细的线性对话图形：圆角对话轮廓内加两点省略号，线条克制，与静音按钮图标同一笔画风格。

## 面板边框

- 现有 `box-shadow` 双层改为单层柔阴影。
- 增加 `1px solid var(--color-border-light,#eff0f1)` 实体边框。
- 圆角由 8px 提升到 10px，玻璃入口与面板层次更协调。

## 数据影响

无。不涉及后端、配置、数据、接口。

## 回退办法

改动集中在 widget.js 的 CSS 字符串与入口 SVG、design.md 规范段、两处版本号。逐段还原即可；已提交可用 git revert。
