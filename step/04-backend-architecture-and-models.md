# Step 04: 后端架构搭建与持久化数据建模

## 1. 后端工程基础设施与环境

后端服务基于 **Python 3.12 + FastAPI + SQLAlchemy 2.0 (Async) + aiosqlite** 构建，位于 `backend/` 目录。

### 1.1 依赖安装清单 (`backend/requirements.txt`)
```text
fastapi>=0.115.0
uvicorn>=0.30.0
pydantic>=2.8.0
sqlalchemy>=2.0.30
aiosqlite>=0.20.0
python-docx>=1.1.0
python-multipart>=0.0.9
openpyxl>=3.1.0
sse-starlette>=2.1.0
httpx>=0.27.0
openai>=1.35.0
```

### 1.2 全局配置 (`backend/app/core/config.py`)
```python
import os
from pathlib import Path
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent.parent

class Settings(BaseModel):
    PROJECT_NAME: str = "SAS-QA AI 问卷智能结构化解析系统"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    # CORS 跨域允许前端访问
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "*"
    ]
    
    # 异步 SQLite 数据库
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite+aiosqlite:///{BASE_DIR.as_posix()}/sas_qa.db")
    
    # 存储目录
    UPLOAD_DIR: Path = BASE_DIR / "storage" / "uploads"
    EXPORT_DIR: Path = BASE_DIR / "storage" / "exports"
    
    # 大模型 API 配置（支持 DeepSeek / 通义千问 / 本地模型）
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1")
    DEFAULT_LLM_MODEL: str = os.getenv("DEFAULT_LLM_MODEL", "deepseek-chat")
    MAX_FILE_SIZE_MB: int = 50

settings = Settings()
```

---

## 2. 异步数据库会话工厂 (`backend/app/core/database.py`)

使用 SQLAlchemy 2.0 异步引擎，开箱即用 SQLite，无需额外配置，生产环境替换 `DATABASE_URL` 即可无缝切至 PostgreSQL：

```python
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from backend.app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False, future=True)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
Base = declarative_base()

async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
```

---

## 3. ORM 实体模型设计 (`backend/app/models/record.py`)

### 3.1 历史记录实体 (`HistoryRecordModel`)
```python
class HistoryRecordModel(Base):
    __tablename__ = "history_records"

    id = Column(String(64), primary_key=True, index=True)
    file_name = Column(String(255), nullable=False)
    file_size = Column(String(64), nullable=False)
    upload_time = Column(String(64), nullable=False)
    status = Column(String(32), default="parsing", index=True) # completed / parsing / failed
    progress = Column(Integer, default=0)
    status_text = Column(String(64), default="解析中")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
```

### 3.2 结构化问卷实体 (`QuestionnaireModel`)
```python
class QuestionnaireModel(Base):
    __tablename__ = "questionnaires"

    id = Column(String(64), primary_key=True, index=True)
    record_id = Column(String(64), unique=True, index=True, nullable=False)
    title = Column(String(255), nullable=False)
    subtitle = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    total_questions = Column(Integer, default=0)
    accuracy_score = Column(Float, default=99.0)
    parsing_duration = Column(String(32), default="3.5 秒")
    word_count = Column(Integer, default=0)
    # 完整的问卷题目与逻辑关系 JSON 树，便于灵活无损演进
    data_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
```

---

## 4. 自动化启动与测试数据装配 (`backend/app/services/record_service.py`)

在应用生命周期（`lifespan`）中：
1. 调用 `await init_db()` 自动检查建表；
2. 检测数据库为空时，自动写入 4 条预设测试基准记录（`产品需求文档.docx`、`商业计划书.docx`、`项目方案.docx`、`会议纪要.docx`），保证启动后开箱即与设计图 100% 吻合。
