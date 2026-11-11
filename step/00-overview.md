# Step 00: 项目总体开发路线与全景规划

## 1. 项目简介
**SAS-QA（Structured AI Survey - Question & Answer）** 是一套面向企业与个人用户的智能化 Word 问卷结构化解析平台。它通过现代 Web 前端与底层 AI 语义推理后端，将非结构化、复杂排版的 Word 文档（`.doc` / `.docx`）自动抽取为具备题目类型、选项编码、必填约束、跳题关联网络的标准数字问卷，支持在线审阅、作答模拟与多格式导出。

---

## 2. 核心技术栈总览

```text
┌────────────────────────────────────────────────────────────────────────┐
│                          前端应用层 (Frontend)                           │
│  Vue 3 (Composition API) + TypeScript + Tailwind CSS v4 + Pinia + Vite │
│  Vue Router 4 + Lucide Icons + Canvas Confetti                         │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTP / RESTful API + SSE 流式推流
┌───────────────────────────────────▼────────────────────────────────────┐
│                          后端服务层 (Backend)                            │
│  Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2.0 (Async) + SQLite │
│  python-docx + openpyxl + OpenAI SDK (DeepSeek / Qwen / 本地模型)       │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. 开发步骤全流程分解

| 阶段步骤 | 文件名称 | 核心目标与交付内容 |
| :--- | :--- | :--- |
| **Step 01** | [`01-requirements-and-design.md`](./01-requirements-and-design.md) | **需求分析与 UI/UX 视觉系统规范**：解析两份设计原图，确立配色、字体、手绘涂鸦规范与模块职责划分。 |
| **Step 02** | [`02-frontend-scaffolding-and-modules.md`](./02-frontend-scaffolding-and-modules.md) | **前端脚手架与架构模块拆分**：配置 Vite + Tailwind v4 + TS，建立 api、stores、types、components 分层结构。 |
| **Step 03** | [`03-frontend-pages-and-interaction.md`](./03-frontend-pages-and-interaction.md) | **核心页面与全功能交互实现**：打造门户页产品介绍、工作台拟真上传、独立路由预览页（`/preview/:id`）与答卷模拟。 |
| **Step 04** | [`04-backend-architecture-and-models.md`](./04-backend-architecture-and-models.md) | **后端架构搭建与持久化数据建模**：配置 FastAPI 基础框架、异步 SQLAlchemy ORM、Pydantic DTO 与预设数据灌入。 |
| **Step 05** | [`05-ai-parsing-pipeline.md`](./05-ai-parsing-pipeline.md) | **Word 底层解析与 AI 结构化流水线**：基于 python-docx 提取段落与表格，实现大模型 Few-Shot 与离线规则引擎双模态。 |
| **Step 06** | [`06-api-and-realtime-sse.md`](./06-api-and-realtime-sse.md) | **RESTful 接口开发与 SSE 实时推流**：实现文件上传异步调度、SSE 4阶段流式推流、问卷在线修改及多格式导出。 |
| **Step 07** | [`07-integration-testing-and-deployment.md`](./07-integration-testing-and-deployment.md) | **前后端自适应联调、自动化测试与部署**：实现自适应降级机制，运行单元测试，提供 Docker 生产部署方案。 |
| **专项模块**| [`document-upload/00-index.md`](./document-upload/00-index.md) | **文档上传与生命周期管理专项模块**：包含魔数安全校验、SHA-256 秒传、分级目录落盘、ORM 模型及全套自动化测试套件。 |
| **接口规范**| [`../api.md`](../api.md) | **系统 RESTful API 完整规范文档**：全量 15 个端点详细参数、响应模型、SSE 推流及 Curl 示例。 |
| **运行指南**| [`../start.md`](../start.md) | **前后端启动与运行部署指南**：环境依赖、启动命令、双模容灾及 Windows 一键批处理脚本。 |

---

## 4. 关键交付产物与验证标准
1. **视觉高度还原**：严格对齐门户页与工作台两份视觉样式的色彩体系、3D 拟真图标、手绘涂鸦线与间距层级。
2. **职责边界清晰**：门户页专注于产品价值传达与场景呈现，工作台专注于核心解析任务与历史记录管理。
3. **独立预览体验**：弃用弹框预览，采用独立路由 `/preview/:id`，支持题目大纲锚点跳转、在线答卷模拟与 JSON 源码展示。
4. **自适应双模驱动**：前端在后端离线时平滑采用 Mock + LocalStorage 运行，后端启动时自动切换为真实网络通信，健壮度 100%。
