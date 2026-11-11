# SAS-QA 智能问卷系统 - RESTful API 接口文档

本文档详细描述 **SAS-QA (Structured AI Survey - Question & Answer)** 平台的后端 API 接口规范、请求参数、响应结构、数据模型及联调示例。

---

## 1. 全局接口规范与基础说明

- **Base URL**：`http://localhost:8000/api/v1`
- **Swagger 在线交互文档**：`http://localhost:8000/api/v1/docs`
- **ReDoc 文档**：`http://localhost:8000/api/v1/redoc`
- **数据传输编码**：`UTF-8`
- **通用数据格式**：`application/json`（文件上传为 `multipart/form-data`，实时流为 `text/event-stream`）
- **时间格式**：`YYYY-MM-DD HH:mm:ss`（本地时间）或 ISO 8601 UTC

### 统一错误码与异常响应格式
当接口发生业务错误或参数校验失败时，返回标准 HTTP 错误状态码，响应体结构如下：
```json
{
  "detail": "错误描述原因"
}
```
常见 HTTP 状态码说明：
- `200 OK`：请求成功处理并返回
- `400 Bad Request`：请求参数非法、文件类型不支持或二进制魔数不匹配
- `404 Not Found`：指定的文档、历史记录或问卷实体不存在
- `422 Unprocessable Entity`：请求 Body 字段未能通过 Pydantic Schema 校验
- `500 Internal Server Error`：服务端未知内部异常（附带事务补偿）

---

## 2. 模块接口导航总览

| 模块名称 | 接口路径 | 请求方式 | 功能概述 |
|:---|:---|:---:|:---|
| **系统探针** | `/health` | `GET` | 系统健康状态与版本检查 |
| **文档管理** | `/documents/upload` | `POST` | 上传 Word 问卷文档（物理落盘文件系统 + MySQL 元数据） |
| **文档管理** | `/documents` | `GET` | 分页拉取已上传的文档元数据列表 |
| **文档管理** | `/documents/{doc_id}` | `GET` | 获取指定文档元数据详情 |
| **文档管理** | `/documents/{doc_id}/download` | `GET` | 流式安全下载原始 Word 文档 |
| **文档管理** | `/documents/{doc_id}` | `DELETE` | 删除文档记录（按引用计数联动清理物理文件） |
| **历史记录** | `/records` | `GET` | 获取工作台历史解析记录列表（支持搜索与状态筛选） |
| **历史记录** | `/records/{record_id}` | `GET` | 获取单条历史记录详情及关联问卷简况 |
| **历史记录** | `/records/{record_id}/rename` | `PUT` | 对历史记录文档进行重命名 |
| **历史记录** | `/records/{record_id}` | `DELETE` | 删除指定的历史记录 |
| **AI 解析流** | `/parse/upload` | `POST` | 上传文档并立即触发后台异步 AI 4 阶段解析流水线 |
| **AI 解析流** | `/parse/progress/{task_id}` | `GET` | SSE 实时推流：长连接分发解析阶段进度 |
| **问卷模型** | `/questionnaire/{record_id}` | `GET` | 获取问卷结构化模型（题目树、选项与逻辑网络） |
| **问卷模型** | `/questionnaire/{record_id}` | `PUT` | 在线保存/更新问卷题目与元信息配置 |
| **问卷导出** | `/questionnaire/{record_id}/export` | `GET` | 问卷多格式导出（Word .docx / Excel .xlsx / JSON Schema） |

---

## 3. 详细接口规范

### 3.1 系统基础与健康探针 (System & Health)

#### 1. 根路径探针
- **请求方式**：`GET /`
- **功能描述**：获取当前运行服务的基本元信息与文档链接。
- **响应示例** (`200 OK`)：
  ```json
  {
    "project": "SAS-QA AI 问卷智能结构化解析系统",
    "version": "1.0.0",
    "docs": "/api/v1/docs",
    "health": "/api/v1/health"
  }
  ```

