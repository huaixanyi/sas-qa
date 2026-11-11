"""Compile the business flow contract to the existing SUR2 IR."""
from backend.app.schemas.questionnaire import Question
from backend.app.services.survey_conditions import rule_condition, resolve_question, option_code, numeric
from backend.app.services.survey_flow import effective_rules, outcome_for
from .schema_validator import Sur2ValidationError
from .rule_capabilities import action_capability
import json

INVERSE = {'selected':'not_selected','not_selected':'selected','equals':'not_equals','not_equals':'equals',
    'greater_than':'less_or_equal','greater_or_equal':'less_than','less_than':'greater_or_equal',
    'less_or_equal':'greater_than','answered':'not_answered','not_answered':'answered'}


def combine(kind, values):
    identity = kind=='all'
    if any(v.get('constant') is not identity for v in values if 'constant' in v):
        return {'constant':not identity}
    cleaned=[]
    for v in values:
        if 'constant' in v:
            continue
        for c in v[kind] if kind in v else [v]:
            if c not in cleaned:
                cleaned.append(c)
    if not cleaned:
        return {'constant':identity}
    return cleaned[0] if len(cleaned)==1 else {kind:cleaned}


def inverse(node):
    if 'constant' in node:
        return {'constant':not node['constant']}
    if 'all' in node:
        return combine('any',[inverse(c) for c in node['all']])
    if 'any' in node:
        return combine('all',[inverse(c) for c in node['any']])
    return {**node,'operator':INVERSE[node['operator']]}


def condition_pair(node, questions, codes, activation=None, option_visibility=None):
    """Return expressions for true and false; unknown satisfies neither."""
    if node.op in ('all','any','not'):
        pairs = [condition_pair(c,questions,codes,activation,option_visibility) for c in node.children]
        if node.op == 'not':
            return pairs[0][1],pairs[0][0]
        kind = 'all' if node.op=='all' else 'any'
        return combine(kind,[p[0] for p in pairs]),combine('any' if kind=='all' else 'all',[p[1] for p in pairs])
    q = resolve_question(questions,node.questionId)
    code = codes[q.id]
    visible = (option_visibility or {}).get(q.id)
    def selected(value):
        option = option_code(q,value)
        check = dict(question_code=code,operator='selected',option_code=option)
        return combine('all',[check,visible.get(option,{'constant':True})]) if visible is not None else check
    answered_value = combine('any',[selected(o.code) for o in q.options or []]) if visible is not None else dict(question_code=code,operator='answered')
    answered = combine('all',[(activation or {}).get(q.id,{'constant':True}),answered_value])
    if node.op in ('answered','not_answered'):
        positive = answered if node.op=='answered' else inverse(answered)
        return positive,inverse(positive)
    if q.type == 'text':
        raise Sur2ValidationError(f'{q.id} 文本条件的目标脚本转义尚未验证')
    values = node.value if isinstance(node.value,list) else [node.value]
    if q.type == 'number_input':
        operator = {'gt':'greater_than','gte':'greater_or_equal','lt':'less_than','lte':'less_or_equal'}.get(node.op,'equals')
        positive = combine('any',[dict(question_code=code,operator=operator,value=format(numeric(v),'f')) for v in values])
    else:
        positive = combine('any',[selected(v) for v in values])
    negative = inverse(positive)
    if node.op in ('ne','not_in'):
        positive,negative = negative,positive
    # Guard all comparisons; this is also important when a numeric value is zero.
    return combine('all',[answered,positive]),combine('all',[answered,negative])


