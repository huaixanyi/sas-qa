# SAS-QA 后端架构设计与技术实施方案

---

## 1. 系统概述与业务背景

### 1.1 系统定位
**SAS-QA（Structured AI Survey - Question & Answer）** 是一套企业级 **Word 格式问卷与调研文档自动化结构化提取平台**。系统通过融合“规则启发式版式分析”与“前沿大语言模型（LLM）深度语义理解”，将非结构化、版式多样的 Word（`.doc` / `.docx`）文档，秒级解析并重构成包含题目编号、题干、题型约束、选项列表、跨题跳转逻辑的标准化数字问卷，并支持在线多维审阅、模拟作答与多平台格式导出。

### 1.2 核心解决的业务痛点
1. **繁琐的手动录入**：传统问卷上线需人工将几十页 Word 复制粘贴至问卷平台，单份耗时 1~3 小时，极易漏填选项与题干。
2. **复杂的逻辑错漏**：中文文档常夹杂“若选A则跳转第N题”、“若选其他请注明”等自然语言跳题规则，人工配置极易产生死循环与断链。
3. **格式壁垒与无法复用**：Word 排版混杂无法直接作为题库资产沉淀，系统需输出标准 JSON Schema、Excel 题库字典及主流平台导入包。

---

## 2. 技术选型与权衡分析

| 模块类别 | 推荐选型 | 备选方案 | 选型权衡依据 |
| :--- | :--- | :--- | :--- |
| **开发语言与环境** | **Python 3.12** | Java / TypeScript | Python 拥有全球最完善的自然语言处理、大模型 SDK（OpenAI, LangChain, vLLM）及文档深度解析生态，研发迭代效率极高。 |
| **Web 核心框架** | **FastAPI** | Flask / Django / NestJS | 原生基于 Starlette 与 Pydantic v2，全异步非阻塞高并发能力强；自动生成标准 OpenAPI / Swagger 交互文档；内建依赖注入机制。 |
| **文档底层解析** | **python-docx + lxml** | Apache POI / Mammoth | 轻量、无 Java 虚拟机常驻开销；能够原生遍历 Word 的段落（Paragraph）、运行块（Run）、表格（Table）以及底层 XML 复选框符号。 |
| **大模型语义提取** | **OpenAI SDK 协议 (DeepSeek / Qwen / GPT-4o)** | 原生 HuggingFace | 遵循统一标准化 Client 接口，可在商业公有云模型（DeepSeek-V3, 通义千问 Qwen-2.5-Max）与企业私有化部署（Ollama, vLLM）间无缝平滑切换。 |
| **数据库与持久化** | **SQLAlchemy 2.0 (Async) + aiosqlite / PostgreSQL** | MongoDB / MySQL | 兼顾开发轻量化（开箱即用 SQLite 单文件数据库）与生产企业级扩展（PostgreSQL 高级 JSONB 索引与高并发事务）。 |
| **数据导出引擎** | **python-docx + openpyxl** | Pandas / CSV | 支持将结构化问卷高精重构回干净清爽的规范 Word 模版与标准 Excel 题库表格。 |
| **实时进度推流** | **SSE (Server-Sent Events)** | WebSocket / Polling | HTTP 单向推流协议开销低，完美契合“文档解析 4 阶段进度与日志推送”场景，断线自重连机制完善，无需维护全双工复杂连接。 |

---

## 3. 整体系统分层架构设计

系统采用现代化**分层微服务与领域驱动设计（DDD）**思想，整体划分为五层架构：

