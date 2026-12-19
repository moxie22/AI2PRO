# 015 仓库结构整理

## 背景

仓库根目录混放了三类文件：项目治理文档、早期教学实验脚本、正式客服代码。协作者 clone 后难以一眼分辨哪些是权威文档、哪些是学习材料、哪些是运行代码。目标是把同类文件归到同一目录，让根目录只留下"从哪读起"的入口。

## 整理目标

1. 项目治理文档集中到 `docs/`：宪法、协作指南、版本基线、设计规范、部署手册。
2. 早期教学实验脚本集中到 `learning-lab/`：五个 Python 实验脚本、四个运行批处理。
3. `README.md` 保留在根目录，作为唯一入口，链接全部改到新路径。
4. 正式运行代码 `selfhosted/`、规格账本 `specs/`、`.gitignore` 保持原位，不参与本次整理。

## 不改动清单（硬约束）

- `selfhosted/` 下所有运行时代码与资源：自动更新脚本 `auto_update.ps1` 的白名单按 `selfhosted/*.py`、`selfhosted/public/*.{html,js,css}`、`selfhosted/data/*.example.json` 硬编码，路径变动会导致线上同步失败。
- `specs/` 下 001–014 及模板：编号账本，不重排、不改名。
- `.gitignore`：忽略规则保持原样。
- 任何文件的内容语义：本次只移动位置与修正引用，不改写正文。

## 分类结构

```
AI2PRO/
├── README.md              仓库入口
├── docs/                  项目治理文档
│   ├── 项目宪法.md
│   ├── 协作对接指南.md
│   ├── 版本基线.md
│   ├── design.md
│   └── 部署手册.md
├── learning-lab/          早期教学实验（非运行代码）
│   ├── selfcheck_lab.py
│   ├── step2_basics.py
│   ├── step3_real.py
│   ├── step3_tool.py
│   ├── temperature_lab.py
│   ├── 运行入门.bat
│   ├── 运行实验.bat
│   ├── 运行工具实验.bat
│   └── 运行真实API.bat
├── selfhosted/            正式客服代码（原样）
└── specs/                 开发规格账本（原样）
```

## 验收清单

- 根目录顶层除 `.gitignore` 外只剩 `README.md`、`docs/`、`learning-lab/`、`selfhosted/`、`specs/`。
- `README.md` 内所有链接指向新路径，无死链。
- `协作对接指南.md` 内指向 `design.md` 的引用改为 `docs/design.md`。
- 每个移动后的文件都能按新路径读到，内容字节不变。
- `selfhosted/` 与 `specs/` 下文件清单整理前后完全一致。