def append_business_flow(raw_questions, converted, *, allow_unresolved=False):
    questions = [Question(**q) for q in raw_questions]
    codes = {q.id:converted[i]['code'] for i,q in enumerate(questions)}
    dest = {q['code']:q for q in converted}
    displays = {}
    rules = {q.id:effective_rules(q) for q in questions}
    pending = []
    def keep_manual_rule(question, rule, error):
        pending.append(dict(
            kind='manual_rule', questionId=question.id,
            targetQuestionId=rule.targetQuestionId, rawText=rule.rawText or '',
            sourceIds=rule.sourceIds or [], reason=str(error),
        ))
    for q in questions:
        for rule in rules[q.id]:
            capability = action_capability(rule.action)
            if not capability.compilable:
                error = Sur2ValidationError(f'{rule.action}：{capability.reason}')
                if not allow_unresolved:
                    raise error
                keep_manual_rule(q, rule, error)
                continue
            if rule.action in ('show','hide'):
                target = resolve_question(questions,rule.targetQuestionId).id
                displays.setdefault(target,[]).append((q,rule))
    activation={}
    option_visibility={}
    arrivals={questions[0].id:[{'constant':True}]} if questions else {}
    for index,q in enumerate(questions):
        reach=combine('any',arrivals.get(q.id,[]))
        conditions=[]
        for owner,rule in displays.get(q.id,[]):
            try:
                true,_=condition_pair(rule_condition(owner,rule),questions,codes,activation,option_visibility)
            except (ValueError, Sur2ValidationError) as exc:
                if not allow_unresolved:
                    raise Sur2ValidationError(f'{owner.id} 规则无法编译：{exc}') from exc
                keep_manual_rule(owner, rule, exc)
                continue
            conditions.append(true if rule.action=='show' else inverse(true))
        visible=combine('all',conditions)
        if q.isHidden or q.isSilentRecord or q.audience=='system':
            visible={'constant':False}
        activation[q.id]=combine('all',[reach,visible])
        conditional = [o for o in q.options or [] if o.visibleWhen is not None]
        if conditional:
            from backend.app.services.option_visibility import validate_option_condition
            compiled_options = {}
            for option in conditional:
                try:
                    validate_option_condition(questions,q,option)
                    condition,_ = condition_pair(option.visibleWhen,questions,codes,activation,option_visibility)
                except ValueError as exc:
                    if not allow_unresolved:
                        raise Sur2ValidationError(f'{q.id} 选项 {option.code}：{exc}') from exc
                    pending.append(dict(questionId=q.id,optionCode=option.code,visibleWhen=option.visibleWhen.model_dump(),reason=str(exc)))
                    condition={'constant':False}
                compiled_options[option.code]=condition
                if q.type in ('single_choice','multiple_choice'):
                    dest[codes[q.id]]['logic'].append(dict(kind='option_display',when=condition,option_code=option.code))
            if q.type in ('single_choice','multiple_choice'):
                option_visibility[q.id]=compiled_options
        # Reachability guards make stale answers on skipped/hidden sources inert.
        if displays.get(q.id):
            dest[codes[q.id]]['logic'].append(dict(kind='display',when=activation[q.id]))
        matched_routes=[]
        for rule in rules[q.id]:
            if rule.action in ('show','hide'):
                continue
            capability = action_capability(rule.action)
            if not capability.compilable:
                continue
            # The route is already guarded by this owner's activation below.
            # Do not recursively embed that same reachability inside its answer.
            route_activation = {**activation, q.id: {'constant': True}}
            try:
                true,_=condition_pair(rule_condition(q,rule),questions,codes,route_activation,option_visibility)
            except (ValueError, Sur2ValidationError) as exc:
                if not allow_unresolved:
                    raise Sur2ValidationError(f'{q.id} 规则无法编译：{exc}') from exc
                keep_manual_rule(q, rule, exc)
                continue
            matched=combine('all',[activation[q.id],true])
            matched_routes.append(true)
            terminal=outcome_for(rule)
            if terminal:
                if terminal not in ('success','screenout','overquota','callback','refusal'):
                    raise Sur2ValidationError(f'{q.id} 的 {terminal} 状态尚需目标平台映射')
                dest[codes[q.id]]['logic'].append(dict(kind='terminate',when=matched,outcome=terminal))
            elif rule.action == 'jump_to':
                target = resolve_question(questions,rule.targetQuestionId).id
                dest[codes[q.id]]['logic'].append(dict(kind='jump',when=matched,target=codes[target]))
                arrivals.setdefault(target,[]).append(matched)
            else:
                raise Sur2ValidationError(f'{q.id} 规则缺少有效结束状态')
        if index+1<len(questions):
            # reach AND NOT(reach AND visible AND any(route)) is equivalent to
            # reach AND NOT(visible AND any(route)); factor reach once.
            fallthrough=combine('all',[reach,inverse(combine('all',[
                visible, combine('any',matched_routes)]))])
            arrivals.setdefault(questions[index+1].id,[]).append(fallthrough)
        if len(json.dumps(activation[q.id]))>200000:
            raise Sur2ValidationError('流程条件展开超过编译上限，请拆分复杂问卷')
    return pending
