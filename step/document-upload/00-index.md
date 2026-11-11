# 文档上传模块（Document Upload Module）实施指南

本目录包含 **SAS-QA 智能问卷系统** 中「文档上传与生命周期管理模块」的完整研发实施步骤。模块采用企业级工业标准设计，实现了多层安全校验、SHA-256 秒传去重、分级归档存储及全异步 RESTful 接口体系。

---

## 模块文档目录索引

| 序号 | 步骤文件 | 核心内容说明 |
|:---|:---|:---|
| **01** | [`01-architecture-and-design.md`](./01-architecture-and-design.md) | 模块系统架构、时序图、数据库设计与秒传机制原理 |
| **02** | [`02-storage-and-security.md`](./02-storage-and-security.md) | 二进制魔数校验（Magic Bytes）、SHA-256 散列算法与分级目录落盘规划 |
| **03** | [`03-schemas-and-models.md`](./03-schemas-and-models.md) | Pydantic v2 请求/响应校验契约与 SQLAlchemy 2.0 异步持久化模型 |
| **04** | [`04-service-and-business-logic.md`](./04-service-and-business-logic.md) | 业务服务层实现（StorageService 与 DocumentService）与秒传去重逻辑 |
| **05** | [`05-api-endpoints-and-router.md`](./05-api-endpoints-and-router.md) | RESTful API 控制器路由挂载（Upload, Detail, Download, Delete, List） |
| **06** | [`06-frontend-integration-and-testing.md`](./06-frontend-integration-and-testing.md) | 自动化端到端测试用例、安全穿透测试与 Vue 3 前端联调指南 |

---

## 模块文件物理结构对照表

```
backend/app/
├── models/
│   ├── __init__.py           # 统一导出 ORM 实体
│   └── document.py           # DocumentModel 实体（表: documents）
├── schemas/
│   └── document.py           # Pydantic 数据契约（UploadResponse, DetailResponse 等）
├── services/
│   ├── storage_service.py    # 存储基础设施层（魔数校验、路径规划、磁盘 IO）
│   └── document_service.py   # 文档业务逻辑层（秒传判断、元数据持久化、删除清理）
└── api/v1/
    ├── router.py             # 路由聚合器（注册 /documents 命名空间）
    └── endpoints/
        └── documents.py      # RESTful HTTP 控制器（Multipart 上传、下载、查询、删除）
```
