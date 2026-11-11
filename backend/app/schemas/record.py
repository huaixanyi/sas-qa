from typing import Optional, List, Literal
from pydantic import BaseModel, Field
from backend.app.schemas.questionnaire import QuestionnaireData

ParseStatus = Literal['completed', 'parsing', 'failed', 'uploaded']

class HistoryRecordSchema(BaseModel):
    id: str
    fileName: str
    fileSize: str
    uploadTime: str
    status: ParseStatus
    progress: Optional[int] = 100
    statusText: Optional[str] = "解析完成"
    errorMessage: Optional[str] = None
    taskId: Optional[str] = None
    parseStartedAt: Optional[str] = None
    parseCompletedAt: Optional[str] = None
    parsingDurationMs: Optional[int] = None
    parseMetrics: List[dict] = Field(default_factory=list)
    questionnaire: Optional[QuestionnaireData] = None

class HistoryRecordListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[HistoryRecordSchema]

class RenameRecordRequest(BaseModel):
    newFileName: str

class ParseTaskResponse(BaseModel):
    taskId: str
    recordId: str
    fileName: str
    fileSize: str
    status: str = "parsing"

class ParseProgressEvent(BaseModel):
    step: int
    percent: int
    message: str
    status: Literal['running', 'completed', 'error'] = 'running'
    recordId: Optional[str] = None
    detailStage: Optional[str] = None
    completedChunks: Optional[int] = None
    totalChunks: Optional[int] = None
    currentChunk: Optional[int] = None
    retryCount: Optional[int] = None
