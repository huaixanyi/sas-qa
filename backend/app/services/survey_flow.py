"""Reference flow runtime. Preview and exporter follow this explicit contract."""
from backend.app.schemas.questionnaire import LogicRule, ReviewIssue
from backend.app.services.survey_conditions import (
    resolve_question, rule_condition, leaves, validate_condition, evaluate_condition, filled, option_code,
)

TERMINALS = {'TERMINATE':'screenout','END':'screenout','SCREENOUT':'screenout','Q10003':'screenout',
    '结束访问':'screenout','终止访问':'screenout','SUCCESS':'success','Q10002':'success',
    'OVERQUOTA':'overquota','Q10004':'overquota','REFUSAL':'refusal','CALLBACK':'callback'}


def outcome_for(rule):
    return rule.outcome or TERMINALS.get(rule.targetQuestionId.upper())


def effective_rules(q):
    rules = list(q.logicRules or [])
    for o in q.options or []:
        outcome = o.outcome or TERMINALS.get((o.jumpTo or '').upper()) or ('screenout' if o.isTerminate else None)
        target = outcome.upper() if outcome else o.jumpTo
        if target:
            rule = LogicRule(targetQuestionId=target, action='terminate' if outcome else 'jump_to',
                             outcome=outcome, condition='equals', conditionValue=o.code, sourceIds=o.sourceIds)
            if not any(not r.when and r.condition == 'equals' and str(r.conditionValue) in (o.id,o.code)
                       and ((outcome and outcome_for(r) == outcome) or (not outcome and r.targetQuestionId == target)) for r in rules):
                rules.append(rule)
    return rules


def flow_issues(data):
    from backend.app.services.option_visibility import option_visibility_issues
    issues = option_visibility_issues(data)
    def add(code, message, q, blocking=True):
        issues.append(ReviewIssue(code=code, message=message, questionId=q.id, sourceIds=q.sourceIds, blocking=blocking))
    indexes = {q.id:i for i,q in enumerate(data.questions)}
    for q in data.questions:
        routes = {}
        for rule in effective_rules(q):
            try:
                node = rule_condition(q,rule)
                validate_condition(node,data.questions)
                outcome = outcome_for(rule)
                if rule.outcome and TERMINALS.get(rule.targetQuestionId.upper()) != rule.outcome:
                    raise ValueError('结束状态与目标不一致；修改为跳题或显隐时请清除旧结束状态')
                if outcome and rule.action in ('show','hide'):
                    raise ValueError('显示／隐藏规则不能带结束状态')
                if rule.action == 'terminate' and not outcome:
                    raise ValueError('结束规则必须指定明确结束状态')
                if rule.action in ('show','hide'):
                    target = resolve_question(data.questions,rule.targetQuestionId)
                    limit = indexes[target.id]-1
                    if indexes[target.id] <= indexes[q.id]:
                        raise ValueError('显示/隐藏目标必须位于规则挂载题之后')
                else:
                    limit = indexes[q.id]
                    if not outcome:
                        target = resolve_question(data.questions,rule.targetQuestionId)
                        if indexes[target.id] <= limit:
                            raise ValueError('跳转目标必须为后续题目，不能形成回跳或循环')
                for leaf in leaves(node):
                    source = resolve_question(data.questions,leaf.questionId)
                    if indexes[source.id] > limit:
                        raise ValueError(f'条件依赖尚未作答的后续题目：{source.code or source.id}')
                if rule.action in ('jump_to','terminate'):
                    key = node.model_dump_json()
                    destination = outcome or target.id
                    if key in routes and routes[key] != destination:
                        add('CONFLICTING_ROUTES','相同条件触发不同跳转或结束状态。',q)
                    routes[key] = destination
            except ValueError as error:
                add('INVALID_FLOW',str(error),q)
    return issues


def evaluate_survey(data, answers, mode='cati'):
    from backend.app.services.option_visibility import visible_options, sanitize_option_answer
    errors = [i.message for i in flow_issues(data)]
    from backend.app.services.runtime_rendering import render_question
    active, active_answers, visible, rendered = [], {}, {}, {}
    outcome = None
    if errors:
        return dict(active=active, answers=active_answers, outcome=outcome, errors=errors, visibleOptions=visible,
                    renderedQuestions=rendered, activeQuestionIds=[])
    displays = {}
    for owner in data.questions:
        for rule in effective_rules(owner):
            if rule.action in ('show','hide'):
                target = resolve_question(data.questions,rule.targetQuestionId)
                displays.setdefault(target.id,[]).append((owner,rule))
    index = 0
    while index < len(data.questions):
        q = data.questions[index]
        index += 1
        if q.isHidden or q.isSilentRecord or q.audience == 'system' or (mode=='cawi' and q.audience=='interviewer'):
            continue
        allowed = True
        for owner,rule in displays.get(q.id,[]):
            matched = evaluate_condition(rule_condition(owner,rule),data.questions,active_answers) is True
            if (rule.action == 'show' and not matched) or (rule.action == 'hide' and matched):
                allowed = False
        if not allowed:
            continue
        active.append(q)
        rendered[q.id] = render_question(q, data.questions, active_answers)
        active_answers[q.id] = answers.get(q.id)
        if q.type in ('single_choice','multiple_choice') and any(o.visibleWhen for o in q.options or []):
            options = visible_options(q,data.questions,active_answers)
            visible[q.id] = [o.id for o in options]
            active_answers[q.id] = sanitize_option_answer(q,options,active_answers[q.id])
            if not options:
                errors.append(f'{q.id} 当前没有可显示的选项，请检查前题答案与选项条件。')
        destinations = set()
        for rule in effective_rules(q):
            if rule.action in ('show','hide'):
                continue
            try:
                if evaluate_condition(rule_condition(q,rule),data.questions,active_answers) is True:
                    terminal = outcome_for(rule)
                    destinations.add(('end',terminal) if terminal else ('jump',resolve_question(data.questions,rule.targetQuestionId).id))
            except ValueError as error:
                errors.append(str(error))
        if len(destinations)>1:
            errors.append(f'{q.id} 同时触发不同跳转或结束状态，请修正规则。')
            break
        if destinations:
            kind,target = next(iter(destinations))
            if kind == 'end':
                outcome = target
                break
            index = next(i for i,item in enumerate(data.questions) if item.id == target)
    return dict(active=active, answers=active_answers, outcome=outcome, errors=errors, visibleOptions=visible,
                renderedQuestions=rendered, activeQuestionIds=[question.id for question in active])
