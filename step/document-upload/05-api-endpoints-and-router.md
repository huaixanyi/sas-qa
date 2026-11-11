# 步骤 05：RESTful API 控制器与路由集成

## 1. 控制器端点清单（`backend/app/api/v1/endpoints/documents.py`）

| 请求方式 | 路径 | 功能说明 | 请求格式 | 响应模型 |
|:---|:---|:---|:---|:---|
| `POST` | `/api/v1/documents/upload` | 上传 Word 问卷并入库 | `multipart/form-data` | `DocumentUploadResponse` |
| `GET` | `/api/v1/documents` | 分页获取已上传文档列表 | Query 参数 (`limit`, `offset`) | `DocumentListResponse` |
| `GET` | `/api/v1/documents/{doc_id}` | 获取指定文档元数据详情 | 路径参数 `doc_id` | `DocumentDetailResponse` |
| `GET` | `/api/v1/documents/{doc_id}/download`| 流式安全下载原始文件 | 路径参数 `doc_id` | `FileResponse` 二进制流 |
| `DELETE`| `/api/v1/documents/{doc_id}` | 删除指定文档记录 | 路径参数 `doc_id` | `DocumentDeleteResponse` |

---

## 2. 路由统一聚合注册（`backend/app/api/v1/router.py`）

在主路由中挂载 `/documents` 前缀，并分配专有 OpenAPI 分组 Tag：

```python
from fastapi import APIRouter
from backend.app.api.v1.endpoints import health, records, parse, questionnaire, documents

api_router = APIRouter()

api_router.include_router(health.router, tags=["系统健康探针"])
api_router.include_router(documents.router, prefix="/documents", tags=["文档上传与生命周期管理"])
api_router.include_router(records.router, prefix="/records", tags=["历史解析记录管理"])
api_router.include_router(parse.router, prefix="/parse", tags=["Word 文档上传与 AI 解析"])
api_router.include_router(questionnaire.router, prefix="/questionnaire", tags=["结构化问卷模型与导出"])
```

访问 `http://localhost:8000/api/v1/docs` 即可在 Swagger UI 中在线交互调试全部文档管理端点。