```mermaid
flowchart TD
    subgraph Client["前端客户端 (Web)"]
        UI_Portal["门户页 /"]
        UI_Workbench["工作台 /workbench"]
        UI_Preview["独立问卷预览页 /preview/:id"]
    end

    subgraph Gateway["网关接入层"]
        ReverseProxy["Nginx / 反向代理"]
        CORS_MW["CORS 跨域与请求追踪中间件"]
        RateLimit["令牌桶请求限流器"]
    end

    subgraph API_Layer["FastAPI 路由接口层 (API Layer)"]
        R_Docs["/api/v1/documents - 文档上传与生命周期"]
        R_Parse["/api/v1/parse - 上传与流式推流"]
        R_Records["/api/v1/records - 历史记录管理"]
        R_Questionnaire["/api/v1/questionnaire - 问卷审阅与导出"]
        R_Health["/api/v1/health - 健康检查探针"]
    end

    subgraph Service_Layer["业务逻辑服务层 (Service Layer)"]
        Doc_Svc["DocumentService & StorageService (物理文件落盘与元数据管理)"]
        Task_Mgr["AsyncTaskManager (异步任务调度)"]
        Record_Svc["RecordService (记录生命周期)"]
        Questionnaire_Svc["QuestionnaireService (问卷校验与模型维护)"]
        Export_Svc["ExportService (Word / Excel / JSON 导出转换)"]
    end

    subgraph Core_Engine["AI 智能解析核心引擎 (Core AI Pipeline)"]
        Docx_Cleaner["DocxParser (文档排版与段落结构树清洗)"]
        LLM_Engine["AIExtractor (大模型结构化语义抽取)"]
        Logic_Inferrer["LogicInferrer (跨题逻辑分支与跳题验证)"]
        Schema_Validator["SchemaValidator (Pydantic 容错修正与格式化)"]
    end

    subgraph Storage_Layer["数据与存储层 (Storage & Persistence)"]
        FileStore["物理文件系统 (storage/uploads/YYYY/MM/DD/) - 物理文档存储"]
        DB[(MySQL 8.0 - 元数据中心 / 结构化问卷主库)]
    end

    Client -->|HTTPS / REST & SSE| Gateway
    Gateway --> API_Layer
    API_Layer --> Service_Layer
    Service_Layer --> Core_Engine
    Service_Layer --> Storage_Layer
    Core_Engine --> Storage_Layer
```

---

## 4. AI 智能解析引擎流水线（AI Pipeline）

文档解析采用**启发式工程预处理 + 大语言模型结构化推理 + 规则引擎后验**的混合流水线：

```mermaid
sequenceDiagram
    autonumber
    actor User as 用户 / 前端
    participant API as FastAPI 接口
    participant TaskPool as 后台异步任务池
    participant DocxEngine as python-docx 结构解析器
    participant LLMEngine as AI 语义大模型引擎
    participant LogicEngine as 逻辑关系校验引擎
    participant DB as 数据库持久层

    User->>API: POST /api/v1/parse/upload (上传 .docx 文件)
    API->>DB: 写入记录，初始状态 status="parsing"
    API-->>User: 立即响应 task_id 与 record_id
    API->>TaskPool: 投递异步解析任务 (Background Task)
    
    par 实时进度推流
        User->>API: GET /api/v1/parse/progress/{task_id} (SSE 推流)
    and 核心解析流水线
        TaskPool->>API: SSE 推送: Step 1 (15%) 文档结构清洗中...
        TaskPool->>DocxEngine: 读取段落、粗体、列表标记、表格单元格
        DocxEngine-->>TaskPool: 输出规整文本块与原始样式树
        
        TaskPool->>API: SSE 推送: Step 2 (45%) AI 语义识别与题型推断...
        TaskPool->>LLMEngine: Few-Shot Prompt + JSON Mode 提取题型与选项
        LLMEngine-->>TaskPool: 返回初步题目 JSON 列表
        
        TaskPool->>API: SSE 推送: Step 3 (75%) 逻辑分支与跳题推断...
        TaskPool->>LogicEngine: 识别自然语言跳题规则 (如 "选A答第4题")，检测死循环
        LogicEngine-->>TaskPool: 构建 LogicRule 关联网络
        
        TaskPool->>API: SSE 推送: Step 4 (95%) 格式化问卷模型构建...
        TaskPool->>DB: 持久化完整的 Questionnaire 数据，status="completed"
        TaskPool->>API: SSE 推送: Step 4 (100%) 解析完成
    end

    User->>API: GET /api/v1/records/{record_id} (获取完整问卷)
    API-->>User: 返回结构化数据并引导跳转 /preview/{id}
```

