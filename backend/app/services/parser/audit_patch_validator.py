"""Deterministic guardrails for source-backed semantic-audit patches."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from backend.app.schemas.questionnaire import QuestionnaireData
from backend.app.services.parser.extraction_contract import SemanticAuditResult
from backend.app.services.parser.topology_extractor import TopologyResult
from backend.app.services.survey_conditions import leaves


@dataclass(frozen=True)
class PatchValidation:
    errors: list[str]

    @property
    def valid(self) -> bool:
        return not self.errors


def _known_source_ids(topology: TopologyResult) -> set[str]:
    return {block.id for block in [*topology.blocks, *getattr(topology, 'story_blocks', [])]}


def _known_question_codes(data: QuestionnaireData) -> set[str]:
    return {value.upper() for question in data.questions for value in (question.id, question.code or '') if value}


def _require_sources(errors: list[str], source_ids: Iterable[str], known: set[str]) -> None:
    values = list(source_ids or [])
    if not values:
        errors.append('MISSING_SOURCE_IDS')
    for source_id in values:
        if source_id not in known:
            errors.append(f'UNKNOWN_SOURCE_ID:{source_id}')


def validate_audit_patch(data: QuestionnaireData, topology: TopologyResult, audit: SemanticAuditResult) -> PatchValidation:
    """Reject LLM patches not anchored to real blocks and globally known questions."""
    errors: list[str] = []
    sources, codes = _known_source_ids(topology), _known_question_codes(data)
    owners = {item.upper() for item in audit.ruleMapPatch.replaceQuestionCodes}
    for finding in audit.findings:
        _require_sources(errors, finding.sourceIds, sources)
        if finding.questionCode and finding.questionCode.upper() not in codes:
            errors.append(f'UNKNOWN_QUESTION_CODE:{finding.questionCode.upper()}')
    for repair in audit.questionRepairs:
        if repair.code.upper() not in codes:
            errors.append(f'UNKNOWN_QUESTION_CODE:{repair.code.upper()}')
        _require_sources(errors, repair.sourceIds, sources)
        for items in (repair.options, repair.rows, repair.columns):
            for item in items:
                _require_sources(errors, item.sourceIds, sources)
    for rule in audit.ruleMapPatch.rules:
        if rule.sourceQuestionCode.upper() not in owners or rule.sourceQuestionCode.upper() not in codes:
            errors.append(f'UNKNOWN_QUESTION_CODE:{rule.sourceQuestionCode.upper()}')
        if rule.targetQuestionCode and rule.targetQuestionCode.upper() not in codes:
            errors.append(f'UNKNOWN_QUESTION_CODE:{rule.targetQuestionCode.upper()}')
        _require_sources(errors, rule.sourceIds, sources)
        if rule.when:
            for leaf in leaves(rule.when):
                if (leaf.questionId or '').upper() not in codes:
                    errors.append(f'UNKNOWN_QUESTION_CODE:{str(leaf.questionId).upper()}')
    for binding in audit.ruleMapPatch.textBindings:
        for code in (binding.ownerQuestionCode, binding.sourceQuestionCode):
            if code.upper() not in codes:
                errors.append(f'UNKNOWN_QUESTION_CODE:{code.upper()}')
        _require_sources(errors, binding.sourceIds, sources)
    for visibility in audit.ruleMapPatch.optionVisibilityRules:
        if visibility.ownerQuestionCode.upper() not in owners or visibility.ownerQuestionCode.upper() not in codes:
            errors.append(f'UNKNOWN_QUESTION_CODE:{visibility.ownerQuestionCode.upper()}')
        _require_sources(errors, visibility.sourceIds, sources)
        for leaf in leaves(visibility.when):
            if (leaf.questionId or '').upper() not in codes:
                errors.append(f'UNKNOWN_QUESTION_CODE:{str(leaf.questionId).upper()}')
    for item in audit.ruleMapPatch.unresolvedSemantics:
        _require_sources(errors, item.sourceIds, sources)
        for code in (item.sourceQuestionCode, item.targetQuestionCode):
            if code and code.upper() not in codes:
                errors.append(f'UNKNOWN_QUESTION_CODE:{code.upper()}')
    return PatchValidation(sorted(set(errors)))


def validate_staged_questionnaire(data: QuestionnaireData) -> PatchValidation:
    """Check the staged copy before an automatic repair can be committed."""
    from backend.app.services.parser.dependency_graph import review_dependencies
    from backend.app.services.survey_flow import flow_issues
    from backend.app.services.sur2.sur2_exporter import questionnaire_data_to_sur2_dict

    errors = [f'{item.code}:{item.message}' for item in [*flow_issues(data), *review_dependencies(data.questions)] if item.blocking]
    try:
        questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
    except Exception as error:
        errors.append(f'SUR2_COMPILATION_FAILED:{error}')
    return PatchValidation(sorted(set(errors)))
