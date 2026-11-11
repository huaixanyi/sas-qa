from typing import List, Optional, Any, Literal
from pydantic import BaseModel, Field, model_validator

QuestionType = Literal[
    'single_choice', 
    'multiple_choice', 
    'text', 
    'number_input',
    'rating', 
    'ranking',
    'matrix', 
    'nps',
    'description'
]

SurveyMode = Literal['unknown', 'cati', 'cawi']
Audience = Literal['respondent', 'interviewer', 'system']
VisitOutcome = Literal['success', 'screenout', 'overquota', 'refusal', 'callback']


class ReviewIssue(BaseModel):
    code: str
    message: str
    questionId: Optional[str] = None
    sourceIds: List[str] = Field(default_factory=list)
    blocking: bool = True


class UnresolvedSemantic(BaseModel):
    """Source-backed semantics that the target platform cannot compile yet."""

    kind: Literal['loop', 'randomization', 'carry_forward', 'quota', 'matrix_branch', 'dynamic_binding']
    sourceQuestionCode: Optional[str] = None
    targetQuestionCode: Optional[str] = None
    rawText: str
    sourceIds: List[str] = Field(default_factory=list)


class QuestionMapItem(BaseModel):
    """Auditable first-pass question classification, anchored to DOCX source blocks."""

    code: str
    type: QuestionType
    captureKind: Literal['simple', 'numeric_with_coded_band'] = 'simple'
    boundaryStartSourceId: str
    boundaryEndSourceId: str
    typeEvidenceSourceIds: List[str] = Field(default_factory=list)
    boundaryEvidenceSourceIds: List[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    rationale: str


class SharedOptionLink(BaseModel):
    """Explicit table-header → column → option association for audit/export."""

    questionCode: str
    tableSourceId: str
    columnIndex: int = Field(ge=1)
    optionSourceIds: List[str] = Field(default_factory=list)


class QuestionDetailArtifact(BaseModel):
    """Source audit trail for one normalized question detail record."""

    code: str
    type: QuestionType
    sourceIds: List[str] = Field(default_factory=list)
    sharedOptionLinks: List[SharedOptionLink] = Field(default_factory=list)


class RuleMapArtifact(BaseModel):
    """Cross-question semantics before original codes are linked to internal IDs."""

    rules: List[dict[str, Any]] = Field(default_factory=list)
    textBindings: List[dict[str, Any]] = Field(default_factory=list)
    optionVisibilityRules: List[dict[str, Any]] = Field(default_factory=list)
    unresolvedSemantics: List[UnresolvedSemantic] = Field(default_factory=list)


class PipelineMetric(BaseModel):
    """One observable LLM or repair phase stored with the generated survey."""

    stage: str
    status: Literal['succeeded', 'failed', 'skipped']
    calls: int = 0
    durationMs: int = 0
    inputTokens: Optional[int] = None
    outputTokens: Optional[int] = None
    totalTokens: Optional[int] = None
    retryReason: Optional[str] = None
    failureReason: Optional[str] = None
    model: Optional[str] = None


class RepairAttempt(BaseModel):
    """Evidence for an automatic repair; no manual review is required."""

    stage: Literal['local_structure_repair', 'semantic_audit', 'semantic_repair', 'semantic_verify']
    status: Literal['succeeded', 'failed', 'no_change', 'skipped']
    attempt: int = 1
    affectedQuestionCodes: List[str] = Field(default_factory=list)
    issueCodes: List[str] = Field(default_factory=list)
    sourceIds: List[str] = Field(default_factory=list)
    beforeHash: Optional[str] = None
    afterHash: Optional[str] = None
    failureReason: Optional[str] = None
    regressionDiff: List[str] = Field(default_factory=list)
    rawPatch: Optional[dict[str, Any]] = None


class ExtractionArtifacts(BaseModel):
    questionMap: List[QuestionMapItem] = Field(default_factory=list)
    questionDetails: List[QuestionDetailArtifact] = Field(default_factory=list)
    ruleMap: RuleMapArtifact = Field(default_factory=RuleMapArtifact)
    pipelineMetrics: List[PipelineMetric] = Field(default_factory=list)
    repairAttempts: List[RepairAttempt] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)


class ContentBlock(BaseModel):
    id: str
    kind: Literal['introduction', 'closing', 'section', 'admin', 'unclassified']
    text: str
    sourceIds: List[str] = Field(default_factory=list)
    audience: Audience = 'respondent'
    orderIndex: Optional[int] = None

class QuestionOption(BaseModel):
    id: str
    code: str
    sourceCode: Optional[str] = None
    label: str
    hasInput: Optional[bool] = False
    isExclusive: Optional[bool] = False
    quota: Optional[int] = None
    isTerminate: Optional[bool] = False
    jumpTo: Optional[str] = None
    instruction: Optional[str] = None
    outcome: Optional[VisitOutcome] = None
    sourceIds: List[str] = Field(default_factory=list)
    visibleWhen: Optional['ConditionExpression'] = None

