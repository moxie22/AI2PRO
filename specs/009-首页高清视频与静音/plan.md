# 009 首页高清视频与静音 方案

## 视频

- 源：`C:\超级大礼包\3.mp4`（49.8MB，H.264，88s，4.52Mbps，faststart 已就位）。
- 直接作为 `/hero.mp4` 投放，不调用 ffmpeg、不重编码、不降码率。
- 服务器 `/hero.mp4` 走现有 Range 分块支持，边下边播。
- poster 沿用 `/hero-poster.jpg`（首帧已在服务器）。

## 静音开关

- home.html 内新增按钮，绝对定位于视频左上/右上角，避开右下角客服悬浮按钮。
- 用内联 SVG 图标（喇叭/静音），不引 CDN、不引图标库。
- `<video>` 保留 `muted` 属性；JS 监听按钮点击，切换 `video.muted`，同步 `aria-label` 与图标显示。
- 按钮样式走 ui.css 的 antd 变量：白底半透明、圆角、细边、hover 反馈。

## 改动文件

- `selfhosted/public/home.html`
- 运行态资源：`public/hero.mp4`（不进 Git）
- 规格三件套

## 验证

- 本地起服务 DOM 断言：视频 src、muted 属性、静音按钮存在；点击逻辑用状态检查。
- 线上验证：视频字节与原片一致、静音按钮渲染。