### 4.1 核心解析步骤详解
1. **阶段 1：文档解析与排版清洗（DocxParser）**
   - 剔除页眉、页脚、版权水印声明等噪声文本；
   - 提取段落编号层级（`一、`、`1.`、`（1）`、`A.`、`[ ]`、`○`、`☑`）；
   - 将表格题（如员工评分矩阵表）打平成标准行-列语义单元。
2. **阶段 2：AI 语义大模型识别（AIExtractor）**
   - 构建针对问卷场景优化的结构化 System Prompt；
   - 采用大模型标准 JSON Mode 输出，严格按照 Pydantic 定义提取 `Question`、`Option` 列表；
   - 自动推断题型分类（`single_choice` 单选、`multiple_choice` 多选、`rating` 打分、`text` 问答、`matrix` 矩阵）。
3. **阶段 3：逻辑分支与跳题推断（LogicInferrer）**
   - 正则 + 语义匹配中文跳转意图（如“请转答第 X 题”、“跳至最后一题”）；
   - 构造有向无环图（DAG），验证题号跳转有效性，避免断链死循环。
4. **阶段 4：容错纠偏与标准化入库（SchemaValidator）**
   - 统一自动纠偏连续题号；计算解析置信度评分（Accuracy Score）；
   - 输出完整的 `QuestionnaireData` JSON 模型入库。

---

## 5. 数据库模型与 E-R 关系设计

```mermaid
erDiagram
    DOCUMENTS ||--o| HISTORY_RECORDS : "1 对 1 或秒传映射"
    HISTORY_RECORDS ||--o| QUESTIONNAIRES : "1 对 1 关联解析结果"
    QUESTIONNAIRES ||--|{ QUESTIONS : "包含 1 到多道"
    QUESTIONS ||--o{ QUESTION_OPTIONS : "包含 0 到多个选项"
    QUESTIONS ||--o{ LOGIC_RULES : "绑定 0 到多个跳题规则"

    DOCUMENTS {
        string id PK "文档ID (doc-xxx)"
        string file_name "原始文档名称"
        string file_ext "扩展名 (.docx/.doc)"
        int file_size_bytes "字节大小"
        string file_size_str "可视化大小 (如 2.4 MB)"
        string file_hash "SHA-256 散列值 (秒传索引)"
        string file_path "物理文件系统存储绝对路径"
        string mime_type "媒体类型"
        string status "状态: uploaded/parsing/completed"
        boolean is_duplicate "是否秒传复用"
        string record_id FK "关联历史记录ID"
        datetime created_at "上传时间"
        datetime updated_at "更新时间"
    }

    HISTORY_RECORDS {
        string id PK "记录ID (rec-xxx)"
        string file_name "原始文档名称"
        string file_size "文件大小展示字符"
        string upload_time "上传展示时间"
        string status "状态: completed/parsing/failed/uploaded"
        int progress "解析进度 0-100"
        string status_text "状态描述文案"
        string error_message "失败错误信息"
        datetime created_at "创建时间"
        datetime updated_at "更新时间"
    }

    QUESTIONNAIRES {
        string id PK "问卷ID (q-xxx)"
        string record_id FK "关联历史记录ID"
        string title "问卷主标题"
        string subtitle "问卷副标题"
        string description "问卷引导文案"
        int total_questions "题目总数"
        float accuracy_score "AI解析准确率评分 (99.4%)"
        string parsing_duration "解析耗时 (3.6秒)"
        int word_count "文档字数统计"
        datetime created_at "创建时间"
        datetime updated_at "更新时间"
    }

    QUESTIONS {
        string id PK "题目ID (q-item-xxx)"
        string questionnaire_id FK "问卷ID"
        int number "题号序号 (1, 2, 3...)"
        string type "题型: single_choice/multiple_choice/rating/text"
        string title "题干内容"
        string description "题干补充说明/提示"
        boolean is_required "是否必填 (true/false)"
        int min_select "多选最少选几项"
        int max_select "多选最多选几项"
        int max_score "评分题满分 (如5分/10分)"
    }

    QUESTION_OPTIONS {
        string id PK "选项ID (opt-xxx)"
        string question_id FK "题目ID"
        string code "选项编号代码 (A, B, C...)"
        string label "选项文本内容"
        boolean has_input "是否包含其他填写框"
    }

    LOGIC_RULES {
        string id PK "规则ID (rule-xxx)"
        string question_id FK "源题目ID"
        string target_question_id "目标跳转题目ID"
        string condition "触发条件: equals/includes/not_equals"
        string condition_value "触发选项ID"
        string action "动作: show/hide/jump_to"
    }
```

