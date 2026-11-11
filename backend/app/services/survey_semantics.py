"""Source-backed survey semantics and export checks shared by parsers and API.

Unsupported semantics are retained for editing; they must never disappear during
SUR2 compilation. This module does not infer target-platform status codes.
"""
import re
from typing import Any

from backend.app.schemas.questionnaire import ContentBlock, QuestionnaireData, ReviewIssue

TERMINAL_OUTCOMES = {
    'TERMINATE': 'screenout', 'END': 'screenout', 'SCREENOUT': 'screenout',
    'Q10003': 'screenout', '结束访问': 'screenout', '终止访问': 'screenout',
    'OVERQUOTA': 'overquota', 'Q10004': 'overquota',
    'SUCCESS': 'success', 'Q10002': 'success',
    'REFUSAL': 'refusal', 'CALLBACK': 'callback',
}


def terminal_outcome(target: str, explicit: str | None = None) -> str | None:
    return explicit or TERMINAL_OUTCOMES.get(str(target).upper())


def instruction_parts(text: str) -> tuple[str, str | None]:
    """Separate explicit interviewer parentheticals without rewriting wording."""
    instructions = []
    def take(match):
        value = match.group(0)
        if any(word in value for word in ('读出', '访员', '访问员', '不要提示', '记录原话')):
            instructions.append(value)
            return ''
        return value
    title = re.sub(r'[（(【][^）)】]+[）)】]', take, text)
    return title.strip(), ' '.join(instructions) or None


def attach_source_coverage(data: QuestionnaireData, topology: Any) -> QuestionnaireData:
    """Retain every unbound block. Coverage means traceability, not accuracy."""
    from backend.app.schemas.questionnaire import SourceBlock
    from backend.app.services.answer_piping import attach_text_bindings
    attach_text_bindings(data)
    all_blocks = list(topology.blocks) + list(getattr(topology, 'story_blocks', []))
    data.sourceBlocks = [SourceBlock(id=b.id, kind=b.kind, text=b.text, location=b.location,
        story=getattr(b, 'story', 'body'), orderIndex=b.order_index,
        cells=(b.raw_data or {}).get('cells',[]),
        structure={k: v for k, v in (b.raw_data or {}).items()
                   if k in ('rows', 'merges', 'paragraphs', 'numbering', 'styleId', 'morphology', 'containers')}) for b in all_blocks]
    data.issues.extend(ReviewIssue(**item) for item in topology.metadata.get('extraction_issues', []))
    known = {block.id for block in all_blocks}
    for b in getattr(topology, 'story_blocks', []):
        if not any(b.id in c.sourceIds for c in data.contentBlocks):
            data.contentBlocks.append(ContentBlock(id=f'story-{b.id}', kind='admin', text=b.text,
                sourceIds=[b.id], audience='system'))
    covered = set()
    for q in data.questions:
        refs = list(q.sourceIds)
        refs.extend(s for o in (q.options or []) + (q.rows or []) + (q.columns or []) for s in o.sourceIds)
        refs.extend(s for r in (q.logicRules or []) for s in r.sourceIds)
        refs.extend(s for b in q.textBindings for s in b.sourceIds)
        covered.update(refs)
        unknown = set(refs) - known
        if unknown:
            data.issues.append(ReviewIssue(code='INVALID_SOURCE', questionId=q.id,
                message='来源块不存在：' + ', '.join(sorted(unknown)), sourceIds=sorted(unknown)))
        if not q.sourceIds:
            data.issues.append(ReviewIssue(code='MISSING_SOURCE', questionId=q.id,
                message='该题缺少原文来源，请核对并补充来源块编号。'))
    for block in data.contentBlocks:
        covered.update(block.sourceIds)
        if set(block.sourceIds) - known:
            data.issues.append(ReviewIssue(code='INVALID_SOURCE', message=f'{block.id} 的来源块不存在。', sourceIds=block.sourceIds))
    for block in topology.blocks:
        if block.id not in covered:
            data.contentBlocks.append(ContentBlock(id=f'source-{block.id}', kind='unclassified',
                text=block.text, sourceIds=[block.id], audience='system'))
    return data


