import json
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.app.core.database import get_db
from backend.app.api.v1.dependencies.auth import get_current_user, require_csrf
from backend.app.models.record import QuestionnaireModel
from backend.app.models.user import UserModel
from backend.app.services.record_service import RecordService
from backend.app.schemas.questionnaire import QuestionnaireData
from backend.app.services.export_service import ExportService
from backend.app.services.survey_semantics import inspect_questionnaire
from backend.app.services.sur2 import export_sur2_bytes
from backend.app.services.sur2.schema_validator import Sur2ValidationError

router = APIRouter()


def analyze_data(data: QuestionnaireData):
    from backend.app.services.sur2.capabilities import capabilities, CAPABILITY_VERSION, VERIFICATION_SCOPE
    issues = [item.model_dump() for item in inspect_questionnaire(data)]
    can_export = True
    try:
        # Unresolved survey semantics may still be downloaded, but a rule or
        # question that needs an export-time placeholder is a compilation gap
        # and remains visible as not fully exportable in review.
        from backend.app.services.sur2.sur2_exporter import questionnaire_data_to_sur2_dict
        compiled = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
        export_sur2_bytes(data, allow_unresolved=True)
        manual = [item for item in compiled.get('unresolved_rules', [])
                  if item.get('kind') in {'manual_rule', 'manual_question'}]
        if manual:
            can_export = False
            issues.append(dict(
                code='SUR2_COMPILATION',
                message='存在无法编译的题目或规则；导出文件保留待人工处理项。',
                questionId=None, sourceIds=[], blocking=True,
            ))
    except (Sur2ValidationError, ValueError) as error:
        can_export = False
        issues.append(dict(code='SUR2_COMPILATION', message=str(error), questionId=None, sourceIds=[], blocking=True))
    return dict(issues=issues, canExportSur2=can_export,
                capabilities=capabilities(), flowVersion=CAPABILITY_VERSION, verificationScope=VERIFICATION_SCOPE)


@router.get('/capabilities')
async def get_capabilities(current_user: UserModel = Depends(get_current_user)):
    from backend.app.services.sur2.capabilities import capabilities, CAPABILITY_VERSION, VERIFICATION_SCOPE
    return dict(version=CAPABILITY_VERSION, capabilities=capabilities(), verificationScope=VERIFICATION_SCOPE)


@router.post('/analyze')
async def analyze_draft(payload: QuestionnaireData, current_user: UserModel = Depends(get_current_user)):
    """Validate an unsaved draft without database/file writes."""
    return analyze_data(payload)


@router.post('/simulate')
async def simulate_draft(payload: dict, current_user: UserModel = Depends(get_current_user)):
    from backend.app.services.survey_flow import evaluate_survey
    from pydantic import ValidationError
    try:
        data = QuestionnaireData.model_validate(payload.get('questionnaire', {}))
        mode = payload.get('mode', 'cati')
        if mode not in ('cati','cawi'):
            raise ValueError('未知预览方式')
        if not isinstance(payload.get('answers', {}), dict):
            raise ValueError('answers 必须为对象')
        result = evaluate_survey(data, payload.get('answers', {}), mode)
        return dict(activeIds=[q.id for q in result['active']], answers=result['answers'],
                    outcome=result['outcome'], errors=result['errors'])
    except (ValidationError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

@router.get("/{record_id}", response_model=QuestionnaireData)
async def get_questionnaire(
    record_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    """获取指定记录对应的结构化问卷模型"""
    if not await RecordService.record_is_owned(db, record_id, current_user.id):
        raise HTTPException(status_code=404, detail="未找到该问卷详情")
    res = await db.execute(select(QuestionnaireModel).where(QuestionnaireModel.record_id == record_id))
    q_model = res.scalar_one_or_none()
    if not q_model:
        raise HTTPException(status_code=404, detail="未找到该问卷详情")

    data_dict = json.loads(q_model.data_json)
    return QuestionnaireData(**data_dict)

@router.put("/{record_id}")
async def update_questionnaire(
    record_id: str,
    payload: QuestionnaireData,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
):
    """保存/在线微调问卷题目与配置"""
    if not await RecordService.record_is_owned(db, record_id, current_user.id):
        raise HTTPException(status_code=404, detail="未找到该问卷")
    res = await db.execute(select(QuestionnaireModel).where(QuestionnaireModel.record_id == record_id))
    q_model = res.scalar_one_or_none()
    if not q_model:
        raise HTTPException(status_code=404, detail="未找到该问卷")

    q_model.title = payload.title
    q_model.subtitle = payload.subtitle
    q_model.description = payload.description
    q_model.total_questions = len(payload.questions)
    payload.totalQuestions = len(payload.questions)
    q_model.data_json = json.dumps(payload.model_dump(), ensure_ascii=False)

    await db.commit()
    return {"code": 200, "message": "问卷更新成功"}


@router.get("/{record_id}/validation")
async def validate_questionnaire(record_id: str, db: AsyncSession = Depends(get_db), current_user: UserModel = Depends(get_current_user)):
    """Read-only validation, including compilation; never writes an export file."""
    if not await RecordService.record_is_owned(db, record_id, current_user.id):
        raise HTTPException(status_code=404, detail='未找到该问卷')
    res = await db.execute(select(QuestionnaireModel).where(QuestionnaireModel.record_id == record_id))
    model = res.scalar_one_or_none()
    if not model:
        raise HTTPException(status_code=404, detail='未找到该问卷')
    data = QuestionnaireData(**json.loads(model.data_json))
    return analyze_data(data)

@router.get("/{record_id}/export")
async def export_questionnaire(
    record_id: str,
    format: str = Query("docx", pattern="^(docx|xlsx|json|sur2)$"),
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
):
    """
    多格式问卷导出（支持 Word .docx / Excel .xlsx / JSON Schema / CATI 官方 .sur2）
    """
    if not await RecordService.record_is_owned(db, record_id, current_user.id):
        raise HTTPException(status_code=404, detail="未找到该问卷")
    res = await db.execute(select(QuestionnaireModel).where(QuestionnaireModel.record_id == record_id))
    q_model = res.scalar_one_or_none()
    if not q_model:
        raise HTTPException(status_code=404, detail="未找到该问卷")

    q_data = QuestionnaireData(**json.loads(q_model.data_json))

    if format == "docx":
        out_file = ExportService.export_docx(q_data, owner_id=current_user.id)
        filename = f"{q_data.title}.docx"
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif format == "xlsx":
        out_file = ExportService.export_excel(q_data, owner_id=current_user.id)
        filename = f"{q_data.title}.xlsx"
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif format == "sur2":
        try:
            out_file = ExportService.export_sur2(q_data, owner_id=current_user.id)
        except Sur2ValidationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        filename = f"{q_data.title}.sur2"
        media_type = "application/octet-stream"
    else:
        out_file = ExportService.export_json(q_data, owner_id=current_user.id)
        filename = f"{q_data.title}.json"
        media_type = "application/json"

    return FileResponse(
        path=out_file,
        filename=filename,
        media_type=media_type
    )
