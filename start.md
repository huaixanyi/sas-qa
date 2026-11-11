# SAS-QA 智能问卷系统 - 前后端启动与运行指南

本文档提供 **SAS-QA（Structured AI Survey - Question & Answer）** 平台的完整环境准备、后端服务启动、前端界面运行、数据库自动初始化以及一键启动脚本指南。

---

## 1. 运行环境准备 (Prerequisites)

| 组件名称 | 推荐版本 | 说明 |
|:---|:---:|:---|
| **Node.js** | `>= 18.18.0` (推荐 v20+) | 前端运行环境，支持 ESM |
| **包管理工具** | `pnpm` (推荐) / `npm` | 推荐使用 `pnpm` (执行速度更快、磁盘占用更低) |
| **Python** | `>= 3.10` (推荐 3.11 / 3.12) | 后端运行环境，全异步 FastAPI 架构 |
| **MySQL** | `>= 8.0` (可选) | 主关系型数据库；**若未开启系统会自动无感切换为内置 SQLite** |

---

## 2. 后端服务启动 (Backend)

后端服务根目录位于 `backend/`，基于 **FastAPI + SQLAlchemy 2.0 (Async) + aiomysql / aiosqlite + python-docx** 构建。

### 步骤 1：安装 Python 依赖库
打开终端，进入项目根目录：
```powershell
# 建议先激活虚拟环境 (可选但推荐):
# python -m venv venv
# .\venv\Scripts\Activate.ps1

# 安装全部核心依赖
pip install -r backend/requirements.txt
```

### 步骤 2：环境配置（可选）
如果使用 MySQL，可参考 `backend/.env.example` 在 `backend/` 目录下创建 `.env`：
```env
# 数据库模式: mysql 或 sqlite
DB_TYPE=mysql

# MySQL 连接配置
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_mysql_password
MYSQL_DATABASE=sas_qa

# 大模型 API Key (可选，未配置时自动使用离线规则推理引擎)
OPENAI_API_KEY=sk-xxxx
OPENAI_BASE_URL=https://api.deepseek.com/v1
DEFAULT_LLM_MODEL=deepseek-chat
```
> **🌟 全自动建库与建表特性**：
> - 您**无需**手动执行任何建库脚本！后端启动时会自动检测并在 MySQL 中执行 `CREATE DATABASE IF NOT EXISTS \`sas_qa\``；
> - 自动创建 `documents`、`history_records`、`questionnaires` 全部数据表和索引，并灌入初始演示例数据；
> - **即使本地未启动 MySQL 服务**，后端也会输出友好提示并**自动无感切换为本地 SQLite**（`backend/sas_qa.db`），保障运行与调试永不中断。

### 步骤 3：启动后端服务
在根目录下执行启动脚本：
```powershell
python backend/run.py
```
或者使用 Uvicorn 原生命令启动：
```powershell
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 步骤 4：验证后端就绪
- **API 根探针**：[http://localhost:8000/](http://localhost:8000/)
- **Swagger UI 交互式文档**：[http://localhost:8000/api/v1/docs](http://localhost:8000/api/v1/docs)
- **ReDoc 接口规范**：[http://localhost:8000/api/v1/redoc](http://localhost:8000/api/v1/redoc)
- **健康检查探针**：[http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)

---

## 3. 前端服务启动 (Frontend)

前端基于 **Vue 3 (Composition API) + TypeScript + Tailwind CSS v4 + Pinia + Vite** 构建。

### 步骤 1：安装前端依赖包
打开新的终端窗口，进入项目根目录：
```powershell
pnpm install
# 若未安装 pnpm，亦可使用: npm install
```

### 步骤 2：启动 Vite 本地开发服务器
```powershell
pnpm dev
```
启动成功后，终端将输出本地访问链接：
```text
  VITE v8.3.0  ready in 280 ms

  ➜  Local:   http://localhost:5173/
  ➜  Network: use --host to expose
