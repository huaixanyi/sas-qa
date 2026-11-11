"""Type-specific Structured Output contract for the QuestionDetail LLM pass.

This module deliberately has no logicRules, textBindings, visibleWhen, jump or
termination fields. Those are cross-question semantics and only RuleMap may
produce them.
"""
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from backend.app.schemas.questionnaire import ContentBlock, ReviewIssue, SurveyMode


class LocalOption(BaseModel):
    """An option/axis that can be evidenced locally in QuestionDetail."""

    model_config = ConfigDict(extra='forbid')
    id: str
    code: str
    sourceCode: str | None = None
    label: str
    hasInput: bool = False
    isExclusive: bool = False
    instruction: str | None = None
    sourceIds: list[str] = Field(default_factory=list)


class _Detail(BaseModel):
    model_config = ConfigDict(extra='forbid')

    id: str
    code: str | None = None
    number: int
    type: str
    title: str
    description: str | None = None
    isRequired: bool = False
    role: Literal['research', 'screening', 'contact', 'callback'] = 'research'
    audience: Literal['respondent', 'interviewer', 'system'] = 'respondent'
    interviewerInstruction: str | None = None
    sourceIds: list[str] = Field(default_factory=list)
    rawText: str | None = None
    isHidden: bool = False
    isSilentRecord: bool = False
    requiredSource: Literal['explicit', 'default', 'unspecified'] = 'unspecified'


class ChoiceDetail(_Detail):
    type: Literal['single_choice', 'multiple_choice', 'ranking']
    options: list[LocalOption] = Field(default_factory=list)
    minSelect: int | None = None
    maxSelect: int | None = None
    mutexPairs: list[list[str]] | None = None


class MatrixDetail(_Detail):
    type: Literal['matrix']
    matrixType: Literal['single', 'multiple', 'text']
    rows: list[LocalOption]
    columns: list[LocalOption]


class ScaleDetail(_Detail):
    type: Literal['rating', 'nps']
    options: list[LocalOption] = Field(default_factory=list)
    minScore: int
    maxScore: int


class NumberDetail(_Detail):
    type: Literal['number_input']
    minValue: float | None = None
    maxValue: float | None = None


class TextDetail(_Detail):
    type: Literal['text', 'description']


QuestionDetail = Annotated[
    Union[ChoiceDetail, MatrixDetail, ScaleDetail, NumberDetail, TextDetail],
    Field(discriminator='type'),
]
QUESTION_DETAIL_ADAPTER = TypeAdapter(QuestionDetail)


class QuestionDetailExtractionResult(BaseModel):
    """The only payload accepted from the second LLM pass."""

    model_config = ConfigDict(extra='forbid')
    title: str
    subtitle: str | None = None
    description: str | None = None
    surveyMode: SurveyMode = 'unknown'
    welcomeText: str | None = None
    endText: str | None = None
    contentBlocks: list[ContentBlock] = Field(default_factory=list)
    questions: list[QuestionDetail] = Field(default_factory=list)
    issues: list[ReviewIssue] = Field(default_factory=list)


def question_detail_schema() -> dict[str, Any]:
    """Return the strict JSON schema used in the QuestionDetail request."""
    from .extraction_contract import _strict_schema

    return _strict_schema(QuestionDetailExtractionResult.model_json_schema())


def detail_projection(question: dict[str, Any]) -> dict[str, Any]:
    """Send only type-owned fields to the strict detail schema."""
    common = {
        key: question.get(key)
        for key in (
            'id', 'code', 'number', 'type', 'title', 'description', 'isRequired',
            'role', 'audience', 'interviewerInstruction', 'sourceIds', 'rawText',
            'isHidden', 'isSilentRecord', 'requiredSource',
        )
    }
    if question.get('type') in {'single_choice', 'multiple_choice', 'ranking'}:
        return {
            **common,
            'options': question.get('options') or [],
            'minSelect': question.get('minSelect'),
            'maxSelect': question.get('maxSelect'),
            'mutexPairs': question.get('mutexPairs'),
        }
    if question.get('type') == 'matrix':
        return {
            **common,
            'matrixType': question.get('matrixType'),
            'rows': question.get('rows'),
            'columns': question.get('columns'),
        }
    if question.get('type') in {'rating', 'nps'}:
        return {
            **common,
            'options': question.get('options') or [],
            'minScore': question.get('minScore'),
            'maxScore': question.get('maxScore'),
        }
    if question.get('type') == 'number_input':
        return {**common, 'minValue': question.get('minValue'), 'maxValue': question.get('maxValue')}
    return common


def validate_detail(question: dict[str, Any]) -> str | None:
    """Reject type leaks and fields without a local source citation."""
    try:
        projected = detail_projection(question)
        QUESTION_DETAIL_ADAPTER.validate_python(projected)
        for collection in ('options', 'rows', 'columns'):
            for item in question.get(collection) or []:
                if not isinstance(item, dict) or not item.get('sourceIds'):
                    return f'{collection} items must have sourceIds'
    except ValidationError as error:
        return error.errors()[0]['msg']
    return None
