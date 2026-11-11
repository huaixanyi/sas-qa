import json
import datetime
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from backend.app.models.record import HistoryRecordModel, QuestionnaireModel
from backend.app.models.document import DocumentModel
from backend.app.services.storage_service import StorageService
from backend.app.schemas.record import HistoryRecordSchema
from backend.app.schemas.questionnaire import QuestionnaireData
from backend.app.services.task_manager import TaskManager

class RecordService:
    """History records, questionnaires, and owner-scoped parse state."""
    @classmethod
    async def record_is_owned(cls, db: AsyncSession, record_id: str, owner_id: str) -> bool:
        """Check record ownership without loading questionnaire JSON."""
        result = await db.execute(
            select(HistoryRecordModel.id).where(
                HistoryRecordModel.id == record_id,
                HistoryRecordModel.owner_id == owner_id,
            )
        )
        return result.scalar_one_or_none() is not None

    """历史解析记录与问卷模型数据库服务"""

    @classmethod
    async def get_all_records(
        cls, 
        db: AsyncSession, 
        owner_id: Optional[str] = None,
        status: Optional[str] = None, 
        keyword: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> List[HistoryRecordSchema]:
        """查询所有记录并装配关联的问卷数据"""
        query = select(HistoryRecordModel)
        if owner_id is not None:
            query = query.where(HistoryRecordModel.owner_id == owner_id)
        
        if status and status != 'all':
            query = query.where(HistoryRecordModel.status == status)
            
        if keyword:
            kw = keyword.strip().lower()
            if kw:
                query = query.where(func.lower(HistoryRecordModel.file_name).like(f'%{kw}%'))

        query = query.order_by(desc(HistoryRecordModel.created_at))
        if offset:
            query = query.offset(offset)
        if limit is not None:
            query = query.limit(limit)
        result = await db.execute(query)
        db_records = result.scalars().all()

        items: List[HistoryRecordSchema] = []
        for r in db_records:
            q_data: Optional[QuestionnaireData] = None
            q_res = await db.execute(select(QuestionnaireModel).where(QuestionnaireModel.record_id == r.id))
            q_model = q_res.scalar_one_or_none()
            if q_model and q_model.data_json:
                try:
                    q_dict = json.loads(q_model.data_json)
                    q_data = QuestionnaireData(**q_dict)
                except Exception as e:
                    print(f"Failed to parse q_json for record {r.id}: {e}")

            r_progress = r.progress
            r_status_text = r.status_text
            r_task_id = TaskManager.get_task_id_for_record(r.id) or r.parse_task_id

            # 若处于 parsing 状态，从 TaskManager 获取内存中最新的实时进度
            if r.status == "parsing":
                live = TaskManager.get_progress(r.id)
                if live:
                    r_progress = live.get("percent", r_progress)
                    r_status_text = live.get("message", r_status_text)
                    r_task_id = live.get("taskId", r_task_id)

            items.append(cls._history_schema(r, q_data, progress=r_progress,
                status_text=r_status_text, task_id=r_task_id))
            
        return items

    @classmethod
    async def count_records(
        cls,
        db: AsyncSession,
        owner_id: Optional[str] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
    ) -> int:
        query = select(func.count(HistoryRecordModel.id))
        if owner_id is not None:
            query = query.where(HistoryRecordModel.owner_id == owner_id)
        if status and status != 'all':
            query = query.where(HistoryRecordModel.status == status)
        if keyword:
            kw = keyword.strip().lower()
            if kw:
                query = query.where(func.lower(HistoryRecordModel.file_name).like(f'%{kw}%'))
        result = await db.execute(query)
        return int(result.scalar() or 0)

    @classmethod
    async def get_record_by_id(cls, db: AsyncSession, record_id: str, owner_id: Optional[str] = None) -> Optional[HistoryRecordSchema]:
        """根据 ID 查询单条记录"""
        query = select(HistoryRecordModel).where(HistoryRecordModel.id == record_id)
        if owner_id is not None:
            query = query.where(HistoryRecordModel.owner_id == owner_id)
        res = await db.execute(query)
        r = res.scalar_one_or_none()
        if not r:
            return None

        q_data: Optional[QuestionnaireData] = None
        q_res = await db.execute(select(QuestionnaireModel).where(QuestionnaireModel.record_id == r.id))
        q_model = q_res.scalar_one_or_none()
        if q_model and q_model.data_json:
            try:
                q_dict = json.loads(q_model.data_json)
                q_data = QuestionnaireData(**q_dict)
            except Exception:
                pass

        r_progress = r.progress
        r_status_text = r.status_text
        r_task_id = TaskManager.get_task_id_for_record(r.id) or r.parse_task_id

        if r.status == "parsing":
            live = TaskManager.get_progress(r.id)
            if live:
                r_progress = live.get("percent", r_progress)
                r_status_text = live.get("message", r_status_text)
                r_task_id = live.get("taskId", r_task_id)

        return cls._history_schema(r, q_data, progress=r_progress,
            status_text=r_status_text, task_id=r_task_id)

    @classmethod
    async def create_record(
        cls, 
        db: AsyncSession, 
        record_id: str, 
        file_name: str, 
        file_size_str: str,
        owner_id: Optional[str] = None,
    ) -> HistoryRecordModel:
        """创建新上传记录（初始状态为 parsing）"""
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        record = HistoryRecordModel(
            id=record_id,
            owner_id=owner_id,
            file_name=file_name,
            file_size=file_size_str,
            upload_time=now_str,
            status="parsing",
            progress=15,
            status_text="解析中",
            parse_started_at=now,
        )
        db.add(record)
        await db.commit()
        await db.refresh(record)
        return record

    @classmethod
    async def update_record_complete(
        cls, 
        db: AsyncSession, 
        record_id: str, 
        questionnaire: QuestionnaireData,
        owner_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> bool:
        """解析完成：更新记录状态并持久化问卷 JSON，同时同步更新 documents 表状态"""
        query = select(HistoryRecordModel).where(HistoryRecordModel.id == record_id)
        if owner_id is not None:
            query = query.where(HistoryRecordModel.owner_id == owner_id)
        if task_id is not None:
            query = query.where(HistoryRecordModel.parse_task_id == task_id)
        res = await db.execute(query)
        r = res.scalar_one_or_none()
        if not r:
            return False
        else:
            cls._finish_parse(r, datetime.datetime.now(datetime.UTC).replace(tzinfo=None))
            r.status = "completed"
            r.progress = 100
            r.status_text = "解析完成"
            r.parse_metrics_json = json.dumps(
                [metric.model_dump() for metric in questionnaire.extractionArtifacts.pipelineMetrics],
                ensure_ascii=False,
            )

        doc_res = await db.execute(select(DocumentModel).where(DocumentModel.record_id == record_id))
        docs = doc_res.scalars().all()
        for doc in docs:
            doc.status = "completed"

        q_json = json.dumps(questionnaire.model_dump(), ensure_ascii=False)
        existing_q_res = await db.execute(select(QuestionnaireModel).where(QuestionnaireModel.record_id == record_id))
        existing_q = existing_q_res.scalar_one_or_none()
        if existing_q:
            existing_q.title = questionnaire.title
            existing_q.subtitle = questionnaire.subtitle
            existing_q.description = questionnaire.description
            existing_q.total_questions = questionnaire.totalQuestions
            existing_q.accuracy_score = questionnaire.metadata.accuracyScore if questionnaire.metadata else None
            existing_q.parsing_duration = questionnaire.metadata.parsingDuration if questionnaire.metadata else "3.5 秒"
            existing_q.word_count = questionnaire.metadata.wordCount if questionnaire.metadata else 1200
            existing_q.data_json = q_json
        else:
            q_model = QuestionnaireModel(
                id=questionnaire.id,
                record_id=record_id,
                title=questionnaire.title,
                subtitle=questionnaire.subtitle,
                description=questionnaire.description,
                total_questions=questionnaire.totalQuestions,
                accuracy_score=questionnaire.metadata.accuracyScore if questionnaire.metadata else None,
                parsing_duration=questionnaire.metadata.parsingDuration if questionnaire.metadata else "3.5 秒",
                word_count=questionnaire.metadata.wordCount if questionnaire.metadata else 1200,
                data_json=q_json
            )
            db.add(q_model)
        await db.commit()
        return True

    @classmethod
    async def mark_record_parsing(
        cls,
        db: AsyncSession,
        record_id: str,
        owner_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> bool:
        query = select(HistoryRecordModel).where(HistoryRecordModel.id == record_id)
        if owner_id is not None:
            query = query.where(HistoryRecordModel.owner_id == owner_id)
        res = await db.execute(query)
        record = res.scalar_one_or_none()
        if not record:
            return False
        record.status = 'parsing'
        record.progress = 15
        record.status_text = '解析中'
        record.error_message = None
        record.parse_started_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        record.parse_completed_at = None
        record.parsing_duration_ms = None
        if task_id is not None:
            record.parse_task_id = task_id
        doc_res = await db.execute(select(DocumentModel).where(DocumentModel.record_id == record_id))
        for document in doc_res.scalars().all():
            document.status = 'parsing'
        await db.commit()
        return True

    @classmethod
    async def mark_record_failed(
        cls,
        db: AsyncSession,
        record_id: str,
        message: str = '解析失败',
        owner_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> bool:
        query = select(HistoryRecordModel).where(HistoryRecordModel.id == record_id)
        if owner_id is not None:
            query = query.where(HistoryRecordModel.owner_id == owner_id)
        if task_id is not None:
            query = query.where(HistoryRecordModel.parse_task_id == task_id)
        res = await db.execute(query)
        record = res.scalar_one_or_none()
        if not record:
            return False
        cls._finish_parse(record, datetime.datetime.now(datetime.UTC).replace(tzinfo=None))
        record.status = 'failed'
        # status_text 作为列表简短摘要，截断保护
        short_summary = (message[:90] + '...') if len(message) > 90 else message
        record.status_text = short_summary
        record.error_message = message
        doc_res = await db.execute(select(DocumentModel).where(DocumentModel.record_id == record_id))
        for document in doc_res.scalars().all():
            document.status = 'failed'
        await db.commit()
        return True

    @classmethod
    async def get_record_by_task_id(
        cls,
        db: AsyncSession,
        task_id: str,
        owner_id: Optional[str] = None,
    ) -> Optional[HistoryRecordSchema]:
        query = select(HistoryRecordModel.id).where(HistoryRecordModel.parse_task_id == task_id)
        if owner_id is not None:
            query = query.where(HistoryRecordModel.owner_id == owner_id)
        result = await db.execute(query)
        record_id = result.scalar_one_or_none()
        if not record_id:
            return None
        return await cls.get_record_by_id(db, record_id, owner_id=owner_id)

    @classmethod
    async def rename_record(cls, db: AsyncSession, record_id: str, new_name: str, owner_id: Optional[str] = None) -> bool:
        """重命名记录文件名（同时同步更新 documents 表）"""
        query = select(HistoryRecordModel).where(HistoryRecordModel.id == record_id)
        if owner_id is not None:
            query = query.where(HistoryRecordModel.owner_id == owner_id)
        res = await db.execute(query)
        r = res.scalar_one_or_none()
        if not r:
            return False
        clean_name = new_name if (new_name.endswith('.docx') or new_name.endswith('.doc')) else f"{new_name}.docx"
        r.file_name = clean_name

        doc_res = await db.execute(select(DocumentModel).where(DocumentModel.record_id == record_id))
        docs = doc_res.scalars().all()
        for doc in docs:
            doc.file_name = clean_name

        await db.commit()
        return True

    @classmethod
    async def delete_record(cls, db: AsyncSession, record_id: str, owner_id: Optional[str] = None) -> bool:
        """删除记录及关联问卷，并同步清理 documents 表与文件系统磁盘文件"""
        query = select(HistoryRecordModel).where(HistoryRecordModel.id == record_id)
        if owner_id is not None:
            query = query.where(HistoryRecordModel.owner_id == owner_id)
        res = await db.execute(query)
        r = res.scalar_one_or_none()
        if not r:
            return False
        
        # 1. 删除关联问卷
        q_res = await db.execute(select(QuestionnaireModel).where(QuestionnaireModel.record_id == record_id))
        q = q_res.scalar_one_or_none()
        if q:
            await db.delete(q)

        # 2. 同步清理关联文档及物理磁盘文件
        doc_res = await db.execute(select(DocumentModel).where(DocumentModel.record_id == record_id))
        docs = doc_res.scalars().all()
        for doc in docs:
            file_path_str = doc.file_path
            await db.delete(doc)
            
            # 校验是否还有其他元数据记录引用同一个磁盘物理文件
            other_ref_stmt = select(func.count(DocumentModel.id)).where(
                DocumentModel.file_path == file_path_str,
                DocumentModel.id != doc.id
            )
            other_res = await db.execute(other_ref_stmt)
            ref_count = other_res.scalar() or 0
            if ref_count == 0:
                StorageService.remove_physical_file(file_path_str)
            
        await db.delete(r)
        await db.commit()
        return True

    @classmethod
    async def get_document_content(
        cls,
        db: AsyncSession,
        record_id: str,
        owner_id: Optional[str] = None,
    ) -> Optional[dict]:
        """获取记录关联的原始 Word 文档内容、Markdown 结构与时序块"""
        from pathlib import Path
        query = select(DocumentModel).where(DocumentModel.record_id == record_id)
        if owner_id is not None:
            query = query.where(DocumentModel.owner_id == owner_id)
        doc_res = await db.execute(query)
        doc = doc_res.scalar_one_or_none()
        if not doc or not doc.file_path:
            return None

        file_path = Path(doc.file_path)
        if not file_path.exists():
            return None

        try:
            from backend.app.services.parser.topology_extractor import TopologyExtractor
            topology = TopologyExtractor.extract_from_docx(file_path)
            md_text = topology.markdown_text
            raw_text = topology.full_raw_text
            word_count = topology.word_count
            table_count = topology.table_count
            paragraph_count = topology.paragraph_count
            blocks = [
                {
                    "id": b.id,
                    "kind": b.kind,
                    "text": b.text,
                    "markdown": b.markdown,
                    "morphology": b.table_morphology,
                    "location": b.location,
                }
                for b in topology.blocks
            ]
        except Exception as e:
            # 异常防护：当文件不是有效 docx 时，切勿将二进制垃圾字符 (如 PK\x03\x04...) 倾倒到前端
            md_text = f"> [!WARNING] 该文档《{doc.file_name}》无法通过标准 Word (.docx) 引擎解构，可能文件内容损坏或格式不兼容。\n\n提示：请确认上传的是合法的 Microsoft Word (.docx) 文档。"
            raw_text = md_text
            word_count = 0
            table_count = 0
            paragraph_count = 0
            blocks = []

        return {
            "recordId": record_id,
            "fileName": doc.file_name,
            "fileSize": doc.file_size_str,
            "markdown": md_text,
            "rawText": raw_text,
            "wordCount": word_count,
            "tableCount": table_count,
            "paragraphCount": paragraph_count,
            "blocks": blocks,
        }

    @classmethod
    async def seed_initial_records(cls, db: AsyncSession):
        pass
    @staticmethod
    def _timestamp(value):
        if value is None:
            return None
        return value.replace(tzinfo=datetime.UTC).isoformat().replace('+00:00', 'Z')

    @classmethod
    def _history_schema(cls, record, questionnaire=None, *, progress=None, status_text=None, task_id=None):
        return HistoryRecordSchema(
            id=record.id,
            fileName=record.file_name,
            fileSize=record.file_size,
            uploadTime=record.upload_time,
            status=record.status,  # type: ignore
            progress=record.progress if progress is None else progress,
            statusText=record.status_text if status_text is None else status_text,
            errorMessage=record.error_message,
            taskId=task_id,
            parseStartedAt=cls._timestamp(record.parse_started_at),
            parseCompletedAt=cls._timestamp(record.parse_completed_at),
            parsingDurationMs=record.parsing_duration_ms,
            parseMetrics=(json.loads(record.parse_metrics_json) if record.parse_metrics_json else (
                [metric.model_dump() for metric in questionnaire.extractionArtifacts.pipelineMetrics]
                if questionnaire else []
            )),
            questionnaire=questionnaire,
        )

    @classmethod
    async def get_document_model(cls, db: AsyncSession, record_id: str, owner_id: Optional[str] = None) -> Optional[DocumentModel]:
        """获取记录关联的底层 Document 实体"""
        query = select(DocumentModel).where(DocumentModel.record_id == record_id)
        if owner_id is not None:
            query = query.where(DocumentModel.owner_id == owner_id)
        doc_res = await db.execute(query)
        return doc_res.scalar_one_or_none()


    @staticmethod
    def _finish_parse(record, now):
        started = record.parse_started_at or now
        record.parse_started_at = started
        record.parse_completed_at = now
        record.parsing_duration_ms = max(0, round((now - started).total_seconds() * 1000))
