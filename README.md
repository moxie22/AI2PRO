# AI2PRO

从零做 Agent 的学习仓库：前半段是 API / function calling 的练习脚本，后半段是一套可独立部署的 Agent 客服。

## 目录

- `temperature_lab.py`、`step2_basics.py`、`step3_tool.py`、`step3_real.py`、`selfcheck_lab.py`：大模型参数、messages 结构、工具调用、真实 API 的练习脚本
- `运行*.bat`：上面脚本的双击启动入口
- `selfhosted/`：不依赖托管平台的自建客服（前端 + 后端 + 8 个免费 API 工具 + 驾驶舱后台）

## 自建客服

完整的部署步骤见 `selfhosted/部署手册.md`。核心结构：

| 文件 | 作用 |
|---|---|
| `selfhosted/server.py` | 后端：收请求、持密钥、调模型、执行工具，零第三方依赖 |
| `selfhosted/tools.py` | 8 个免费 API 工具的注册表与执行器 |
| `selfhosted/public/index.html` | 访客对话页 |
| `selfhosted/public/admin.html` | 驾驶舱后台：看状态、改配置、管理工具 |
| `selfhosted/start.bat.example` | Windows 启动脚本模板，复制为 start.bat 后填 key |
| `selfhosted/.env.example` | 环境变量模板 |
| `selfhosted/data/config.example.json` | 客服配置模板 |

## 密钥与配置

**密钥和后台配置不进仓库。** 后端读三个环境变量：

- `DEEPSEEK_KEY`：DeepSeek API key，只在服务器设置
- `ADMIN_TOKEN`：后台管理口令
- `PORT`：端口，默认 8000

`data/config.json`（后台里改出来的客服名、提示词、工具开关）是运行态数据，也在 `.gitignore` 里排除。部署时从 `config.example.json` 复制一份出来改。
