"""Bind explicit question-code columns across the entire document, never by proximity."""
import re
from collections import Counter, defaultdict

from backend.app.schemas.questionnaire import QuestionOption


def shared_columns(rows):
    if len(rows) < 2 or len(rows[0]) < 3:
        return {}
    columns = {}
    for index, header in enumerate(rows[0][1:], 1):
        match = re.fullmatch(r'\s*([A-Za-z]+\d+)\s*(?:[-—－:：、].*)?', header)
        if not match:
            return {}
        code = match[1].upper()
        if code in columns:
            return {}
        columns[code] = index
    # Only explicit code cells qualify; free-text matrix answers do not.
    if any(len(row) != len(rows[0]) or not row[0].strip() or
           any(cell.strip() and not re.fullmatch(r'[A-Za-z0-9_]+', cell.strip())
               for cell in row[1:]) for row in rows[1:]):
        return {}
    return columns


def resolve_shared_options(questions, topology, issues):
    candidates = defaultdict(list)
    links = []
    for block in topology.blocks:
        rows = (block.raw_data or {}).get('rows', [])
        for code, column in shared_columns(rows).items():
            values = [(row[column].strip(), row[0].strip()) for row in rows[1:] if row[column].strip()]
            if values and len({value[0] for value in values}) == len(values):
                candidates[code].append((block.id, column, values))
    counts = Counter((q.code or '').upper() for q in questions)
    for q in questions:
        code = (q.code or '').upper()
        if counts[code] != 1 or len(candidates[code]) != 1 or q.type not in ('single_choice', 'multiple_choice'):
            continue
        source, column, values = candidates[code][0]
        existing = {o.code: o for o in q.options}
        q.options = [
            (existing[c].model_copy(update={'label': label,
                'sourceIds': list(dict.fromkeys([*existing[c].sourceIds, source]))})
             if c in existing else QuestionOption(id=f'opt-{q.number}-{c}', code=c, label=label,
                hasInput=bool(re.search('请注明|请填写|其他|其它', label)), sourceIds=[source]))
            for c, label in values
        ]
        q.sourceIds = list(dict.fromkeys([*q.sourceIds, source]))
        links.append({
            'questionCode': code,
            'tableSourceId': source,
            'columnIndex': column,
            'optionSourceIds': [source],
        })
        for issue in issues:
            if issue.questionId not in (q.id, q.code, code):
                continue
            if issue.code == 'MISSING_OPTIONS' and not re.search('回圈|循环|带入|随机|配额', issue.message):
                issue.code = 'SHARED_OPTIONS_RESOLVED'
                issue.message = f'{code} 已从全文共享表 {source} 的对应列关联选项。'
                issue.sourceIds = list(dict.fromkeys([*issue.sourceIds, source]))
                issue.blocking = False
            elif re.search(r'未.*(?:品牌列表|选项集合)|缺少.*选项', issue.message):
                # Mixed/unknown model issues may contain unsupported semantics.
                # Correct the false premise, but never silently clear that blocker.
                issue.message = (f'{code} 已从共享表 {source} 关联选项，选项列表不再缺失。'
                    '原提示涉及的其他执行语义仍需核对（如自动回圈/答案带入），不能据此视为已支持。'
                    f'原模型判断：{issue.message}')
                issue.sourceIds = list(dict.fromkeys([*issue.sourceIds, source]))
    return links
