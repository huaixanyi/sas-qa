"""
问卷结构规范化与校验器 (从 qav3/sur2_exporter.py 与 export_safety.py 抽取的关键核心逻辑)
核心职责:
1. 校验模型输出的原始候选 JSON，填充确定性业务默认值。
2. 规范题型别名 (TYPE_ALIASES: 单选/多选/评分/矩阵/填空)。
3. 补全选项 (options) 与矩阵行列 (rows/columns) 的内部唯一编号与布尔属性。
4. 校验逻辑规则 (logic) 的合法性与有效性，确保跳转目标与源题目切实存在。
"""
from __future__ import annotations

import copy
import json
import math
import re
from typing import Any

SCHEMA_VERSION = "sur2-ir-v1"

TYPE_MAP = {
    "single_choice": "SChoiceQuestion",
    "multiple_choice": "MChoiceQuestion",
    "text_input": "SBlankQuestion",
    "number_input": "SBlankQuestion",
    "matrix_single_choice": "SFormQuestion",
    "matrix_multiple_choice": "MFormQuestion",
    "matrix_text": "BFormQuestion",
    "ranking": "MChoiceQuestion",
    "mixed_single_choice": "SChoiceQuestion",
    "mixed_multiple_choice": "MChoiceQuestion",
    "describe": "DescribeQuestion",
    "description": "DescribeQuestion",
    "upload": "UploadQuestion",
    "signature": "SignatureQuestion",
}

LEGAL_SUR2_CATEGORIES = {
    "StartSentence",
    "EndSentence",
    "DescribeQuestion",
    "SBlankQuestion",
    "MBlankQuestion",
    "SChoiceQuestion",
    "MChoiceQuestion",
    "SFormQuestion",
    "MFormQuestion",
    "BFormQuestion",
    "UploadQuestion",
    "SignatureQuestion",
}


TYPE_ALIASES = {
    "single": "single_choice",
    "radio": "single_choice",
    "单选": "single_choice",
    "单选题": "single_choice",
    "multiple": "multiple_choice",
    "checkbox": "multiple_choice",
    "多选": "multiple_choice",
    "多选题": "multiple_choice",
    "fill": "text_input",
    "blank": "text_input",
    "填空": "text_input",
    "填空题": "text_input",
    "文本题": "text_input",
    "text": "text_input",
    "数字题": "number_input",
    "数值题": "number_input",
    "矩阵单选题": "matrix_single_choice",
    "矩阵多选题": "matrix_multiple_choice",
    "矩阵填空题": "matrix_text",
    "排序题": "ranking",
    "rating": "single_choice",
    "scale": "single_choice",
    "likert": "single_choice",
    "评分": "single_choice",
    "评分题": "single_choice",
    "nps": "single_choice",
    "matrix": "matrix_single_choice",
    "矩阵题": "matrix_single_choice",
}


class Sur2ValidationError(ValueError):
    """问卷结构与语义校验异常类"""


def _bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on", "是", "必答"}:
        return True
    if text in {"0", "false", "no", "off", "否", "非必答", ""}:
        return False
    raise Sur2ValidationError(f"无法识别布尔值：{value}")


def _clean_code(value: Any, fallback: str) -> str:
    code = str(value or fallback).strip().upper().rstrip(".．")
    return code or fallback


