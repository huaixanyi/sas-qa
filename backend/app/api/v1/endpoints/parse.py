import asyncio
import json
import uuid
import datetime
from pathlib import Path
from typing import Dict, Any
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, BackgroundTasks
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.config import settings
from backend.app.core.database import get_db, AsyncSessionLocal
from backend.app.api.v1.dependencies.auth import get_current_user, require_csrf
from backend.app.models.user import UserModel
from backend.app.services.record_service import RecordService
from backend.app.services.docx_parser import DocxParser
from backend.app.services.ai_extractor import AIExtractor
from backend.app.schemas.record import ParseTaskResponse
from backend.app.services.task_manager import TaskManager

router = APIRouter()


async def resolve_owned_parse_record(
    db: AsyncSession,
    task_or_record_id: str,
    owner_id: str,
):
    """Resolve an SSE identifier without allowing task IDs to cross user scopes."""
    context = TaskManager.get_task_context(task_or_record_id)
    if context:
        if context['ownerId'] != owner_id:
            return None
        record = await RecordService.get_record_by_id(
            db, context['recordId'], owner_id=owner_id
        )
        return record if record and record.taskId == task_or_record_id else None

    if task_or_record_id.startswith('rec-'):
        return await RecordService.get_record_by_id(
            db, task_or_record_id, owner_id=owner_id
        )

    record = await RecordService.get_record_by_task_id(
        db, task_or_record_id, owner_id=owner_id
    )
    if record:
        TaskManager.register_task(task_or_record_id, record.id, owner_id)
    return record


async def run_async_parse_pipeline(
    task_id: str,
    record_id: str,
    owner_id: str,
    file_path: Path,
    original_filename: str,
    file_size_str: str
):
    """后台异步 AI 解析流水线"""
    try:
        async with AsyncSessionLocal() as db_session:
            active_record = await RecordService.get_record_by_task_id(
                db_session, task_id, owner_id=owner_id
            )
        if not active_record or active_record.id != record_id:
            # A newer reparse replaced this task, or it has no matching owner.
            # A stale worker must never alter a current record.
            return
        TaskManager.register_task(task_id, record_id, owner_id)
        TaskManager.update_progress(
            task_id=task_id,
            record_id=record_id,
            owner_id=owner_id,
            step=1,
            percent=5,
            message="正在读取 Word 文档...",
            status="running"
        )

        # 阶段 1：底层文档解析
        parsed_doc = DocxParser.parse_docx(file_path)

        TaskManager.update_progress(
            task_id=task_id,
            record_id=record_id,
            owner_id=owner_id,
            step=1,
            percent=15,
            message="已提取文档时序拓扑，正在规划解析分块...",
            status="running"
        )

        def report_llm_progress(event: Dict[str, Any]) -> None:
            TaskManager.update_progress(
                task_id=task_id,
                record_id=record_id,
                owner_id=owner_id,
                step=event['step'],
                percent=event['percent'],
                message=event['message'],
                status='running',
                detail_stage=event.get('detailStage'),
                completed_chunks=event.get('completedChunks'),
                total_chunks=event.get('totalChunks'),
                current_chunk=event.get('currentChunk'),
                retry_count=event.get('retryCount'),
            )

        # 阶段 2 & 3：AI 语义结构化提取与逻辑分支推断
        questionnaire = await AIExtractor.extract_questionnaire(
            file_name=original_filename,
            file_size_str=file_size_str,
            parsed_doc=parsed_doc,
            progress_callback=report_llm_progress,
        )

        TaskManager.update_progress(
            task_id=task_id,
            record_id=record_id,
            owner_id=owner_id,
            step=4,
            percent=95,
            message="正在保存结构化问卷...",
            detail_stage='persistence',
            status="running"
        )

        # 写入数据库完成状态
        async with AsyncSessionLocal() as db_session:
            completed = await RecordService.update_record_complete(
                db=db_session,
                record_id=record_id,
                questionnaire=questionnaire,
                owner_id=owner_id,
                task_id=task_id,
            )
        if not completed:
            return

        TaskManager.update_progress(
            task_id=task_id,
            record_id=record_id,
            owner_id=owner_id,
            step=4,
            percent=100,
            message="提取完成，请对照原文复核内容与逻辑。",
            detail_stage='completed',
            status="completed"
        )

    except Exception as e:
        error_msg = str(e)
        print(f"[Parse Pipeline Error] Task {task_id} failed: {error_msg}")
        try:
            async with AsyncSessionLocal() as db_session:
                failed = await RecordService.mark_record_failed(
                    db_session,
                    record_id,
                    message=error_msg,
                    owner_id=owner_id,
                    task_id=task_id,
                )
            if not failed:
                return
        except Exception as db_err:
            print(f"[Parse Pipeline DB Error] Failed to mark record failed: {db_err}")

        TaskManager.update_progress(
            task_id=task_id,
            record_id=record_id,
            owner_id=owner_id,
            step=4,
            percent=100,
            message=error_msg,
            status="error"
        )


