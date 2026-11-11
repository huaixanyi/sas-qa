"""Correct the narrow contradiction: explicit contact continuation vs success end."""
import re


def repair_contact_continuation(questions):
    """Mutate parsing/export copies only. Never infer continuation from a label."""
    for q in questions:
        if q.get('role') != 'contact':
            continue
        for option in q.get('options') or []:
            instruction = (option.get('instruction') or '').strip()
            if not re.match(r'^继续(?:访问|问卷)?(?:[，,、；;。\s]|$)', instruction):
                continue
            if re.search('结束|终止|完成|跳至|跳到', instruction):
                continue
            if option.get('outcome') != 'success':
                continue
            option['outcome'] = None
            option['isTerminate'] = False
            if str(option.get('jumpTo') or '').upper() in ('SUCCESS', 'Q10002'):
                option['jumpTo'] = None
            values = {str(option.get('code')), str(option.get('id'))}
            def contradictory(rule):
                when = rule.get('when')
                if when:
                    owner_refs = {str(q.get('id'))}
                    if q.get('code'):
                        owner_refs.add(str(q['code']))
                    if (when.get('op') not in ('eq', 'in') or when.get('children')
                            or str(when.get('questionId')) not in owner_refs):
                        return False
                    condition = when.get('value')
                else:
                    if rule.get('condition', 'equals') not in ('equals', 'includes'):
                        return False
                    condition = rule.get('conditionValue')
                if isinstance(condition, list) and len(condition) == 1:
                    condition = condition[0]
                return (str(condition) in values
                    and rule.get('action') in ('terminate', 'jump_to')
                    and (rule.get('outcome') == 'success' or str(rule.get('targetQuestionId') or '').upper() in ('SUCCESS', 'Q10002')))
            q['logicRules'] = [rule for rule in q.get('logicRules') or [] if not contradictory(rule)]
