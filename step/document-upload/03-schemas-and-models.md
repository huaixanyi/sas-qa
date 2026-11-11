# 步骤 03：数据契约与持久化模型定义

## 1. Pydantic 校验模型（`backend/app/schemas/document.py`）

在 FastAPI 中，使用 Pydantic v2 声明强类型请求/响应规范：

```python
from typing import Optional, List
from pydantic import BaseModel, Field

class DocumentUploadResponse(BaseModel):
    """文档上传成功响应模型"""
    docId: str = Field(..., description="文档唯一标识 ID")
    fileName: str = Field(..., description="原始文件名")
    fileExt: str = Field(..., description="文件扩展名")
    fileSizeBytes: int = Field(..., description="文件字节大小")
    fileSizeStr: str = Field(..., description="格式化文件大小 (如 1.2 MB)")
    fileHash: str = Field(..., description="文件的 SHA-256 校验哈希")
    mimeType: str = Field(..., description="检测到的文件 MIME 类型")
    status: str = Field("uploaded", description="文档当前生命周期状态")
    isDuplicate: bool = Field(False, description="是否命中已有文档哈希 (秒传)")
    uploadTime: str = Field(..., description="上传时间戳")
    recordId: Optional[str] = Field(None, description="预分配或关联的问卷记录 ID")
    downloadUrl: str = Field(..., description="文件原件下载 URL")
    parseUrl: Optional[str] = Field(None, description="触发 AI 解析的 URL")

class DocumentDetailResponse(BaseModel):
    """文档详情元信息响应模型"""
    id: str
    fileName: str
    fileExt: str
    fileSizeBytes: int
    fileSizeStr: str
    fileHash: str
    mimeType: str
    status: str
    isDuplicate: bool
    recordId: Optional[str] = None
    createdAt: str
    updatedAt: str
    downloadUrl: str

class DocumentListResponse(BaseModel):
    """文档列表分页响应模型"""
    total: int = Field(..., description="总文档数")
    items: List[DocumentDetailResponse] = Field(..., description="文档列表")

class DocumentDeleteResponse(BaseModel):
    """文档删除结果响应模型"""
    docId: str
    success: bool
    message: str
```

---

## 2. SQLAlchemy ORM 实体（`backend/app/models/document.py`）

通过 SQLAlchemy 声明式基类定义与 SQLite / MySQL 对应的表结构：

```python
import datetime
from sqlalchemy import Column, String, Integer, DateTime, Boolean
from backend.app.core.database import Base

class DocumentModel(Base):
    __tablename__ = "documents"

    id = Column(String(64), primary_key=True, index=True)
    file_name = Column(String(255), nullable=False)
    file_ext = Column(String(16), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    file_size_str = Column(String(32), nullable=False)
    file_hash = Column(String(64), index=True, nullable=False)  # SHA-256
    file_path = Column(String(500), nullable=False)             # 物理路径
    mime_type = Column(String(128), nullable=False)
    status = Column(String(32), default="uploaded", index=True)
    is_duplicate = Column(Boolean, default=False)
    record_id = Column(String(64), nullable=True, index=True)
    
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
并在 `backend/app/models/__init__.py` 中导出注册，确保应用启动时 `init_db()` 能够无缝自动建表。

---

## 3. 库和表的全自动创建机制（Auto DDL Initialization）

系统在应用启动（`backend/app/main.py` 的 `lifespan` 阶段）会全自动执行三步闭环，**无需开发者手动执行任何 SQL 脚本或建库建表命令**：

1. **全自动建库（CREATE DATABASE IF NOT EXISTS）**：
   - 无论 MySQL 中是否已经存在目标数据库，系统会先通过临时引擎连接 MySQL 实例；
   - 自动执行：
     ```sql
     CREATE DATABASE IF NOT EXISTS `sas_qa` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
     ```
   - 杜绝传统项目中由于数据库不存在导致的 `Unknown database 'sas_qa'` 握手崩溃。
2. **全自动建表（CREATE TABLE IF NOT EXISTS）**：
   - 使用包含目标数据库的异步引擎连接 `sas_qa`；
   - 触发 SQLAlchemy `Base.metadata.create_all`；
   - 自动分析所有模型实体，一键建全 `documents`（文档存储元数据表）、`history_records`（工作台解析记录表）、`questionnaires`（结构化问卷模型表），包括主键、SHA-256 散列索引及外键关联。
3. **全自动演示数据灌入（Auto Seeding）**：
   - 若检测到系统为首次部署初始化，自动写入 4 条预设测试记录与对应问卷模型，确保工作台即开即用。
