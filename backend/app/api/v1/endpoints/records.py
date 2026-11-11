import uuid
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import get_db
from backend.app.api.v1.dependencies.auth import get_current_user, require_csrf
from backend.app.models.user import UserModel
from backend.app.services.record_service import RecordService
from backend.app.schemas.record import HistoryRecordListResponse, RenameRecordRequest, HistoryRecordSchema, ParseTaskResponse
from backend.app.api.v1.endpoints.parse import run_async_parse_pipeline
from backend.app.services.task_manager import TaskManager

router = APIRouter()

@router.get("", response_model=HistoryRecordListResponse)
async def list_records(
    status: Optional[str] = Query(None, description="状态过滤: completed, parsing, failed"),
    keyword: Optional[str] = Query(None, description="文档名称搜索关键词"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    """获取所有历史解析记录列表"""
    total = await RecordService.count_records(db, owner_id=current_user.id, status=status, keyword=keyword)
    items = await RecordService.get_all_records(
        db, owner_id=current_user.id, status=status, keyword=keyword, limit=limit, offset=offset,
    )
    return HistoryRecordListResponse(total=total, limit=limit, offset=offset, items=items)

@router.get("/{record_id}", response_model=HistoryRecordSchema)
async def get_record(
    record_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    """获取单条记录详情及关联问卷数据"""
    rec = await RecordService.get_record_by_id(db, record_id, owner_id=current_user.id)
    if not rec:
        raise HTTPException(status_code=404, detail="未找到该历史记录")
    return rec

@router.get("/{record_id}/document-content")
async def get_record_document_content(
    record_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    """获取指定记录对应的原始 Word 文档提取内容与结构化 Markdown，用于双栏预览左侧渲染"""
    content = await RecordService.get_document_content(db, record_id, owner_id=current_user.id)
    if not content:
        raise HTTPException(status_code=404, detail="未找到关联的原始文档内容")
    return content

@router.post("/{record_id}/reparse", response_model=ParseTaskResponse)
async def reparse_record(
    record_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
):
    """对已有记录重新触发 AI 语义解析流水线"""
    rec = await RecordService.get_record_by_id(db, record_id, owner_id=current_user.id)
    if not rec:
        raise HTTPException(status_code=404, detail="未找到该历史记录")

    doc = await RecordService.get_document_model(db, record_id, owner_id=current_user.id)
    if not doc or not doc.file_path or not Path(doc.file_path).exists():
        raise HTTPException(status_code=400, detail="原始 Word 文件不存在或已清理，请重新上传文档进行解析。")

    task_id = f"task-{uuid.uuid4().hex[:12]}"
    started = await RecordService.mark_record_parsing(
        db,
        record_id,
        owner_id=current_user.id,
        task_id=task_id,
    )
    if not started:
        raise HTTPException(status_code=404, detail="未找到当前用户的历史记录")
    TaskManager.register_task(task_id, record_id, current_user.id)

    background_tasks.add_task(
        run_async_parse_pipeline,
        task_id=task_id,
        record_id=record_id,
        owner_id=current_user.id,
        file_path=Path(doc.file_path),
        original_filename=doc.file_name,
        file_size_str=doc.file_size_str or "未知"
    )

    return ParseTaskResponse(
        taskId=task_id,
        recordId=record_id,
        fileName=doc.file_name,
        fileSize=doc.file_size_str or "未知",
        status="parsing"
    )

@router.put("/{record_id}/rename")
async def rename_record(
    record_id: str,
    payload: RenameRecordRequest,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
):
    """重命名历史记录"""
    ok = await RecordService.rename_record(db, record_id, payload.newFileName, owner_id=current_user.id)
    if not ok:
        raise HTTPException(status_code=404, detail="记录不存在或更新失败")
    return {"code": 200, "message": "重命名成功"}

@router.delete("/{record_id}")
async def delete_record(
    record_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
):
    """删除历史记录"""
    ok = await RecordService.delete_record(db, record_id, owner_id=current_user.id)
    if not ok:
        raise HTTPException(status_code=404, detail="记录不存在或删除失败")
    return {"code": 200, "message": "删除记录成功"}