#### 2. 系统健康检查探针
- **请求方式**：`GET /api/v1/health`
- **功能描述**：Kubernetes / Docker 探针及集群负载均衡健康巡检。
- **响应示例** (`200 OK`)：
  ```json
  {
    "status": "healthy",
    "service": "SAS-QA AI Backend Engine",
    "version": "1.0.0"
  }
  ```

---

### 3.2 文档上传与生命周期管理 (Document Management)

#### 1. 上传 Word 问卷文档
- **请求方式**：`POST /api/v1/documents/upload`
- **请求格式**：`multipart/form-data`
- **底层架构**：
  1. 先进行文件三道防线安全校验（扩展名、体积上限、Magic Bytes 校验）；
  2. 计算 SHA-256 散列值，查库判断是否命中秒传；
  3. 若非重复，立即写入物理磁盘（`storage/uploads/YYYY/MM/DD/{hash}_{name}`）；
  4. 验证写盘成功后，将元数据持久化入 MySQL；若 MySQL 失败则触发物理回滚补偿。
- **请求参数**：
  | 参数名 | 位于 | 类型 | 必填 | 说明 |
  |:---|:---|:---|:---:|:---|
  | `file` | FormData | `File` | 是 | Word 文档文件（仅限 `.docx` 或 `.doc`） |
  | `create_record` | Query | `bool` | 否 | 是否同步在工作台创建解析占位记录，默认 `true` |
- **响应参数** (`DocumentUploadResponse`)：
  | 字段名 | 类型 | 说明 |
  |:---|:---|:---|
  | `docId` | string | 文档唯一标识 ID，如 `doc-f7d345b49532` |
  | `fileName` | string | 原始文件名 |
  | `fileExt` | string | 扩展名，如 `.docx` |
  | `fileSizeBytes` | int | 物理文件字节数 |
  | `fileSizeStr` | string | 格式化大小，如 `2.4 MB` |
  | `fileHash` | string | 全量 SHA-256 散列值（秒传索引） |
  | `mimeType` | string | MIME 媒体类型 |
  | `status` | string | 当前状态，固定为 `uploaded` |
  | `isDuplicate` | bool | 是否命中秒传缓存（`true` 表示直接复用物理文件） |
  | `uploadTime` | string | 上传时间串 |
  | `recordId` | string | 关联创建的工作台记录 ID |
  | `downloadUrl` | string | 原件安全流式下载 URL |
  | `parseUrl` | string | 触发 AI 解析流水线的 URL |
- **响应示例** (`200 OK`)：
  ```json
  {
    "docId": "doc-0e6d9d2b4d63",
    "fileName": "2024年智能办公软件用户满意度与需求调研.docx",
    "fileExt": ".docx",
    "fileSizeBytes": 245760,
    "fileSizeStr": "240.0 KB",
    "fileHash": "39b5282b5fe27d1487f8976bce9856f616d2f33f6a27e3692aa4f952f4c3a109",
    "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "status": "uploaded",
    "isDuplicate": false,
    "uploadTime": "2026-09-17 21:42:21",
    "recordId": "rec-1789652541-bd4131",
    "downloadUrl": "/api/v1/documents/doc-0e6d9d2b4d63/download",
    "parseUrl": "/api/v1/documents/doc-0e6d9d2b4d63/parse"
  }
  ```

#### 2. 分页获取已上传文档列表
- **请求方式**：`GET /api/v1/documents`
- **Query 参数**：
  - `limit` (int，默认 20，范围 1-100)：每页条数
  - `offset` (int，默认 0)：起始偏移游标
