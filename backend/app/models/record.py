import datetime
from sqlalchemy import Column, String, Integer, DateTime, Text, Float
from sqlalchemy.dialects.mysql import LONGTEXT
from backend.app.core.database import Base

class HistoryRecordModel(Base):
    """历史解析记录表 (元数据存储于 MySQL)"""
    __tablename__ = "history_records"
    __table_args__ = {
        "mysql_charset": "utf8mb4",
        "mysql_collate": "utf8mb4_unicode_ci"
    }

    id = Column(String(64), primary_key=True, index=True, comment="记录唯一ID (rec-xxxx)")
    owner_id = Column(String(64), nullable=True, index=True, comment="所属用户 ID")
    file_name = Column(String(255), nullable=False, comment="文档名称")
    file_size = Column(String(64), nullable=False, comment="文档体积")
    upload_time = Column(String(64), nullable=False, comment="上传展示时间")
    status = Column(String(32), default="parsing", index=True, comment="状态: completed, parsing, failed, uploaded")
    progress = Column(Integer, default=0, comment="进度 (0-100)")
    status_text = Column(String(255), default="解析中", comment="状态描述")
    error_message = Column(Text, nullable=True, comment="异常错误原因")
    parse_task_id = Column(String(64), nullable=True, index=True, comment="当前或最近一次解析任务 ID")
    parse_started_at = Column(DateTime, nullable=True, comment="服务端开始解析时间（UTC）")
    parse_completed_at = Column(DateTime, nullable=True, comment="服务端结束解析时间（UTC）")
    parsing_duration_ms = Column(Integer, nullable=True, comment="解析总耗时（毫秒）")
    parse_metrics_json = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True, comment="LLM 阶段指标与失败原因 JSON")
    created_at = Column(DateTime, default=datetime.datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, comment="更新时间")

class QuestionnaireModel(Base):
    """结构化问卷实体表 (元数据与完整题目树存储于 MySQL)"""
    __tablename__ = "questionnaires"
    __table_args__ = {
        "mysql_charset": "utf8mb4",
        "mysql_collate": "utf8mb4_unicode_ci"
    }

    id = Column(String(64), primary_key=True, index=True, comment="问卷唯一ID (q-xxxx)")
    record_id = Column(String(64), unique=True, index=True, nullable=False, comment="关联记录ID")
    title = Column(String(255), nullable=False, comment="问卷主标题")
    subtitle = Column(String(255), nullable=True, comment="问卷副标题")
    description = Column(Text, nullable=True, comment="说明文本")
    total_questions = Column(Integer, default=0, comment="总题数")
    accuracy_score = Column(Float, nullable=True, comment="经评估的准确率；未评估为NULL")
    parsing_duration = Column(String(32), default="3.5 秒", comment="解析耗时")
    word_count = Column(Integer, default=0, comment="统计词数")
    # 兼容 MySQL 的 LONGTEXT 大容量 JSON 树
    data_json = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=False, comment="题目与逻辑分支 JSON 数据")
    created_at = Column(DateTime, default=datetime.datetime.utcnow, comment="生成时间")
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, comment="更新时间")
