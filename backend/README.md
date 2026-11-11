# SAS-QA 后端服务 (Backend Service)

基于 **Python 3.12 + FastAPI + SQLAlchemy 2.0 (Async) + python-docx + OpenAI SDK** 构建的智能 Word 问卷结构化解析后端引擎。

---

## 🌟 核心特性
- **高性能异步架构**：基于 FastAPI，支持全异步非阻塞请求处理与 OpenAPI 自动文档。
- **Word 原生深度提取**：基于 `python-docx` 提取段落、粗体题号、表格行与复选框。
- **大模型驱动结构化解析**：兼容 OpenAI API 规范（支持 DeepSeek-V3 / 通义千问 Qwen / 本地 Ollama），并内置离线启发式规则引擎保底。
- **SSE 实时流式进度**：Server-Sent Events 4 阶段进度与日志推流。
- **开箱即用 SQLite 持久化**：启动自动建表并灌入 4 条基准记录，方便快速联调。
- **多格式一键导出**：一键将问卷导出为干净排版的 Word（`.docx`）、Excel 题库字典（`.xlsx`）或标准 JSON Schema。

---

## 🚀 快速启动

### 1. 安装依赖
```bash
pip install -r backend/requirements.txt
```

### 2. 启动服务
```bash
python backend/run.py
```
服务启动后访问：
- **完整接口文档**：详见根目录 [`api.md`](../api.md)
- **Swagger 交互文档**：`http://localhost:8000/api/v1/docs`
- **Redoc 文档**：`http://localhost:8000/api/v1/redoc`
- **系统探针**：`http://localhost:8000/api/v1/health`

---

## ⚙️ 可选环境变量配置
创建 `.env` 文件或在系统环境变量中配置：
```bash
# 大模型配置（可选，未配置时自动使用内置启发式引擎）
OPENAI_API_KEY=sk-your-api-key
OPENAI_BASE_URL=https://api.deepseek.com/v1
DEFAULT_LLM_MODEL=deepseek-chat

# 数据库配置（可选，默认内置 SQLite）
DATABASE_URL=sqlite+aiosqlite:///sas_qa.db
```
