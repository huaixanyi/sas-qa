import datetime

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.app.core.database import Base
from backend.app.models.record import HistoryRecordModel
from backend.app.schemas.questionnaire import QuestionnaireData, QuestionnaireMetadata
from backend.app.services.record_service import RecordService


def questionnaire():
    return QuestionnaireData(
        id='questionnaire-timing', title='时长测试', createdAt='', updatedAt='', totalQuestions=0,
        metadata=QuestionnaireMetadata(originalFileName='timing.docx', fileSize='1 KB', parserMode='llm'),
        questions=[],
    )


@pytest_asyncio.fixture
async def db(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'timing.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_completed_history_record_returns_authoritative_parse_timing(db):
    record = await RecordService.create_record(db, 'rec-timing-complete', 'timing.docx', '1 KB')
    assert record.status == 'parsing'
    assert record.parse_started_at is not None
    record.parse_started_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(seconds=2)
    await db.commit()

    await RecordService.update_record_complete(db, record.id, questionnaire())
    loaded = await RecordService.get_record_by_id(db, record.id)

    assert loaded.status == 'completed'
    assert loaded.parseStartedAt is not None
    assert loaded.parseCompletedAt is not None
    assert loaded.parsingDurationMs >= 1_500


@pytest.mark.asyncio
async def test_failed_history_record_returns_end_and_parse_duration(db):
    record = await RecordService.create_record(db, 'rec-timing-failed', 'timing.docx', '1 KB')
    record.parse_started_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(seconds=1)
    await db.commit()

    await RecordService.mark_record_failed(db, record.id, '解析异常')
    loaded = await RecordService.get_record_by_id(db, record.id)

    assert loaded.status == 'failed'
    assert loaded.statusText == '解析异常'
    assert loaded.parseCompletedAt is not None
    assert loaded.parsingDurationMs >= 500


@pytest.mark.asyncio
async def test_legacy_record_keeps_new_timing_fields_empty(db):
    record = HistoryRecordModel(
        id='rec-legacy', file_name='legacy.docx', file_size='1 KB', upload_time='2026-09-01 10:00',
        status='completed', progress=100, status_text='解析完成',
    )
    db.add(record)
    await db.commit()

    loaded = await RecordService.get_record_by_id(db, record.id)
    assert loaded.parseStartedAt is None
    assert loaded.parseCompletedAt is None
    assert loaded.parsingDurationMs is None