- **响应示例** (`200 OK`)：
  ```json
  {
    "total": 1,
    "items": [
      {
        "id": "doc-0e6d9d2b4d63",
        "fileName": "2024年智能办公软件用户满意度与需求调研.docx",
        "fileExt": ".docx",
        "fileSizeBytes": 245760,
        "fileSizeStr": "240.0 KB",
        "fileHash": "39b5282b5fe27d1487f8976bce9856f616d2f33f6a27e3692aa4f952f4c3a109",
        "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "status": "uploaded",
        "isDuplicate": false,
        "recordId": "rec-1789652541-bd4131",
        "createdAt": "2026-09-17 21:42:21",
        "updatedAt": "2026-09-17 21:42:21",
        "downloadUrl": "/api/v1/documents/doc-0e6d9d2b4d63/download"
      }
    ]
  }
  ```

#### 3. 获取指定文档详情
- **请求方式**：`GET /api/v1/documents/{doc_id}`
- **Path 参数**：`doc_id` (string，必填) - 文档唯一 ID
- **响应示例** (`200 OK`)：返回与列表单条一致的 `DocumentDetailResponse` 对象。

#### 4. 流式安全下载原始 Word 文档
- **请求方式**：`GET /api/v1/documents/{doc_id}/download`
- **Path 参数**：`doc_id` (string，必填) - 文档唯一 ID
- **响应头**：
  - `Content-Type`: `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
  - `Content-Disposition`: `attachment; filename="...docx"`
- **响应体**：原始二进制文件流。

#### 5. 删除文档记录与物理清理
- **请求方式**：`DELETE /api/v1/documents/{doc_id}`
- **Path 参数**：`doc_id` (string，必填)
- **安全机制**：先删除 MySQL 元数据，并校验当前物理文件是否被其他秒传记录引用；仅在引用计数清零后才物理擦除磁盘文件。
- **响应示例** (`200 OK`)：
  ```json
  {
    "docId": "doc-0e6d9d2b4d63",
    "success": true,
    "message": "文档及关联数据删除成功"
  }
  ```

---

### 3.3 历史解析记录管理 (History Records)

#### 1. 获取工作台历史解析记录列表
- **请求方式**：`GET /api/v1/records`
- **Query 参数**：
  - `status` (string，可选)：按状态过滤，可选值 `completed` / `parsing` / `failed` / `uploaded`
  - `keyword` (string，可选)：按文档名称模糊搜索
- **响应示例** (`200 OK`)：
  ```json
  {
    "total": 4,
    "items": [
      {
        "id": "rec-1",
        "fileName": "产品需求文档.docx",
        "fileSize": "3.8 MB",
        "uploadTime": "2024-09-12 14:30",
        "status": "completed",
        "progress": 100,
        "statusText": "解析完成",
        "questionnaire": {
          "id": "q-1",
          "title": "2024年智能办公软件用户满意度与需求调研",
          "totalQuestions": 4,
          "metadata": {
            "accuracyScore": 99.4,
            "parsingDuration": "3.6 秒"
          }
        }
      }
    ]
  }
  ```

#### 2. 获取单条记录详情
- **请求方式**：`GET /api/v1/records/{record_id}`
- **Path 参数**：`record_id` (string，必填)
- **响应示例** (`200 OK`)：返回单个 `HistoryRecordSchema` 记录对象。

#### 3. 重命名历史记录
- **请求方式**：`PUT /api/v1/records/{record_id}/rename`
- **请求格式**：`application/json`
- **请求体**：
  ```json
  {
    "newFileName": "2024年度客户满意度终稿调研.docx"
  }
  ```
- **响应示例** (`200 OK`)：
  ```json
  {
    "code": 200,
    "message": "重命名成功"
  }
  ```

#### 4. 删除指定历史记录
- **请求方式**：`DELETE /api/v1/records/{record_id}`
- **Path 参数**：`record_id` (string，必填)
- **响应示例** (`200 OK`)：
  ```json
  {
    "code": 200,
    "message": "删除记录成功"
  }
  ```

---

### 3.4 Word 文档 AI 解析与 SSE 实时推流 (AI Parsing & Realtime SSE)

#### 1. 上传文档并触发 AI 异步流水线
- **请求方式**：`POST /api/v1/parse/upload`
- **请求格式**：`multipart/form-data`
- **请求参数**：
  | 参数名 | 位于 | 类型 | 必填 | 说明 |
  |:---|:---|:---|:---:|:---|
  | `file` | FormData | `File` | 是 | Word 文档文件（`.docx`） |
- **响应示例** (`200 OK`)：
  ```json
  {
    "taskId": "task-8f921bcda091",
    "recordId": "rec-1789652541-a1b2c3",
    "fileName": "组织架构满意度调研.docx",
    "fileSize": "1.8 MB",
    "status": "parsing"
  }
  ```

#### 2. SSE 实时推流：长连接获取解析进度
- **请求方式**：`GET /api/v1/parse/progress/{task_id}`
- **响应头**：`Content-Type: text/event-stream`
- **推流机制**：
  客户端发起 EventSource 连接后，后端异步推送 4 个解析阶段进度事件，直到状态变为 `completed` 或 `error` 自动闭合。
- **SSE 事件报文流示例**：
  ```http
  event: progress
  data: {"step": 1, "percent": 15, "message": "正在解析 Word 段落与版式结构...", "status": "running"}

  event: progress
  data: {"step": 2, "percent": 45, "message": "AI 大模型正在识别题干、选项与题型...", "status": "running"}

  event: progress
  data: {"step": 3, "percent": 80, "message": "正在推断分支跳题与关联逻辑网络...", "status": "running"}

  event: progress
  data: {"step": 4, "percent": 95, "message": "正在生成并持久化标准问卷 Schema...", "status": "running"}

  event: complete
  data: {"step": 4, "percent": 100, "message": "解析完成！", "status": "completed", "recordId": "rec-1789652541-a1b2c3"}
  ```

---

### 3.5 结构化问卷模型与多格式导出 (Questionnaire & Export)

#### 1. 获取问卷完整结构化数据
- **请求方式**：`GET /api/v1/questionnaire/{record_id}`
- **Path 参数**：`record_id` (string，必填) - 对应解析记录 ID
- **响应示例** (`200 OK`)：
  ```json
  {
    "id": "q-1",
    "title": "2024年智能办公软件用户满意度与需求调研",
    "subtitle": "本问卷由 Word 文档《产品需求文档.docx》经 SAS-QA AI 自动化解析生成",
    "description": "尊敬的用户您好，为了持续改善智能办公产品的使用体验，我们需要了解您的工作习惯及核心诉求。",
    "createdAt": "2024-09-12 14:30",
    "updatedAt": "2024-09-12 14:30",
    "totalQuestions": 4,
    "metadata": {
      "originalFileName": "产品需求文档.docx",
      "fileSize": "3.8 MB",
      "parsingDuration": "4.2 秒",
      "accuracyScore": 99.2,
      "wordCount": 1420
    },
    "questions": [
      {
        "id": "q-1-1",
        "number": 1,
        "type": "single_choice",
        "title": "您当前所在的行业领域是？",
        "description": "请选择与您日常业务最贴合的行业类别",
        "isRequired": true,
        "options": [
          { "id": "opt-1-1-1", "code": "A", "label": "互联网 / 软件 / IT信息技术" },
          { "id": "opt-1-1-2", "code": "B", "label": "金融 / 银行 / 证券保险" },
          { "id": "opt-1-1-3", "code": "C", "label": "教育 / 科研 / 咨询学术机构" },
          { "id": "opt-1-1-4", "code": "D", "label": "制造业 / 消费品 / 供应链" }
        ],
        "logicRules": []
      },
      {
        "id": "q-1-2",
        "number": 2,
        "type": "multiple_choice",
        "title": "您日常处理问卷或结构化文档时，最常遇到的痛点是什么？",
        "description": "【多选题】最多可选 3 项",
        "isRequired": true,
        "maxSelect": 3,
        "options": [
          { "id": "opt-1-2-1", "code": "A", "label": "Word 文档格式复杂，手工录入问卷系统耗时耗力" },
          { "id": "opt-1-2-2", "code": "B", "label": "逻辑跳转分支多，容易遗漏跳题设置" },
          { "id": "opt-1-2-3", "code": "C", "label": "各部门提交的格式不标准，难以统一归档" }
        ],
        "logicRules": []
      }
    ]
  }
  ```

#### 2. 在线保存/更新问卷题目与配置
- **请求方式**：`PUT /api/v1/questionnaire/{record_id}`
- **请求格式**：`application/json`
- **请求体**：完整的 `QuestionnaireData` JSON 模型（可修改标题、说明、题目列表、题型、选项及逻辑关系）。
- **响应示例** (`200 OK`)：
  ```json
  {
    "code": 200,
    "message": "问卷更新成功"
  }
  ```

#### 3. 问卷多格式导出
- **请求方式**：`GET /api/v1/questionnaire/{record_id}/export`
- **Query 参数**：
  - `format` (string，必填)：导出格式，必须为 `docx`、`xlsx` 或 `json` 之一。
- **不同格式返回规格**：
  | 格式参数 | 返回 Content-Type | 产物说明 |
  |:---:|:---|:---|
  | `docx` | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | 标准 Word 问卷排版文档（含标题、说明、段落题型与选项方框） |
  | `xlsx` | `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` | Excel 题目对照矩阵表（序号、题干、题型、必填、选项定义） |
  | `json` | `application/json` | 标准 JSON Schema 结构体（适合直接导入主流在线问卷系统） |
- **Curl 示例**：
  ```bash
  # 导出为 Word
  curl -O -J "http://localhost:8000/api/v1/questionnaire/rec-1/export?format=docx"

  # 导出为 Excel
  curl -O -J "http://localhost:8000/api/v1/questionnaire/rec-1/export?format=xlsx"

  # 导出为 JSON
  curl -O -J "http://localhost:8000/api/v1/questionnaire/rec-1/export?format=json"
  ```

---

## 4. 关键数据类型与枚举定义

### 题型枚举 (`QuestionType`)
- `single_choice`：单选题（单选圆钮）
- `multiple_choice`：多选题（多选方框，可配合 `minSelect` / `maxSelect` 约束）
- `rating`：打分题 / 量表题（星级或分值，配合 `maxScore`）
- `text`：填空简答题 / 开放式问答
- `matrix`：矩阵单选 / 多选题

### 记录状态枚举 (`ParseStatus`)
- `uploaded`：文件已存入文件系统且元数据在 MySQL 登记，等待启动解析
- `parsing`：AI 结构化解析流水线运行中（0% - 99%）
- `completed`：解析全流程成功，已生成标准问卷树与跳题逻辑
- `failed`：解析异常或文档损坏中断

---

## 5. 快速联调代码示例 (JavaScript / TypeScript Fetch)

```typescript
// 1. 上传文档到文件系统并入库 MySQL
async function uploadWordDoc(file: File) {
  const formData = new FormData();
  formData.append('file', file);

  const res = await fetch('http://localhost:8000/api/v1/documents/upload', {
    method: 'POST',
    body: formData
  });
  const data = await res.json();
  console.log('上传结果 (秒传标识:', data.isDuplicate, ')', data);
  return data;
}

// 2. 监听 SSE 实时解析推流
function listenProgress(taskId: string) {
  const evtSource = new EventSource(`http://localhost:8000/api/v1/parse/progress/${taskId}`);

  evtSource.onmessage = (e) => {
    const progress = JSON.parse(e.data);
    console.log(`[步骤 ${progress.step}] ${progress.percent}%: ${progress.message}`);
    if (progress.status === 'completed') {
      console.log('解析完成，问卷 ID:', progress.recordId);
      evtSource.close();
    }
  };

  evtSource.onerror = (err) => {
    console.error('SSE 通信异常:', err);
    evtSource.close();
  };
}
```
