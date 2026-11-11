import os
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from sqlalchemy import text, inspect, update
from backend.app.core.config import settings

Base = declarative_base()

def create_engine_for_url(url: str):
    """根据数据库类型配置针对性的连接池参数"""
    is_sqlite = url.startswith("sqlite")
    if is_sqlite:
        return create_async_engine(
            url,
            echo=False,
            future=True
        )
    # MySQL 配置 (aiomysql)
    return create_async_engine(
        url,
        echo=False,
        future=True,
        pool_size=10,
        max_overflow=20,
        pool_recycle=3600,
        pool_pre_ping=True,
        connect_args={"charset": "utf8mb4"}
    )

class DatabaseSessionManager:
    """动态数据库会话管理器，支持 MySQL 与 SQLite 无感切换"""
    def __init__(self):
        self.current_url = settings.DATABASE_URL
        self._engine = create_engine_for_url(self.current_url)
        self._sessionmaker = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )

    @property
    def engine(self):
        return self._engine

    def switch_to_sqlite(self):
        self.current_url = settings.SQLITE_FALLBACK_URL
        self._engine = create_engine_for_url(self.current_url)
        self._sessionmaker = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )

    def __call__(self):
        return self._sessionmaker()

db_manager = DatabaseSessionManager()
AsyncSessionLocal = db_manager

# 导出 engine 引用供兼容
class EngineProxy:
    def __getattr__(self, name):
        return getattr(db_manager.engine, name)

engine = EngineProxy()

async def get_db():
    """FastAPI 依赖注入：获取异步数据库 Session"""
    async with AsyncSessionLocal() as session:
      try:
        yield session
        await session.commit()
      except Exception:
        await session.rollback()
        raise
      finally:
        await session.close()

async def ensure_mysql_database_exists():
    """
    【自动建库】启动时优先连接 MySQL 实例（不依赖数据库是否存在），
    自动执行 CREATE DATABASE IF NOT EXISTS `sas_qa`
    """
    if settings.DB_TYPE.lower() != "mysql":
        return
    temp_engine = create_async_engine(
        settings.MYSQL_SERVER_URL,
        echo=False,
        isolation_level="AUTOCOMMIT"
    )
    try:
        async with temp_engine.connect() as conn:
            db_name = settings.MYSQL_DATABASE
            await conn.execute(text(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                f"DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
            ))
            print(f"[{settings.PROJECT_NAME}] [MySQL] 自动校验/建库成功: `{db_name}`")
    finally:
        await temp_engine.dispose()

async def init_db():
    """
    【全自动初始化库和表】
    1. 自动建库：MySQL 自动创建 `sas_qa` 数据库，SQLite 自动创建 `.db` 文件；
    2. 自动建表：SQLAlchemy Base.metadata.create_all 自动创建 documents、history_records、questionnaires 表；
    3. 平滑容灾：若本地 MySQL 未开启，无缝降级使用 SQLite 并自动建表，开发测试零阻碍。
    """
    try:
        if settings.DB_TYPE.lower() == "mysql":
            # 1. 自动建库
            await ensure_mysql_database_exists()
        
        # 2. 自动建表 (如果表不存在则自动执行 CREATE TABLE)
        async with db_manager.engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
            await conn.run_sync(Base.metadata.create_all)
            await conn.run_sync(_migrate_history_record_timing_columns)
            await conn.run_sync(_migrate_auth_columns)
        await _ensure_auth_bootstrap_and_ownership()
        print(f"[{settings.PROJECT_NAME}] [DB] 数据库与数据表自动初始化成功: {db_manager.engine.url.drivername} ({db_manager.engine.url.database})")
    except Exception as e:
        if settings.DB_TYPE.lower() == "mysql":
            print(f"[{settings.PROJECT_NAME}] [Notice] MySQL ({settings.MYSQL_HOST}:{settings.MYSQL_PORT}) 暂不可达: {e}")
            print(f"[{settings.PROJECT_NAME}] [Fallback] 正在自动切换至本地 SQLite 引擎 ({settings.SQLITE_FALLBACK_URL}) 保障运行...")
            
            db_manager.switch_to_sqlite()
            async with db_manager.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
                await conn.run_sync(_migrate_history_record_timing_columns)
                await conn.run_sync(_migrate_auth_columns)
            await _ensure_auth_bootstrap_and_ownership()
            print(f"[{settings.PROJECT_NAME}] [DB] SQLite 降级数据库与数据表全自动初始化就绪！")
        else:
            raise e


def _migrate_history_record_timing_columns(sync_conn):
    """Add timing columns to existing history tables without rewriting rows."""
    inspector = inspect(sync_conn)
    if 'history_records' not in inspector.get_table_names():
        return
    existing = {column['name'] for column in inspector.get_columns('history_records')}
    required = {
        'parse_task_id': 'VARCHAR(64) NULL',
        'parse_started_at': 'DATETIME NULL',
        'parse_completed_at': 'DATETIME NULL',
        'parsing_duration_ms': 'INTEGER NULL',
        'parse_metrics_json': 'TEXT NULL',
    }
    for name, definition in required.items():
        if name not in existing:
            sync_conn.execute(text(f'ALTER TABLE history_records ADD COLUMN {name} {definition}'))
    index_names = {index['name'] for index in inspector.get_indexes('history_records')}
    if 'ix_history_records_parse_task_id' not in index_names:
        sync_conn.execute(text(
            'CREATE INDEX ix_history_records_parse_task_id ON history_records (parse_task_id)'
        ))


def _migrate_auth_columns(sync_conn):
    """Add resource-owner columns for installations created before login support."""
    inspector = inspect(sync_conn)
    for table_name in ('history_records', 'documents'):
        if table_name not in inspector.get_table_names():
            continue
        existing = {column['name'] for column in inspector.get_columns(table_name)}
        if 'owner_id' not in existing:
            sync_conn.execute(text(f'ALTER TABLE {table_name} ADD COLUMN owner_id VARCHAR(64) NULL'))


async def _ensure_auth_bootstrap_and_ownership():
    from backend.app.models.document import DocumentModel
    from backend.app.models.record import HistoryRecordModel
    from backend.app.services.auth_service import AuthService

    async with AsyncSessionLocal() as session:
        admin = await AuthService.ensure_bootstrap_admin(session)
        if admin is None:
            return
        await session.execute(
            update(HistoryRecordModel)
            .where(HistoryRecordModel.owner_id.is_(None))
            .values(owner_id=admin.id)
        )
        await session.execute(
            update(DocumentModel)
            .where(DocumentModel.owner_id.is_(None))
            .values(owner_id=admin.id)
        )
        await session.commit()