class SourceCell(BaseModel):
    row: int
    column: int
    location: str
    text: str


class SourceBlock(BaseModel):
    id: str
    kind: str
    text: str
    location: str
    story: Literal['body', 'header', 'footer'] = 'body'
    orderIndex: int
    cells: List[SourceCell] = Field(default_factory=list)
    structure: dict[str, Any] = Field(default_factory=dict)


class ConditionExpression(BaseModel):
    op: Literal['all', 'any', 'not', 'eq', 'ne', 'in', 'not_in', 'gt', 'gte', 'lt', 'lte', 'answered', 'not_answered']
    questionId: Optional[str] = None
    value: str | float | List[str] | None = None
    children: List['ConditionExpression'] = Field(default_factory=list)

    @model_validator(mode='after')
    def validate_shape(self):
        if self.op in ('all', 'any', 'not'):
            if not self.children or (self.op == 'not' and len(self.children) != 1):
                raise ValueError('条件组不能为空，not 必须包含一个子条件')
            if self.questionId is not None or self.value is not None:
                raise ValueError('条件组不能同时包含题号或比较值')
        else:
            if not self.questionId or self.children:
                raise ValueError('条件必须引用题目，叶条件不能包含子条件')
            if self.op not in ('answered', 'not_answered') and self.value is None:
                raise ValueError('比较条件缺少值')
        return self


class LogicRule(BaseModel):
    targetQuestionId: str
    condition: Literal['equals', 'includes', 'not_equals'] = 'equals'
    conditionValue: Any = None
    action: Literal['show', 'hide', 'jump_to', 'terminate']
    outcome: Optional[VisitOutcome] = None
    rawText: Optional[str] = None
    sourceIds: List[str] = Field(default_factory=list)
    when: Optional[ConditionExpression] = None

class TextBinding(BaseModel):
    placeholder: str
    sourceQuestionId: str
    valueType: Literal['answer', 'option_label', 'option_input', 'row_answer'] = 'answer'
    optionCode: Optional[str] = None
    rowCode: Optional[str] = None
    sourceIds: List[str] = Field(default_factory=list)


class Question(BaseModel):
    id: str
    code: Optional[str] = None
    number: int
    type: QuestionType
    matrixType: Literal['single', 'multiple', 'text'] = 'single'
    title: str
    description: Optional[str] = None
    isRequired: bool = False
    options: Optional[List[QuestionOption]] = []
    rows: Optional[List[QuestionOption]] = None
    columns: Optional[List[QuestionOption]] = None
    minSelect: Optional[int] = None
    maxSelect: Optional[int] = None
    maxScore: Optional[int] = None
    minValue: Optional[float] = None
    maxValue: Optional[float] = None
    mutexPairs: Optional[List[List[str]]] = None
    logicRules: Optional[List[LogicRule]] = []
    textBindings: List[TextBinding] = Field(default_factory=list)
    role: Literal['research', 'screening', 'contact', 'callback'] = 'research'
    audience: Audience = 'respondent'
    interviewerInstruction: Optional[str] = None
    sourceIds: List[str] = Field(default_factory=list)
    rawText: Optional[str] = None
    isHidden: bool = False
    isSilentRecord: bool = False
    minScore: Optional[int] = None
    requiredSource: Literal['explicit', 'default', 'unspecified'] = 'unspecified'

class QuestionnaireMetadata(BaseModel):
    originalFileName: str
    fileSize: str
    parsingDuration: str = "3.5 秒"
    accuracyScore: Optional[float] = None
    wordCount: int = 1200
    parserMode: Literal['llm', 'heuristics', 'fallback', 'legacy'] = 'legacy'
    fallbackReason: Optional[str] = None

    @model_validator(mode='after')
    def clear_unmeasured_legacy_accuracy(self):
        if self.parserMode == 'legacy':
            self.accuracyScore = None
        return self

class QuestionnaireData(BaseModel):
    id: str
    title: str
    subtitle: Optional[str] = None
    description: Optional[str] = None
    createdAt: str
    updatedAt: str
    totalQuestions: int
    questions: List[Question]
    metadata: Optional[QuestionnaireMetadata] = None
    surveyMode: SurveyMode = 'unknown'
    welcomeText: Optional[str] = None
    endText: Optional[str] = None
    contentBlocks: List[ContentBlock] = Field(default_factory=list)
    issues: List[ReviewIssue] = Field(default_factory=list)
    unresolvedSemantics: List[UnresolvedSemantic] = Field(default_factory=list)
    extractionArtifacts: ExtractionArtifacts = Field(default_factory=ExtractionArtifacts)
    qualityScore: dict[str, int | float] = Field(default_factory=dict)
    reviewStatus: Literal['unreviewed', 'reviewed'] = 'unreviewed'
    sourceBlocks: List[SourceBlock] = Field(default_factory=list)
