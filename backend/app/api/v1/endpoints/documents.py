import os
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.api.v1.dependencies.auth import get_current_user, require_csrf
from backend.app.models.user import UserModel
from backend.app.services.document_service import DocumentService
from backend.app.schemas.document import (
    DocumentUploadResponse,
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentDeleteResponse
)

router = APIRouter()

@router.post("/upload", response_model=DocumentUploadResponse, summary="上传 Word 问卷文档")
async def upload_document(
    file: UploadFile = File(..., description="要上传的 Word DOCX 文件；旧版 .doc 请先另存为 .docx"),
    create_record: bool = Query(True, description="是否同步创建历史解析待处理记录"),
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
):
    """
    ## 文档上传标准接口
    - **文件格式支持**：仅 `.docx`；不支持旧版 `.doc`
    - **安全机制**：Magic Bytes 二进制魔数校验、文件名合法化、大小上限限制
    - **性能机制**：基于 SHA-256 计算哈希，支持**秒传去重**
    - **分级存储**：按 `storage/uploads/YYYY/MM/DD/` 自动规划归档
    """
    return await DocumentService.handle_upload(
        db=db,
        upload_file=file,
        owner_id=current_user.id,
        create_record=create_record
    )

@router.get("", response_model=DocumentListResponse, summary="获取已上传文档列表")
async def list_documents(
    limit: int = Query(20, ge=1, le=100, description="分页拉取数量"),
    offset: int = Query(0, ge=0, description="分页偏移量"),
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    """获取系统内已上传的文档元数据列表"""
    return await DocumentService.list_documents(db=db, owner_id=current_user.id, limit=limit, offset=offset)

@router.get("/{doc_id}", response_model=DocumentDetailResponse, summary="获取指定文档元数据")
async def get_document_info(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    """查询特定文档的存储路径、大小、SHA-256 及解析关联状态"""
    doc = await DocumentService.get_document_by_id(db=db, doc_id=doc_id, owner_id=current_user.id)
    return DocumentDetailResponse(
        id=doc.id,
        fileName=doc.file_name,
        fileExt=doc.file_ext,
        fileSizeBytes=doc.file_size_bytes,
        fileSizeStr=doc.file_size_str,
        fileHash=doc.file_hash,
        mimeType=doc.mime_type,
        status=doc.status,
        isDuplicate=doc.is_duplicate,
        recordId=doc.record_id,
        createdAt=doc.created_at.strftime("%Y-%m-%d %H:%M:%S") if doc.created_at else "",
        updatedAt=doc.updated_at.strftime("%Y-%m-%d %H:%M:%S") if doc.updated_at else "",
        downloadUrl=f"/api/v1/documents/{doc.id}/download"
    )

@router.get("/{doc_id}/download", summary="下载已上传的原始文件")
async def download_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    """安全流式下载原始已上传文档"""
    doc = await DocumentService.get_document_by_id(db=db, doc_id=doc_id, owner_id=current_user.id)
    file_path = Path(doc.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="物理存储文件不存在或已被移除")

    return FileResponse(
        path=file_path,
        filename=doc.file_name,
        media_type=doc.mime_type
    )

@router.delete("/{doc_id}", response_model=DocumentDeleteResponse, summary="删除指定文档及物理文件")
async def delete_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
):
    """删除文档元信息，并在无其他文档引用同一哈希/文件时物理清理磁盘文件"""
    success = await DocumentService.delete_document(db=db, doc_id=doc_id, owner_id=current_user.id)
    return DocumentDeleteResponse(
        docId=doc_id,
        success=success,
        message="文档及关联数据删除成功"
    )
