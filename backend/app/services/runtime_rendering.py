"""Render linked answer bindings with simulated answers without mutating a survey."""
from __future__ import annotations

import copy

from backend.app.schemas.questionnaire import Question


def _source_question(questions: list[Question], reference: str) -> Question | None:
    matches = [question for question in questions if question.id == reference or question.code == reference]
    return matches[0] if len(matches) == 1 else None


def _selected_labels(question: Question, answer) -> list[str]:
    selected = answer if isinstance(answer, list) else [answer]
    values = {str(value) for value in selected if value is not None}
    return [option.label for option in question.options or [] if option.id in values or option.code in values]


def _binding_value(binding, questions: list[Question], answers: dict) -> str:
    source = _source_question(questions, binding.sourceQuestionId)
    if not source:
        return binding.placeholder
    answer = answers.get(source.id)
    if answer is None:
        return ''
    kind = binding.valueType
    if kind == 'answer':
        if source.type in ('single_choice', 'multiple_choice', 'rating', 'nps'):
            labels = _selected_labels(source, answer)
            return '、'.join(labels) if labels else str(answer)
        return str(answer)
    if kind in ('option_label', 'option_input'):
        option = next((item for item in source.options or []
                       if item.id == binding.optionCode or item.code == binding.optionCode), None)
        if not option:
            return binding.placeholder
        if kind == 'option_label':
            return option.label
        if isinstance(answer, dict):
            return str(answer.get(option.code, answer.get(option.id, '')))
        return str(answer) if str(answer) in {option.id, option.code} else ''
    if kind == 'row_answer':
        if not isinstance(answer, dict):
            return ''
        row = next((item for item in source.rows or []
                    if item.id == binding.rowCode or item.code == binding.rowCode), None)
        value = answer.get(row.code if row else binding.rowCode, answer.get(row.id if row else binding.rowCode))
        column = next((item for item in source.columns or []
                       if item.id == str(value) or item.code == str(value)), None)
        return column.label if column else ('' if value is None else str(value))
    return binding.placeholder


def render_question(question: Question, questions: list[Question], answers: dict) -> dict:
    """Return respondent-facing text after substituting resolved prior answers."""
    rendered = {'title': question.title, 'description': question.description, 'options': [], 'rows': [], 'columns': []}
    replacements = {binding.placeholder: _binding_value(binding, questions, answers)
                    for binding in question.textBindings or []}
    def replace(value: str | None) -> str | None:
        if value is None:
            return None
        result = value
        for placeholder, actual in replacements.items():
            result = result.replace(placeholder, actual)
        return result
    rendered['title'] = replace(question.title)
    rendered['description'] = replace(question.description)
    for name in ('options', 'rows', 'columns'):
        rendered[name] = [
            {**item.model_dump(), 'label': replace(item.label)}
            for item in getattr(question, name) or []
        ]
    return copy.deepcopy(rendered)