def inspect_questionnaire(data: QuestionnaireData) -> list[ReviewIssue]:
    from backend.app.services.survey_flow import flow_issues
    from backend.app.services.answer_piping import text_binding_issues
    issues = list(data.issues)
    unresolved_codes = {
        'loop': 'UNSUPPORTED_LOOP',
        'randomization': 'UNSUPPORTED_RANDOMIZATION',
        'carry_forward': 'UNSUPPORTED_CARRY_FORWARD',
        'quota': 'UNSUPPORTED_QUOTA',
        'matrix_branch': 'UNSUPPORTED_MATRIX_SEMANTICS',
        'dynamic_binding': 'UNSUPPORTED_TEXT_BINDING',
    }
    question_id_by_code = {
        question.code.strip().upper(): question.id
        for question in data.questions if question.code and question.code.strip()
    }
    for semantic in data.unresolvedSemantics:
        issues.append(ReviewIssue(
            code=unresolved_codes[semantic.kind],
            message=semantic.rawText,
            questionId=question_id_by_code.get((semantic.sourceQuestionCode or '').strip().upper(), semantic.sourceQuestionCode),
            sourceIds=semantic.sourceIds,
            blocking=True,
        ))
    issues.extend(text_binding_issues(data))
    flow_problems = flow_issues(data)
    issues.extend(flow_problems)
    def issue(code, message, q=None):
        issues.append(ReviewIssue(code=code, message=message, questionId=q.id if q else None,
                                  sourceIds=q.sourceIds if q else []))
    if not data.questions:
        issue('NO_QUESTIONS', '未识别到可执行题目；不能生成虚构题目代替原文。')
    if not data.metadata or data.metadata.parserMode == 'legacy':
        issue('LEGACY_REPARSE', '历史问卷缺少场景、来源和执行语义，请使用原 Word 重新解析；不能直接当作已验证问卷导出。')
    if data.metadata and data.metadata.parserMode in ('heuristics', 'fallback') and data.reviewStatus != 'reviewed':
        issue('REVIEW_REQUIRED', '规则解析结果尚未核对，请对照原文检查后确认。')
    if any(b.kind == 'unclassified' for b in data.contentBlocks):
        issue('UNCLASSIFIED_CONTENT', '仍有未归类原文，请在结构数据中明确归类，避免遗漏题目或规则。')
    for block in data.contentBlocks:
        mapped_text = data.welcomeText if block.kind == 'introduction' else data.endText if block.kind == 'closing' else None
        if block.kind in ('introduction', 'closing') and block.text.strip() and block.text.strip() not in (mapped_text or ''):
            issue('UNMAPPED_CONTENT', f'{block.id} 的开场／结束原文尚未映射到 welcomeText/endText。')
        if block.kind == 'section' and block.audience == 'respondent' and block.text.strip() not in ('卷首语：', '卷首语:', '卷首语'):
            if not any(block.text.strip() in (q.title + ' ' + (q.description or '')) for q in data.questions):
                issue('UNMAPPED_CONTENT', f'{block.id} 的章节说明尚未映射到说明节点或题目提示。')
    if data.surveyMode == 'cawi' and any(q.role in ('contact', 'callback') for q in data.questions):
        issue('MODE_CONFLICT', '网页问卷仍包含电话接触或回访流程，需要先完成场景适配。')
    ids = {q.id for q in data.questions}
    codes = {q.code for q in data.questions if q.code}
    if len(ids) != len(data.questions):
        issue('DUPLICATE_QUESTION_ID', '存在重复题目 ID。')
    if len(codes) != sum(bool(q.code) for q in data.questions):
        issue('DUPLICATE_QUESTION_CODE', '存在重复原题号，请核对跳转引用。')
    known_sources = {b.id for b in data.sourceBlocks}
    if len(known_sources) != len(data.sourceBlocks):
        issue('DUPLICATE_SOURCE_ID', '原文来源编号重复，无法可靠定位。')
    for q in data.questions:
        if known_sources:
            refs=set(q.sourceIds)
            refs.update(s for o in (q.options or [])+(q.rows or [])+(q.columns or []) for s in o.sourceIds)
            refs.update(s for r in q.logicRules or [] for s in r.sourceIds)
            refs.update(s for b in q.textBindings for s in b.sourceIds)
            if not q.sourceIds:
                issue('MISSING_SOURCE', '题目缺少原文来源，请关联对应原文后再导出。', q)
            if refs-known_sources:
                issue('INVALID_SOURCE', '题目包含不存在的来源编号：'+', '.join(sorted(refs-known_sources)), q)
        if not q.title.strip():
            issue('EMPTY_TITLE', '题干不能为空。', q)
        if q.isSilentRecord or q.audience == 'system':
            issue('UNSUPPORTED_SILENT', '静默记录／后台赋值尚未验证，不能导出为普通可见题目。', q)
        if q.isHidden and (q.isRequired or q.logicRules or any(o.jumpTo or o.outcome or o.isTerminate for o in q.options or [])):
            issue('HIDDEN_EXECUTION', '静态隐藏题不能要求作答或触发答题规则；后台赋值执行尚未实现。', q)
        if q.interviewerInstruction or q.audience == 'interviewer' or any(o.instruction for o in (q.options or [])):
            issue('UNSUPPORTED_INTERVIEWER_VISIBILITY', '访员专用内容的目标平台可见性尚未验证，不能混入受访者提示。', q)
        options = q.options or []
        for axis in (q.rows or [], q.columns or []):
            if len({o.code for o in axis}) != len(axis) or len({o.id for o in axis}) != len(axis):
                issue('DUPLICATE_AXIS_CODE', '矩阵行列的 ID 或编码重复。', q)
        if len({o.id for o in options}) != len(options):
            issue('DUPLICATE_OPTION_ID', '选项 ID 重复。', q)
        for low,high in ((q.minValue,q.maxValue),(q.minSelect,q.maxSelect),(q.minScore,q.maxScore)):
            import math
            if any(v is not None and not math.isfinite(v) for v in (low,high)):
                issue('INVALID_BOUNDS', '范围必须为有限数值。', q)
            if low is not None and high is not None and low>high:
                issue('INVALID_BOUNDS', '最小值不能大于最大值。', q)
        if any(v is not None and v<0 for v in (q.minSelect,q.maxSelect)):
            issue('INVALID_BOUNDS', '选择数量不能为负数。', q)
        if q.type in ('multiple_choice','ranking') and q.minSelect is not None and q.minSelect>len(options):
            issue('INVALID_BOUNDS', '最少选择数超过选项总数。', q)
        if q.type=='matrix' and q.matrixType=='multiple' and q.minSelect is not None and q.minSelect>len(q.columns or []):
            issue('INVALID_BOUNDS', '每行最少选择数超过矩阵列数。', q)
        if q.type=='rating' and not options and q.maxScore is not None and q.maxScore-(q.minScore if q.minScore is not None else 1)>100:
            issue('INVALID_BOUNDS', '评分范围超过当前预览上限 101 个分值。', q)
        for axis in (q.rows or []) + (q.columns or []):
            if axis.instruction or axis.outcome or axis.quota is not None or axis.jumpTo or axis.isTerminate or axis.isExclusive:
                issue('UNSUPPORTED_MATRIX_SEMANTICS', '矩阵行列包含尚未实现的指令、结束状态或约束，请先确认目标平台映射。', q)
        if q.type in ('single_choice', 'multiple_choice', 'ranking') and not options:
            issue('MISSING_OPTIONS', '选择题缺少原文选项，不能自动补造选项。', q)
        if q.type == 'rating' and not options and q.maxScore is None:
            issue('MISSING_SCALE', '评分题缺少明确量表范围。', q)
        if q.type == 'matrix' and (not q.rows or not q.columns):
            issue('MISSING_MATRIX', '矩阵题缺少行或列，不能自动补造满意度量表。', q)
        if len({o.code for o in options}) != len(options):
            issue('DUPLICATE_OPTION_CODE', '选项编码重复。', q)
        source_codes = [o.sourceCode for o in options if o.sourceCode]
        if len(set(source_codes)) != len(source_codes):
            issue('AMBIGUOUS_SOURCE_OPTIONS', '原文存在重复选项编码，内部已分配唯一编码，原始规则仍需人工消歧。', q)
        for o in options:
            if o.quota is not None:
                issue('UNSUPPORTED_QUOTA', '选项配额尚未编译，不能静默忽略。', q)
        for rule in q.logicRules or []:
            from backend.app.services.survey_conditions import leaves, rule_condition, resolve_question
            if not flow_problems and any(resolve_question(data.questions,l.questionId).type=='text' and l.op not in ('answered','not_answered') for l in leaves(rule_condition(q,rule))):
                issue('UNSUPPORTED_TEXT_CONDITION', '文本答案比较的目标脚本语法尚未验证，不能按选项编码导出。', q)
            outcome = terminal_outcome(rule.targetQuestionId, rule.outcome)
            if not outcome and rule.targetQuestionId not in ids | codes:
                issue('UNRESOLVED_TARGET', f'跳转目标不存在：{rule.targetQuestionId}', q)
            if not rule.when and (rule.conditionValue is None or rule.conditionValue == ''):
                issue('EMPTY_CONDITION', '规则缺少条件值。', q)
        terminal_by_option = {}
        for o in options:
            if o.outcome:
                terminal_by_option.setdefault(o.code, set()).add(o.outcome)
        for rule in q.logicRules or []:
            outcome = terminal_outcome(rule.targetQuestionId, rule.outcome)
            if outcome and not rule.when and rule.condition in ('equals', 'includes'):
                values = rule.conditionValue if isinstance(rule.conditionValue, list) else [rule.conditionValue]
                for value in values:
                    terminal_by_option.setdefault(str(value), set()).add(outcome)
        if any(len(outcomes) > 1 for outcomes in terminal_by_option.values()):
            issue('CONFLICTING_OUTCOMES', '同一选项触发了相互冲突的结束状态，请核对原文。', q)
    # Stable deduplication makes API and export report the same defects.
    if not flow_problems and not any(i.code in ('INVALID_BOUNDS','MISSING_SCALE','MISSING_OPTIONS','DUPLICATE_OPTION_CODE') for i in issues):
        from backend.app.services.flow_analysis import analyze_conditions
        issues.extend(analyze_conditions(data))
    unique = {}
    for item in issues:
        unique[(item.code, item.questionId, item.message)] = item
    return list(unique.values())