---

## 6. 核心 RESTful API 接口规范

系统遵循标准 RESTful 规范，前缀为 `/api/v1`：

### 6.1 文档上传与解析模块

#### 1. 上传 Word 文档并启动解析
- **请求**：`POST /api/v1/parse/upload`
- **Content-Type**：`multipart/form-data`
- **入参**：
  - `file`: 二进制文件流（`.doc` / `.docx`，最大限制 50MB）
- **响应**（HTTP 200）：
```json
{
  "code": 200,
  "message": "文件上传成功，AI 解析流水线已启动",
  "data": {
    "taskId": "task-1726589123000",
    "recordId": "rec-1726589123000",
    "fileName": "产品需求问卷.docx",
    "fileSize": "3.8 MB",
    "status": "parsing"
  }
}
```

#### 2. 实时多阶段解析进度推流（SSE）
- **请求**：`GET /api/v1/parse/progress/{taskId}`
- **Accept**：`text/event-stream`
- **推流消息样例**：
```text
event: progress
data: {"step": 1, "percent": 25, "message": "正在解析 Word 段落与版式结构...", "status": "running"}

event: progress
data: {"step": 2, "percent": 65, "message": "AI 大模型正在识别题目与选项结构...", "status": "running"}

event: progress
data: {"step": 3, "percent": 90, "message": "正在推断分支跳题与关联逻辑...", "status": "running"}

event: complete
data: {"step": 4, "percent": 100, "message": "解析完成！", "recordId": "rec-1726589123000", "status": "completed"}
```

---

### 6.2 历史解析记录管理模块

#### 3. 获取历史解析记录列表
- **请求**：`GET /api/v1/records?status=all&keyword=&limit=20&page=1`
- **响应**（HTTP 200）：
```json
{
  "code": 200,
  "data": {
    "total": 4,
    "items": [
      {
        "id": "rec-1",
        "fileName": "产品需求文档.docx",
        "fileSize": "3.8 MB",
        "uploadTime": "2024-09-12 14:30",
        "status": "completed",
        "statusText": "解析完成",
        "totalQuestions": 6,
        "accuracyScore": 99.2
      }
    ]
  }
}
```

#### 4. 重命名历史记录
- **请求**：`PUT /api/v1/records/{id}/rename`
- **入参**：`{ "newFileName": "新产品调研表.docx" }`
- **响应**（HTTP 200）：更新后的记录对象。

#### 5. 删除历史记录
- **请求**：`DELETE /api/v1/records/{id}`
- **响应**（HTTP 200）：`{ "code": 200, "message": "删除成功" }`

---

### 6.3 问卷结构模型与导出模块

#### 6. 获取结构化问卷详情
- **请求**：`GET /api/v1/questionnaire/{recordId}`
- **响应**（HTTP 200）：返回完整结构化问卷模型 `QuestionnaireData`（包含各题目及选项）。

#### 7. 保存/在线修改问卷题目
- **请求**：`PUT /api/v1/questionnaire/{recordId}`
- **入参**：更新后的 `QuestionnaireData` 完整实体。
- **响应**（HTTP 200）：`{ "code": 200, "message": "问卷更新成功" }`

#### 8. 多格式导出问卷
- **请求**：`POST /api/v1/questionnaire/{recordId}/export`
- **入参**：`{ "format": "docx" | "xlsx" | "json" | "wjx" }`
- **响应**：下载生成的二进制文件流或标准文本响应。

---

## 7. 高并发与长耗时任务方案

1. **异步解耦架构**：
   - 文件上传仅负责“文件落盘校验 + 创建任务单”，在 `< 200ms` 内即刻响应用户，杜绝长请求超时（HTTP 504）。
   - 核心解析任务交由 `FastAPI BackgroundTasks` 或异步任务池执行。
