import hashlib
import re
import datetime
from pathlib import Path
from typing import Tuple
from fastapi import HTTPException
from backend.app.core.config import settings

class StorageService:
    """
    底层物理文件存储与安全服务
    负责文件魔数校验 (Magic Bytes)、SHA-256 计算、分级目录创建、存取与清理
    """

    # 常见 Word 文件的二进制文件头魔数
    # docx (本质是 PKZip 压缩包): 50 4B 03 04
    DOCX_MAGIC = b"PK\x03\x04"
    ALLOWED_EXTENSIONS = {".docx"}
    MIME_MAP = {
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    }

    @classmethod
    def sanitize_filename(cls, filename: str) -> str:
        """净化文件名，移除非法字符，防止路径穿越攻击"""
        clean_name = re.sub(r'[\\/*?:"<>|]', '_', filename).strip()
        return clean_name or "uploaded_document.docx"

    @classmethod
    def compute_sha256(cls, content: bytes) -> str:
        """计算文件内容的 SHA-256 哈希散列值"""
        sha = hashlib.sha256()
        sha.update(content)
        return sha.hexdigest()

    @classmethod
    def validate_file(cls, filename: str, content: bytes) -> Tuple[str, str, str]:
        """
        全方位多重安全校验：
        1. 扩展名校验
        2. 大小上限校验
        3. 文件头魔数 (Magic Bytes) 真实类型深度校验
        返回: (clean_filename, file_ext, mime_type)
        """
        clean_name = cls.sanitize_filename(filename)
        ext = Path(clean_name).suffix.lower()

        if ext not in cls.ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"不支持的文件格式 '{ext}'，仅允许上传 .docx 文档；旧版 .doc 请先另存为 DOCX"
            )

        # 文件大小校验
        size_bytes = len(content)
        max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
        if size_bytes == 0:
            raise HTTPException(status_code=400, detail="上传文件内容为空")
        if size_bytes > max_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"文件大小 ({size_bytes / (1024 * 1024):.1f}MB) 超出系统上限 {settings.MAX_FILE_SIZE_MB}MB"
            )

        # 魔数（Magic Bytes）深度校验，防止伪装扩展名的恶意文件
        if ext == ".docx":
            if not content.startswith(cls.DOCX_MAGIC):
                raise HTTPException(
                    status_code=400,
                    detail="文件内容损坏或不是合法的 Word .docx 文档（签名魔数不匹配）"
                )
        mime_type = cls.MIME_MAP.get(ext, "application/octet-stream")
        return clean_name, ext, mime_type

    @classmethod
    def format_file_size(cls, size_bytes: int) -> str:
        """格式化可读文件体积"""
        if size_bytes >= 1024 * 1024:
            return f"{(size_bytes / (1024 * 1024)):.1f} MB"
        elif size_bytes >= 1024:
            return f"{(size_bytes / 1024):.1f} KB"
        else:
            return f"{size_bytes} B"

    @classmethod
    def get_partitioned_storage_path(cls, file_hash: str, filename: str) -> Path:
        """
        按 YYYY/MM/DD 年月日分级存储目录规划，防止单目录过多 inode 影响性能
        路径如: storage/uploads/2026/09/17/a1b2c3d4e5f6_需求调研问卷.docx
        """
        now = datetime.datetime.now()
        date_dir = settings.UPLOAD_DIR / now.strftime("%Y") / now.strftime("%m") / now.strftime("%d")
        date_dir.mkdir(parents=True, exist_ok=True)
        
        # 使用 hash 前缀防重名覆盖
        stored_filename = f"{file_hash[:12]}_{filename}"
        return date_dir / stored_filename

    @classmethod
    def save_file_content(cls, destination: Path, content: bytes) -> None:
        """安全写入物理磁盘"""
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, "wb") as f:
            f.write(content)

    @classmethod
    def remove_physical_file(cls, file_path_str: str) -> bool:
        """删除物理磁盘文件"""
        try:
            p = Path(file_path_str)
            if p.exists() and p.is_file():
                p.unlink()
                return True
        except Exception as e:
            print(f"[Storage Warning] Failed to delete file {file_path_str}: {e}")
        return False
