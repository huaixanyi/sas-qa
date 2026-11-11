import os
from pathlib import Path
from pydantic import BaseModel
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# 加载 backend/.env 文件
env_path = BASE_DIR / ".env"
if env_path.exists():
    load_dotenv(env_path)

class Settings(BaseModel):
    PROJECT_NAME: str = "SAS-QA AI 问卷智能结构化解析系统"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    # 允许的前端跨域源
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]
    # Vite may select the next available local port. Keep credentialed CORS
    # restricted to loopback addresses rather than using a wildcard origin.
    CORS_ORIGIN_REGEX: str = r"^http://(localhost|127\.0\.0\.1)(:\d+)?$"
    
    # 数据库配置 (支持 MySQL / SQLite)
    DB_TYPE: str = os.getenv("DB_TYPE", "mysql")  # "mysql" 或 "sqlite"
    MYSQL_HOST: str = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT: int = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER: str = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD: str = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE: str = os.getenv("MYSQL_DATABASE", "sas_qa")

    # 文件存储目录 (物理文件系统存盘)
    UPLOAD_DIR: Path = BASE_DIR / "storage" / "uploads"
    EXPORT_DIR: Path = BASE_DIR / "storage" / "exports"
    
    # 大模型 API 与解析开关
    ENABLE_LLM_PARSER: bool = os.getenv("ENABLE_LLM_PARSER", "true").lower() in ("true", "1", "yes")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1")
    DEFAULT_LLM_MODEL: str = os.getenv("DEFAULT_LLM_MODEL", "deepseek-chat")
    AUDIT_LLM_MODEL: str = os.getenv("AUDIT_LLM_MODEL", "")
    LLM_MAX_RETRIES: int = int(os.getenv("LLM_MAX_RETRIES", "2"))
    LLM_RETRY_BASE_SECONDS: float = float(os.getenv("LLM_RETRY_BASE_SECONDS", "1"))
    AUDIT_MAX_CONTEXT_CHARS: int = int(os.getenv("AUDIT_MAX_CONTEXT_CHARS", "90000"))
    
    # 文件上传限制
    MAX_FILE_SIZE_MB: int = 50

    # 登录与 JWT 会话认证
    AUTH_JWT_SECRET: str = os.getenv("AUTH_JWT_SECRET", "")
    AUTH_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("AUTH_TOKEN_EXPIRE_MINUTES", "60"))
    AUTH_COOKIE_SECURE: bool = os.getenv("AUTH_COOKIE_SECURE", "false").lower() in ("true", "1", "yes")
    AUTH_BOOTSTRAP_USERNAME: str = os.getenv("AUTH_BOOTSTRAP_USERNAME", "")
    AUTH_BOOTSTRAP_PASSWORD: str = os.getenv("AUTH_BOOTSTRAP_PASSWORD", "")

    @property
    def DATABASE_URL(self) -> str:
        """根据 DB_TYPE 与环境变量动态构建异步数据库连接字符串"""
        explicit_url = os.getenv("DATABASE_URL")
        if explicit_url:
            return explicit_url
        if self.DB_TYPE.lower() == "mysql":
            pwd_part = f":{self.MYSQL_PASSWORD}" if self.MYSQL_PASSWORD else ""
            return f"mysql+aiomysql://{self.MYSQL_USER}{pwd_part}@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}?charset=utf8mb4"
        return f"sqlite+aiosqlite:///{BASE_DIR.as_posix()}/sas_qa.db"

    @property
    def MYSQL_SERVER_URL(self) -> str:
        """连接至 MySQL 实例（不指定数据库），用于启动时自动执行 CREATE DATABASE"""
        pwd_part = f":{self.MYSQL_PASSWORD}" if self.MYSQL_PASSWORD else ""
        return f"mysql+aiomysql://{self.MYSQL_USER}{pwd_part}@{self.MYSQL_HOST}:{self.MYSQL_PORT}/?charset=utf8mb4"

    @property
    def SQLITE_FALLBACK_URL(self) -> str:
        return f"sqlite+aiosqlite:///{BASE_DIR.as_posix()}/sas_qa.db"

settings = Settings()

# 确保存储目录在物理文件系统中建立
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings.EXPORT_DIR.mkdir(parents=True, exist_ok=True)
