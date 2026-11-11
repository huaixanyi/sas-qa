"""Typed conditions shared by flow validation, execution and SUR2 adaptation."""
from decimal import Decimal, InvalidOperation
from backend.app.schemas.questionnaire import ConditionExpression, Question, LogicRule


def resolve_question(questions, ref):
    matches = [q for q in questions if q.id == ref or q.code == ref]
    if len(matches) != 1:
        raise ValueError(f'题目引用不存在或不唯一：{ref}')
    return matches[0]


def rule_condition(q: Question, rule: LogicRule) -> ConditionExpression:
    if rule.when:
        return rule.when
    return ConditionExpression(op={'equals':'eq','includes':'in','not_equals':'ne'}[rule.condition],
                               questionId=q.id, value=rule.conditionValue)


def leaves(node):
    if node.children:
        return [leaf for child in node.children for leaf in leaves(child)]
    return [node]


def filled(value):
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (dict, list)):
        return any(filled(v) for v in (value.values() if isinstance(value, dict) else value))
    return True


def option_code(q, value):
    value = str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)
    # Conditions are written with the questionnaire's canonical business code.
    # A DOCX display/source index can overlap another option's code (e.g. the
    # source index "2" for code "1" beside canonical code "2"). Prefer the
    # canonical field before falling back to an internal ID or source alias.
    for field in ('code', 'id', 'sourceCode'):
        codes = {o.code for o in q.options or [] if str(getattr(o, field, None)) == value}
        if len(codes) > 1:
            raise ValueError(f'{q.id} 的选项引用不唯一：{value}')
        if codes:
            return next(iter(codes))
    if q.type in ('rating','nps') and not q.options:
        low = q.minScore if q.minScore is not None else (0 if q.type == 'nps' else 1)
        high = q.maxScore if q.maxScore is not None else (10 if q.type == 'nps' else None)
        number = numeric(value)
        if high is not None and number == int(number) and low <= number <= high:
            return str(int(number))
    raise ValueError(f'{q.id} 的条件引用了不存在的选项：{value}')


def numeric(value):
    try:
        if isinstance(value, (bool, list, dict)):
            raise ValueError()
        n = Decimal(str(value).strip())
        if not n.is_finite():
            raise ValueError()
        return n
    except (InvalidOperation, ValueError):
        raise ValueError(f'无效数值条件：{value}') from None


def validate_condition(node, questions):
    for leaf in leaves(node):
        q = resolve_question(questions, leaf.questionId)
        if q.type == 'description' or q.isHidden or q.isSilentRecord or q.audience == 'system':
            raise ValueError(f'{q.id} 不能作为当前执行器的答题条件来源')
        if leaf.op in ('answered','not_answered'):
            continue
        if q.type == 'matrix':
            raise ValueError(f'{q.id} 的矩阵逐格条件尚未支持，请保留为待核对规则')
        values = leaf.value if isinstance(leaf.value, list) else [leaf.value]
        if not values:
            raise ValueError('条件值列表不能为空')
        if leaf.op in ('gt','gte','lt','lte'):
            if q.type != 'number_input' or len(values) != 1:
                raise ValueError('大小比较目前仅支持数值题的单个数值')
        if q.type == 'number_input':
            for v in values:
                numeric(v)
        elif q.type != 'text':
            for v in values:
                option_code(q, v)


def evaluate_condition(node, questions, answers):
    """Three-valued evaluation: absent answers stay unknown through NOT."""
    if node.op in ('all','any','not'):
        values = [evaluate_condition(c, questions, answers) for c in node.children]
        if node.op == 'not':
            return None if values[0] is None else not values[0]
        if node.op == 'all':
            return False if False in values else None if None in values else True
        return True if True in values else None if None in values else False
    q = resolve_question(questions, node.questionId)
    answer = answers.get(q.id)
    present = filled(answer)
    if node.op == 'answered':
        return present
    if node.op == 'not_answered':
        return not present
    if not present:
        return None
    values = node.value if isinstance(node.value, list) else [node.value]
    if q.type == 'number_input':
        actual = numeric(answer)
        expected = [numeric(v) for v in values]
        if node.op in ('gt','gte','lt','lte'):
            return {'gt':actual > expected[0], 'gte':actual >= expected[0],
                    'lt':actual < expected[0], 'lte':actual <= expected[0]}[node.op]
        found = actual in expected
    elif q.type == 'text':
        found = str(answer) in [str(v) for v in values]
    else:
        selected = answer if isinstance(answer, list) else [answer]
        found = bool({option_code(q,v) for v in selected} & {option_code(q,v) for v in values})
    return not found if node.op in ('ne','not_in') else found
