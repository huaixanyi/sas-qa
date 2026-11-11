# Step 07: 前后端联调、自动化测试与部署方案

## 1. 前后端自适应双模联调机制

为了实现“既能独立进行前端演示，又能无缝连接真实后端数据”，前端服务层（`src/api/index.ts`）实现了**自适应双模驱动（Dual-Mode Architecture）**：

```mermaid
flowchart TD
    Req["前端组件发起数据请求 (如 getHistoryRecords)"] --> TryBackend["尝试向 http://localhost:8000 发起请求 (超时 1.2s)"]
    
    TryBackend --> CheckBackend{"后端是否正常响应?"}
    CheckBackend -->|HTTP 200| UseBackendData["使用真实数据库数据并渲染"]
    CheckBackend -->|网络超时 / 离线| FallbackMock["平滑降级至本地 Mock + LocalStorage"]
    
    FallbackMock --> RenderUI["保持 UI 顺畅交互，零报错"]
    UseBackendData --> RenderUI
```

**核心价值**：
- 在未启动后端服务的环境下，用户直接 `pnpm dev` 即可完整演示所有上传、解析动画与问卷作答；
- 一旦执行 `python backend/run.py` 启动后端，前端无需做任何配置修改，自动即刻与真实 Python 后端、SQLite 数据库进行真实通信！

---

## 2. 后端自动化集成测试 (`backend/tests/test_api.py`)

提供全自动化集成测试脚本，覆盖所有关键接口：

```bash
python backend/tests/test_api.py
```

### 测试执行结果
```text
1. 正在初始化测试数据库...
2. 初始记录装配成功！
[OK] GET /api/v1/health -> {'status': 'healthy', 'service': 'SAS-QA AI Backend Engine', 'version': '1.0.0'}
[OK] GET /api/v1/records -> total: 4
   - [completed] 产品需求文档.docx (3.8 MB)
   - [completed] 商业计划书.docx (5.2 MB)
   - [parsing] 项目方案.docx (4.6 MB)
   - [completed] 会议纪要.docx (1.4 MB)
[OK] GET /api/v1/questionnaire/rec-1 -> 2024年智能办公软件用户满意度与需求调研 (questions: 4)

ALL BACKEND API TESTS PASSED SUCCESSFULLY!
```

---

## 3. 本地启动指南

### 3.1 启动前端开发服务器
```bash
# 根目录下执行
pnpm install
pnpm dev
```
访问地址：
- 门户首页：`http://localhost:5173/`
- 工作台：`http://localhost:5173/workbench`
- 独立问卷预览页：`http://localhost:5173/preview/rec-1`

### 3.2 启动后端服务
```bash
# 根目录下执行
python backend/run.py
```
- 后端服务端口：`http://localhost:8000`
- Swagger 接口交互文档：`http://localhost:8000/api/v1/docs`
- Redoc 文档：`http://localhost:8000/api/v1/redoc`

---

## 4. 生产环境容器化部署方案（Docker & Nginx）

### 4.1 前端 Nginx 配置 (`nginx.conf`)
```nginx
server {
    listen 80;
    server_name localhost;

    location / {
        root /usr/share/nginx/html;
        index index.html;
        try_files $uri $uri/ /index.html;
    }

    # 反向代理后端 API
    location /api/ {
        proxy_pass http://backend:8000/api/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        
        # 开启 SSE 流式推流支持
        proxy_set_header Connection '';
        proxy_http_version 1.1;
        chunked_transfer_encoding off;
        proxy_buffering off;
        proxy_cache off;
    }
}
```

### 4.2 docker-compose 编排 (`docker-compose.yml`)
```yaml
version: '3.8'

services:
  backend:
    build:
      context: .
      dockerfile: backend/Dockerfile
    ports:
      - "8000:8000"
    volumes:
      - ./backend/storage:/app/storage
      - ./sas_qa.db:/app/sas_qa.db
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - OPENAI_BASE_URL=${OPENAI_BASE_URL}
      - DEFAULT_LLM_MODEL=${DEFAULT_LLM_MODEL}

  frontend:
    build:
      context: .
      dockerfile: Dockerfile
    ports:
      - "80:80"
    depends_on:
      - backend
```