2. **大模型调用高可用与重试**：
   - 增加**指数退避重试（Exponential Backoff）**与超时机制（默认 45 秒超时）。
   - 增加降级备用模型策略（如默认主推 DeepSeek-V3，发生熔断时自动平滑切换至 Qwen 或本地 Ollama）。
3. **任务状态心跳与容灾恢复**：
   - 任务状态持久化保存在数据库；服务重启时自动扫描处理中（`parsing` 超过 5 分钟）的任务，自动标记失败并提供“重新解析”能力。

---

## 8. 企业级安全合规体系

1. **文件上传安全拦截**：
   - 采用文件头魔数（Magic Number）严格校验真实文件类型，杜绝后缀伪造的恶意可执行脚本；
   - 限制单个文件不超过 50MB，针对超大文件进行流式写入，防止内存溢出。
2. **Prompt 注入防御与内容安全**：
   - 用户文档内容与 System Instruction 进行严格结构化界定，防止 Word 内部夹杂“Ignore previous instructions”恶意指令破坏输出格式；
   - 敏感信息脱敏过滤器（手机号、身份证号等私密信息可选在入库前自动打码）。
3. **数据隔离与加密存储**：
   - 文件路径使用 UUID 重命名存储，杜绝目录遍历攻击；
   - 支持设置文档临时保留周期（如 30 天后自动清理原文件缓存）。

---

## 9. 目录结构与实施计划

### 9.1 后端工程目录结构
```text
backend/
├── app/
│   ├── api/                         # API 路由聚合与依赖注入
│   │   ├── deps.py                  # DB 会话与鉴权依赖
│   │   └── v1/
│   │       ├── endpoints/
│   │       │   ├── parse.py         # 上传与 SSE 推流
│   │       │   ├── records.py       # 历史记录 CRUD
│   │       │   ├── questionnaire.py # 问卷详情、编辑与导出
│   │       │   └── health.py        # 健康探针
│   │       └── router.py            # API v1 路由总入口
│   ├── core/                        # 系统核心基础设施
│   │   ├── config.py                # 环境变量与 Pydantic Settings
│   │   ├── database.py              # 异步 SQLAlchemy 会话工厂
│   │   └── security.py              # 文件安全与类型校验
│   ├── models/                      # SQLAlchemy ORM 数据库实体
│   │   ├── base.py
│   │   ├── record.py                # 历史记录实体
│   │   └── questionnaire.py         # 问卷、题目、选项实体
│   ├── schemas/                     # Pydantic 输入/输出 DTO 校验模型
│   │   ├── questionnaire.py         # 问卷 Schema
│   │   └── record.py                # 记录与任务 DTO
│   ├── services/                    # 核心业务与引擎服务
│   │   ├── docx_parser.py           # 原生 python-docx 文档解析清洗
│   │   ├── ai_extractor.py          # AI 大模型提示词与结构化提取引擎
│   │   ├── export_service.py        # Word / Excel / JSON 导出引擎
│   │   └── record_service.py        # 业务逻辑编排
│   ├── utils/
│   │   └── storage.py               # 本地/云端存储管理
│   └── main.py                      # FastAPI 启动入口、中间件与生命周期
├── storage/                         # 上传与导出的本地文件目录
│   ├── uploads/
│   └── exports/
├── requirements.txt                 # Python 依赖清单
├── run.py                           # 快速本地启动脚本
└── README.md
```

### 9.2 实施步骤
1. 构建 `app/core` 与 `app/models`，完成异步 SQLite 数据库引擎与数据表自动化迁移。
2. 构建 `app/schemas`，严格对齐前端已实现的 TypeScript 结构。
3. 实现 `services/docx_parser.py` 与 `services/ai_extractor.py`，支持 Word 段落/表格结构读取与 AI 智能解析输出。
4. 实现 `services/export_service.py`，支持生成规范 Word、Excel 与 JSON 导出。
5. 编写全套 RESTful API 与 SSE 推流路由，测试联调验证。
