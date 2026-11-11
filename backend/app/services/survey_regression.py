"""Deterministic runtime snapshots for post-repair survey-flow regression checks."""
from __future__ import annotations

from dataclasses import dataclass

from backend.app.schemas.questionnaire import QuestionnaireData
from backend.app.services.survey_flow import evaluate_survey


@dataclass(frozen=True)
class CriticalPathSnapshot:
    paths: dict[str, tuple[str | None, tuple[str, ...], tuple[str, ...]]]


@dataclass(frozen=True)
class CriticalPathComparison:
    errors: list[str]
    differences: list[str]


def critical_path_snapshot(data: QuestionnaireData, limit: int = 80) -> CriticalPathSnapshot:
    """Exercise each selectable branch with deterministic preceding answers."""
    defaults = {}
    for question in data.questions:
        if question.options:
            defaults[question.id] = question.options[0].code
    paths = {}
    for question in data.questions:
        for option in question.options or []:
            if len(paths) >= limit:
                return CriticalPathSnapshot(paths)
            answers = dict(defaults)
            answers[question.id] = option.code
            result = evaluate_survey(data, answers)
            paths[f'{question.code or question.id}={option.code}'] = (
                result.get('outcome'), tuple(result.get('activeQuestionIds') or ()), tuple(result.get('errors') or ()),
            )
    return CriticalPathSnapshot(paths)


def compare_critical_paths(before: CriticalPathSnapshot, after_data: QuestionnaireData) -> CriticalPathComparison:
    """Record changed branches; hard-fail only newly invalid executable paths."""
    after = critical_path_snapshot(after_data)
    errors = sorted({message for _, _, messages in after.paths.values() for message in messages})
    differences = []
    for key, old in before.paths.items():
        new = after.paths.get(key)
        if new and new != old:
            differences.append(f'{key}: {old[0] or "continue"} -> {new[0] or "continue"}')
    return CriticalPathComparison(errors=errors, differences=differences)
