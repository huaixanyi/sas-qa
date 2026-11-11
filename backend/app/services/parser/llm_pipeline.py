"""
大语言模型结构化提取流水线 (LLM Pipeline)
功能?
1. 集成 OpenAI 兼容接口 (?DeepSeek, OpenAI, Qwen ??
2. 全文单次提取，不按长度自动分块?
3. 提示词强化：
   - 输入规范?Markdown 表格?OpenXML 拓扑时序?
   - 注入前序题目骨架 (Prefix Skeleton)，辅助跨块引用并在合并后检查?
   - 严格约束输出 JSON 格式?
4. 健壮?JSON 清洗与容错修?(Markdown 围栏剥离、括号补??
5. 执行下游安全自愈：OptionRepairer ?LogicLinker?
"""

import json
import re
import datetime
import logging
import hashlib
import time
from contextvars import ContextVar
from typing import List, Dict, Any, Optional, Callable
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)
from backend.app.core.config import settings
from backend.app.schemas.questionnaire import (
    QuestionnaireData,
    Question,
    QuestionOption,
    QuestionnaireMetadata,
    QuestionType,
    QuestionMapItem,
    QuestionDetailArtifact,
    RuleMapArtifact,
    ExtractionArtifacts,
    RepairAttempt,
    PipelineMetric,
)
from .topology_extractor import TopologyResult
from .context_builder import build_chunk_context
from .semantic_chunker import SemanticChunker
from .option_repair import OptionRepairer
from .logic_linker import LogicLinker
from .dependency_graph import review_dependencies
from .question_detail_contract import QuestionDetailExtractionResult, question_detail_schema
from .rendered_question_deduper import merge_rendered_question_duplicates
from .rule_map_coverage import missing_rule_map_coverage
from .quality_repair import final_repair_candidates
from .privacy import redact_payload, redact_sensitive_text
from .llm_retry import retry_llm_call
from .block_roles import content_blocks_from_roles, non_question_source_ids

from .extraction_contract import (
    LLM_SYSTEM_PROMPT,
    LLM_TYPE_CLASSIFICATION_PROMPT,
    LLM_RULE_MAP_PROMPT,
    LLM_LOCAL_REPAIR_PROMPT,
    QuestionRepairResult,
    RuleMapResult,
    TypeClassificationResult,
    question_type_plan_schema,
    question_repair_schema,
    rule_map_schema,
    semantic_audit_schema,
    SemanticAuditResult,
    LLM_SEMANTIC_AUDIT_PROMPT,
)
from backend.app.services.survey_semantics import attach_source_coverage
from backend.app.services.answer_piping import literal_answer_bindings
from backend.app.schemas.questionnaire import ContentBlock, ReviewIssue, LogicRule

QUESTION_DETAIL_STRICT_SCHEMA = question_detail_schema()
TYPE_CLASSIFICATION_STRICT_SCHEMA = question_type_plan_schema()
RULE_MAP_STRICT_SCHEMA = rule_map_schema()
QUESTION_REPAIR_STRICT_SCHEMA = question_repair_schema()
SEMANTIC_AUDIT_STRICT_SCHEMA = semantic_audit_schema()
_PIPELINE_METRICS: ContextVar[Optional[List[PipelineMetric]]] = ContextVar('pipeline_metrics', default=None)


