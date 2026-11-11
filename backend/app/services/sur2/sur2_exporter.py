"""
SUR2 工业级问卷 XML 导出器 (对齐 Java CatiSurveyXMLWriter2 / CatiSurveyXMLReader2 官方规范)
职责说明:
1. 将语义层问卷 JSON 确定性编译为问卷平台所需的 SUR2 格式 (UTF-16 XML)。
2. 生成 64 位确定性 Java 实体 ID (基于哈希，保证相同输入生成稳定 ID)。
3. 严格遵循 Java 官方 12 种 EnumQuestionCategory 题型枚举。
4. 接入 MsXmlConvert 编码器，所有字符串属性严格使用 _xHHHH_ 本地名转义。
5. 增强 ScriptVO 生成能力，支持 AnswerCheck、Initialize 与 JumpProblem 全套 CATI 脚本语法。
6. 严格输出带 UTF-16 声明的 XML 二进制字节流。
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from .schema_validator import (
        Sur2ValidationError,
        normalize_questionnaire,
        validate_exportable,
        TYPE_MAP,
        TYPE_ALIASES,
        LEGAL_SUR2_CATEGORIES,
        _clean_code,
        _bool,
    )
except (ImportError, ValueError):
    from schema_validator import (
        Sur2ValidationError,
        normalize_questionnaire,
        validate_exportable,
        TYPE_MAP,
        TYPE_ALIASES,
        LEGAL_SUR2_CATEGORIES,
        _clean_code,
        _bool,
    )
try:
    from .msxml_convert import encode_local_name, decode_name
    from .vo_field_types import VO_STRING_FIELDS
except (ImportError, ValueError):
    from msxml_convert import encode_local_name, decode_name
    from vo_field_types import VO_STRING_FIELDS

from .script_language import (ScriptComparison, ScriptCount, ScriptExpression, ScriptGoto, ScriptIf,
                              ScriptLiteral, ScriptLogical, ScriptReference, ScriptSet, ScriptShow)

# Ensure SampleStatusVO has string fields registered
VO_STRING_FIELDS.setdefault("SampleStatusVO", {"statusName", "statusCategory"})


@dataclass
class _IdFactory:
    """确定性 64 位整型 ID 生成器，模拟 Java 实体主键序列"""
    value: int

    def next(self) -> str:
        self.value += 1
        return str(self.value)


def _id_factory(data: dict[str, Any]) -> _IdFactory:
    """根据规范化 JSON 的 SHA-256 哈希值计算唯一偏移，确保相同内容导出 ID 100% 确定"""
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    offset = int(hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12], 16)
    return _IdFactory(2_600_000_000_000_000_000 + offset * 1000)


def _element(parent: ET.Element, tag: str, attrs: dict[str, Any]) -> ET.Element:
    """
    向父节点添加属性的 XML 子节点。
    严格对齐 Java CatiSurveyXMLWriter2:
    - 针对 String 类型字段使用 MsXmlConvert.encodeLocalName 转义为 _xHHHH_
    - 针对 Boolean、Number、Enum 等非 String 字段直接保留原值
    """
    string_fields = VO_STRING_FIELDS.get(tag, set())
    cleaned_attrs: dict[str, str] = {}
    for key, value in attrs.items():
        if key in string_fields:
            cleaned_attrs[key] = encode_local_name("" if value is None else str(value))
        elif isinstance(value, bool):
            cleaned_attrs[key] = "true" if value else "false"
        elif value is None:
            cleaned_attrs[key] = ""
        else:
            cleaned_attrs[key] = str(value)
    return ET.SubElement(parent, tag, cleaned_attrs)


def _question_style(question_id: str, questionnaire_id: str, question: dict[str, Any]) -> dict[str, Any]:
    return {
        "serialVersionUID": "",
        "questionId": question_id,
        "questionnaireId": questionnaire_id,
        "itemShowType": "Vertical",
        "itemHorizontalCount": "1",
        "questionWidth": "",
        "leftTitleWidth": "",
        "tableLayout": "HorizontalAxis",
        "tableTitleWrap": "false",
        "itemStyle": "FivePointStar",
    }


def _has_scripts(question: dict[str, Any]) -> bool:
    """检查题目是否配置了逻辑跳转或需要生成校验脚本"""
    if question.get("logic"):
        return True
    options = question.get("options", [])
    for opt in options:
        if _bool(opt.get("open")) or _bool(opt.get("exclusive")):
            return True
        if opt.get("exclusive_with") or opt.get("mutex_with"):
            return True
        label = opt.get("label", "").strip()
        if label in {"以上都不", "以上都无", "以上都不是", "都不", "无", "没有", "均无", "均不是"}:
            return True
    validation = question.get("validation", {})
    if validation.get("mutex_pairs") or question.get("mutex_pairs"):
        return True
    if validation.get("min_value") is not None or validation.get("max_value") is not None:
        return True
    if validation.get("min_selections", 0) > 1 or validation.get("max_selections", 0) > 0:
        return True
    if question["type"].startswith('matrix_') and (_bool(question.get("required")) or validation.get('min_selections') or validation.get('max_selections')):
        return True
    return False


def _question_setting(question_id: str, questionnaire_id: str, question: dict[str, Any]) -> dict[str, Any]:
    validation = question.get("validation", {})
    randomization = question.get("randomization", {})
    q_type = question.get("type", "")

    # 排序题按 Java 规范使用 MChoiceQuestion + displayOrder="Order"
    if q_type == "ranking":
        display_order = "Order"
    else:
        display_order = "Random" if _bool(randomization.get("options")) else "Order"

    return {
        "serialVersionUID": "",
        "questionId": question_id,
        "questionnaireId": questionnaire_id,
        "showStrategy": "Hidden" if question.get('hidden') else "Show",
        "uploadType": "None",
        "voiceRobotOn": "Off",
        "scriptOn": "On" if _has_scripts(question) else "Off",
        "mustAnswer": question.get("required", False),
        "dumbQuestion": "false",
        "voteQuestion": "false",
        "showVoteResult": "false",
        "maxSelectNum": validation.get("max_selections", 0),
        "minSelectNum": validation.get("min_selections", 0),
        "proportionValue": "0",
        "quotaQuestion": "false",
        "quotaMismatchQuestionId": "0",
        "quotaFullQuestionId": "0",
        "mustBeDrawn": "false",
        "displayOrder": display_order,
        "drawCount": "0",
        "qItemDisplayOrder": "Random" if _bool(randomization.get("rows")) else "Order",
        "qItemDrawCount": "0",
        "cItemDisplayOrder": "Random" if _bool(randomization.get("columns")) else "Order",
        "cItemDrawCount": "0",
        "showItemNoStrategy": "Default",
        "showQItemNoStrategy": "Default",
        "showCItemNoStrategy": "Default",
        "restoreQuestion": "false",
        "maxNumberOfUploadedFiles": "0",
        "singleFileMaxLimit": "0",
        "questionRecordVoice": "Off",
        "questionPhotograph": "Off",
        "photoNum": "1",
        "locationQuestionFlag": "No",
        "showSearchBoxFlag": "false",
    }


def _item_style(item_id: str, question_id: str, questionnaire_id: str) -> dict[str, Any]:
    return {
        "serialVersionUID": "",
        "itemId": item_id,
        "questionId": question_id,
        "questionnaireId": questionnaire_id,
        "textStyle": "UnderLine",
        "rowHeight": "1",
        "colWidth": "0",
        "tipShowType": "Default",
        "maxValueText": "",
        "minValueText": "",
    }


def _item_setting(item_id: str, question_id: str, questionnaire_id: str, item: dict[str, Any]) -> dict[str, Any]:
    return {
        "serialVersionUID": "",
        "itemId": item_id,
        "questionId": question_id,
        "questionnaireId": questionnaire_id,
        "allowText": _bool(item.get("open")),
        "mustAnswer": "false",
        "isUnique": "false",
        "defaultSelect": _bool(item.get("default_selected")),
        "defaultValue": "",
        "itemExclusive": _bool(item.get("exclusive")),
        "itemMutex": "false",
        "score": item.get("score", 0),
        "mustBeDrawn": "false",
        "relQuestionId": "0",
        "relItemId": "0",
        "fixedPos": _bool(item.get("fixed_position")),
        "voiceRobotOn": "Off",
    }


def _item_validate(item_id: str, question_id: str, questionnaire_id: str, question: dict[str, Any]) -> dict[str, Any]:
    validation = question.get("validation", {})
    return {
        "serialVersionUID": "",
        "itemId": item_id,
        "questionId": question_id,
        "questionnaireId": questionnaire_id,
        "validateType": "Decimal" if question["type"] == "number_input" else "None",
        "minWordCount": validation.get("min_length", ""),
        "maxWordCount": validation.get("max_length", ""),
        "minValue": validation.get("min_value", ""),
        "maxValue": validation.get("max_value", ""),
    }


def _condition_expression(condition: dict[str, Any]) -> str:
    """Serialize a structured flow condition through the script expression AST."""
    if 'constant' in condition:
        return ScriptLiteral(bool(condition['constant'])).render()
    if "all" in condition:
        return ScriptLogical('AND', tuple(ScriptExpression(_condition_expression(x)) for x in condition["all"])).render()
    if "any" in condition:
        return ScriptLogical('OR', tuple(ScriptExpression(_condition_expression(x)) for x in condition["any"])).render()
    code = condition["question_code"]
    match = re.fullmatch(r'Q([1-9]\d*)', str(code))
    if not match:
        raise Sur2ValidationError(f'条件引用不是标准 SUR2 题号：{code}')
    question_no = int(match.group(1))
    operator = condition.get("operator", "selected")
    option = condition.get("sur2_option_index", condition.get("option_code"))
    row = condition.get("row_index") or condition.get("row_code")

    def position(value: Any, name: str) -> int:
        matched = re.search(r'([1-9]\d*)$', str(value))
        if not matched:
            raise Sur2ValidationError(f'条件引用缺少有效{name}序号：{value}')
        return int(matched.group(1))

    option_no = position(option, '选项') if option is not None else None
    path = (position(row, '矩阵行'),) if row else ()

    def ref(attribute: str, *, selected_option: int | None = option_no) -> ScriptReference:
        return ScriptReference(question_no, path=path, option_no=selected_option, attribute=attribute)

    option_ref = ref('S')
    value_ref = ref('V', selected_option=None)
    code_ref = ref('C', selected_option=None)
    comparison_ref = value_ref if condition.get('answer_reference') == 'value' else code_ref
    value = ScriptLiteral(condition.get('value', ''))
    mapping = {
        "selected": ScriptComparison(option_ref, '=', ScriptLiteral(True)),
        "not_selected": ScriptComparison(option_ref, '!=', ScriptLiteral(True)),
        "equals": ScriptComparison(comparison_ref, '=', value) if option is None else ScriptComparison(option_ref, '=', ScriptLiteral(True)),
        "not_equals": ScriptComparison(comparison_ref, '!=', value),
        "greater_than": ScriptComparison(comparison_ref, '>', value),
        "greater_or_equal": ScriptComparison(comparison_ref, '>=', value),
        "less_than": ScriptComparison(comparison_ref, '<', value),
        "less_or_equal": ScriptComparison(comparison_ref, '<=', value),
        "answered": ScriptLogical('AND', (ScriptComparison(value_ref, '!=', ScriptLiteral('')), ScriptComparison(value_ref, '!=', ScriptLiteral(None)))) if condition.get('answer_reference') == 'value' else ScriptComparison(ScriptCount(ScriptReference.question(question_no)), '>', ScriptLiteral(0)),
        "not_answered": ScriptLogical('OR', (ScriptComparison(value_ref, '=', ScriptLiteral('')), ScriptComparison(value_ref, '=', ScriptLiteral(None)))) if condition.get('answer_reference') == 'value' else ScriptComparison(ScriptCount(ScriptReference.question(question_no)), '=', ScriptLiteral(0)),
    }
    if operator not in mapping:
        raise Sur2ValidationError(f"不支持的逻辑运算符：{operator}")
    return mapping[operator].render()


def _negate_condition(condition: dict[str, Any]) -> str:
    """对条件进行反转，用于题目显示逻辑 (若不满足条件，则隐去该题目: #Q-D#=TRUE)"""
    if 'constant' in condition:
        return 'FALSE' if condition['constant'] else 'TRUE'
    if "all" in condition:
        return " OR ".join(f"({_negate_condition(x)})" for x in condition["all"])
    if "any" in condition:
        return " AND ".join(f"({_negate_condition(x)})" for x in condition["any"])
    inverse = {
        "selected": "not_selected",
        "not_selected": "selected",
        "equals": "not_equals",
        "not_equals": "equals",
        "greater_than": "less_or_equal",
        "greater_or_equal": "less_than",
        "less_than": "greater_or_equal",
        "less_or_equal": "greater_than",
        "answered": "not_answered",
        "not_answered": "answered",
    }
    changed = dict(condition)
    changed["operator"] = inverse.get(condition.get("operator", "selected"), "not_selected")
    return _condition_expression(changed)


def _questionnaire_style(questionnaire_id: str) -> dict[str, Any]:
    """严格与 Java nmodel 的 QuestionnaireStyleVO 属性对齐"""
    return {
        "serialVersionUID": "",
        "questionnaireId": questionnaire_id,
        "theme": "Default",
        "themeBgType": "Image",
        "themeBgColor": "",
        "themeColor": "",
        "backGround": "",
        "backGroundCompose": "",
        "unifiedFontType": "",
        "unifiedFontSize": "0",
        "unifiedFontColor": "",
        "questionnaireTitleFontType": "",
        "questionnaireTitleFontSize": "0",
        "questionnaireTitleColor": "",
        "welcomeFontType": "",
        "welcomeFontSize": "0",
        "welcomeFontColor": "",
        "perorationFontType": "",
        "perorationFontSize": "0",
        "perorationFontColor": "",
        "questionTitleFontType": "",
        "questionTitleFontSize": "0",
        "questionTitleFontColor": "",
        "subQuestionTitleFontType": "",
        "subQuestionTitleFontSize": "0",
        "subQuestionTitleFontColor": "",
        "optionFontType": "",
        "optionFontSize": "0",
        "optionFontColor": "",
        "openOptionFontType": "",
        "openOptionFontSize": "0",
        "openOptionFontColor": "",
        "promptFontType": "",
        "promptFontSize": "0",
        "promptFontColor": "",
        "bgOpacity": "0",
        "themeMobile": "Default",
        "themeBgTypeMobile": "Image",
        "themeBgColorMobile": "",
        "themeColorMobile": "",
        "backGroundMobile": "",
        "backGroundMobileCompose": "",
        "unifiedFontTypeMobile": "",
        "unifiedFontSizeMobile": "0",
        "unifiedFontColorMobile": "",
        "qnTitleFontTypeMobile": "",
        "qnTitleFontSizeMobile": "0",
        "qnTitleColorMobile": "",
        "welcomeFontTypeMobile": "",
        "welcomeFontSizeMobile": "0",
        "welcomeFontColorMobile": "",
        "perorationFontTypeMobile": "",
        "perorationFontSizeMobile": "0",
        "perorationFontColorMobile": "",
        "questionTitleFontTypeMobile": "",
        "questionTitleFontSizeMobile": "0",
        "questionTitleFontColorMobile": "",
        "subQsTitleFontTypeMobile": "",
        "subQsTitleFontSizeMobile": "0",
        "subQsTitleFontColorMobile": "",
        "optionFontTypeMobile": "",
        "optionFontSizeMobile": "0",
        "optionFontColorMobile": "",
        "openOptionFontTypeMobile": "",
        "openOptionFontSizeMobile": "0",
        "openOptionFontColorMobile": "",
        "promptFontTypeMobile": "",
        "promptFontSizeMobile": "0",
        "promptFontColorMobile": "",
        "bgOpacityMobile": "0",
        "coverData": "",
        "fontStyle": "Little",
    }


def _questionnaire_setting(questionnaire_id: str) -> dict[str, Any]:
    return {
        "serialVersionUID": "",
        "questionnaireId": questionnaire_id,
        "showTitle": "true",
        "showQuestionNoStrategy": "ShowSystemNo",
        "batchQuestionNoStrategy": "All",
        "questionNoPrefixCode": "",
        "showItemNoStrategy": "ShowCustomNo",
        "showItemNoPrefixCode": "",
        "showQItemNoStrategy": "Default",
        "showQItemNoPrefixCode": "",
        "showCItemNoStrategy": "Default",
        "pageMode": "SingleQuestion",
        "singleQuestionSettingFlag": "0",
        "voiceToneColourId": "0",
        "volume": "0",
        "speechRate": "0",
    }


def _append_question_items(
    containers: dict[str, ET.Element],
    ids: _IdFactory,
    questionnaire_id: str,
    question_id: str,
    question: dict[str, Any],
) -> None:
    """构建题目的 ItemVO 集合 (选项、矩阵行与列、填空项)"""
    if question["type"].startswith("matrix_"):
        item_defs = [("Question", row) for row in question["rows"]] + [("Item", col) for col in question["columns"]]
    elif question["type"] in {"text_input", "number_input"}:
        item_defs = [("Item", {"code": "1", "label": "", "open": True})]
    else:
        item_defs = [("Item", option) for option in question["options"]]

    dimension_indexes = {"Question": 0, "Item": 0}
    for dimension, item in item_defs:
        item_id = ids.next()
        dimension_indexes[dimension] += 1
        item_index = dimension_indexes[dimension] - 1
        code = str(item.get("code") or dimension_indexes[dimension])
        _element(containers["ItemVOs"], "ItemVO", {
            "serialVersionUID": "",
            "id": item_id,
            "questionId": question_id,
            "questionnaireId": questionnaire_id,
            "dimension": dimension,
            "itemLevel": "0",
            "itemNo": f"{question['code']}-{code}",
            "userDefineNo": code,
            "itemIndex": item_index,
            "title": item.get("label", ""),
            "tip": item.get("note", ""),
            "parentItemId": "0",
        })
        _element(containers["ItemStyleVOs"], "ItemStyleVO", _item_style(item_id, question_id, questionnaire_id))
        _element(containers["ItemSettingVOs"], "ItemSettingVO", _item_setting(item_id, question_id, questionnaire_id, item))
        _element(containers["ItemValidateVOs"], "ItemValidateVO", _item_validate(item_id, question_id, questionnaire_id, question))


def _append_scripts(
    parent: ET.Element,
    ids: _IdFactory,
    questionnaire_id: str,
    question_id: str,
    question: dict[str, Any],
    end_codes: dict[str, str],
) -> None:
    """
    构建 ScriptVO 脚本节点。
    基于 script.pdf 全面支持：
    - Initialize: 题目/子题目显隐控制 (IF ... THEN #Qi-D#=TRUE)
    - JumpProblem: 跳转与终止控制 (IF ... THEN GOTO #Qx#)
    - AnswerCheck: 选项互斥、填空非空、选中数量约束校验 (IF ... THEN SHOW ...)
    """
    script_index = 0
    q_code = question["code"]
    q_type = question["type"]
    if not re.fullmatch(r'Q[1-9]\d*', q_code):
        raise Sur2ValidationError(f'无法为非标准 SUR2 题号生成脚本：{q_code}')
    question_no = int(q_code[1:])

    def add_script(script_type: str, if_expr: str, then_expr: str, expr: str, else_expr: str = ''):
        nonlocal script_index
        _element(parent, "ScriptVO", {
            "serialVersionUID": "",
            "id": ids.next(),
            "questionnaireId": questionnaire_id,
            "questionId": question_id,
            "shortScriptId": "0",
            "scriptType": script_type,
            "scriptIndex": script_index,
            "showMode": "FormMode",
            "ifExpression": if_expr,
            "thenExpression": then_expr,
            "elseExpression": else_expr,
            "expression": expr,
        })
        script_index += 1

    # 1. 显隐与跳转逻辑
    for logic in question.get("logic", []):
        kind = logic.get("kind")
        when = logic.get("when")
        if kind == "note" or not when:
            continue
        if kind == "option_display":
            position = logic['sur2_option_index']
            option = question['options'][position - 1]
            if_expr = _negate_condition(when)
            then_statements = [
                ScriptSet(ScriptReference(question_no, option_no=position, attribute='D'), True),
                ScriptSet(ScriptReference.option_selected(question_no, position), False),
            ]
            if option.get('open'):
                then_statements.append(ScriptSet(ScriptReference.option_input(question_no, position), ''))
            else_statements = (ScriptSet(ScriptReference(question_no, option_no=position, attribute='D'), False),)
            statement = ScriptIf(ScriptExpression(if_expr), tuple(then_statements), else_statements)
            then_expr = '；'.join(item.render() for item in then_statements)
            else_expr = '；'.join(item.render() for item in else_statements)
            expr = statement.render()
            add_script('Initialize',if_expr,then_expr,expr,else_expr)
        elif kind == "display":
            if_expr = _negate_condition(when)
            then_statements = (ScriptSet(ScriptReference(question_no, attribute='D'), True),)
            else_statements = (ScriptSet(ScriptReference(question_no, attribute='D'), False),)
            statement = ScriptIf(ScriptExpression(if_expr), then_statements, else_statements)
            then_expr = then_statements[0].render()
            else_expr = else_statements[0].render()
            expr = statement.render()
            add_script("Initialize", if_expr, then_expr, expr, else_expr)
        elif kind == "jump":
            target = _clean_code(logic.get("target"), "")
            if_expr = _condition_expression(when)
            if not re.fullmatch(r'Q[1-9]\d*', target):
                raise Sur2ValidationError(f'无法跳转到非标准 SUR2 题号：{target}')
            goto = ScriptGoto(int(target[1:]))
            statement = ScriptIf(ScriptExpression(if_expr), (goto,))
            then_expr = goto.render()
            expr = statement.render()
            add_script("JumpProblem", if_expr, then_expr, expr)
        elif kind == "terminate":
            outcome = logic.get("outcome", "screenout")
            if outcome not in end_codes:
                raise Sur2ValidationError(f"{q_code} 包含不支持的终止状态：{outcome}")
            end_target = end_codes[outcome]
            if_expr = _condition_expression(when)
            if not re.fullmatch(r'Q[1-9]\d*', end_target):
                raise Sur2ValidationError(f'结束目标不是有效 SUR2 题号：{end_target}')
            goto = ScriptGoto(int(end_target[1:]))
            statement = ScriptIf(ScriptExpression(if_expr), (goto,))
            then_expr = goto.render()
            expr = statement.render()
            add_script("JumpProblem", if_expr, then_expr, expr)

    # 2. AnswerCheck 校验逻辑 (基于 script.pdf)
    options = question.get("options", [])
    validation = question.get("validation", {})

    def add_answer_check(if_expr: str, then_expr: str) -> None:
        """Build AnswerCheck through the AST, never by concatenating IF text."""
        statement = ScriptIf(ScriptExpression(if_expr), (ScriptShow(then_expr),))
        add_script("AnswerCheck", if_expr, then_expr, statement.render())

    def question_ref(attribute: str | None = None) -> ScriptReference:
        return ScriptReference(question_no, attribute=attribute)

    def option_ref(option_no: int, attribute: str | None = None) -> ScriptReference:
        return ScriptReference(question_no, option_no=option_no, attribute=attribute)

    def row_ref(row_no: int, column_no: int | None = None, attribute: str | None = None) -> ScriptReference:
        return ScriptReference(question_no, path=(row_no,), option_no=column_no, attribute=attribute)

    # 2.1 互斥选项检查 (针对多选题)
    if q_type in {"multiple_choice", "mixed_multiple_choice"}:
        for opt_idx, opt in enumerate(options, start=1):
            is_exclusive = _bool(opt.get("exclusive"))
            label = opt.get("label", "").strip()
            if not is_exclusive and label in {"以上都不", "以上都无", "以上都不是", "都不", "无", "没有", "均无", "均不是"}:
                is_exclusive = True
            if is_exclusive:
                if_expr = f"COUNT({question_ref().render()})>1 AND {option_ref(opt_idx, 'S').render()}=TRUE"
                then_expr = f"注意：选项[{label or opt_idx}]与其他选项互斥！"
                add_answer_check(if_expr, then_expr)

    # 2.2 两两互斥校验 (Mutual Exclusive Pairs)
    mutex_pairs = []
    if validation.get("mutex_pairs"):
        mutex_pairs.extend(validation["mutex_pairs"])
    if question.get("mutex_pairs"):
        mutex_pairs.extend(question["mutex_pairs"])
    for opt in options:
        opt_code = str(opt.get("code", ""))
        for other in opt.get("exclusive_with", []) or opt.get("mutex_with", []):
            mutex_pairs.append((opt_code, str(other)))
    for rule in question.get("logic", []):
        if rule.get("kind") in {"mutex", "exclusive", "mutex_pair"} or rule.get("action") == "mutex":
            rule_opts = [str(x) for x in (rule.get("options") or rule.get("option_codes") or [])]
            for i in range(len(rule_opts)):
                for j in range(i + 1, len(rule_opts)):
                    mutex_pairs.append((rule_opts[i], rule_opts[j]))

    opt_code_to_idx = {str(opt.get("code")): idx for idx, opt in enumerate(options, start=1)}
    opt_code_to_label = {str(opt.get("code")): opt.get("label", str(opt.get("code"))) for opt in options}
    seen_pairs = set()

    for pair in mutex_pairs:
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            code_a, code_b = str(pair[0]), str(pair[1])
            if code_a in opt_code_to_idx and code_b in opt_code_to_idx and code_a != code_b:
                sorted_pair = tuple(sorted([code_a, code_b]))
                if sorted_pair in seen_pairs:
                    continue
                seen_pairs.add(sorted_pair)
                idx_a = opt_code_to_idx[code_a]
                idx_b = opt_code_to_idx[code_b]
                label_a = opt_code_to_label[code_a]
                label_b = opt_code_to_label[code_b]
                if_expr = f"{option_ref(idx_a, 'S').render()}=TRUE AND {option_ref(idx_b, 'S').render()}=TRUE"
                then_expr = f"注意：选项[{label_a}]与选项[{label_b}]互斥，不能同时选择！"
                add_answer_check(if_expr, then_expr)

    # 2.3 开放填空项内容非空校验
    for opt_idx, opt in enumerate(options, start=1):
        if _bool(opt.get("open")):
            label = opt.get("label", "").strip() or f"选项{opt_idx}"
            selection = option_ref(opt_idx, 'S').render()
            input_value = option_ref(opt_idx, 'V').render()
            if_expr = f"{selection}=TRUE AND ({input_value}='' OR {input_value}=NULL)"
            then_expr = f"请填写[{label}]的具体内容！"
            add_answer_check(if_expr, then_expr)

    # 2.4 选择数量范围校验
    if q_type in {"multiple_choice", "mixed_multiple_choice"}:
        min_sel = validation.get("min_selections", 0)
        max_sel = validation.get("max_selections", 0)
        total_opts = len(options)
        if max_sel > 0 and max_sel < total_opts:
            if_expr = f"COUNT({question_ref().render()})>{max_sel}"
            then_expr = f"最多只能选择{max_sel}项！"
            add_answer_check(if_expr, then_expr)
        if min_sel > 1:
            if_expr = f"COUNT({question_ref().render()})<{min_sel}"
            then_expr = f"至少需要选择{min_sel}项！"
            add_answer_check(if_expr, then_expr)

    # 2.5 矩阵单选必答校验 (每一行必须有选择)
    if q_type in ('matrix_single_choice','matrix_multiple_choice') and _bool(question.get("required")):
        for row_idx, row in enumerate(question.get("rows", []), start=1):
            row_label = row.get("label", "").strip() or f"第{row_idx}行"
            if_expr = f"COUNT({row_ref(row_idx).render()})=0"
            then_expr = f"请完成[{row_label}]的作答！"
            add_answer_check(if_expr, then_expr)

    if q_type == 'matrix_multiple_choice':
        for row_idx,row in enumerate(question.get('rows',[]),1):
            count = f'COUNT({row_ref(row_idx).render()})'
            for key,operator in [('min_selections','<'),('max_selections','>')]:
                bound = validation.get(key)
                if bound is not None and bound > 0:
                    if_expr = f'{count}{operator}{bound}'
                    if not question.get('required'):
                        if_expr = f'{count}>0 AND {if_expr}'
                    then_expr = f'请检查[{row.get("label",row_idx)}]的选择数量'
                    add_answer_check(if_expr, then_expr)
    if q_type == 'matrix_text' and question.get('required'):
        for row_idx,row in enumerate(question.get('rows',[]),1):
            for col_idx,col in enumerate(question.get('columns',[]),1):
                ref = row_ref(row_idx, col_idx, 'V').render()
                if_expr = f"{ref}='' OR {ref}=NULL"
                then_expr = f'请填写[{row.get("label",row_idx)} / {col.get("label",col_idx)}]'
                add_answer_check(if_expr, then_expr)

    # 2.6 数字题数值范围校验 (min_value, max_value)
    min_val = validation.get("min_value")
    max_val = validation.get("max_value")
    if min_val is not None or max_val is not None:
        if min_val is not None and max_val is not None:
            value_ref = question_ref('V').render()
            if_expr = f"{value_ref}<{min_val} OR {value_ref}>{max_val}"
            then_expr = f"填写数值必须在{min_val}至{max_val}之间！"
            add_answer_check(if_expr, then_expr)
        elif min_val is not None:
            if_expr = f"{question_ref('V').render()}<{min_val}"
            then_expr = f"填写数值不能小于{min_val}！"
            add_answer_check(if_expr, then_expr)
        elif max_val is not None:
            if_expr = f"{question_ref('V').render()}>{max_val}"
            then_expr = f"填写数值不能大于{max_val}！"
            add_answer_check(if_expr, then_expr)


def questionnaire_data_to_sur2_dict(data: Any, *, allow_unresolved: bool = False) -> dict[str, Any]:
    """
    将业务 QuestionnaireData 模型 (或其序列化字典) 转换为 SUR2 规范化引擎所需的字典结构。
    兼容单选题、多选题、评分题、NPS、文本题、矩阵题及 logicRules 联动规则。
    """
    if hasattr(data, "model_dump"):
        data_dict = data.model_dump()
    elif isinstance(data, dict):
        data_dict = copy.deepcopy(data)
    else:
        raise TypeError(f"Unsupported questionnaire data type: {type(data)}")

    original_data = copy.deepcopy(data_dict)
    raw_questions = data_dict.get("questions", [])
    if raw_questions and isinstance(raw_questions[0], dict) and "sur2_category" in raw_questions[0]:
        return data_dict

    from backend.app.services.parser.contact_repair import repair_contact_continuation
    repair_contact_continuation(raw_questions)

    from backend.app.schemas.questionnaire import QuestionnaireData
    from backend.app.services.survey_semantics import inspect_questionnaire, terminal_outcome
    blocking = []
    if isinstance(data, QuestionnaireData) or 'createdAt' in data_dict:
        business = QuestionnaireData(**data_dict)
        blocking = [item for item in inspect_questionnaire(business) if item.blocking]
    else:
        from backend.app.services.answer_piping import resolve_bindings
        blocking = [item for i in range(len(raw_questions)) for item in resolve_bindings(raw_questions, i)[1]]
    if blocking and not allow_unresolved:
        raise Sur2ValidationError('\n'.join(f'{i.questionId or "问卷"}: {i.message}' for i in blocking))
    source_semantics = list(data_dict.get('unresolvedSemantics') or [])
    unresolved_semantics = []
    artifact_semantics = ((data_dict.get('extractionArtifacts') or {}).get('ruleMap') or {}).get('unresolvedSemantics') or []
    known_semantics = set()
    for semantic in [*source_semantics, *artifact_semantics]:
        key = (semantic.get('kind'), semantic.get('sourceQuestionCode'), semantic.get('targetQuestionCode'), semantic.get('rawText'))
        if key not in known_semantics:
            known_semantics.add(key)
            unresolved_semantics.append(semantic)

    title = data_dict.get("title") or "未命名问卷"
    desc = data_dict.get("description") or ""
    welcome = data_dict.get('welcomeText') or ''

    # 构建 id 与 code 映射
    id_to_code: dict[str, str] = {}
    code_to_qdict: dict[str, dict[str, Any]] = {}
    opt_id_to_code: dict[str, str] = {}

    for idx, q in enumerate(raw_questions, start=1):
        num = idx
        q_code = f"Q{num}"
        q_id = str(q.get("id") or q_code)
        id_to_code[q_id] = q_code
        if q.get('code'):
            id_to_code[str(q['code'])] = q_code

        for opt_idx, opt in enumerate(q.get("options") or [], start=1):
            o_code = str(opt.get("code") or opt_idx)
            o_id = str(opt.get("id") or o_code)
            opt_id_to_code[o_id] = o_code
            opt_id_to_code[o_code] = o_code

    converted_questions: list[dict[str, Any]] = []

    from backend.app.services.answer_piping import compile_text_bindings
    from backend.app.services.sur2.script_language import ScriptSyntaxError, validate_embedded_scripts
    compiled_questions = compile_text_bindings(raw_questions)
    try:
        for question in compiled_questions:
            for field in ('title', 'description'):
                validate_embedded_scripts(question.get(field))
            for collection in ('options', 'rows', 'columns'):
                for item in question.get(collection) or []:
                    validate_embedded_scripts(item.get('label'))
    except ScriptSyntaxError as error:
        raise Sur2ValidationError(str(error)) from error
    for idx, q in enumerate(compiled_questions, start=1):
        num = idx
        q_code = f"Q{num}"
        raw_type = q.get("type", "single_choice")
        title_text = q.get("title") or f"题目 {num}"
        tip_text = q.get("description") or ""
        is_required = bool(q.get("isRequired", True))

        # 题型映射
        sur2_type = TYPE_ALIASES.get(raw_type, raw_type)

        # 选项组装
        options = []
        raw_options = q.get("options") or []
        if raw_options:
            for opt_idx, opt in enumerate(raw_options, start=1):
                o_code = str(opt.get("code") or opt_idx)
                options.append({
                    "code": o_code,
                    "label": opt.get("label") or f"选项{opt_idx}",
                    "open": bool(opt.get("hasInput") or opt.get("open")),
                    "exclusive": bool(opt.get("exclusive") or opt.get("isExclusive")),
                    "score": opt.get("score", 0),
                    "source_code": opt.get('sourceCode') or o_code,
                })
        elif sur2_type in {"single_choice", "rating"}:
            if raw_type == "rating":
                max_score = q.get("maxScore")
                if max_score is None:
                    raise Sur2ValidationError(f'{q_code} 缺少评分量表范围')
                min_score = q.get('minScore') if q.get('minScore') is not None else 1
                options = [{"code": str(i), "label": f"{i}分"} for i in range(min_score, max_score + 1)]
            elif raw_type == "nps":
                options = [{"code": str(i), "label": f"{i}分"} for i in range(0, 11)]
            else:
                raise Sur2ValidationError(f'{q_code} 缺少原文选项')

        # 校验信息组装
        validation = dict(q.get("validation") or {})
        if q.get("minSelect") is not None:
            validation["min_selections"] = q["minSelect"]
        if q.get("maxSelect") is not None:
            validation["max_selections"] = q["maxSelect"]
        if q.get("minValue") is not None:
            validation["min_value"] = q["minValue"]
        if q.get("maxValue") is not None:
            validation["max_value"] = q["maxValue"]
        if q.get("mutexPairs"):
            validation["mutex_pairs"] = q["mutexPairs"]
        elif q.get("mutex_pairs"):
            validation["mutex_pairs"] = q["mutex_pairs"]

        q_dict: dict[str, Any] = {
            "code": q_code,
            "source_code": q.get('code') or '',
            "type": sur2_type,
            "title": title_text,
            "tip": tip_text,
            "required": is_required,
            "hidden": bool(q.get('isHidden')),
            "options": options,
            "validation": validation,
            "logic": copy.deepcopy(q.get("logic") or []),
        }

        # 矩阵题行列处理
        if sur2_type.startswith("matrix_") or raw_type == "matrix":
            if raw_type == "matrix":
                sur2_type = {'single':'matrix_single_choice','multiple':'matrix_multiple_choice','text':'matrix_text'}[q.get('matrixType') or 'single']
                q_dict["type"] = sur2_type
            raw_rows = q.get("rows") or []
            raw_cols = q.get("columns") or []
            rows = []
            for r_idx, r in enumerate(raw_rows, 1):
                r_code = str(r.get("code") if isinstance(r, dict) and r.get("code") is not None else r_idx)
                r_label = str(r.get("label") if isinstance(r, dict) else r)
                rows.append({
                    "code": r_code,
                    "label": r_label,
                    "open": bool(r.get("open") or r.get("hasInput") if isinstance(r, dict) else False),
                })
            cols = []
            for c_idx, c in enumerate(raw_cols, 1):
                c_code = str(c.get("code") if isinstance(c, dict) and c.get("code") is not None else c_idx)
                c_label = str(c.get("label") if isinstance(c, dict) else c)
                cols.append({
                    "code": c_code,
                    "label": c_label,
                    "open": bool(c.get("open") or c.get("hasInput") if isinstance(c, dict) else False),
                })

            if not rows and options:
                rows = options
                options = []
                q_dict["options"] = []
            if not rows or not cols:
                raise Sur2ValidationError(f'{q_code} 矩阵缺少原文行列')
            q_dict["rows"] = rows
            q_dict["columns"] = cols

        code_to_qdict[q_code] = q_dict
        converted_questions.append(q_dict)

    # A permissive export must remain a valid SUR2 document even when the
    # source never supplied the option catalogue.  Do not invent options: emit
    # a clearly labelled description node and retain the original question in
    # source_document/unresolved_rules for the target-platform editor.
    pending = []
    if allow_unresolved:
        choice_types = {'single_choice', 'multiple_choice', 'ranking',
                        'mixed_single_choice', 'mixed_multiple_choice'}
        for raw, converted in zip(raw_questions, converted_questions):
            missing_choice_options = converted.get('type') in choice_types and not converted.get('options')
            missing_matrix_axes = (str(converted.get('type') or '').startswith('matrix_')
                                   and (not converted.get('rows') or not converted.get('columns')))
            if not (missing_choice_options or missing_matrix_axes):
                continue
            source_code = raw.get('code') or converted.get('source_code') or converted.get('code')
            pending.append({
                'kind': 'manual_question', 'questionId': source_code,
                'rawText': raw.get('title') or converted.get('title') or '',
                'sourceIds': raw.get('sourceIds') or [],
                'reason': '原题缺少可执行的选项或矩阵轴；已降级为待人工补全说明，未虚构答案项。',
            })
            converted.update({
                'type': 'description',
                'title': f'【待人工补全】{source_code}: {converted.get("title") or ""}',
                'tip': '原文缺少可执行选项或矩阵轴；请在目标平台补全后再发布。',
                'required': False, 'options': [], 'rows': [], 'columns': [],
                'validation': {'min_selections': 0, 'max_selections': 0}, 'logic': [],
            })

    from .flow_adapter import append_business_flow
    pending.extend(append_business_flow(raw_questions, converted_questions, allow_unresolved=allow_unresolved))
    pending.extend({
        'kind': semantic.get('kind'),
        'questionId': semantic.get('sourceQuestionCode'),
        'targetQuestionCode': semantic.get('targetQuestionCode'),
        'rawText': semantic.get('rawText'),
        'sourceIds': semantic.get('sourceIds') or [],
        'reason': '目标平台尚未支持该跨题语义，需人工处理',
    } for semantic in unresolved_semantics)

    return {
        "title": title,
        "description": desc,
        "questionnaire": {
            "welcome_text": welcome,
            "end_text": data_dict.get('endText') or '',
        },
        "questions": converted_questions,
        "unresolved_rules": pending,
        "warnings": [item.model_dump() for item in blocking],
        "source_document": original_data if allow_unresolved and (pending or blocking or original_data != data_dict) else None,
    }


def export_sur2_bytes(source: Any, *, allow_unresolved: bool = False) -> bytes:
    """
    核心入口：将业务问卷 JSON 或 QuestionnaireData 编译为标准 SUR2 (UTF-16 XML) 二进制数据。
    """
    # 若传入的是 QuestionnaireData 或其字典，先转为标准字典
    if hasattr(source, "model_dump") or (isinstance(source, dict) and "questions" in source and source["questions"] and isinstance(source["questions"][0], dict) and ("isRequired" in source["questions"][0] or "hasInput" in str(source))):
        source = questionnaire_data_to_sur2_dict(source, allow_unresolved=allow_unresolved)
    # 1. 结构归一化并填充 SUR2 存储缺省值
    data = normalize_questionnaire(source)
    # 2. 导出安全性防御审查
    validate_exportable(data)

    # 3. 初始化确定性 ID 工厂
    ids = _id_factory(data)
    questionnaire_id = ids.next()

    # 4. 构建根节点 Questionnaire2VO
    root = ET.Element(
        "Questionnaire2VO",
        {
            "serialVersionUID": "",
            "id": questionnaire_id,
            "projectId": "0",
            "copyQuestionnaireId": "0",
            "questionnaireNo": f"问卷{questionnaire_id[-12:]}",
            "title": data["title"],
            "tableIndex": "0",
            "editType": "0",
        },
    )
    _element(root, "QuestionnaireStyleVO", _questionnaire_style(questionnaire_id))
    _element(root, "QuestionnaireSettingVO", _questionnaire_setting(questionnaire_id))

    # 5. 构建 15 类 VO 容器列表
    containers = {name: ET.SubElement(root, name) for name in [
        "VariableVOs", "ScriptVOs", "Question2VOs", "QuestionStyleVOs",
        "QuestionSettingVOs", "SampleStatusVOS", "SentenceSettingVOs",
        "QuestionGroup2VOs", "QuestionGroupRelationVOs", "ItemVOs",
        "ItemStyleVOs", "ItemSettingVOs", "ItemValidateVOs",
    ]}

    # 变量 VariableVOs
    for index, variable in enumerate(data.get("variables", [])):
        if isinstance(variable, dict):
            _element(containers["VariableVOs"], "VariableVO", {
                "serialVersionUID": "",
                "id": ids.next(),
                "questionnaireId": questionnaire_id,
                "variableIndex": index,
                "variableName": variable.get("name") or f"V{index + 1}",
                "dataType": "Int" if str(variable.get("type") or "").lower() in {"number", "integer", "int"} else "String",
            })

    # 分组 QuestionGroup2VOs (Pages)
    group_id = ids.next()
    _element(containers["QuestionGroup2VOs"], "QuestionGroup2VO", {
        "id": group_id,
        "questionnaireId": questionnaire_id,
        "groupType": "Pages",
        "parentGroupId": "0",
        "groupNo": "",
        "groupIndex": "0",
        "groupName": "",
    })

    start_id = ids.next()
    question_ids: dict[str, str] = {}
    for question in data["questions"]:
        question_ids[question["code"]] = ids.next()

    # 预置终止节点
    end_definitions = {
        "success": {"id": ids.next(), "code": "Q10002", "status": "50", "name": "成功", "text": data["questionnaire"]["end_text"]},
        "screenout": {"id": ids.next(), "code": "Q10003", "status": "51", "name": "甄别终止", "text": "感谢您的参与，本次访问到此结束。"},
        "overquota": {"id": ids.next(), "code": "Q10004", "status": "52", "name": "配额已满", "text": "感谢您的参与，本次访问配额已满。"},
        "refusal": {"id": ids.next(), "code": "Q10005", "status": "53", "name": "拒访", "text": "感谢您的时间，本次访问到此结束。", "display": "Accessing", "prop": "End"},
        "callback": {"id": ids.next(), "code": "Q10006", "status": "54", "name": "回访", "text": "已记录您的回访意愿，感谢您的时间。", "display": "Accessing", "prop": "Callback"},
    }

    # 起始语节点 StartSentence
    _element(containers["Question2VOs"], "Question2VO", {
        "serialVersionUID": "",
        "id": start_id,
        "questionnaireId": questionnaire_id,
        "questionCategory": "StartSentence",
        "questionNo": "Q10001",
        "userDefineNo": "",
        "questionIndex": "0",
        "title": data["questionnaire"]["welcome_text"],
        "tip": "",
    })

    # 正文题目 Question2VOs
    for index, question in enumerate(data["questions"]):
        question_id = question_ids[question["code"]]
        category = question["sur2_category"]
        if category not in LEGAL_SUR2_CATEGORIES:
            raise Sur2ValidationError(f"非法题型枚举：{category}")

        _element(containers["Question2VOs"], "Question2VO", {
            "serialVersionUID": "",
            "id": question_id,
            "questionnaireId": questionnaire_id,
            "questionCategory": category,
            "questionNo": question["code"],
            "userDefineNo": question.get('source_code') or question["code"],
            "questionIndex": index,
            "title": question["title"],
            "tip": question["tip"],
        })
        _element(containers["QuestionStyleVOs"], "QuestionStyleVO", _question_style(question_id, questionnaire_id, question))
        _element(containers["QuestionSettingVOs"], "QuestionSettingVO", _question_setting(question_id, questionnaire_id, question))
        _element(containers["QuestionGroupRelationVOs"], "QuestionGroupRelationVO", {
            "groupId": group_id,
            "questionId": question_id,
            "questionnaireId": questionnaire_id,
        })
        _append_question_items(containers, ids, questionnaire_id, question_id, question)

    # 结束语节点 EndSentence
    for end_index, end in enumerate(end_definitions.values(), start=len(data["questions"])):
        _element(containers["Question2VOs"], "Question2VO", {
            "serialVersionUID": "",
            "id": end["id"],
            "questionnaireId": questionnaire_id,
            "questionCategory": "EndSentence",
            "questionNo": end["code"],
            "userDefineNo": "",
            "questionIndex": end_index,
            "title": end["text"],
            "tip": "",
        })
        _element(containers["SentenceSettingVOs"], "SentenceSettingVO", {
            "serialVersionUID": "",
            "questionId": end["id"],
            "questionnaireId": questionnaire_id,
            "sampleStatus": end["status"],
            "showStrategy": "Show",
            "sampleStatusDisplay": end.get('display', 'HiddenSuccess' if end['status'] == '50' else 'HiddenFailure'),
            "invalidQuestionnaire": "false",
            "voiceRobotOn": "Off",
        })
        _element(containers["SampleStatusVOS"], "SampleStatusVO", {
            "serialVersionUID": "",
            "id": ids.next(),
            "statusCode": end["status"],
            "statusName": end["name"],
            "statusCategory": end["name"],
            "statusIndex": int(end["status"]) - 50,
            "statusDisplay": end.get('display', 'HiddenSuccess' if end['status'] == '50' else 'HiddenFailure'),
            "statusProp": end.get('prop', 'End'),
            "statusIncidence": "Statistics",
            "questionnaireId": questionnaire_id,
        })

    # 脚本节点 ScriptVOs
    for question in data["questions"]:
        _append_scripts(
            containers["ScriptVOs"],
            ids,
            questionnaire_id,
            question_ids[question["code"]],
            question,
            {name: end["code"] for name, end in end_definitions.items()},
        )

    if allow_unresolved and data.get('source_document'):
        # An XML comment preserves source semantics without inventing executable
        # CATI status mappings or inserting internal notes into respondent text.
        evidence = dict(mode='manual_completion_required',
            unresolvedRules=data.get('unresolved_rules', []), issues=data.get('warnings', []),
            questionnaire=data['source_document'])
        payload = json.dumps(evidence, ensure_ascii=True).replace('--', r'\u002d\u002d')
        root.append(ET.Comment('SAS_QA_PENDING_REVIEW\n' + payload + '\n'))

    # 6. 组装并转换为标准 UTF-16 字节流
    xml_body = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    declaration = '<?xml version="1.0" encoding="utf-16"?>\n'
    return (declaration + xml_body).encode("utf-16")


def export_sur2_file(source: dict[str, Any], output_path: str | Path) -> Path:
    """将业务问卷导出为磁盘上的 .sur2 物理文件"""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sur2_bytes = export_sur2_bytes(source)
    out.write_bytes(sur2_bytes)
    return out
