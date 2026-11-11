"""Select safe, source-backed final repairs after the full questionnaire links.

The LLM is never asked to invent a correction merely because a generic review
issue exists.  It is invoked only for local question structure that can be
re-extracted from cited DOCX blocks; flow and unsupported-platform semantics
remain in RuleMap/validation output.
"""
from __future__ import annotations

from backend.app.schemas.questionnaire import QuestionnaireData
from backend.app.services.survey_semantics import inspect_questionnaire


LOCAL_STRUCTURE_CODES = frozenset({
    'MISSING_OPTIONS',
    'MISSING_MATRIX',
    'TYPE_OPTIONS_CONFLICT',
})


def final_repair_candidates(data: QuestionnaireData) -> list[dict[str, object]]:
    """Return deterministic, source-backed local defects eligible for LLM repair."""
    issues_by_question: dict[str, list] = {}
    for issue in inspect_questionnaire(data):
        if issue.blocking and issue.questionId and issue.code in LOCAL_STRUCTURE_CODES:
            issues_by_question.setdefault(issue.questionId, []).append(issue)

    candidates = []
    for question in data.questions:
        issues = []
        for issue in issues_by_question.get(question.id, []):
            # Some extraction-time MISSING_OPTIONS notices become obsolete after
            # shared-table association.  Do not spend an LLM repair call on a
            # questionnaire whose final linked structure is already complete.
            if issue.code == 'MISSING_OPTIONS' and question.options:
                continue
            if issue.code == 'MISSING_MATRIX' and question.rows and question.columns:
                continue
            if issue.code == 'TYPE_OPTIONS_CONFLICT' and not (
                question.type == 'number_input' and question.options
            ):
                continue
            issues.append(issue)
        if not issues:
            continue
        source_ids = set(question.sourceIds)
        for issue in issues:
            source_ids.update(issue.sourceIds)
        if not source_ids:
            continue
        candidates.append({
            'questionId': question.id,
            'issueCodes': sorted({issue.code for issue in issues}),
            'sourceIds': sorted(source_ids),
        })
    return candidates
