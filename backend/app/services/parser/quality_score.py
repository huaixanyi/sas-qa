"""Transparent, deterministic quality indicators for a generated questionnaire."""
from __future__ import annotations

from backend.app.schemas.questionnaire import QuestionnaireData


def calculate_quality_score(data: QuestionnaireData) -> dict[str, int | float]:
    questions = data.questions or []
    cited = sum(1 for item in questions if item.sourceIds)
    source_coverage = round(100 * cited / len(questions)) if questions else 0
    blocking = sum(1 for issue in data.issues if issue.blocking)
    unresolved = len(data.unresolvedSemantics)
    repairs = sum(1 for item in data.extractionArtifacts.repairAttempts if item.status == 'succeeded')
    executable = max(0, 100 - min(100, unresolved * 12 + blocking * 8))
    overall = max(0, min(100, round(source_coverage * 0.45 + executable * 0.55 - repairs * 2)))
    return {
        'overall': overall, 'sourceCoverage': source_coverage,
        'executableCompleteness': executable, 'blockingIssueCount': blocking,
        'unresolvedSemanticCount': unresolved, 'automaticRepairCount': repairs,
    }
