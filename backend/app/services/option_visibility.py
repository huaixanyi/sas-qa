"""Generic, earlier-answer-driven option visibility for ordinary choices."""
import re
from backend.app.schemas.questionnaire import ReviewIssue
from backend.app.services.survey_conditions import validate_condition, leaves, resolve_question, evaluate_condition, option_code


def validate_option_condition(questions, owner, option):
    if owner.type not in ('single_choice', 'multiple_choice'):
        raise ValueError('选项条件显示目前仅支持普通单选／多选题')
    validate_condition(option.visibleWhen, questions)
    index = next(i for i,q in enumerate(questions) if q is owner)
    for leaf in leaves(option.visibleWhen):
        source = resolve_question(questions, leaf.questionId)
        if questions.index(source) >= index:
            raise ValueError('选项显示条件只能引用前题，不能引用自身或后续题目')
        if source.type == 'text' and leaf.op not in ('answered', 'not_answered'):
            raise ValueError('文本内容比较尚未验证，不能作为选项显示条件')


def option_visibility_issues(data):
    issues = []
    for q in data.questions:
        for o in (q.options or []) + (q.rows or []) + (q.columns or []):
            if re.search(r'(?:详见|参见|见)\s*(?:附件|附表).*?(?:型号|列表)', o.label):
                issues.append(ReviewIssue(code='MISSING_OPTION_CATALOG', questionId=q.id,
                    sourceIds=o.sourceIds or q.sourceIds,
                    message=f'选项 {o.code} 仅指向附件，缺少实际型号列表；请将对应 DOCX 型号表纳入解析或补充真实选项。'))
            if o.visibleWhen is None:
                continue
            try:
                if o not in (q.options or []):
                    raise ValueError('矩阵行列条件显示尚未支持')
                validate_option_condition(data.questions,q,o)
            except ValueError as exc:
                issues.append(ReviewIssue(code='INVALID_OPTION_VISIBILITY', questionId=q.id,
                    sourceIds=o.sourceIds or q.sourceIds, message=f'选项 {o.code}：{exc}'))
    return issues


def visible_options(q, questions, answers):
    return [o for o in q.options or [] if o.visibleWhen is None
            or evaluate_condition(o.visibleWhen, questions, answers) is True]


def sanitize_option_answer(q, options, answer):
    """Remove only newly hidden choices; leave malformed values for validation."""
    allowed = {o.code for o in options}
    def keep(value):
        try:
            return option_code(q,value) in allowed
        except ValueError:
            return True
    if isinstance(answer,list):
        return [v for v in answer if keep(v)]
    return answer if answer is None or keep(answer) else None