def _normalize_condition(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not value:
        raise Sur2ValidationError("逻辑条件必须是非空对象")
    if set(value)=={'constant'} and isinstance(value['constant'],bool):
        return value.copy()
    groups = [key for key in ("all", "any") if key in value]
    if groups:
        if len(groups) != 1 or any(k in value for k in ("question_code", "question", "operator")):
            raise Sur2ValidationError("复合条件不能混合 all/any 或叶子条件")
        key = groups[0]
        if set(value) != {key}:
            raise Sur2ValidationError("复合条件包含未实现的附加语义")
        children = value[key]
        if not isinstance(children, list) or not children or any(x is None for x in children):
            raise Sur2ValidationError("复合条件必须包含非空条件数组")
        return {key: [_normalize_condition(item) for item in children]}
    question_code = value.get("question_code") or value.get("question") or value.get("source_question")
    if not question_code:
        raise Sur2ValidationError("逻辑条件缺少 question_code")
    operator = str(value.get("operator") or value.get("op") or "selected").lower()
    supported = {"selected", "not_selected", "equals", "not_equals", "greater_than",
                 "greater_or_equal", "less_than", "less_or_equal", "answered", "not_answered"}
    if operator not in supported:
        raise Sur2ValidationError(f"不支持的逻辑运算符：{operator}")
    result = {**copy.deepcopy(value), "question_code": _clean_code(question_code, ""), "operator": operator}
    option_code = value.get("option_code", value.get("option"))
    if option_code is not None:
        result["option_code"] = str(option_code).strip()
    if operator in {"equals", "not_equals", "greater_than", "greater_or_equal", "less_than", "less_or_equal"}:
        if "value" not in value or value["value"] is None or isinstance(value["value"], (dict, list, bool)):
            raise Sur2ValidationError("比较条件缺少有效 value")
    return result


def _normalize_logic(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, list):
        raise Sur2ValidationError("logic 必须是数组")
    result = []
    aliases = {
        "show": "display",
        "display_if": "display",
        "show_if": "display",
        "display_condition": "display",
        "skip": "jump",
        "goto": "jump",
        "end": "terminate",
        "finish": "terminate",
    }
    for item in value:
        if isinstance(item, str):
            result.append({"kind": "note", "when": None, "target": None, "raw_text": item})
            continue
        if not isinstance(item, dict):
            raise Sur2ValidationError("logic 条目必须是对象")
        kind = str(item.get("kind") or item.get("type") or "note").lower()
        kind = aliases.get(kind, kind)
        result.append(
            {
                **copy.deepcopy(item),
                "kind": kind,
                "when": _normalize_condition(item.get("when", item.get("condition"))),
                "target": item.get("target") or item.get("target_question") or item.get("target_question_code"),
                "outcome": str(item.get("outcome") or "screenout").lower(),
                "raw_text": str(item.get("raw_text") or item.get("description") or ""),
            }
        )
    return result


def _condition_refs(condition: dict[str, Any] | None) -> list[str]:
    if not condition or 'constant' in condition:
        return []
    if "all" in condition:
        return [ref for part in condition["all"] for ref in _condition_refs(part)]
    if "any" in condition:
        return [ref for part in condition["any"] for ref in _condition_refs(part)]
    return [condition["question_code"]]


def _resolve_condition_options(
    condition: dict[str, Any], questions_by_code: dict[str, dict[str, Any]], owner_code: str,
) -> None:
    if 'constant' in condition:
        return
    for key in ("all", "any"):
        if key in condition:
            for part in condition[key]:
                _resolve_condition_options(part, questions_by_code, owner_code)
            return
    source = questions_by_code[condition['question_code']]
    if source['type'] in ('number_input','text_input'):
        condition['answer_reference'] = 'value'
    if source['type'] == 'number_input' and condition.get('operator') in {
        'equals', 'not_equals', 'greater_than', 'greater_or_equal', 'less_than', 'less_or_equal'
    }:
        value = str(condition.get('value', '')).strip()
        if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)', value):
            raise Sur2ValidationError(f'{owner_code} 的数值条件不是有效数字：{value}')
        condition['value'] = value
        condition['answer_reference'] = 'value'
    if condition.get("operator") not in {"selected", "not_selected"}:
        return
    option_code = condition.get("option_code")
    if option_code is None:
        raise Sur2ValidationError(f"{owner_code} 的选择条件缺少 option_code")
    source = questions_by_code.get(condition.get("question_code"))
    if not source:
        return
    for index, option in enumerate(source.get("options", []), start=1):
        if str(option.get("code")) == str(option_code) or str(option.get("id")) == str(option_code):
            condition["sur2_option_index"] = str(index)
            return
    raise Sur2ValidationError(f'{owner_code} 的条件引用了不存在的选项：{option_code}')


