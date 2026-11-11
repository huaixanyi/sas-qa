import uuid
import datetime
from typing import Optional, List, Tuple
from pathlib import Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from fastapi import UploadFile, HTTPException

from backend.app.models.document import DocumentModel
from backend.app.models.record import HistoryRecordModel, QuestionnaireModel
from backend.app.services.storage_service import StorageService
from backend.app.schemas.document import DocumentUploadResponse, DocumentDetailResponse, DocumentListResponse

class DocumentService:
    """
    文档上传与生命周期管理服务 (核心规范: 文件物理存储到文件系统，元数据持久化到 MySQL)
    支持:
    - 文件安全魔数校验
    - 本地文件系统目录归档与落盘
    - SHA-256 秒传排重识别
    - MySQL 关系型元数据存储
    - DB 写入异常时的物理文件回滚补偿 (Compensating Cleanup)
    - 引用计数级安全物理文件删除
    """

    @classmethod
    async def handle_upload(
        cls,
        db: AsyncSession,
        upload_file: UploadFile,
        owner_id: Optional[str] = None,
        create_record: bool = True
    ) -> DocumentUploadResponse:
        """
        核心两阶段上传流程:
        =======================================================
        【阶段 1：操作系统文件系统物理存盘 (Filesystem First)】
        =======================================================
        1. 读取二进制文件流
        2. 多维度安全校验 (扩展名、文件大小限制、Magic Bytes 魔数检测)
        3. 计算 SHA-256 散列指纹
        4. 排重检测 (若非秒传复用，则立即流式写入操作系统文件系统目录)
        5. 确认磁盘物理文件完整就绪

        =======================================================
        【阶段 2：元数据持久化至 MySQL (Metadata into MySQL)】
        =======================================================
        6. 构造 DocumentModel 实体（记录文件名、大小、哈希、物理绝对路径）
        7. 构造 HistoryRecordModel 实体（关联工作台展示）
        8. 执行 MySQL 事务提交
        9. 【事务补偿】：若 MySQL 操作失败，自动触发物理文件清理补偿，杜绝孤儿文件
        """
        content = await upload_file.read()
        raw_filename = upload_file.filename or "uploaded.docx"

        # 1 & 2: 校验与净化
        clean_name, ext, mime_type = StorageService.validate_file(raw_filename, content)
        size_bytes = len(content)
        size_str = StorageService.format_file_size(size_bytes)

        # 3: 计算全量 SHA-256 指纹
        file_hash = StorageService.compute_sha256(content)

        # 4: 秒传排重检查 (查询 MySQL 元数据表)
        stmt = select(DocumentModel).where(DocumentModel.file_hash == file_hash)
        # A duplicate flag is user-visible, so never use another user's
        # document metadata to decide this upload is a duplicate.
        if owner_id is not None:
            stmt = stmt.where(DocumentModel.owner_id == owner_id)
        stmt = stmt.order_by(desc(DocumentModel.created_at))
        res = await db.execute(stmt)
        existing_doc = res.scalars().first()

        is_duplicate = False
        newly_created_path: Optional[Path] = None

        if existing_doc and Path(existing_doc.file_path).exists():
            # 命中秒传：直接复用已有物理磁盘文件路径
            saved_path_str = existing_doc.file_path
            is_duplicate = True
        else:
            # 阶段 1：先将物理文件存储到文件系统磁盘
            target_path = StorageService.get_partitioned_storage_path(file_hash, clean_name)
            StorageService.save_file_content(target_path, content)
            newly_created_path = target_path
            saved_path_str = str(target_path.resolve())

        # 阶段 2：元数据持久化到 MySQL 数据库
        doc_id = f"doc-{uuid.uuid4().hex[:12]}"
        now = datetime.datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")

        record_id = None
        if create_record:
            record_id = f"rec-{int(now.timestamp())}-{uuid.uuid4().hex[:6]}"
            history_record = HistoryRecordModel(
                id=record_id,
                owner_id=owner_id,
                file_name=clean_name,
                file_size=size_str,
                upload_time=now_str,
                status="uploaded",
                progress=0,
                status_text="等待解析",
                created_at=now,
                updated_at=now
            )
            db.add(history_record)

        doc_model = DocumentModel(
            id=doc_id,
            owner_id=owner_id,
            file_name=clean_name,
            file_ext=ext,
            file_size_bytes=size_bytes,
            file_size_str=size_str,
            file_hash=file_hash,
            file_path=saved_path_str,
            mime_type=mime_type,
            status="uploaded",
            is_duplicate=is_duplicate,
            record_id=record_id,
            created_at=now,
            updated_at=now
        )
        db.add(doc_model)

        try:
            # 提交 MySQL 事务
            await db.commit()
            await db.refresh(doc_model)
        except Exception as db_err:
            # 异常补偿：如果写入 MySQL 发生错误，且刚才新建了物理文件，则执行补偿动作，删除孤儿文件
            await db.rollback()
            if newly_created_path and newly_created_path.exists():
                StorageService.remove_physical_file(str(newly_created_path))
                print(f"[Storage Rollback] MySQL 事务失败，已回滚清理刚存入文件系统的物理文件: {newly_created_path}")
            raise HTTPException(
                status_code=500,
                detail=f"元数据入库 MySQL 失败: {str(db_err)}"
            )

        return DocumentUploadResponse(
            docId=doc_id,
            fileName=clean_name,
            fileExt=ext,
            fileSizeBytes=size_bytes,
            fileSizeStr=size_str,
            fileHash=file_hash,
            mimeType=mime_type,
            status=doc_model.status,
            isDuplicate=is_duplicate,
            uploadTime=now_str,
            recordId=record_id,
            downloadUrl=f"/api/v1/documents/{doc_id}/download",
            parseUrl=f"/api/v1/documents/{doc_id}/parse"
        )

    @classmethod
    async def get_document_by_id(cls, db: AsyncSession, doc_id: str, owner_id: Optional[str] = None) -> DocumentModel:
        """根据 doc_id 从 MySQL 查询文档元数据实体"""
        stmt = select(DocumentModel).where(DocumentModel.id == doc_id)
        if owner_id is not None:
            stmt = stmt.where(DocumentModel.owner_id == owner_id)
        res = await db.execute(stmt)
        doc = res.scalars().first()
        if not doc:
            raise HTTPException(status_code=404, detail=f"未找到文档记录 ID '{doc_id}'")
        return doc

    @classmethod
    async def list_documents(
        cls,
        db: AsyncSession,
        owner_id: Optional[str] = None,
        limit: int = 20,
        offset: int = 0
    ) -> DocumentListResponse:
        """从 MySQL 分页获取已存文档元数据列表"""
        count_stmt = select(func.count(DocumentModel.id))
        if owner_id is not None:
            count_stmt = count_stmt.where(DocumentModel.owner_id == owner_id)
        total_res = await db.execute(count_stmt)
        total = total_res.scalar() or 0

        stmt = select(DocumentModel).order_by(desc(DocumentModel.created_at))
        if owner_id is not None:
            stmt = stmt.where(DocumentModel.owner_id == owner_id)
        stmt = stmt.offset(offset).limit(limit)
        res = await db.execute(stmt)
        docs = res.scalars().all()

        items = [
            DocumentDetailResponse(
                id=d.id,
                fileName=d.file_name,
                fileExt=d.file_ext,
                fileSizeBytes=d.file_size_bytes,
                fileSizeStr=d.file_size_str,
                fileHash=d.file_hash,
                mimeType=d.mime_type,
                status=d.status,
                isDuplicate=d.is_duplicate,
                recordId=d.record_id,
                createdAt=d.created_at.strftime("%Y-%m-%d %H:%M:%S") if d.created_at else "",
                updatedAt=d.updated_at.strftime("%Y-%m-%d %H:%M:%S") if d.updated_at else "",
                downloadUrl=f"/api/v1/documents/{d.id}/download"
            )
            for d in docs
        ]

        return DocumentListResponse(total=total, items=items)

    @classmethod
    async def delete_document(cls, db: AsyncSession, doc_id: str, owner_id: Optional[str] = None) -> bool:
        """
        删除文档：先删除关联的问卷、历史记录和文档元数据，并在无其他文档引用同一底层物理文件时清理文件系统文件
        """
        doc = await cls.get_document_by_id(db, doc_id, owner_id=owner_id)
        file_path_str = doc.file_path
        record_id = doc.record_id

        # 1. 级联清理关联问卷与历史记录
        if record_id:
            q_res = await db.execute(select(QuestionnaireModel).where(QuestionnaireModel.record_id == record_id))
            q = q_res.scalar_one_or_none()
            if q:
                await db.delete(q)

            h_res = await db.execute(select(HistoryRecordModel).where(HistoryRecordModel.id == record_id))
            h = h_res.scalar_one_or_none()
            if h:
                await db.delete(h)

        # 2. 从 MySQL 中移除文档元数据
        await db.delete(doc)
        await db.commit()

        # 3. 检查 MySQL 中是否还有其他记录引用了同一个物理文件路径
        other_ref_stmt = select(func.count(DocumentModel.id)).where(DocumentModel.file_path == file_path_str)
        other_res = await db.execute(other_ref_stmt)
        ref_count = other_res.scalar() or 0

        if ref_count == 0:
            # 无其他引用，安全清理文件系统中的物理文件
            StorageService.remove_physical_file(file_path_str)

        return True
