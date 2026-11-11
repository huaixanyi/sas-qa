from fastapi import APIRouter
from backend.app.api.v1.endpoints import auth, health, records, parse, questionnaire, documents

api_router = APIRouter()

api_router.include_router(health.router, tags=["系统健康探针"])
api_router.include_router(auth.router, prefix="/auth", tags=["登录与会话"])
api_router.include_router(documents.router, prefix="/documents", tags=["文档上传与生命周期管理"])
api_router.include_router(records.router, prefix="/records", tags=["历史解析记录管理"])
api_router.include_router(parse.router, prefix="/parse", tags=["Word 文档上传与 AI 解析"])
api_router.include_router(questionnaire.router, prefix="/questionnaire", tags=["结构化问卷模型与导出"])