```

### 步骤 3：浏览器访问核心功能页面
| 页面名称 | 访问路由 | 页面功能说明 |
|:---|:---|:---|
| **产品门户首页** | [`http://localhost:5173/`](http://localhost:5173/) | 产品功能展示、4步解析流程说明、核心应用场景与 CTA 引导 |
| **智能工作台** | [`http://localhost:5173/workbench`](http://localhost:5173/workbench) | Word 拖拽拟真上传、预设文档体验、多任务历史卡片管理 |
| **问卷结构化预览** | [`http://localhost:5173/preview/rec-1`](http://localhost:5173/preview/rec-1) | 独立大屏预览、大纲跳转、答卷人体验模式与 Word/Excel/JSON 导出 |

### 步骤 4：生产环境编译打包
```powershell
pnpm build
# 产物输出至 dist/ 目录，可通过 pnpm preview 进行本地生产预览
```

---

## 4. Windows 一键极速双开方案 (One-Click Launch)

项目根目录提供了两种一键并发启动脚本，任选其一均可一键拉起前后端服务：

### 方式 A：双击运行 `start.bat`（推荐）
在文件资源管理器中直接双击根目录下的 **[`start.bat`](./start.bat)**：
- 采用通用 ASCII 兼容指令，彻底杜绝 Windows CMD 中文代码页导致的命令拆分与乱码问题；
- **智能端口防冲突与自动探测**：启动时自动检测后端（8000）与前端（5173）端口，若已被占用则自动 +1 探测下一个可用端口；
- 自动拉起两个独立的终端窗口并发运行：
  1. **[Backend] 窗口**：运行 `python backend/run.py --port <Port>`
  2. **[Frontend] 窗口**：运行 `pnpm dev --port <Port>`，并动态注入对应后端通信端口
- 等待 3 秒后自动调用默认浏览器打开产品门户首页。

### 方式 B：PowerShell 运行 `start.ps1`
右键选择“使用 PowerShell 运行”或在终端中执行：
```powershell
.\start.ps1
```
内置基于 TcpListener 的端口冲突自动顺延检测，彩色终端输出各个阶段启动状态，并自动拉起浏览器。

### 方式 C：PowerShell 单行命令直接启动
```powershell
Start-Process cmd.exe -ArgumentList "/k", "python backend/run.py"; Start-Process cmd.exe -ArgumentList "/k", "pnpm dev"
```

---

## 5. 前后端双模通信机制 (Dual-Mode Fallback)

前端内部封装了自适应通信适配器（[`src/api/index.ts`](./src/api/index.ts)）：

```text
┌────────────────────────────────────────────────────────┐
│                   前端浏览器 (Frontend)                 │
└───────────────────────────┬────────────────────────────┘
                            │ 发送请求 (超时检测 1.2s)
                            ▼
               ┌────────────────────────┐
               │ 后端 8000 服务是否在线？ │
               └────────────┬───────────┘
                    是      │      否
           ┌────────────────┴────────────────┐
           ▼                                 ▼
┌──────────────────────┐          ┌──────────────────────┐
│  连接真实后端 API     │          │   自动降级至 Mock +   │
│  MySQL / 文件系统持久化│          │   LocalStorage 本地存储  │
└──────────────────────┘          └──────────────────────┘
```
- **后端开启时**：数据全量实时流转至后端 FastAPI、文件系统落盘与 MySQL 数据库；
- **后端未开启时**：前端界面依然 100% 完整可用，无白屏、无阻断，具备完备的离线演示体验。

---

## 6. 常见问题排查 (Troubleshooting)

### Q1：提示 `端口 8000 已被占用` (Port 8000 in use)？
**排查与解决**：
```powershell
# 查看占用 8000 端口的进程 PID
netstat -ano | findstr :8000
# 强制终止指定 PID 进程（如 PID 为 12345）
taskkill /F /PID 12345
```
或修改 `backend/run.py` 中的 `port=8000` 为其他端口（如 `8001`）。

### Q2：提示 `端口 5173 已被占用`？
Vite 会自动顺延寻找下一个可用端口（如 `http://localhost:5174`），无需手动处理。

### Q3：MySQL 报错 `Can't connect to MySQL server on '127.0.0.1'`？
- 系统会自动捕获该异常并**自动平滑切换至本地内置 SQLite（`backend/sas_qa.db`）**，不会影响您的正常使用；
- 若希望连接 MySQL，请检查本地 MySQL 服务是否已开启（Windows 服务中查看 `MySQL80` 是否运行），并在 `backend/.env` 中核对用户名与密码。

### Q4：Windows 终端显示中文乱码？
在 PowerShell 或 CMD 中运行前，先执行以下命令切换为 UTF-8 代码页：
```powershell
chcp 65001
```