@router.post("/upload", response_model=ParseTaskResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
):
    """
    上传 Word (.docx) 文档并触发异步 AI 解析流程
    统一调用 DocumentService：物理落盘文件系统 + 写入 MySQL documents 表与 history_records 表
    """
    from backend.app.services.document_service import DocumentService

    doc_res = await DocumentService.handle_upload(
        db=db,
        upload_file=file,
        owner_id=current_user.id,
        create_record=True
    )

    task_id = f"task-{uuid.uuid4().hex[:12]}"
    record_id = doc_res.recordId

    doc = await DocumentService.get_document_by_id(db=db, doc_id=doc_res.docId, owner_id=current_user.id)
    saved_path = Path(doc.file_path)
    started = await RecordService.mark_record_parsing(
        db,
        record_id,
        owner_id=current_user.id,
        task_id=task_id,
    )
    if not started:
        raise HTTPException(status_code=404, detail='未找到当前用户的解析记录')
    TaskManager.register_task(task_id, record_id, current_user.id)

    # 触发后台异步解析任务
    background_tasks.add_task(
        run_async_parse_pipeline,
        task_id=task_id,
        record_id=record_id,
        owner_id=current_user.id,
        file_path=saved_path,
        original_filename=doc_res.fileName,
        file_size_str=doc_res.fileSizeStr
    )

    return ParseTaskResponse(
        taskId=task_id,
        recordId=record_id,
        fileName=doc_res.fileName,
        fileSize=doc_res.fileSizeStr,
        status="parsing"
    )

@router.get("/progress/{task_id}")
async def get_parse_progress_stream(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    """
    SSE (Server-Sent Events) 实时推流：下发文档解析多阶段进度
    参数 task_id 支持传入真实的 taskId (task-xxx) 或 recordId (rec-xxx)
    """
    owned_record = await resolve_owned_parse_record(db, task_id, current_user.id)
    target_rec_id = owned_record.id if owned_record else None
    if not owned_record:
        raise HTTPException(status_code=404, detail='未找到该解析任务')

    async def event_generator():
        last_snapshot = None
        while True:
            progress = TaskManager.get_progress(task_id)
            if not progress:
                # 尝试根据 task_id 找到绑定的 record_id，或者 task_id 本身就是 record_id
                # 检查数据库是否已完成或失败
                async with AsyncSessionLocal() as db_session:
                    rec = await RecordService.get_record_by_id(db_session, target_rec_id, owner_id=current_user.id)
                    if rec and rec.status == "completed":
                        yield {
                            "event": "complete",
                            "data": json.dumps({
                                "step": 4,
                                "percent": 100,
                                "message": "提取完成，请对照原文复核内容与逻辑。",
                                "status": "completed",
                                "recordId": rec.id
                            }, ensure_ascii=False)
                        }
                        break
                    elif rec and rec.status == "failed":
                        yield {
                            "event": "complete",
                            "data": json.dumps({
                                "step": 4,
                                "percent": 100,
                                "message": rec.errorMessage or rec.statusText or "AI 解析中断",
                                "status": "error",
                                "recordId": rec.id
                            }, ensure_ascii=False)
                        }
                        break

                progress = {
                    "step": 1,
                    "percent": 15,
                    "message": "正在准备任务...",
                    "status": "running",
                    "taskId": task_id
                }

            snapshot = json.dumps(progress, ensure_ascii=False, sort_keys=True)
            if snapshot != last_snapshot:
                last_snapshot = snapshot
                yield {
                    "event": "progress" if progress["status"] == "running" else "complete",
                    "data": json.dumps(progress, ensure_ascii=False)
                }

            if progress["status"] in ["completed", "error"]:
                break

            await asyncio.sleep(0.3)

    return EventSourceResponse(event_generator())
