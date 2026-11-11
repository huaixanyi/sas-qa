"""Source-backed text references; compile only documented script.pdf primitives.

Question/option codes are identifiers, never SUR2 positions. Resolution is shared
by validation and export so permissive exports cannot bypass reference checks.
"""
import copy
import re

from backend.app.schemas.questionnaire import ReviewIssue, TextBinding
from backend.app.services.sur2.script_language import ScriptReference


# A literal answer marker is a deterministic source of truth.  It deliberately
# accepts the bracket forms Word questionnaires commonly use, so a missing LLM
# RuleMap entry cannot turn an otherwise unambiguous reference into plain text.
MARKER = re.compile(
    r'[【（(［\[]\s*(?:插入|引用|代入|带入)\s*'
    r'(?P<body>[^】）)］\]]+?)\s*[】）)］\]]'
)
SOURCE_CODE = re.compile(r'(?:第\s*)?(?P<source>[A-Za-z][A-Za-z0-9_.-]*)(?:\s*题)?')
ROW_ANSWER = re.compile(r'第\s*(?P<row>\d+)\s*行\s*(?:的\s*)?(?:答案|回答)')
OPTION_TITLE = re.compile(r'(?:选中(?:的)?|选择(?:的)?)?\s*第\s*(?P<option>\d+)\s*项(?:\s*(?:标题|选项))?')
OTHER_INPUT = re.compile(r'(?:其他|other)\s*(?:项)?\s*(?:填写(?:内容)?|输入(?:内容)?|开放(?:内容)?)', re.IGNORECASE)


def text_fields(question):
    yield question, 'title'
    yield question, 'description'
    for key in ('options', 'rows', 'columns'):
        for item in question.get(key) or []:
            yield item, 'label'


def literal_answer_bindings(question):
    """Infer only explicit ``（插入AS7题答案）``-style answer references.

    This is not semantic inference: the original marker itself supplies both
    the source question code and the requested answer value.  RuleMap entries
    remain authoritative for every more complex form of cross-question logic.
    ``fieldPath`` is retained so the generated RuleMap artifact can show where
    the literal appeared.
    """
    fields = [(question, 'title', 'title'), (question, 'description', 'description')]
    fields.extend((item, 'label', 'option_label') for item in question.get('options') or [])
    fields.extend((item, 'label', 'row_label') for item in question.get('rows') or [])
    fields.extend((item, 'label', 'column_label') for item in question.get('columns') or [])
    for item, key, field_path in fields:
        for match in MARKER.finditer(item.get(key) or ''):
            source = SOURCE_CODE.search(match.group('body'))
            if not source:
                continue
            suffix = match.group('body')[source.end():].strip()
            value_type, option_code, row_code = 'answer', None, None
            if row := ROW_ANSWER.search(suffix):
                value_type, row_code = 'row_answer', row.group('row')
            elif OTHER_INPUT.search(suffix):
                # Resolve the actual source option after all shared option
                # tables are linked.  ``__other__`` never reaches SUR2.
                value_type, option_code = 'option_input', '__other__'
            elif option := OPTION_TITLE.search(suffix):
                value_type, option_code = 'option_label', option.group('option')
            elif suffix and not re.search(r'(?:的\s*)?(?:答案|回答)$', suffix):
                # The brackets are not enough evidence by themselves.  Keep
                # unrelated parenthetical text untouched.
                continue
            yield {
                'placeholder': match[0],
                'sourceQuestionId': source.group('source'),
                'valueType': value_type,
                'optionCode': option_code,
                'rowCode': row_code,
                'fieldPath': field_path,
                'sourceIds': question.get('sourceIds') or [],
            }


def bindings_for(question):
    bindings = copy.deepcopy(question.get('textBindings') or [])
    explicit = {b.get('placeholder') for b in bindings}
    for binding in literal_answer_bindings(question):
        if binding['placeholder'] not in explicit:
            bindings.append({key: value for key, value in binding.items() if key != 'fieldPath'})
            explicit.add(binding['placeholder'])
    return bindings


def attach_text_bindings(data, *, infer_legacy: bool | None = None):
    """Persist RuleMap bindings plus unambiguous literal answer references.

    ``infer_legacy`` is retained for callers from older parser paths.  Literal
    markers are safe to persist for every parser mode because they name their
    source code directly and require no natural-language interpretation.
    """
    for q in data.questions:
        bindings = bindings_for(q.model_dump())
        q.textBindings = [TextBinding(**b) for b in bindings]
    return data


def _unique(items, reference, fields):
    matches = [(i, item) for i, item in enumerate(items)
               if reference is not None and any(str(item.get(k)) == str(reference)
                   for k in fields if item.get(k) is not None)]
    if len(matches) != 1:
        raise ValueError(f'引用 {reference!r} 不存在或不唯一')
    return matches[0]


def _unique_or_position(items, reference, fields):
    """Resolve an original code first, then an explicit 1-based display index."""
    try:
        return _unique(items, reference, fields)
    except ValueError:
        suffix_matches = [
            (index, item) for index, item in enumerate(items)
            if str(reference).isdigit() and any(
                re.search(rf'(?<!\d){re.escape(str(reference))}$', str(item.get(field) or ''))
                for field in fields
            )
        ]
        if len(suffix_matches) == 1:
            return suffix_matches[0]
        if str(reference).isdigit() and 1 <= int(reference) <= len(items):
            return int(reference) - 1, items[int(reference) - 1]
        raise