class LLMPipeline:
    """Structured LLM questionnaire extraction pipeline."""

    @staticmethod
    def _report_progress(
        callback: Optional[Callable[[Dict[str, Any]], None]],
        event: Dict[str, Any],
    ) -> None:
        if not callback:
            return
        try:
            callback(event)
        except Exception:
            logger.warning('Progress callback failed', exc_info=True)

    @staticmethod
    def _record_llm_metric(stage: str, started: float, response: Any, *, retry_reason: Optional[str] = None) -> None:
        metrics = _PIPELINE_METRICS.get()
        if metrics is None:
            return
        usage = getattr(response, 'usage', None)
        retries = int(getattr(response, '_sasqa_retry_count', 0) or 0)
        metrics.append(PipelineMetric(
            stage=stage, status='succeeded', calls=1 + retries,
            durationMs=round((time.perf_counter() - started) * 1000),
            inputTokens=getattr(usage, 'prompt_tokens', None),
            outputTokens=getattr(usage, 'completion_tokens', None),
            totalTokens=getattr(usage, 'total_tokens', None),
            retryReason=retry_reason or ('transient_llm_failure' if retries else None),
        ))

    @classmethod
    async def _create_completion(cls, client: AsyncOpenAI, **kwargs: Any) -> Any:
        """Create a completion with bounded retries and retain retry telemetry."""
        response, retries = await retry_llm_call(
            lambda: client.chat.completions.create(**kwargs),
        )
        try:
            setattr(response, '_sasqa_retry_count', retries)
        except Exception:
            # Some compatible clients expose immutable response objects.  The
            # call still succeeds; token metrics simply omit the retry count.
            pass
        return response

    @classmethod
    def _validate_question_map(
        cls,
        type_plan: Dict[str, Any],
        topology: TopologyResult,
        primary_source_ids: set[str],
    ) -> tuple[Dict[str, Any], List[QuestionMapItem], List[Dict[str, Any]]]:
        """Keep topology as the boundary authority and retain LLM evidence for review."""
        plan = TypeClassificationResult.model_validate(type_plan).model_dump()
        positions = {block.id: index for index, block in enumerate(topology.blocks)}
        primary = sorted((item for item in primary_source_ids if item in positions), key=positions.get)
        if not primary:
            return plan, [], []
        artifacts: List[QuestionMapItem] = []
        issues: List[Dict[str, Any]] = []
        excluded_sources = non_question_source_ids(plan.get('blockRoles') or [])
        accepted_questions: List[Dict[str, Any]] = []
        for item in plan.get('questions') or []:
            code = str(item.get('code') or '').strip().upper()
            if not code:
                continue
            source_ids = [source_id for source_id in item.get('sourceIds') or [] if source_id in positions]
            if source_ids and set(source_ids).issubset(excluded_sources):
                issues.append({
                    'code': 'NON_QUESTION_BLOCK_REJECTED', 'questionId': code,
                    'message': 'A source block classified as non-question was rejected from QuestionMap.',
                    'sourceIds': source_ids, 'blocking': False,
                })
                continue
            evidence = [source_id for source_id in item.get('typeEvidenceSourceIds') or [] if source_id in positions]
            candidates = sorted(set(source_ids or evidence) & primary_source_ids, key=positions.get)
            safe_start = candidates[0] if candidates else primary[0]
            safe_end = candidates[-1] if candidates else primary[-1]
            start = item.get('boundaryStartSourceId') or safe_start
            end = item.get('boundaryEndSourceId') or safe_end
            invalid = (start not in primary_source_ids or end not in primary_source_ids
                       or start not in positions or end not in positions or positions[start] > positions[end])
            if invalid:
                issues.append({
                    'code': 'INVALID_QUESTION_BOUNDARY', 'questionId': code,
                    'message': f'Question {code} has an invalid LLM boundary; DOCX topology was used.',
                    'sourceIds': list(dict.fromkeys([*(item.get('boundaryEvidenceSourceIds') or []), start, end])),
                    'blocking': True,
                })
                start, end = safe_start, safe_end
            item['boundaryStartSourceId'] = start
            item['boundaryEndSourceId'] = end
            item['typeEvidenceSourceIds'] = evidence or source_ids or [start]
            item['boundaryEvidenceSourceIds'] = [source_id for source_id in (
                item.get('boundaryEvidenceSourceIds') or [start, end]
            ) if source_id in positions] or [start, end]
            artifacts.append(QuestionMapItem(
                code=code, type=item['type'], captureKind=item['captureKind'],
                boundaryStartSourceId=start, boundaryEndSourceId=end,
                typeEvidenceSourceIds=item['typeEvidenceSourceIds'],
                boundaryEvidenceSourceIds=item['boundaryEvidenceSourceIds'],
                confidence=item['confidence'], rationale=item['rationale'] or 'No rationale supplied',
            ))
            accepted_questions.append(item)
        plan['questions'] = accepted_questions
        return plan, artifacts, issues

    @classmethod
    async def parse(
        cls,
        topology: TopologyResult,
        file_name: str,
        file_size_str: str = "未知大小",
        start_time: Optional[datetime.datetime] = None,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> QuestionnaireData:
        """Run the document-to-questionnaire extraction pipeline."""
        if not settings.OPENAI_API_KEY:
            raise ValueError('OPENAI_API_KEY is required for LLM extraction')

        if start_time is None:
            start_time = datetime.datetime.now()

        client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
        )

        raw_questions: List[Dict[str, Any]] = []
        survey_title = topology.inferred_title or file_name.replace(".docx", "").replace(".doc", "")
        survey_subtitle = ""
        survey_desc = ""
        extracted_parts = []
        unresolved_semantics = []
        question_map: List[QuestionMapItem] = []
        classification_issues: List[Dict[str, Any]] = []
        rule_map_rules: List[Dict[str, Any]] = []
        rule_map_bindings: List[Dict[str, Any]] = []
        rule_map_visibility: List[Dict[str, Any]] = []
        rule_map_unresolved: List[Dict[str, Any]] = []
        global_rule_issues: List[Dict[str, Any]] = []
        pipeline_metrics: List[PipelineMetric] = []
        telemetry_token = _PIPELINE_METRICS.set(pipeline_metrics)

        chunks = SemanticChunker.plan_chunks(topology)
        type_plans: List[Dict[str, Any]] = []
        chunk_contexts: List[str] = []
        try:
            # The compact classification pass makes type a verified input for
            # detail extraction instead of one of many competing output fields.
            for chunk in chunks:
                cls._report_progress(progress_callback, {
                    'step': 2,
                    'percent': 18 + int(27 * len(type_plans) / len(chunks)),
                    'message': 'Classifying question types',
                    'detailStage': 'type_classification',
                    'completedChunks': len(type_plans),
                    'totalChunks': len(chunks),
                    'currentChunk': chunk.index + 1,
                    'retryCount': 0,
                })
                context = build_chunk_context(topology, chunk.blocks)
                chunk_contexts.append(context)
                classified = await cls._classify_chunk(
                    client=client,
                    prompt_content=context,
                    file_name=file_name,
                    chunk_index=chunk.index,
                    total_chunks=len(chunks),
                )
                type_plan, mapped_questions, map_issues = cls._validate_question_map(
                    classified, topology, {block.id for block in chunk.blocks},
                )
                type_plans.append(type_plan)
                question_map.extend(mapped_questions)
                classification_issues.extend(map_issues)
                cls._report_progress(progress_callback, {
                    'step': 2,
                    'percent': 18 + int(27 * len(type_plans) / len(chunks)),
                    'message': 'Question type classification complete',
                    'detailStage': 'type_classification',
                    'completedChunks': len(type_plans),
                    'totalChunks': len(chunks),
                    'currentChunk': chunk.index + 1,
                    'retryCount': 0,
                })

            for completed, (chunk, context, type_plan) in enumerate(zip(chunks, chunk_contexts, type_plans)):
                cls._report_progress(progress_callback, {
                    'step': 2,
                    'percent': 46 + int(29 * completed / len(chunks)),
                    'message': f'Extracting question details: {chunk.index + 1}/{len(chunks)}',
                    'detailStage': 'content_extraction',
                    'completedChunks': completed,
                    'totalChunks': len(chunks),
                    'currentChunk': chunk.index + 1,
                    'retryCount': 0,
                })
                part = await cls._extract_chunk(
                    client=client,
                    prompt_content=context,
                    type_plan=type_plan,
                    file_name=file_name,
                    chunk_index=chunk.index,
                    total_chunks=len(chunks),
                )
                cls._strip_detail_cross_question_semantics(part)
                cls._apply_block_roles_to_detail(part, type_plan, topology)
                cls._apply_type_plan(part, type_plan)
                cls._validate_typed_details(part)
                raw_questions.extend(part.get("questions", []))
                survey_title = part.get("title") or survey_title
                survey_subtitle = part.get("subtitle") or survey_subtitle
                survey_desc = part.get("description") or survey_desc
                extracted_parts.append(part)
                cls._report_progress(progress_callback, {
                    'step': 2,
                    'percent': 46 + int(29 * (completed + 1) / len(chunks)),
                    'message': f'Question details extracted: {completed + 1}/{len(chunks)}',
                    'detailStage': 'content_extraction',
                    'completedChunks': completed + 1,
                    'totalChunks': len(chunks),
                    'currentChunk': chunk.index + 1,
                    'retryCount': 0,
                })

            for completed, (chunk, context, type_plan, part) in enumerate(zip(chunks, chunk_contexts, type_plans, extracted_parts)):
                cls._report_progress(progress_callback, {
                    'step': 3,
                    'percent': 76 + int(12 * completed / len(chunks)),
                    'message': f'Extracting cross-question rules: {chunk.index + 1}/{len(chunks)}',
                    'detailStage': 'rule_extraction',
                    'completedChunks': completed,
                    'totalChunks': len(chunks),
                    'currentChunk': chunk.index + 1,
                    'retryCount': 0,
                })
                rule_map = await cls._extract_rule_map_chunk(
                    client=client,
                    prompt_content=context,
                    type_plan=type_plan,
                    detail_part=part,
                    file_name=file_name,
                    chunk_index=chunk.index,
                    total_chunks=len(chunks),
                )
                validated_rule_map = RuleMapResult.model_validate(rule_map)
                coverage = missing_rule_map_coverage(chunk.blocks, validated_rule_map.model_dump())
                if coverage:
                    cls._report_progress(progress_callback, {
                        'step': 3,
                        'percent': 82,
                        'message': 'Extracting missing logic rules',
                        'detailStage': 'rule_coverage_repair',
                        'completedChunks': completed,
                        'totalChunks': len(chunks),
                        'currentChunk': chunk.index + 1,
                        'retryCount': 1,
                    })
                    retried = await cls._extract_rule_map_chunk(
                        client=client,
                        prompt_content=context,
                        type_plan=type_plan,
                        detail_part=part,
                        file_name=file_name,
                        chunk_index=chunk.index,
                        total_chunks=len(chunks),
                        coverage_requirements=coverage,
                    )
                    repaired_rule_map = RuleMapResult.model_validate(retried)
                    merged_rule_map = {
                        'rules': [*validated_rule_map.rules, *repaired_rule_map.rules],
                        'textBindings': [*validated_rule_map.textBindings, *repaired_rule_map.textBindings],
                        'optionVisibilityRules': [*validated_rule_map.optionVisibilityRules, *repaired_rule_map.optionVisibilityRules],
                        'unresolvedSemantics': [*validated_rule_map.unresolvedSemantics, *repaired_rule_map.unresolvedSemantics],
                    }
                    validated_rule_map = RuleMapResult.model_validate(merged_rule_map)
                    for requirement in missing_rule_map_coverage(chunk.blocks, validated_rule_map.model_dump()):
                        global_rule_issues.append({
                            'code': 'RULEMAP_COVERAGE_GAP', 'questionId': None,
                            'message': f'原文指令未被 RuleMap 覆盖：{requirement["kind"]}。{requirement["rawText"]}',
                            'sourceIds': requirement['sourceIds'], 'blocking': True,
                        })
                rule_map_rules.extend(item.model_dump() for item in validated_rule_map.rules)
                rule_map_bindings.extend(item.model_dump() for item in validated_rule_map.textBindings)
                rule_map_visibility.extend(item.model_dump() for item in validated_rule_map.optionVisibilityRules)
                rule_map_unresolved.extend(item.model_dump() for item in validated_rule_map.unresolvedSemantics)
                # A repair sees all three artefacts for this exact chunk.  It is
                # deliberately unable to rewrite type or RuleMap semantics.
                repair_candidates = cls._find_local_repair_candidates(part, type_plan)
                for candidate in repair_candidates:
                    cls._report_progress(progress_callback, {
                        'step': 3,
                        'percent': 82,
                        'message': f'Repairing source-backed question details: {candidate["code"]}',
                        'detailStage': 'local_repair',
                        'completedChunks': completed,
                        'totalChunks': len(chunks),
                        'currentChunk': chunk.index + 1,
                        'retryCount': 0,
                    })
                    repaired = await cls._repair_question_chunk(
                        client=client,
                        prompt_content=cls._repair_context_for_question(
                            context, candidate, type_plan, validated_rule_map.model_dump(),
                        ),
                        type_plan=type_plan,
                        detail_question=candidate['question'],
                        rule_map=validated_rule_map.model_dump(),
                        issue_codes=candidate['issueCodes'],
                        file_name=file_name,
                    )
                    cls._merge_local_repair(part, candidate['question'], repaired, type_plan)
                    cls._validate_typed_details(part)
                cls._report_progress(progress_callback, {
                    'step': 3,
                    'percent': 76 + int(12 * (completed + 1) / len(chunks)),
                    'message': f'Cross-question rules extracted: {completed + 1}/{len(chunks)}',
                    'detailStage': 'rule_extraction',
                    'completedChunks': completed + 1,
                    'totalChunks': len(chunks),
                    'currentChunk': chunk.index + 1,
                    'retryCount': 0,
                })
        finally:
            await client.close()

        # RuleMap may reference a question owned by a different semantic chunk.
        # Link only after every detail record is present in one global registry.
        cls._synthesize_literal_text_bindings(
            raw_questions, rule_map_bindings, topology=topology, question_map=question_map,
        )
        global_rule_detail = {'questions': raw_questions, 'issues': []}
        unresolved_semantics.extend(cls._apply_rule_map(global_rule_detail, {
            'rules': rule_map_rules,
            'textBindings': rule_map_bindings,
            'optionVisibilityRules': rule_map_visibility,
            'unresolvedSemantics': rule_map_unresolved,
        }))
        global_rule_issues.extend(global_rule_detail['issues'])

        cls._report_progress(progress_callback, {
            'step': 3, 'percent': 89, 'message': '正在合并分块结果与共享选项?..',
            'detailStage': 'global_merge', 'completedChunks': len(chunks),
            'totalChunks': len(chunks), 'currentChunk': len(chunks), 'retryCount': 0,
        })

        # 转换为标准的 Question 实例
        from .contact_repair import repair_contact_continuation
        repair_contact_continuation(raw_questions)
        raw_questions, rendered_duplicate_events = merge_rendered_question_duplicates(raw_questions, topology)
        questions: List[Question] = []
        for idx, q_data in enumerate(raw_questions, 1):
            q_code = q_data.get("code")
            if not q_code:
                # 尝试?title 中提取原始问卷题号兜?(?Q1, S1, P1, A3)
                m_code = re.match(r"^([A-Za-z]+\d+[A-Za-z0-9_\-]*)", str(q_data.get("title", "")).strip())
                if m_code:
                    q_code = m_code.group(1).rstrip(".").upper()
                else:
                    q_code = None
            else:
                q_code = str(q_code).strip().upper()

            q_type = q_data.get("type", "single_choice")
            if q_type not in [
                "single_choice",
                "multiple_choice",
                "text",
                "number_input",
                "rating",
                "ranking",
                "matrix",
                "nps",
                "description",
            ]:
                raise ValueError(f'无法识别的题型：{q_type}')

            options = []
            for opt_idx, opt_data in enumerate(q_data.get("options", []) or [], 1):
                opt_code = str(opt_data.get("code") or opt_idx)
                opt_label = str(opt_data.get("label") or "")
                is_term = bool(opt_data.get("isTerminate", False))
                jump_to = opt_data.get("jumpTo")
                options.append(
                    QuestionOption(
                        id=f"opt-{idx}-{opt_code}",
                        code=opt_code,
                        sourceCode=opt_data.get('sourceCode'),
                        label=opt_label,
                        hasInput=bool(opt_data.get("hasInput", False)),
                        isExclusive=bool(opt_data.get("isExclusive", False)),
                        quota=opt_data.get("quota"),
                        isTerminate=is_term,
                        jumpTo=jump_to,
                        instruction=opt_data.get('instruction'),
                        outcome=opt_data.get('outcome'),
                        sourceIds=opt_data.get('sourceIds') or [],
                        visibleWhen=opt_data.get('visibleWhen'),
                    )
                )

            rows = []
            for r_idx, r_data in enumerate(q_data.get("rows") or [], 1):
                r_code = str(r_data.get("code") or r_idx)
                rows.append(
                    QuestionOption(**{**r_data, 'id': f'row-{idx}-{r_code}', 'code': r_code})
                )

            columns = []
            for c_idx, c_data in enumerate(q_data.get("columns") or [], 1):
                c_code = str(c_data.get("code") or c_idx)
                columns.append(
                    QuestionOption(**{**c_data, 'id': f'col-{idx}-{c_code}', 'code': c_code})
                )

            mutex_pairs = []
            for pair in q_data.get("mutexPairs") or []:
                if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                    mutex_pairs.append([str(pair[0]), str(pair[1])])

            # 解析大模型直接语义输出的 logicRules
            logic_rules: List[LogicRule] = []
            for r_item in q_data.get("logicRules") or []:
                if isinstance(r_item, dict) and r_item.get("targetQuestionId"):
                    target_qid = str(r_item["targetQuestionId"]).strip()
                    cond = r_item.get("condition", "equals")
                    if cond not in ["equals", "includes", "not_equals"]:
                        raise ValueError(f'无法表达的条件：{cond}')
                    act = r_item.get("action", "jump_to")
                    if act not in ["show", "hide", "jump_to", "terminate"]:
                        raise ValueError(f'无法表达的动作：{act}')
                    c_val = r_item.get("conditionValue")
                    logic_rules.append(
                        LogicRule(
                            targetQuestionId=target_qid,
                            condition=cond,
                            conditionValue=c_val,
                            action=act,
                            outcome=r_item.get('outcome'),
                            rawText=r_item.get('rawText'),
                            sourceIds=r_item.get('sourceIds') or [],
                            when=r_item.get('when'),
                        )
                    )

            # 综合选项层级声明?isTerminate ?jumpTo，无缝集成到 logicRules (保障双重畅?
            for opt in options:
                if opt.outcome:
                    if not any(r.outcome == opt.outcome and str(r.conditionValue) == opt.code for r in logic_rules):
                        logic_rules.append(LogicRule(targetQuestionId=opt.outcome.upper(), condition='equals',
                            conditionValue=opt.code, action='terminate', outcome=opt.outcome, sourceIds=opt.sourceIds))
                elif opt.isTerminate:
                    if not any(r.targetQuestionId.upper() in ("TERMINATE", "END") and str(r.conditionValue) == str(opt.code) for r in logic_rules):
                        logic_rules.append(
                            LogicRule(
                                targetQuestionId="TERMINATE",
                                condition="equals",
                                conditionValue=opt.code,
                                action="jump_to",
                            )
                        )
                elif opt.jumpTo:
                    dest = str(opt.jumpTo).strip()
                    if not any(r.targetQuestionId == dest and str(r.conditionValue) == str(opt.code) for r in logic_rules):
                        logic_rules.append(
                            LogicRule(
                                targetQuestionId=dest,
                                condition="equals",
                                conditionValue=opt.code,
                                action="jump_to",
                            )
                        )

            questions.append(
                Question(
                    id=f"q-{idx}",
                    code=q_code,
                    number=idx,
                    type=q_type,
                    matrixType=q_data.get('matrixType') or 'single',
                    title=str(q_data.get("title", f"Question {idx}")),
                    description=q_data.get("description"),
                    isRequired=bool(q_data.get("isRequired", False)),
                    requiredSource=q_data.get('requiredSource') or 'unspecified',
                    role=q_data.get('role') or 'research',
                    audience=q_data.get('audience') or 'respondent',
                    interviewerInstruction=q_data.get('interviewerInstruction'),
                    textBindings=q_data.get('textBindings') or [],
                    sourceIds=q_data.get('sourceIds') or [],
                    rawText=q_data.get('rawText'),
                    isHidden=bool(q_data.get('isHidden', False)),
                    isSilentRecord=bool(q_data.get('isSilentRecord', False)),
                    minScore=q_data.get('minScore'),
                    options=options,
                    rows=rows if rows else None,
                    columns=columns if columns else None,
                    minSelect=q_data.get("minSelect"),
                    maxSelect=q_data.get("maxSelect"),
                    maxScore=q_data.get("maxScore"),
                    minValue=float(q_data["minValue"]) if q_data.get("minValue") is not None else None,
                    maxValue=float(q_data["maxValue"]) if q_data.get("maxValue") is not None else None,
                    mutexPairs=mutex_pairs if mutex_pairs else None,
                    logicRules=logic_rules,
                )
            )

        # Remap unique model IDs; cross-chunk code references are resolved next.
        original_ids = [str(q.get('id') or '') for q in raw_questions]
        id_map = {old: questions[i].id for i, old in enumerate(original_ids) if old and original_ids.count(old) == 1}
        source_codes = {q.code for q in questions if q.code}
        for question in questions:
            from backend.app.services.survey_conditions import leaves
            for option in (question.options or []) + (question.rows or []) + (question.columns or []):
                if option.visibleWhen:
                    for leaf in leaves(option.visibleWhen):
                        reference = leaf.questionId
                        candidates = [i for i, raw in enumerate(raw_questions)
                                      if str(raw.get('id') or '') == reference
                                      or (questions[i].code and questions[i].code == reference.upper())]
                        if len(candidates) == 1:
                            leaf.questionId = questions[candidates[0]].id
                        else:
                            unresolved = f'unresolved:{reference}'
                            while unresolved in ({q.id for q in questions} | source_codes):
                                unresolved = 'unresolved:' + unresolved
                            leaf.questionId = unresolved
            for binding in question.textBindings:
                reference = binding.sourceQuestionId
                candidates = [i for i, raw in enumerate(raw_questions)
                              if str(raw.get('id') or '') == reference
                              or (questions[i].code and questions[i].code == reference.upper())]
                if len(candidates) == 1:
                    binding.sourceQuestionId = questions[candidates[0]].id
                else:
                    # Preserve the failed original reference without letting a
                    # regenerated q-N ID accidentally turn it into a valid one.
                    unresolved = f'unresolved:{reference}'
                    aliases = {q.id for q in questions} | source_codes
                    while unresolved in aliases:
                        unresolved = 'unresolved:' + unresolved
                    binding.sourceQuestionId = unresolved
            for rule in question.logicRules or []:
                if rule.targetQuestionId.upper() not in source_codes:
                    rule.targetQuestionId = id_map.get(rule.targetQuestionId, rule.targetQuestionId)
                if rule.when:
                    from backend.app.services.survey_conditions import leaves
                    for leaf in leaves(rule.when):
                        if leaf.questionId.upper() not in source_codes:
                            leaf.questionId = id_map.get(leaf.questionId, leaf.questionId)

        from .shared_options import resolve_shared_options
        issues = [ReviewIssue(**item) for item in classification_issues]
        issues.extend(ReviewIssue(**item) for part in extracted_parts for item in (part.get('issues') or []))
        issues.extend(ReviewIssue(**item) for item in global_rule_issues)
        issues.extend(ReviewIssue(
            code='RENDERED_QUESTION_DUPLICATE_MERGED',
            questionId=event['primaryId'],
            message=f"Question {event['code']} source blocks were merged.",
            sourceIds=event['sourceIds'],
            blocking=False,
        ) for event in rendered_duplicate_events)
        for item in issues:
            if item.questionId:
                item.questionId = id_map.get(item.questionId, item.questionId)
        shared_option_links = resolve_shared_options(questions, topology, issues)

        # A type plan is only useful when the saved question still conforms to
        # that type.  Do not silently render an empty choice question or hide
        # enumerated source values behind a numeric input.
        choice_types = {'single_choice', 'multiple_choice', 'rating', 'ranking', 'nps'}
        for question in questions:
            if question.type in choice_types and not question.options:
                if not any(issue.code == 'MISSING_OPTIONS' and issue.questionId == question.id
                           for issue in issues):
                    issues.append(ReviewIssue(
                        code='MISSING_OPTIONS',
                        questionId=question.id,
                        message='The question requires options, but none were extracted.',
                        sourceIds=question.sourceIds,
                        blocking=True,
                    ))
            if question.type == 'number_input' and question.options:
                issues.append(ReviewIssue(
                    code='TYPE_OPTIONS_CONFLICT',
                    questionId=question.id,
                    message='Numeric question has discrete choices and needs review.',
                    sourceIds=question.sourceIds,
                    blocking=True,
                ))

        # 选项冲突与填空自?
        questions, _ = OptionRepairer.repair_questions(questions)

        # 跨题与跨块逻辑链接
        questions = LogicLinker.link_question_logics(questions, infer_legacy=False)
        issues.extend(review_dependencies(questions, shared_option_links))
        cls._report_progress(progress_callback, {
            'step': 3, 'percent': 90, 'message': '正在链接跳转规则并校验题型约?..',
            'detailStage': 'logic_linking', 'completedChunks': len(chunks),
            'totalChunks': len(chunks), 'currentChunk': len(chunks), 'retryCount': 0,
        })

        duration_sec = round((datetime.datetime.now() - start_time).total_seconds(), 1)
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

        metadata = QuestionnaireMetadata(
            originalFileName=file_name,
            fileSize=file_size_str,
            parsingDuration=f"{duration_sec} seconds",
            accuracyScore=None,
            parserMode='llm',
            wordCount=topology.word_count,
        )

        modes = {part.get('surveyMode') for part in extracted_parts} - {None, '', 'unknown'}
        content_blocks_by_id: Dict[str, ContentBlock] = {}
        for part in extracted_parts:
            for block_data in part.get('contentBlocks') or []:
                block = ContentBlock(**block_data)
                # A source-backed role block can occur in adjacent semantic
                # chunks.  One canonical copy preserves document ordering.
                content_blocks_by_id.setdefault(block.id, block)
        content_blocks = sorted(
            content_blocks_by_id.values(),
            key=lambda block: block.orderIndex if block.orderIndex is not None else len(topology.blocks),
        )
        if len(modes) > 1:
            issues.append(ReviewIssue(code='MODE_AMBIGUOUS', message='Survey mode differs across document blocks.'))
        for item in issues:
            if item.questionId:
                item.questionId = id_map.get(item.questionId, item.questionId)
        detail_artifacts = [
            QuestionDetailArtifact(
                code=question.code, type=question.type, sourceIds=question.sourceIds,
                sharedOptionLinks=[link for link in shared_option_links if link['questionCode'] == question.code],
            )
            for question in questions if question.code
        ]
        result = QuestionnaireData(
            id="q-" + str(int(datetime.datetime.now().timestamp())),
            title=survey_title,
            subtitle=survey_subtitle or None,
            description=survey_desc or None,
            createdAt=now_str,
            updatedAt=now_str,
            totalQuestions=len(questions),
            questions=questions,
            metadata=metadata,
            surveyMode=next(iter(modes)) if len(modes) == 1 else 'unknown',
            welcomeText=next((p['welcomeText'] for p in extracted_parts if p.get('welcomeText')), None),
            endText=next((p['endText'] for p in reversed(extracted_parts) if p.get('endText')), None),
            contentBlocks=content_blocks,
            issues=issues,
            unresolvedSemantics=unresolved_semantics,
            extractionArtifacts=ExtractionArtifacts(
                questionMap=question_map,
                questionDetails=detail_artifacts,
                ruleMap=RuleMapArtifact(
                    rules=rule_map_rules,
                    textBindings=rule_map_bindings,
                    optionVisibilityRules=rule_map_visibility,
                    unresolvedSemantics=unresolved_semantics,
                ),
                pipelineMetrics=pipeline_metrics,
                provenance={
                    'extractModel': settings.DEFAULT_LLM_MODEL,
                    'auditModel': settings.AUDIT_LLM_MODEL or settings.DEFAULT_LLM_MODEL,
                    'promptHashes': {
                        'type': cls._stable_hash(LLM_TYPE_CLASSIFICATION_PROMPT),
                        'detail': cls._stable_hash(LLM_SYSTEM_PROMPT),
                        'ruleMap': cls._stable_hash(LLM_RULE_MAP_PROMPT),
                        'audit': cls._stable_hash(LLM_SEMANTIC_AUDIT_PROMPT),
                    },
                    'schemaVersion': 'questionnaire-v3', 'pipelineVersion': '2026-10-16',
                },
            ),
        )
        result = attach_source_coverage(result, topology)
        await cls._auto_repair_final_questionnaire(
            result, topology=topology, file_name=file_name, progress_callback=progress_callback,
        )
        await cls._semantic_audit_and_repair(
            result, topology=topology, file_name=file_name, progress_callback=progress_callback,
        )
        from .quality_score import calculate_quality_score
        result.qualityScore = calculate_quality_score(result)
        cls._report_progress(progress_callback, {
            'step': 4, 'percent': 99, 'message': '问卷结构、逻辑与语义审计已完成',
            'detailStage': 'logic_linking', 'completedChunks': len(chunks),
            'totalChunks': len(chunks), 'currentChunk': len(chunks), 'retryCount': 0,
        })
        # Exercise the same compiler used by the export endpoint. Unresolved
        # business semantics are intentionally allowed here, but an invalid
        # concrete SUR2 representation remains a source-linked blocking issue.
        try:
            from backend.app.services.sur2.sur2_exporter import questionnaire_data_to_sur2_dict
            questionnaire_data_to_sur2_dict(result, allow_unresolved=True)
        except Exception as error:
            result.issues.append(ReviewIssue(
                code='SUR2_COMPILATION_FAILED',
                message=f'本地修复?SUR2 编译校验失败：{error}',
                blocking=True,
            ))
        _PIPELINE_METRICS.reset(telemetry_token)
        return result

    @staticmethod
    def _stable_hash(value: Any) -> str:
        payload = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(payload.encode('utf-8')).hexdigest()[:16]

    @classmethod
    def _semantic_audit_context(cls, data: QuestionnaireData, topology: TopologyResult) -> str:
        """Build a bounded, source-first context for the independent audit pass."""
        from .program_blocks import extract_program_blocks
        blocks = [*topology.blocks, *getattr(topology, 'story_blocks', [])]
        referenced = {
            source_id for question in data.questions for source_id in question.sourceIds
        }
        for directive in extract_program_blocks(blocks):
            referenced.add(directive.source_id)
        source, used = [], 0
        for block in blocks:
            if block.id not in referenced:
                continue
            text = redact_sensitive_text(block.text)
            if source and used + len(text) > settings.AUDIT_MAX_CONTEXT_CHARS:
                continue
            source.append({'id': block.id, 'text': text, 'location': block.location})
            used += len(text)
        selected_ids = {item['id'] for item in source}
        # Questions without a selected source block are irrelevant to this audit
        # unit; retain question-less fallback only when the document is small.
        scoped_questions = [question.model_dump() for question in data.questions
                            if not selected_ids or selected_ids.intersection(question.sourceIds)]
        return json.dumps(redact_payload({
            'sourceBlocks': source,
            'questionMap': [item.model_dump() for item in data.extractionArtifacts.questionMap],
            'questionDetails': [item.model_dump() for item in data.extractionArtifacts.questionDetails],
            'ruleMap': data.extractionArtifacts.ruleMap.model_dump(),
            'finalQuestionnaire': {
                'surveyMode': data.surveyMode,
                'questions': scoped_questions,
            },
        }), ensure_ascii=False)

    @classmethod
    async def _semantic_audit_call(cls, client: AsyncOpenAI, context: str, file_name: str) -> tuple[Dict[str, Any], Any]:
        user_prompt = f'Document: {file_name}\nAudit input:\n{redact_sensitive_text(context)}'
        try:
            response = await cls._create_completion(client,
                model=settings.AUDIT_LLM_MODEL or settings.DEFAULT_LLM_MODEL,
                messages=[
                    {'role': 'system', 'content': LLM_SEMANTIC_AUDIT_PROMPT},
                    {'role': 'user', 'content': user_prompt},
                ],
                response_format={'type': 'json_schema', 'json_schema': {
                    'name': 'questionnaire_semantic_audit', 'strict': True,
                    'schema': SEMANTIC_AUDIT_STRICT_SCHEMA,
                }},
                temperature=0,
            )
        except Exception as error:
            if getattr(error, 'status_code', None) not in (400, 422):
                raise
            response = await cls._create_completion(client,
                model=settings.AUDIT_LLM_MODEL or settings.DEFAULT_LLM_MODEL,
                messages=[
                    {'role': 'system', 'content': LLM_SEMANTIC_AUDIT_PROMPT + '\nJSON Schema:\n' + json.dumps(SEMANTIC_AUDIT_STRICT_SCHEMA, ensure_ascii=False)},
                    {'role': 'user', 'content': user_prompt},
                ],
                response_format={'type': 'json_object'}, temperature=0,
            )
        if not response.choices or response.choices[0].finish_reason != 'stop':
            raise ValueError('语义审计模型未完整结束，不能应用修复补丁')
        parsed = cls._clean_and_parse_json(response.choices[0].message.content or '{}')
        return SemanticAuditResult.model_validate(parsed, extra='forbid').model_dump(), response

    @classmethod
    def _replace_rule_map_owners(cls, data: QuestionnaireData, patch: Dict[str, Any]) -> bool:
        """Replace complete semantic records for owners and relink from the canonical RuleMap."""
        owners = {str(code).strip().upper() for code in patch.get('replaceQuestionCodes') or [] if str(code).strip()}
        if not owners:
            return False
        current = data.extractionArtifacts.ruleMap.model_dump()
        owner_key = {
            'rules': 'sourceQuestionCode', 'textBindings': 'ownerQuestionCode',
            'optionVisibilityRules': 'ownerQuestionCode', 'unresolvedSemantics': 'sourceQuestionCode',
        }
        merged: Dict[str, list] = {}
        for field, key in owner_key.items():
            previous = [item for item in current.get(field) or [] if str(item.get(key) or '').strip().upper() not in owners]
            incoming = list(patch.get(field) or [])
            invalid = [item for item in incoming if str(item.get(key) or '').strip().upper() not in owners]
            if invalid:
                raise ValueError(f'语义审计补丁包含未声明所属题?{field} 记录')
            merged[field] = [*previous, *incoming]
        validated = RuleMapResult.model_validate(merged)
        raw_questions = [question.model_dump() for question in data.questions]
        # RuleMap is the only source of cross-question semantics. Clearing all
        # executable fields before reapplying prevents a replaced owner from
        # retaining a stale action while keeping unaffected RuleMap entries.
        for question in raw_questions:
            question['logicRules'] = []
            question['textBindings'] = []
            for option in question.get('options') or []:
                option['visibleWhen'] = None
        detail = {'questions': raw_questions, 'issues': []}
        unresolved = cls._apply_rule_map(detail, validated.model_dump())
        rebuilt = [Question.model_validate(item) for item in raw_questions]
        rebuilt, _ = OptionRepairer.repair_questions(rebuilt)
        data.questions = LogicLinker.link_question_logics(rebuilt, infer_legacy=False)
        data.unresolvedSemantics = list(validated.unresolvedSemantics)
        data.extractionArtifacts.ruleMap = RuleMapArtifact(
            rules=[item.model_dump() for item in validated.rules],
            textBindings=[item.model_dump() for item in validated.textBindings],
            optionVisibilityRules=[item.model_dump() for item in validated.optionVisibilityRules],
            unresolvedSemantics=data.unresolvedSemantics,
        )
        data.issues.extend(ReviewIssue(**item) for item in detail['issues'])
        return True

    @classmethod
    async def _semantic_audit_and_repair(
        cls,
        data: QuestionnaireData,
        *,
        topology: TopologyResult,
        file_name: str,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]],
    ) -> None:
        """One audit/repair/verify cycle. Audit failure never discards a survey."""
        if not settings.OPENAI_API_KEY:
            return
        before = cls._stable_hash(data.model_dump())
        from backend.app.services.survey_regression import critical_path_snapshot, compare_critical_paths
        before_paths = critical_path_snapshot(data)
        started = time.perf_counter()
        cls._report_progress(progress_callback, {
            'step': 4, 'percent': 94, 'message': 'AI 正在根据原文审计最终问卷语?..',
            'detailStage': 'semantic_audit', 'retryCount': 0,
        })
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY, base_url=settings.OPENAI_BASE_URL)
        try:
            audit_raw, response = await cls._semantic_audit_call(client, cls._semantic_audit_context(data, topology), file_name)
            audit = SemanticAuditResult.model_validate(audit_raw)
            usage = getattr(response, 'usage', None)
            metric = PipelineMetric(
                stage='semantic_audit', status='succeeded', calls=1,
                durationMs=round((time.perf_counter() - started) * 1000),
                inputTokens=getattr(usage, 'prompt_tokens', None), outputTokens=getattr(usage, 'completion_tokens', None),
                totalTokens=getattr(usage, 'total_tokens', None),
                model=settings.AUDIT_LLM_MODEL or settings.DEFAULT_LLM_MODEL,
            )
            data.extractionArtifacts.pipelineMetrics.append(metric)
            if audit.verdict == 'confirmed':
                data.extractionArtifacts.repairAttempts.append(RepairAttempt(
                    stage='semantic_audit', status='no_change', beforeHash=before, afterHash=before,
                ))
                return
            from .audit_patch_validator import validate_audit_patch, validate_staged_questionnaire
            patch_validation = validate_audit_patch(data, topology, audit)
            if not patch_validation.valid:
                data.issues.append(ReviewIssue(
                    code='AUDIT_PATCH_REJECTED',
                    message='Audit patch lacks verifiable source evidence: ' + '; '.join(patch_validation.errors),
                    blocking=True,
                ))
                data.extractionArtifacts.repairAttempts.append(RepairAttempt(
                    stage='semantic_repair', status='failed', attempt=1,
                    issueCodes=[item.code for item in audit.findings], beforeHash=before, afterHash=before,
                    failureReason=';'.join(patch_validation.errors),
                    rawPatch=redact_payload({'questionRepairs': [item.model_dump() for item in audit.questionRepairs],
                                               'ruleMapPatch': audit.ruleMapPatch.model_dump()}),
                ))
                return
            # Automatic repair is transactional: mutate a deep copy, then
            # commit it only after deterministic flow/dependency/SUR2 checks.
            staged = data.model_copy(deep=True)
            findings = [ReviewIssue(code=item.code, message=item.message, questionId=item.questionCode,
                                    sourceIds=item.sourceIds, blocking=item.blocking) for item in audit.findings]
            staged.issues.extend(findings)
            changed = False
            for repair in audit.questionRepairs:
                question = next((item for item in staged.questions if item.code and item.code.upper() == repair.code.upper()), None)
                if question is None:
                    continue
                for field in ('options', 'rows', 'columns'):
                    value = getattr(repair, field)
                    if value:
                        setattr(question, field, value)
                        changed = True
                for field in ('title', 'description', 'interviewerInstruction', 'matrixType', 'minSelect',
                              'maxSelect', 'minScore', 'maxScore', 'minValue', 'maxValue'):
                    value = getattr(repair, field)
                    if value is not None and value != getattr(question, field):
                        setattr(question, field, value)
                        changed = True
                question.sourceIds = list(dict.fromkeys([*question.sourceIds, *repair.sourceIds]))
                staged.issues.extend(repair.issues)
            changed = cls._replace_rule_map_owners(staged, audit.ruleMapPatch.model_dump()) or changed
            after = cls._stable_hash(staged.model_dump())
            status = 'succeeded' if changed else 'no_change'
            affected = [*audit.ruleMapPatch.replaceQuestionCodes, *(repair.code for repair in audit.questionRepairs)]
            repair_attempt = RepairAttempt(
                stage='semantic_repair', status=status, attempt=1,
                affectedQuestionCodes=list(dict.fromkeys(affected)),
                issueCodes=[item.code for item in audit.findings],
                sourceIds=sorted({sid for item in audit.findings for sid in item.sourceIds}),
                beforeHash=before, afterHash=after,
                rawPatch=redact_payload({
                    'questionRepairs': [item.model_dump() for item in audit.questionRepairs],
                    'ruleMapPatch': audit.ruleMapPatch.model_dump(),
                }),
            )
            if changed:
                regression = compare_critical_paths(before_paths, staged)
                repair_attempt.regressionDiff = regression.differences
                if regression.errors:
                    repair_attempt.failureReason = ';'.join(regression.errors)
            staged_validation = validate_staged_questionnaire(staged) if changed else None
            if (regression.errors if changed else []) or (staged_validation and not staged_validation.valid):
                reason = ';'.join([*(regression.errors if changed else []), *(staged_validation.errors if staged_validation else [])])
                data.issues.append(ReviewIssue(code='AUDIT_PATCH_ROLLED_BACK', message='自动修复未通过编译或运行校验：' + reason, blocking=True))
                repair_attempt.status = 'failed'
                repair_attempt.failureReason = reason
                data.extractionArtifacts.repairAttempts.append(repair_attempt)
                return
            staged.extractionArtifacts.repairAttempts.append(repair_attempt)
            if changed:
                cls._report_progress(progress_callback, {
                    'step': 4, 'percent': 97, 'message': 'AI 修复完成，正在复核关键跳转路?..',
                    'detailStage': 'semantic_verify', 'retryCount': 1,
                })
                verified_raw, verify_response = await cls._semantic_audit_call(client, cls._semantic_audit_context(staged, topology), file_name)
                verified = SemanticAuditResult.model_validate(verified_raw)
                verify_usage = getattr(verify_response, 'usage', None)
                staged.extractionArtifacts.pipelineMetrics.append(PipelineMetric(
                    stage='semantic_verify', status='succeeded', calls=1,
                    durationMs=0, inputTokens=getattr(verify_usage, 'prompt_tokens', None),
                    outputTokens=getattr(verify_usage, 'completion_tokens', None), totalTokens=getattr(verify_usage, 'total_tokens', None),
                ))
                staged.extractionArtifacts.repairAttempts.append(RepairAttempt(
                    stage='semantic_verify', status='no_change' if verified.verdict == 'confirmed' else 'failed',
                    attempt=2, affectedQuestionCodes=list(dict.fromkeys(affected)), beforeHash=after,
                    afterHash=after, failureReason=None if verified.verdict == 'confirmed' else '审计修复后仍发现语义问题',
                ))
                if verified.verdict != 'confirmed':
                    data.issues.append(ReviewIssue(code='AUDIT_PATCH_ROLLED_BACK',
                        message='Verification audit did not confirm the repair; patch was rolled back.', blocking=True))
                    data.extractionArtifacts.repairAttempts.extend(staged.extractionArtifacts.repairAttempts[-2:])
                    return
            if changed:
                data.__dict__.update(staged.__dict__)
            else:
                data.extractionArtifacts.repairAttempts.append(repair_attempt)
        except Exception as error:
            logger.warning('Final semantic audit failed; preserving generated questionnaire', exc_info=True)
            reason = str(error)[:500]
            data.extractionArtifacts.pipelineMetrics.append(PipelineMetric(
                stage='semantic_audit', status='failed', calls=1,
                durationMs=round((time.perf_counter() - started) * 1000), failureReason=reason,
            ))
            data.extractionArtifacts.repairAttempts.append(RepairAttempt(
                stage='semantic_audit', status='failed', beforeHash=before, afterHash=before,
                failureReason=reason,
            ))
        finally:
            await client.close()

    @classmethod
    async def _auto_repair_final_questionnaire(
        cls,
        data: QuestionnaireData,
        *,
        topology: TopologyResult,
        file_name: str,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]],
    ) -> int:
        """Run one bounded Function Calling repair pass after global validation.

        Only missing source-backed local structure is eligible.  This keeps the
        model from guessing survey flow, terminating paths, or platform syntax.
        Those remain governed by RuleMap and the deterministic compiler gate.
        """
        candidates = final_repair_candidates(data)
        if not candidates:
            return 0

        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY, base_url=settings.OPENAI_BASE_URL)
        repaired_count = 0
        rule_map = data.extractionArtifacts.ruleMap.model_dump()
        map_by_code = {
            item.code.strip().upper(): item
            for item in data.extractionArtifacts.questionMap if item.code and item.code.strip()
        }
        blocks = [*topology.blocks, *getattr(topology, 'story_blocks', [])]

        def retain_validation_issue(question: Question, candidate: Dict[str, Any]) -> None:
            for code in candidate['issueCodes']:
                if any(issue.code == code and issue.questionId == question.id for issue in data.issues):
                    continue
                data.issues.append(ReviewIssue(
                    code=code, questionId=question.id,
                    message=f'自动校验发现 {question.code} 仍需从原文修复：{code}',
                    sourceIds=list(candidate['sourceIds']), blocking=True,
                ))

        try:
            for index, candidate in enumerate(candidates, 1):
                question = next((item for item in data.questions if item.id == candidate['questionId']), None)
                if question is None or not question.code:
                    continue
                source_ids = set(candidate['sourceIds'])
                source_context = '\n\n'.join(
                    f'[{block.id}] {block.text}' for block in blocks if block.id in source_ids
                )
                if not source_context:
                    continue
                plan = map_by_code.get(question.code.strip().upper())
                if plan:
                    plan_question = plan.model_dump()
                    plan_question['sourceIds'] = list(dict.fromkeys([
                        *plan_question.get('sourceIds', []), *question.sourceIds,
                    ]))
                else:
                    plan_question = {
                        'code': question.code, 'type': question.type,
                        'captureKind': 'simple', 'sourceIds': list(question.sourceIds),
                    }
                cls._report_progress(progress_callback, {
                    'step': 3, 'percent': 92,
                    'message': f'AI is checking and repairing question {index}/{len(candidates)}: {question.code}',
                    'detailStage': 'final_quality_repair',
                    'completedChunks': index - 1, 'totalChunks': len(candidates),
                    'currentChunk': index, 'retryCount': 1,
                })
                try:
                    repair_started = time.perf_counter()
                    repaired = await cls._repair_question_chunk(
                        client=client,
                        prompt_content=source_context,
                        type_plan={'questions': [plan_question]},
                        detail_question=question.model_dump(),
                        rule_map=rule_map,
                        issue_codes=list(candidate['issueCodes']),
                        file_name=file_name,
                    )
                except Exception:
                    # Automatic repair is best-effort.  The deterministic issue
                    # is deliberately retained, so an unavailable LLM cannot
                    # turn a known defect into a failed parsing job.
                    logger.warning('Final questionnaire auto-repair failed for %s', question.code, exc_info=True)
                    data.extractionArtifacts.repairAttempts.append(RepairAttempt(
                        stage='local_structure_repair', status='failed', affectedQuestionCodes=[question.code],
                        issueCodes=list(candidate['issueCodes']), sourceIds=list(candidate['sourceIds']),
                        failureReason='模型调用或结构化输出失败',
                    ))
                    retain_validation_issue(question, candidate)
                    continue
                patch = QuestionRepairResult.model_validate(repaired)
                if patch.code.strip().upper() != question.code.strip().upper():
                    continue
                changed = False
                for field in ('options', 'rows', 'columns'):
                    value = getattr(patch, field)
                    if value:
                        setattr(question, field, value)
                        changed = True
                if patch.rawText:
                    question.rawText = patch.rawText
                question.sourceIds = list(dict.fromkeys([*question.sourceIds, *patch.sourceIds]))
                data.issues.extend(patch.issues)
                if changed:
                    repaired_count += 1
                    data.extractionArtifacts.pipelineMetrics.append(PipelineMetric(
                        stage='final_quality_repair', status='succeeded', calls=1,
                        durationMs=round((time.perf_counter() - repair_started) * 1000),
                    ))
                    data.extractionArtifacts.repairAttempts.append(RepairAttempt(
                        stage='local_structure_repair', status='succeeded', affectedQuestionCodes=[question.code],
                        issueCodes=list(candidate['issueCodes']), sourceIds=list(candidate['sourceIds']), rawPatch=redact_payload(patch.model_dump()),
                    ))
                    repaired_codes = set(candidate['issueCodes'])
                    data.issues = [issue for issue in data.issues if not (
                        issue.questionId == question.id and issue.code in repaired_codes
                    )]
                else:
                    data.extractionArtifacts.repairAttempts.append(RepairAttempt(
                        stage='local_structure_repair', status='no_change', affectedQuestionCodes=[question.code],
                        issueCodes=list(candidate['issueCodes']), sourceIds=list(candidate['sourceIds']),
                    ))
                    retain_validation_issue(question, candidate)
        finally:
            await client.close()

        if repaired_count:
            data.questions, _ = OptionRepairer.repair_questions(data.questions)
            data.questions = LogicLinker.link_question_logics(data.questions, infer_legacy=False)
        return repaired_count

    @classmethod
    def _apply_type_plan(cls, detail: Dict[str, Any], type_plan: Dict[str, Any]) -> None:
        """Make the classifier's type decision authoritative for detail extraction."""
        plans = TypeClassificationResult.model_validate(type_plan).questions
        by_code = {item.code.strip().upper(): item for item in plans if item.code and item.code.strip()}
        for question in detail.get('questions') or []:
            code = str(question.get('code') or '').strip().upper()
            planned = by_code.get(code)
            if not planned:
                continue
            reported_type = question.get('type')
            if reported_type and reported_type != planned.type:
                detail.setdefault('issues', []).append({
                    'code': 'TYPE_DETAIL_CONFLICT',
                    'questionId': question.get('id') or question.get('code'),
                    'message': f"Detail type {reported_type} differs from QuestionMap type {planned.type}.",
                    'sourceIds': list(dict.fromkeys([*(question.get('sourceIds') or []), *planned.sourceIds])),
                    'blocking': True,
                })
            question['type'] = planned.type
            if planned.captureKind == 'numeric_with_coded_band':
                detail.setdefault('issues', []).append({
                    'code': 'UNSUPPORTED_COMPOSITE_CAPTURE',
                    'questionId': question.get('id') or question.get('code'),
                    'message': 'Numeric and coded response requirements need review.',
                    'sourceIds': planned.sourceIds,
                    'blocking': True,
                })

    @classmethod
    def _strip_detail_cross_question_semantics(cls, detail: Dict[str, Any]) -> None:
        """QuestionDetail may describe one question only; RuleMap owns cross-question behavior."""
        for question in detail.get('questions') or []:
            question.pop('logicRules', None)
            question.pop('textBindings', None)
            for option in [*(question.get('options') or []), *(question.get('rows') or []), *(question.get('columns') or [])]:
                if not isinstance(option, dict):
                    continue
                option.pop('visibleWhen', None)
                option.pop('outcome', None)
                option.pop('jumpTo', None)
                option.pop('isTerminate', None)

    @classmethod
    def _apply_block_roles_to_detail(
        cls,
        detail: Dict[str, Any],
        type_plan: Dict[str, Any],
        topology: TopologyResult,
    ) -> None:
        """Keep confident non-question source blocks out of QuestionDetail.

        The classifier decides the semantic role.  This local guard does not
        inspect human language: it only rejects an LLM detail record when all
        of its cited source blocks were classified as non-question, then
        preserves those original blocks as ordered content.
        """
        plan = TypeClassificationResult.model_validate(type_plan).model_dump()
        excluded_sources = non_question_source_ids(plan.get('blockRoles') or [])
        accepted_questions: List[Dict[str, Any]] = []
        for question in detail.get('questions') or []:
            source_ids = list(question.get('sourceIds') or [])
            if source_ids and set(source_ids).issubset(excluded_sources):
                detail.setdefault('issues', []).append({
                    'code': 'NON_QUESTION_DETAIL_REJECTED',
                    'questionId': question.get('id') or question.get('code'),
                    'message': 'A detail record sourced only from non-question blocks was rejected.',
                    'sourceIds': source_ids,
                    'blocking': False,
                })
                continue
            accepted_questions.append(question)
        detail['questions'] = accepted_questions

        canonical_blocks = content_blocks_from_roles(topology, plan.get('blockRoles') or [])
        canonical_sources = {
            source_id for block in canonical_blocks for source_id in block.sourceIds
        }
        preserved_blocks = []
        for block in detail.get('contentBlocks') or []:
            source_ids = set(block.get('sourceIds') or [])
            if source_ids and source_ids & canonical_sources:
                continue
            preserved_blocks.append(block)
        detail['contentBlocks'] = [
            *preserved_blocks,
            *(block.model_dump() for block in canonical_blocks),
        ]

    @classmethod
    def _validate_typed_details(cls, detail: Dict[str, Any]) -> None:
        from .question_detail_contract import validate_detail
        for question in detail.get('questions') or []:
            message = validate_detail(question)
            if message:
                detail.setdefault('issues', []).append({
                    'code': 'TYPE_DETAIL_CONFLICT',
                    'questionId': question.get('id') or question.get('code'),
                    'message': f'题型详情字段不符?{question.get("type")} 约束：{message}',
                    'sourceIds': question.get('sourceIds') or [],
                    'blocking': True,
                })

    @classmethod
    def _find_local_repair_candidates(
        cls, detail: Dict[str, Any], type_plan: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Return only source-backed choice details that deterministic checks can name."""
        plans = TypeClassificationResult.model_validate(type_plan).questions
        plan_by_code = {item.code.strip().upper(): item for item in plans if item.code and item.code.strip()}
        choice_types = {'single_choice', 'multiple_choice', 'rating', 'ranking', 'nps'}
        result = []
        for question in detail.get('questions') or []:
            code = str(question.get('code') or '').strip().upper()
            plan = plan_by_code.get(code)
            if not plan or plan.type not in choice_types:
                continue
            identifiers = {code, str(question.get('id') or '').strip().upper()}
            issue_codes = {
                issue.get('code') for issue in detail.get('issues') or []
                if str(issue.get('questionId') or '').strip().upper() in identifiers
                and issue.get('code') in {'MISSING_OPTIONS', 'TYPE_OPTIONS_CONFLICT'}
            }
            has_options = bool(question.get('options'))
            if not issue_codes or ('MISSING_OPTIONS' not in issue_codes and has_options):
                continue
            source_ids = set(plan.sourceIds) | set(question.get('sourceIds') or [])
            if not source_ids:
                continue
            result.append({'code': code, 'question': question, 'issueCodes': sorted(issue_codes)})
        return result

    @classmethod
    def _repair_context_for_question(
        cls,
        chunk_context: str,
        candidate: Dict[str, Any],
        type_plan: Dict[str, Any],
        rule_map: Dict[str, Any],
    ) -> str:
        """Restrict a repair prompt to the candidate's cited original blocks."""
        code = str(candidate.get('code') or '').strip().upper()
        source_ids = set(candidate.get('question', {}).get('sourceIds') or [])
        for item in TypeClassificationResult.model_validate(type_plan).questions:
            if (item.code or '').strip().upper() == code:
                source_ids.update(item.sourceIds)
                source_ids.update(item.typeEvidenceSourceIds)
                source_ids.update(item.boundaryEvidenceSourceIds)
        mapped = RuleMapResult.model_validate(rule_map)
        for rule in mapped.rules:
            if code in {(rule.sourceQuestionCode or '').strip().upper(), (rule.targetQuestionCode or '').strip().upper()}:
                source_ids.update(rule.sourceIds)
        for binding in mapped.textBindings:
            if code in {binding.ownerQuestionCode.strip().upper(), binding.sourceQuestionCode.strip().upper()}:
                source_ids.update(binding.sourceIds)
        for visibility in mapped.optionVisibilityRules:
            if visibility.ownerQuestionCode.strip().upper() == code:
                source_ids.update(visibility.sourceIds)
        blocks = re.split(r'(?=^\[B\d+\])', chunk_context, flags=re.MULTILINE)
        retained = []
        for block in blocks:
            match = re.match(r'^\[(B\d+)\]', block)
            if match and match.group(1) in source_ids:
                retained.append(block)
        return '\n\n'.join(retained) or chunk_context

    @classmethod
    def _merge_local_repair(
        cls,
        detail: Dict[str, Any],
        question: Dict[str, Any],
        repaired_data: Dict[str, Any],
        type_plan: Dict[str, Any],
    ) -> None:
        repaired = QuestionRepairResult.model_validate(repaired_data)
        if repaired.code.strip().upper() != str(question.get('code') or '').strip().upper():
            raise ValueError('Local repair returned a different question code.')
        repaired_dump = repaired.model_dump()
        for field in ('options', 'rows', 'columns'):
            values = repaired_dump[field]
            if values:
                question[field] = values
        if repaired.rawText:
            question['rawText'] = repaired.rawText
        question['sourceIds'] = list(dict.fromkeys([
            *(question.get('sourceIds') or []), *repaired.sourceIds,
        ]))
        if question.get('options'):
            identifiers = {str(question.get('code') or '').strip().upper(), str(question.get('id') or '').strip().upper()}
            detail['issues'] = [
                issue for issue in detail.get('issues') or []
                if not (issue.get('code') == 'MISSING_OPTIONS'
                        and str(issue.get('questionId') or '').strip().upper() in identifiers)
            ]
        detail.setdefault('issues', []).extend(item.model_dump() for item in repaired.issues)
        cls._apply_type_plan(detail, type_plan)

    @classmethod
    async def _repair_question_chunk(
        cls,
        client: AsyncOpenAI,
        prompt_content: str,
        type_plan: Dict[str, Any],
        detail_question: Dict[str, Any],
        rule_map: Dict[str, Any],
        issue_codes: List[str],
        file_name: str,
    ) -> Dict[str, Any]:
        started = time.perf_counter()
        user_prompt = (
            f'Document: {file_name}\nConfirmed type plan:\n{json.dumps(type_plan, ensure_ascii=False)}'
            f'\nQuestion to repair:\n{json.dumps(detail_question, ensure_ascii=False)}'
            f'\nRuleMap for the same source-backed chunk (read-only):\n{json.dumps(rule_map, ensure_ascii=False)}'
            f'\nDeterministic failures: {json.dumps(issue_codes)}'
            f'\nSource context:\n{redact_sensitive_text(prompt_content)}'
        )
        try:
            response = await cls._create_completion(client,
                model=settings.DEFAULT_LLM_MODEL,
                messages=[{'role': 'system', 'content': LLM_LOCAL_REPAIR_PROMPT}, {'role': 'user', 'content': user_prompt}],
                response_format={'type': 'json_schema', 'json_schema': {
                    'name': 'questionnaire_local_repair', 'strict': True, 'schema': QUESTION_REPAIR_STRICT_SCHEMA,
                }}, temperature=0,
            )
        except Exception as error:
            if getattr(error, 'status_code', None) not in (400, 422):
                raise
            response = await cls._create_completion(client,
                model=settings.DEFAULT_LLM_MODEL,
                messages=[{'role': 'system', 'content': LLM_LOCAL_REPAIR_PROMPT + '\nJSON Schema:\n' + json.dumps(QUESTION_REPAIR_STRICT_SCHEMA, ensure_ascii=False)},
                          {'role': 'user', 'content': user_prompt}],
                response_format={'type': 'json_object'}, temperature=0,
            )
        if not response.choices or response.choices[0].finish_reason != 'stop':
            raise ValueError('Local repair model output was incomplete.')
        cls._record_llm_metric('local_structure_repair', started, response)
        parsed = cls._clean_and_parse_json(response.choices[0].message.content or '{}')
        return QuestionRepairResult.model_validate(parsed, extra='forbid').model_dump()

    @classmethod
    def _synthesize_literal_text_bindings(
        cls,
        questions: List[Dict[str, Any]],
        rule_map_bindings: List[Dict[str, Any]],
        *,
        topology: TopologyResult,
        question_map: List[QuestionMapItem],
    ) -> None:
        """Fill formal answer markers that the RuleMap model call omitted.

        ``（插入AS7题答案）`` states the source code and answer-value intent
        verbatim.  Recording this deterministic fallback in RuleMap retains one
        canonical cross-question binding path without asking the LLM to guess.
        """
        known = {
            (
                str(item.get('ownerQuestionCode') or '').strip().upper(),
                item.get('placeholder') or '',
            )
            for item in rule_map_bindings
        }
        for question in questions:
            owner_code = str(question.get('code') or '').strip().upper()
            if not owner_code:
                continue
            source_ids = list(question.get('sourceIds') or [])
            if not source_ids:
                mapped_question = next((item for item in question_map if item.code == owner_code), None)
                if mapped_question:
                    source_ids = [mapped_question.boundaryStartSourceId]
            if not source_ids:
                code_pattern = re.compile(
                    # A trailing full stop is normally the DOCX question-number
                    # delimiter (``AS5.``), not part of the code.  A dot followed
                    # by an identifier character still denotes a compound code.
                    rf'(?<![A-Za-z0-9_-]){re.escape(owner_code)}(?![A-Za-z0-9_-]|\.[A-Za-z0-9])', re.IGNORECASE,
                )
                source_ids = [block.id for block in topology.blocks if code_pattern.search(block.text)]
            for binding in literal_answer_bindings(question):
                key = (owner_code, binding['placeholder'])
                if key in known:
                    continue
                rule_map_bindings.append({
                    'ownerQuestionCode': owner_code,
                    'fieldPath': binding['fieldPath'],
                    'placeholder': binding['placeholder'],
                    'sourceQuestionCode': binding['sourceQuestionId'],
                    # Preserve the precise, deterministic marker semantics.
                    # Treating every marker as a generic answer silently turns
                    # "AS7 selected option 2" into the full AS7 response.
                    'valueType': binding['valueType'],
                    'optionCode': binding.get('optionCode'),
                    'rowCode': binding.get('rowCode'),
                    'rawText': binding['placeholder'],
                    'sourceIds': binding['sourceIds'] or source_ids,
                })
                known.add(key)

    @classmethod
    def _apply_rule_map(cls, detail: Dict[str, Any], rule_map: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Attach canonical rule semantics to their original source question."""
        mapped = RuleMapResult.model_validate(rule_map)
        questions = {str(item.get('code') or '').strip().upper(): item
                     for item in detail.get('questions') or [] if item.get('code')}
        for rule in mapped.rules:
            if not rule.sourceIds:
                detail.setdefault('issues', []).append({
                    'code': 'UNSOURCED_RULE', 'questionId': rule.sourceQuestionCode,
                    'message': rule.rawText, 'sourceIds': [], 'blocking': True,
                })
                continue
            owner = questions.get(rule.sourceQuestionCode.strip().upper())
            if not owner:
                detail.setdefault('issues', []).append({
                    'code': 'UNRESOLVED_RULE_SOURCE', 'questionId': rule.sourceQuestionCode,
                    'message': f'逻辑规则来源题未在当前结果中找到：{rule.sourceQuestionCode}',
                    'sourceIds': rule.sourceIds, 'blocking': True,
                })
                continue
            target = rule.targetQuestionCode or (rule.outcome or 'TERMINATE').upper()
            candidate = {
                'targetQuestionId': target, 'condition': 'equals', 'conditionValue': None,
                'action': rule.action, 'outcome': rule.outcome, 'rawText': rule.rawText,
                'sourceIds': rule.sourceIds, 'when': rule.when.model_dump() if rule.when else None,
            }
            if not any(existing.get('action') == candidate['action']
                       and existing.get('targetQuestionId') == candidate['targetQuestionId']
                       and existing.get('when') == candidate['when']
                       for existing in owner.setdefault('logicRules', [])):
                owner['logicRules'].append(candidate)
        for binding in mapped.textBindings:
            if not binding.sourceIds:
                detail.setdefault('issues', []).append({
                    'code': 'UNSOURCED_TEXT_BINDING', 'questionId': binding.ownerQuestionCode,
                    'message': binding.rawText, 'sourceIds': [], 'blocking': True,
                })
                continue
            owner = questions.get(binding.ownerQuestionCode.strip().upper())
            if not owner:
                detail.setdefault('issues', []).append({
                    'code': 'UNRESOLVED_RULE_SOURCE', 'questionId': binding.ownerQuestionCode,
                    'message': f'答案引用的所属题未找到：{binding.ownerQuestionCode}',
                    'sourceIds': binding.sourceIds, 'blocking': True,
                })
                continue
            candidate = {
                'placeholder': binding.placeholder, 'sourceQuestionId': binding.sourceQuestionCode,
                'valueType': binding.valueType, 'optionCode': binding.optionCode,
                'rowCode': binding.rowCode, 'sourceIds': binding.sourceIds,
            }
            if not any(existing.get('placeholder') == candidate['placeholder']
                       and existing.get('sourceQuestionId') == candidate['sourceQuestionId']
                       for existing in owner.setdefault('textBindings', [])):
                owner['textBindings'].append(candidate)
        for visibility in mapped.optionVisibilityRules:
            if not visibility.sourceIds:
                detail.setdefault('issues', []).append({
                    'code': 'UNSOURCED_OPTION_VISIBILITY', 'questionId': visibility.ownerQuestionCode,
                    'message': visibility.rawText, 'sourceIds': [], 'blocking': True,
                })
                continue
            owner = questions.get(visibility.ownerQuestionCode.strip().upper())
            option = next((item for item in (owner or {}).get('options') or []
                           if str(item.get('code') or '') == visibility.optionCode), None)
            if not option:
                detail.setdefault('issues', []).append({
                    'code': 'UNRESOLVED_OPTION_VISIBILITY', 'questionId': visibility.ownerQuestionCode,
                    'message': visibility.rawText, 'sourceIds': visibility.sourceIds, 'blocking': True,
                })
                continue
            option['visibleWhen'] = visibility.when.model_dump()
        codes = {
            'loop': 'UNSUPPORTED_LOOP', 'randomization': 'UNSUPPORTED_RANDOMIZATION',
            'carry_forward': 'UNSUPPORTED_CARRY_FORWARD', 'quota': 'UNSUPPORTED_QUOTA',
            'matrix_branch': 'UNSUPPORTED_MATRIX_SEMANTICS', 'dynamic_binding': 'UNSUPPORTED_TEXT_BINDING',
        }
        for semantic in mapped.unresolvedSemantics:
            detail.setdefault('issues', []).append({
                'code': codes[semantic.kind], 'questionId': semantic.sourceQuestionCode,
                'message': semantic.rawText, 'sourceIds': semantic.sourceIds, 'blocking': True,
            })
        return [semantic.model_dump() for semantic in mapped.unresolvedSemantics]

    @classmethod
    async def _extract_rule_map_chunk(
        cls,
        client: AsyncOpenAI,
        prompt_content: str,
        type_plan: Dict[str, Any],
        detail_part: Dict[str, Any],
        file_name: str,
        chunk_index: int = 0,
        total_chunks: int = 1,
        coverage_requirements: List[Dict[str, Any]] | None = None,
    ) -> Dict[str, Any]:
        started = time.perf_counter()
        user_prompt = f"文档名称: {file_name}\n"
        if total_chunks > 1:
            user_prompt += f"分块说明: ?{chunk_index + 1}/{total_chunks} 分块\n"
        user_prompt += ('\n题型计划：\n' + json.dumps(type_plan, ensure_ascii=False)
                        + '\n题目细节骨架：\n' + json.dumps(detail_part.get('questions') or [], ensure_ascii=False)
                        + f"\n原始来源数据：\n{redact_sensitive_text(prompt_content)}")
        if coverage_requirements:
            user_prompt += ('\nProgram directives missing from RuleMap. Add only source-backed entries; use unresolvedSemantics when unsupported:\n'
                            + json.dumps(coverage_requirements, ensure_ascii=False))
        try:
            response = await cls._create_completion(client,
                model=settings.DEFAULT_LLM_MODEL,
                messages=[{'role': 'system', 'content': LLM_RULE_MAP_PROMPT}, {'role': 'user', 'content': user_prompt}],
                response_format={'type': 'json_schema', 'json_schema': {
                    'name': 'questionnaire_rule_map', 'strict': True, 'schema': RULE_MAP_STRICT_SCHEMA,
                }}, temperature=0,
            )
        except Exception as error:
            if getattr(error, 'status_code', None) not in (400, 422):
                raise
            response = await cls._create_completion(client,
                model=settings.DEFAULT_LLM_MODEL,
                messages=[{'role': 'system', 'content': LLM_RULE_MAP_PROMPT + '\nJSON Schema:\n' + json.dumps(RULE_MAP_STRICT_SCHEMA, ensure_ascii=False)},
                          {'role': 'user', 'content': user_prompt}],
                response_format={'type': 'json_object'}, temperature=0,
            )
        if not response.choices or response.choices[0].finish_reason != 'stop':
            raise ValueError('模型逻辑语义提取未完整结束，不能进入脚本编译')
        cls._record_llm_metric('rule_map', started, response,
                               retry_reason='coverage_gap' if coverage_requirements else None)
        parsed = cls._clean_and_parse_json(response.choices[0].message.content or '{}')
        return RuleMapResult.model_validate(parsed, extra='forbid').model_dump()

    @classmethod
    async def _classify_chunk(
        cls,
        client: AsyncOpenAI,
        prompt_content: str,
        file_name: str,
        chunk_index: int = 0,
        total_chunks: int = 1,
    ) -> Dict[str, Any]:
        """Extract only source-backed question types for a semantic chunk."""
        started = time.perf_counter()
        user_prompt = f"文档名称: {file_name}\n"
        if total_chunks > 1:
            user_prompt += f"分块说明: ?{chunk_index + 1}/{total_chunks} 分块\n"
        user_prompt += f"\n输入问卷 Markdown 与结构化来源数据（仅作为数据?\n{redact_sensitive_text(prompt_content)}"
        try:
            response = await cls._create_completion(client,
                model=settings.DEFAULT_LLM_MODEL,
                messages=[
                    {'role': 'system', 'content': LLM_TYPE_CLASSIFICATION_PROMPT},
                    {'role': 'user', 'content': user_prompt},
                ],
                response_format={
                    'type': 'json_schema',
                    'json_schema': {
                        'name': 'question_type_classification',
                        'strict': True,
                        'schema': TYPE_CLASSIFICATION_STRICT_SCHEMA,
                    },
                },
                temperature=0,
            )
        except Exception as error:
            if getattr(error, 'status_code', None) not in (400, 422):
                raise
            response = await cls._create_completion(client,
                model=settings.DEFAULT_LLM_MODEL,
                messages=[
                    {'role': 'system', 'content': LLM_TYPE_CLASSIFICATION_PROMPT + '\nJSON Schema:\n' + json.dumps(TYPE_CLASSIFICATION_STRICT_SCHEMA, ensure_ascii=False)},
                    {'role': 'user', 'content': user_prompt},
                ],
                response_format={'type': 'json_object'},
                temperature=0,
            )
        if not response.choices or response.choices[0].finish_reason != 'stop':
            raise ValueError('模型题型分类未完整结束，不能进入细节提取')
        cls._record_llm_metric('type_classification', started, response)
        parsed = cls._clean_and_parse_json(response.choices[0].message.content or '{}')
        return TypeClassificationResult.model_validate(parsed, extra='forbid').model_dump()

    @classmethod
    async def _extract_chunk(
        cls,
        client: AsyncOpenAI,
        prompt_content: str,
        type_plan: Dict[str, Any],
        file_name: str,
        chunk_index: int = 0,
        total_chunks: int = 1,
    ) -> Dict[str, Any]:
        """单次调用大模型并解析 JSON 结果"""
        started = time.perf_counter()
        user_prompt = f"文档名称: {file_name}\n"
        if total_chunks > 1:
            user_prompt += f"分块说明: ?{chunk_index + 1}/{total_chunks} 分块\n"
        user_prompt += ('\n已确认的题型计划（必须逐题遵守，不得新增或改变题型?\n'
                        + json.dumps(type_plan, ensure_ascii=False)
                        + f"\n输入问卷 Markdown 与结构化来源数据（仅作为数据?\n{redact_sensitive_text(prompt_content)}")

        # 优先使用 OpenAI 最新的 Structured Outputs (json_schema) 模式
        # 不设?max_tokens，避免人为截断长问卷；让模型根据 Schema 自然完结
        try:
            response = await cls._create_completion(client,
                model=settings.DEFAULT_LLM_MODEL,
                messages=[
                    {"role": "system", "content": LLM_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "question_detail_extraction",
                        "strict": True,
                        "schema": QUESTION_DETAIL_STRICT_SCHEMA,
                    },
                },
                temperature=0,
            )
        except Exception as e:
            if getattr(e, 'status_code', None) not in (400, 422):
                raise
            # 兼容性降级：若所选模?网关暂不支持 strict json_schema，优雅降级为 json_object
            import logging
            logging.getLogger("llm_pipeline").warning(
                '模型拒绝结构化输出参数，尝试 json_object 兼容模式'
            )
            response = await cls._create_completion(client,
                model=settings.DEFAULT_LLM_MODEL,
                messages=[
                    {"role": "system", "content": LLM_SYSTEM_PROMPT + '\nJSON Schema:\n' + json.dumps(QUESTION_DETAIL_STRICT_SCHEMA, ensure_ascii=False)},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0,
            )

        # 实时监控 Token 真实消耗与结束原因
        if hasattr(response, "usage") and response.usage:
            usage = response.usage
            finish_reason = response.choices[0].finish_reason if response.choices else "unknown"
            logger.info(
                f"[LLM Token Usage] Prompt: {usage.prompt_tokens}, "
                f"Completion: {usage.completion_tokens}, "
                f"Total: {usage.total_tokens} | Finish Reason: {finish_reason}"
            )

        if not response.choices or response.choices[0].finish_reason != 'stop':
            raise ValueError('模型输出未完整结束，不能当作完整问卷保存')
        cls._record_llm_metric('question_detail', started, response)
        content = response.choices[0].message.content or "{}"
        parsed = cls._clean_and_parse_json(content)
        return QuestionDetailExtractionResult.model_validate(parsed, extra='forbid').model_dump()

    @classmethod
    def _clean_and_parse_json(cls, raw_text: str) -> Dict[str, Any]:
        """Remove Markdown fences and parse a model JSON response safely."""
        cleaned = raw_text.strip()
        # 剥离 ```json ... ```
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            # 容错：尝试截取最外层 { ... }
            first_brace = cleaned.find("{")
            last_brace = cleaned.rfind("}")
            if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
                sub_str = cleaned[first_brace : last_brace + 1]
                try:
                    return json.loads(sub_str)
                except json.JSONDecodeError:
                    pass
            raise ValueError('Model returned incomplete or invalid JSON.')

