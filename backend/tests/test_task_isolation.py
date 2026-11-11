import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.app.core.database import Base
from backend.app.core.config import settings
from backend.app.api.v1.endpoints.parse import resolve_owned_parse_record
from backend.app.schemas.questionnaire import QuestionnaireData, QuestionnaireMetadata
from backend.app.services.export_service import ExportService
from backend.app.services.record_service import RecordService
from backend.app.services.task_manager import TaskManager


def questionnaire() -> QuestionnaireData:
    return QuestionnaireData(
        id='questionnaire-task-isolation',
        title='Task isolation',
        createdAt='',
        updatedAt='',
        totalQuestions=0,
        metadata=QuestionnaireMetadata(originalFileName='task.docx', fileSize='1 KB', parserMode='llm'),
        questions=[],
    )


@pytest_asyncio.fixture
async def db(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'tasks.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


def test_running_task_is_bound_to_one_user_and_record():
    TaskManager.reset_for_tests()
    TaskManager.register_task('task-owned', 'rec-owned', 'user-a')

    assert TaskManager.is_task_owned('task-owned', 'user-a')
    assert not TaskManager.is_task_owned('task-owned', 'user-b')
    assert TaskManager.get_task_context('task-owned') == {
        'recordId': 'rec-owned',
        'ownerId': 'user-a',
    }

    with pytest.raises(PermissionError):
        TaskManager.update_progress(
            task_id='task-owned',
            record_id='rec-owned',
            owner_id='user-b',
            step=1,
            percent=10,
            message='must not update another user task',
        )


@pytest.mark.asyncio
async def test_parse_task_id_is_persisted_and_enforced_for_reparse(db):
    TaskManager.reset_for_tests()
    record = await RecordService.create_record(
        db, 'rec-owned', 'task.docx', '1 KB', owner_id='user-a'
    )

    assert await RecordService.mark_record_parsing(
        db, record.id, owner_id='user-a', task_id='task-first'
    )
    assert not await RecordService.mark_record_parsing(
        db, record.id, owner_id='user-b', task_id='task-foreign'
    )
    first = await RecordService.get_record_by_id(db, record.id, owner_id='user-a')
    assert first.taskId == 'task-first'

    assert await RecordService.mark_record_parsing(
        db, record.id, owner_id='user-a', task_id='task-second'
    )
    assert not await RecordService.update_record_complete(
        db, record.id, questionnaire(), owner_id='user-a', task_id='task-first'
    )
    assert await RecordService.update_record_complete(
        db, record.id, questionnaire(), owner_id='user-a', task_id='task-second'
    )


@pytest.mark.asyncio
async def test_sse_task_lookup_rejects_another_user_and_recovers_after_restart(db):
    TaskManager.reset_for_tests()
    record = await RecordService.create_record(
        db, 'rec-sse', 'sse.docx', '1 KB', owner_id='user-a'
    )
    await RecordService.mark_record_parsing(
        db, record.id, owner_id='user-a', task_id='task-sse'
    )
    TaskManager.register_task('task-sse', record.id, 'user-a')

    assert await resolve_owned_parse_record(db, 'task-sse', 'user-b') is None
    assert (await resolve_owned_parse_record(db, 'task-sse', 'user-a')).id == record.id

    TaskManager.reset_for_tests()
    # The durable task ID still authorizes the owner after process memory is lost.
    assert (await resolve_owned_parse_record(db, 'task-sse', 'user-a')).id == record.id
    assert await resolve_owned_parse_record(db, 'task-sse', 'user-b') is None


def test_exports_are_created_in_separate_user_directories(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'EXPORT_DIR', tmp_path)
    data = questionnaire()

    first = ExportService.export_json(data, owner_id='user-a')
    second = ExportService.export_json(data, owner_id='user-b')

    assert first.parent == tmp_path / 'user-a'
    assert second.parent == tmp_path / 'user-b'
    assert first != second
    assert first.exists() and second.exists()


@pytest.mark.asyncio
async def test_history_queries_paginate_only_the_current_users_records(db):
    for index in range(3):
        await RecordService.create_record(
            db, f'rec-page-{index}', f'visible-{index}.docx', '1 KB', owner_id='user-a'
        )
    await RecordService.create_record(
        db, 'rec-page-foreign', 'foreign.docx', '1 KB', owner_id='user-b'
    )

    total = await RecordService.count_records(db, owner_id='user-a')
    first_page = await RecordService.get_all_records(
        db, owner_id='user-a', limit=2, offset=0
    )
    second_page = await RecordService.get_all_records(
        db, owner_id='user-a', limit=2, offset=2
    )

    assert total == 3
    assert len(first_page) == 2
    assert len(second_page) == 1
    assert all(item.id != 'rec-page-foreign' for item in first_page + second_page)