def _other_open_option(items):
    matches = [(index, option) for index, option in enumerate(items)
               if option.get('hasInput') and re.search(r'(?:其他|other)', option.get('label') or '', re.IGNORECASE)]
    if len(matches) != 1:
        raise ValueError('引用“其他项填写内容”时，来源题必须有唯一的“其他”开放选项')
    return matches[0]


def _has_dynamic_label(source, items):
    markers = [b.get('placeholder') for b in bindings_for(source) if b.get('placeholder')]
    return any(any(marker in (item.get('label') or '') for marker in markers) for item in items)


def _expression(questions, owner_index, binding):
    index, source = _unique(questions, binding.get('sourceQuestionId'), ('id', 'code'))
    if index >= owner_index:
        raise ValueError('答案引用必须指向前面的题目，不能引用自身或后续题目')
    kind = binding.get('valueType') or 'answer'
    qtype = source.get('type')
    question_no = index + 1
    if kind in ('answer', 'row_answer') and binding.get('optionCode') is not None:
        raise ValueError('答案／矩阵行引用不能同时指定 optionCode')
    if kind != 'row_answer' and binding.get('rowCode') is not None:
        raise ValueError('非矩阵行引用不能指定 rowCode')
    if kind == 'answer':
        if qtype not in ('text', 'number_input', 'single_choice', 'multiple_choice', 'rating', 'nps'):
            raise NotImplementedError('该题型没有可用于题干插入的已验证答案变量；请指定可引用的题目或矩阵行')
        if qtype in ('single_choice', 'rating', 'nps') and _has_dynamic_label(source, source.get('options') or []):
            raise NotImplementedError('来源选项含动态标题，嵌套答案引用尚未验证')
        return ScriptReference.answer_value(question_no).render()
    if kind in ('option_label', 'option_input'):
        if qtype not in ('single_choice', 'multiple_choice'):
            raise NotImplementedError('选项引用仅支持普通单选／多选题')
        option_code = binding.get('optionCode')
        oi, option = (_other_open_option(source.get('options') or []) if option_code == '__other__'
                      else _unique_or_position(source.get('options') or [], option_code, ('id', 'code', 'sourceCode')))
        if kind == 'option_input' and not option.get('hasInput'):
            raise ValueError('引用的选项不是开放填写项')
        if kind == 'option_label' and _has_dynamic_label(source, [option]):
            raise NotImplementedError('来源选项含动态标题，嵌套答案引用尚未验证')
        return (ScriptReference.option_input(question_no, oi + 1)
                if kind == 'option_input' else ScriptReference.option_title(question_no, oi + 1)).render()
    if kind == 'row_answer':
        if qtype != 'matrix' or (source.get('matrixType') or 'single') != 'single':
            raise NotImplementedError('行答案引用仅支持单选矩阵')
        ri, _ = _unique_or_position(source.get('rows') or [], binding.get('rowCode'), ('id', 'code', 'sourceCode'))
        if any(c.get('hasInput') for c in source.get('columns') or []):
            raise NotImplementedError('带开放列的矩阵行答案尚未验证')
        if _has_dynamic_label(source, source.get('columns') or []):
            raise NotImplementedError('来源矩阵列含动态标题，嵌套答案引用尚未验证')
        return ScriptReference.matrix_row_value(question_no, ri + 1).render()
    raise ValueError(f'未知答案引用类型：{kind}')


def resolve_bindings(questions, owner_index):
    owner = questions[owner_index]
    bindings = bindings_for(owner)
    replacements, issues = {}, []
    groups = {}
    for binding in bindings:
        groups.setdefault(binding.get('placeholder') or '', []).append(binding)
    for marker, group in groups.items():
        binding = group[0]
        try:
            if not marker or not any(marker in (obj.get(key) or '') for obj, key in text_fields(owner)):
                raise ValueError('引用占位文字为空或已不在题干、提示或选项中，请同步修订 textBindings')
            signatures = {(b.get('sourceQuestionId'), b.get('valueType') or 'answer', b.get('optionCode'), b.get('rowCode')) for b in group}
            if len(signatures) != 1:
                raise ValueError('同一占位文字有相互冲突的引用定义')
            if any(other != marker and (other in marker or marker in other) for other in groups if other):
                raise ValueError('引用占位文字互相重叠，请使用不同的完整标记')
            replacements[marker] = _expression(questions, owner_index, binding)
        except (ValueError, NotImplementedError) as exc:
            issues.append(ReviewIssue(code='UNSUPPORTED_TEXT_BINDING' if isinstance(exc, NotImplementedError) else 'INVALID_TEXT_BINDING',
                questionId=owner.get('id'), sourceIds=binding.get('sourceIds') or owner.get('sourceIds') or [],
                message=f'{marker or "答案引用"}：{exc}'))
    return replacements, issues


def text_binding_issues(data):
    questions = [q.model_dump() for q in data.questions]
    return [issue for i in range(len(questions)) for issue in resolve_bindings(questions, i)[1]]


def compile_text_bindings(questions):
    """Return a copy, retaining invalid markers verbatim for manual completion."""
    result = copy.deepcopy(questions)
    for i, q in enumerate(result):
        replacements, _ = resolve_bindings(questions, i)
        if replacements:
            pattern = re.compile('|'.join(re.escape(key) for key in sorted(replacements, key=len, reverse=True)))
            for obj, key in text_fields(q):
                if obj.get(key):
                    obj[key] = pattern.sub(lambda match: replacements[match[0]], obj[key])
    return result
