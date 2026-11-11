from typing import Dict, Any, Optional

class TaskManager:
    """全局解析任务与实时进度管理池"""
    
    # 双重索引：同时以 task_id 与 record_id 作为 key 缓存最新进度字典
    active_task_progress: Dict[str, Dict[str, Any]] = {}
    record_to_task_map: Dict[str, str] = {}
    task_to_record_map: Dict[str, str] = {}
    task_contexts: Dict[str, Dict[str, str]] = {}

    @classmethod
    def register_task(cls, task_id: str, record_id: str, owner_id: str) -> None:
        """Bind a live parse task to exactly one record and user."""
        context = {"recordId": record_id, "ownerId": owner_id}
        existing = cls.task_contexts.get(task_id)
        if existing and existing != context:
            raise ValueError("task ID is already bound to a different record or user")
        cls.task_contexts[task_id] = context
        cls.record_to_task_map[record_id] = task_id
        cls.task_to_record_map[task_id] = record_id

    @classmethod
    def get_task_context(cls, task_id: str) -> Optional[Dict[str, str]]:
        context = cls.task_contexts.get(task_id)
        return dict(context) if context else None

    @classmethod
    def is_task_owned(cls, task_id: str, owner_id: str) -> bool:
        context = cls.task_contexts.get(task_id)
        return bool(context and context["ownerId"] == owner_id)

    @classmethod
    def reset_for_tests(cls) -> None:
        cls.active_task_progress.clear()
        cls.record_to_task_map.clear()
        cls.task_to_record_map.clear()
        cls.task_contexts.clear()

    @classmethod
    def update_progress(
        cls,
        task_id: str,
        record_id: str,
        step: int,
        percent: int,
        message: str,
        status: str = "running",
        owner_id: Optional[str] = None,
        detail_stage: Optional[str] = None,
        completed_chunks: Optional[int] = None,
        total_chunks: Optional[int] = None,
        current_chunk: Optional[int] = None,
        retry_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        context = cls.task_contexts.get(task_id)
        if context:
            if context["recordId"] != record_id or owner_id != context["ownerId"]:
                raise PermissionError("task progress update does not match its owner or record")
        elif owner_id:
            cls.register_task(task_id, record_id, owner_id)
        data = {
            "step": step,
            "percent": percent,
            "message": message,
            "status": status,
            "recordId": record_id,
            "taskId": task_id,
        }
        if detail_stage is not None:
            data['detailStage'] = detail_stage
        if completed_chunks is not None:
            data['completedChunks'] = completed_chunks
        if total_chunks is not None:
            data['totalChunks'] = total_chunks
        if current_chunk is not None:
            data['currentChunk'] = current_chunk
        if retry_count is not None:
            data['retryCount'] = retry_count
        cls.active_task_progress[task_id] = data
        cls.active_task_progress[record_id] = data
        cls.record_to_task_map[record_id] = task_id
        cls.task_to_record_map[task_id] = record_id
        return data

    @classmethod
    def get_progress(cls, identifier: str) -> Optional[Dict[str, Any]]:
        """支持传入 task_id (task-xxx) 或 record_id (rec-xxx) 获取实时进度"""
        if not identifier:
            return None
        return cls.active_task_progress.get(identifier)

    @classmethod
    def get_task_id_for_record(cls, record_id: str) -> Optional[str]:
        return cls.record_to_task_map.get(record_id)

    @classmethod
    def get_record_id_for_task(cls, task_id: str) -> Optional[str]:
        return cls.task_to_record_map.get(task_id)