def _normalize_axis(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        raise Sur2ValidationError("矩阵行列必须是数组")
    result = []
    for index, value in enumerate(values):
        if isinstance(value, str):
            value = {"label": value}
        if not isinstance(value, dict) or not str(value.get("label") or value.get("title") or "").strip():
            raise Sur2ValidationError("矩阵行列包含空白或无效条目")
        result.append({
            **copy.deepcopy(value),
            "open": _bool(value.get("open", value.get("allow_text"))),
            "code": str(value["code"] if value.get("code") not in (None, "") else index + 1),
            "label": str(value.get("label") or value.get("title")).strip()
        })
    if len({v["code"] for v in result}) != len(result):
        raise Sur2ValidationError("矩阵行列编号重复")
    return result


def normalize_questionnaire(source: dict[str, Any], *, source_text: str = "") -> dict[str, Any]:
    """校验大模型输出并补齐业务缺省值"""
    if not isinstance(source, dict):
        raise Sur2ValidationError("问卷 JSON 顶层必须是对象")
    data = copy.deepcopy(source)
    questionnaire_meta = data.get("questionnaire") if isinstance(data.get("questionnaire"), dict) else {}
    title = str(data.get("title") or questionnaire_meta.get("title") or "未命名问卷").strip()
    raw_questions = data.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        raise Sur2ValidationError("questions 必须是非空数组")

    questions: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_questions, start=1):
        if not isinstance(raw, dict):
            raise Sur2ValidationError(f"第 {index} 道题不是 JSON 对象")
        code = _clean_code(raw.get("code"), f"Q{index}")
        if code in seen:
            raise Sur2ValidationError(f"题号重复：{code}")
        seen.add(code)
        question_type = str(raw.get("type") or "").strip()
        question_type = TYPE_ALIASES.get(question_type, question_type)
        if question_type not in TYPE_MAP:
            raise Sur2ValidationError(f"{code} 的题型不支持：{question_type or '未填写'}")
        title_value = str(raw.get("title") or "").strip()
        if not title_value:
            raise Sur2ValidationError(f"{code} 缺少题目标题")

        if raw.get("options") is not None and not isinstance(raw["options"], list):
            raise Sur2ValidationError(f"{code} options 必须是数组")
        options = []
        for option_index, option in enumerate(raw.get("options") or [], start=1):
            if isinstance(option, str):
                option = {"label": option}
            if not isinstance(option, dict) or not str(option.get("label") or "").strip():
                raise Sur2ValidationError(f"{code} 的第 {option_index} 个选项缺少文本")
            options.append(
                {
                    **copy.deepcopy(option),
                    "code": str(option["code"] if option.get("code") not in (None, "") else option_index).strip(),
                    "label": str(option["label"]).strip(),
                    "open": _bool(option.get("open") or option.get("allow_text")),
                    "exclusive": _bool(option.get("exclusive")),
                    "fixed_position": _bool(option.get("fixed_position")),
                    "default_selected": _bool(option.get("default_selected")),
                    "score": option.get("score", 0),
                    "note": str(option.get("note") or ""),
                }
            )

        rows = raw.get("rows") or raw.get("items") or raw.get("sub_questions") or []
        columns = raw.get("columns") or []

        if question_type.startswith("matrix_"):
            if not rows and options and columns:
                rows = options
                options = []
            elif rows and not columns and options:
                columns = options
                options = []
            elif question_type == "matrix_text" and not columns and (rows or options):
                rows = rows or options
                options = []
                columns = [{"code": "1", "label": "填空", "open": True}]
            if not rows or not columns:
                raise Sur2ValidationError(f"{code} 矩阵缺少 rows 或 columns，禁止改变题型")
        if question_type in {"single_choice", "multiple_choice", "ranking", "mixed_single_choice", "mixed_multiple_choice"} and not options:
            raise Sur2ValidationError(f'{code} 缺少原文选项，禁止补造默认选项')
        if len({o["code"] for o in options}) != len(options):
            raise Sur2ValidationError(f"{code} 选项编号重复")

        for field in ("validation", "randomization"):
            if raw.get(field) is not None and not isinstance(raw[field], dict):
                raise Sur2ValidationError(f"{code} {field} 必须是对象")
        validation = raw.get("validation") if isinstance(raw.get("validation"), dict) else {}
        if question_type in {"single_choice", "mixed_single_choice"}:
            validation.setdefault("min_selections", 1 if _bool(raw.get("required")) else 0)
            validation.setdefault("max_selections", 1)
        elif question_type in {"multiple_choice", "mixed_multiple_choice", "ranking", "matrix_multiple_choice"}:
            validation.setdefault("min_selections", 1 if _bool(raw.get("required")) else 0)
            validation.setdefault("max_selections", len(options) or len(columns))
        else:
            validation.setdefault("min_selections", 0)
            validation.setdefault("max_selections", 0)

        questions.append(
            {
                **copy.deepcopy(raw),
                "code": code,
                "type": question_type,
                "sur2_category": TYPE_MAP[question_type],
                "title": title_value,
                "type_label": raw.get("type_label") or question_type,
                "category": str(raw.get("category") or ""),
                "tip": str(raw.get("tip") or raw.get("note") or ""),
                "note": str(raw.get("note") or raw.get("tip") or ""),
                "required": _bool(raw.get("required")),
                "options": options,
                "rows": _normalize_axis(rows),
                "columns": _normalize_axis(columns),
                "validation": validation,
                "randomization": raw.get("randomization") if isinstance(raw.get("randomization"), dict) else {},
                "logic": _normalize_logic(raw.get("logic")),
                "raw_text": str(raw.get("raw_text") or ""),
                "needs_confirmation": _bool(raw.get("needs_confirmation")),
            }
        )

    codes = {q["code"] for q in questions}
    questions_by_code = {q["code"]: q for q in questions}
    for question in questions:
        for logic in question["logic"]:
            if logic["kind"] not in {"note", "display", "option_display", "jump", "terminate"}:
                raise Sur2ValidationError(f"{question['code']} 包含无法识别的逻辑类型：{logic['kind']}")
            condition = logic.get("when")
            if logic["kind"] != "note" and not condition:
                raise Sur2ValidationError(f"{question['code']} 的 {logic['kind']} 逻辑缺少结构化 when 条件")
            for ref in _condition_refs(condition):
                if ref not in codes:
                    raise Sur2ValidationError(f"{question['code']} 的逻辑引用了不存在的题目：{ref}")
            if condition:
                _resolve_condition_options(condition, questions_by_code, question["code"])
            if logic['kind'] == 'option_display':
                if question['type'] not in ('single_choice','multiple_choice','mixed_single_choice','mixed_multiple_choice'):
                    raise Sur2ValidationError('选项显示仅支持普通单选／多选')
                matches = [i for i,o in enumerate(question['options'],1) if str(o['code']) == str(logic.get('option_code'))]
                if len(matches) != 1:
                    raise Sur2ValidationError('选项显示目标不存在或不唯一')
                logic['sur2_option_index'] = matches[0]
            target = logic.get("target")
            if logic["kind"] == "jump" and not target:
                raise Sur2ValidationError(f"{question['code']} 的 jump 逻辑缺少 target")
            if target and _clean_code(target, "") not in codes:
                raise Sur2ValidationError(f"{question['code']} 的跳转目标不存在：{target}")

    return {
        **data,
        "schema_version": SCHEMA_VERSION,
        "title": title,
        "questionnaire": {
            **questionnaire_meta,
            "title": title,
            "description": str(questionnaire_meta.get("description") or data.get("description") or ""),
            "welcome_text": str(questionnaire_meta.get("welcome_text") or ""),
            "end_text": str(questionnaire_meta.get("end_text") or ""),
        },
        "variables": data.get("variables") if isinstance(data.get("variables"), list) else [],
        "questions": questions,
        "warnings": data.get("warnings") if isinstance(data.get("warnings"), list) else [],
    }


def validate_exportable(data: dict[str, Any]):
    """检查问卷数据是否满足结构化闭环与逻辑完备性"""
    def reject(msg): raise Sur2ValidationError(msg)
    allowed_root = {'schema_version', 'title', 'description', 'questionnaire', 'variables', 'questions', 'warnings', 'source_coverage', 'rules', 'source_document', 'fidelity_audit', 'needs_confirmation', 'unresolved_rules'}
    unknown = [k for k, v in data.items() if k not in allowed_root and v not in (None, '', [], {})]
    if unknown:
        reject('问卷包含未实现的全局字段：' + ','.join(unknown))
    for q in data.get('questions', []):
        code = q['code']
        if q['type'].startswith('matrix_') and q.get('options'):
            reject(f'{code} 矩阵题包含未使用的 options')
        elif (q.get('rows') or q.get('columns')) and not q['type'].startswith('matrix_'):
            reject(f'{code} 非矩阵题包含未使用的行列')
        if q.get('needs_confirmation'):
            reject(f'{code} 存在待确认逻辑，需先核实')
