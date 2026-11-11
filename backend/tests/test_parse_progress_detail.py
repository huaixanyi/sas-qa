from backend.app.services.task_manager import TaskManager


def test_task_progress_carries_detail_stage_and_chunk_counts():
    event = TaskManager.update_progress(
        task_id='task-detail',
        record_id='rec-detail',
        step=2,
        percent=32,
        message='正在判断题型：第 2/3 块',
        detail_stage='type_classification',
        completed_chunks=1,
        total_chunks=3,
        current_chunk=2,
        retry_count=0,
    )

    assert event['detailStage'] == 'type_classification'
    assert event['completedChunks'] == 1
    assert event['totalChunks'] == 3
    assert event['currentChunk'] == 2
    assert event['retryCount'] == 0
