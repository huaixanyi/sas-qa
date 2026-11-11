import datetime
from sqlalchemy import Column, String, Integer, DateTime, Boolean, Text
from backend.app.core.database import Base

class DocumentModel(Base):
    """
    文档持久化实体表 (元数据存储于 MySQL)
    记录文件系统物理磁盘中的 Word 文档元信息、SHA-256 哈希及文件路径
    """
    __tablename__ = "documents"
    __table_args__ = {
        "mysql_charset": "utf8mb4",
        "mysql_collate": "utf8mb4_unicode_ci"
    }

    id = Column(String(64), primary_key=True, index=True, comment="文档全局唯一ID (doc-xxxx)")
    owner_id = Column(String(64), nullable=True, index=True, comment="所属用户 ID")
    file_name = Column(String(255), nullable=False, comment="原始文件名")
    file_ext = Column(String(16), nullable=False, comment="文件扩展名 (.docx / .doc)")
    file_size_bytes = Column(Integer, nullable=False, comment="物理文件字节大小")
    file_size_str = Column(String(32), nullable=False, comment="格式化文件大小 (如 2.4 MB)")
    file_hash = Column(String(64), index=True, nullable=False, comment="文件 SHA-256 哈希值 (秒传排重索引)")
    file_path = Column(String(500), nullable=False, comment="操作系统物理文件存储路径")
    mime_type = Column(String(128), nullable=False, comment="MIME媒体类型")
    status = Column(String(32), default="uploaded", index=True, comment="状态: uploaded, parsing, completed, failed")
    is_duplicate = Column(Boolean, default=False, comment="是否命中秒传复用")
    record_id = Column(String(64), nullable=True, index=True, comment="关联的历史解析记录ID")
    
    created_at = Column(DateTime, default=datetime.datetime.utcnow, comment="上传入库时间")
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, comment="最后修改时间")
