# 015 实施方案

## 改动方式

在临时 SHA-256 克隆 `/tmp/ai2pro_push` 内用 `git mv` 移动文件，保留重命名历史；完成后同步到本地工作区。移动只改路径，不改文件内容。

## 迁移清单

| 原路径 | 新路径 | 类型 |
|---|---|---|
| `项目宪法.md` | `docs/项目宪法.md` | 治理文档 |
| `协作对接指南.md` | `docs/协作对接指南.md` | 治理文档 |
| `版本基线.md` | `docs/版本基线.md` | 治理文档 |
| `design.md` | `docs/design.md` | 治理文档 |
| `selfhosted/部署手册.md` | `docs/部署手册.md` | 治理文档 |
| `selfcheck_lab.py` | `learning-lab/selfcheck_lab.py` | 教学脚本 |
| `step2_basics.py` | `learning-lab/step2_basics.py` | 教学脚本 |
| `step3_real.py` | `learning-lab/step3_real.py` | 教学脚本 |
| `step3_tool.py` | `learning-lab/step3_tool.py` | 教学脚本 |
| `temperature_lab.py` | `learning-lab/temperature_lab.py` | 教学脚本 |
| `运行入门.bat` | `learning-lab/运行入门.bat` | 教学脚本 |
| `运行实验.bat` | `learning-lab/运行实验.bat` | 教学脚本 |
| `运行工具实验.bat` | `learning-lab/运行工具实验.bat` | 教学脚本 |
| `运行真实API.bat` | `learning-lab/运行真实API.bat` | 教学脚本 |

## 引用修正

| 文件 | 修正内容 |
|---|---|
| `README.md` | 项目文档区 5 条链接改到 `docs/`；部署手册链接改到 `docs/部署手册.md`；新增"教学实验"入口指向 `learning-lab/` |
| `docs/协作对接指南.md` | 3 处 `design.md` 引用改为 `docs/design.md` |

## 批处理说明

四个 `.bat` 内含 `cd /d "%~dp0"`，移动后工作目录自动指向 `learning-lab/`，脚本调用的同目录 `.py` 仍然可运行，无需改内容。

## 数据影响

无。不涉及运行代码、配置、数据、接口。

## 回退办法

`git mv` 产生的重命名在提交前可直接 `git mv` 移回原位；已提交则用 `git revert` 撤销该次提交。引用修正随文件移动一起回退。
