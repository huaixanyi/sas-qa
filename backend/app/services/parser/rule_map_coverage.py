"""Semantic coverage gate for explicitly extracted DOCX program blocks."""
from __future__ import annotations

from typing import Any, Iterable

from .program_blocks import extract_program_blocks


def _source_records(records: list[dict[str, Any]], source_id: str) -> list[dict[str, Any]]:
    return [item for item in records if source_id in (item.get('sourceIds') or [])]


def _has_code(record: dict[str, Any], codes: tuple[str, ...], *keys: str) -> bool:
    if not codes:
        return True
    values = {str(record.get(key) or '').upper() for key in keys}
    # Older persisted RuleMaps predate owner-code fields.  Keep them covered
    # by source ID; current structured output always supplies those fields.
    return values == {''} or bool(values.intersection(codes))


def _covered(directive, rule_map: dict[str, Any]) -> bool:
    source_id, kind, codes = directive.source_id, directive.kind, directive.question_codes
    if kind == 'text_binding':
        return any(_has_code(item, codes, 'ownerQuestionCode', 'sourceQuestionCode')
                   for item in _source_records(rule_map.get('textBindings') or [], source_id))
    if kind == 'route':
        return any(item.get('action') in {'jump_to', 'terminate'}
                   and _has_code(item, codes, 'sourceQuestionCode', 'targetQuestionCode')
                   and (not directive.target_question_code or not item.get('targetQuestionCode')
                        or str(item.get('targetQuestionCode')).upper() == directive.target_question_code)
                   and (not directive.has_condition or 'when' not in item or item.get('when') is not None)
                   for item in _source_records(rule_map.get('rules') or [], source_id))
    if kind == 'visibility':
        return any(item.get('action') in {'show', 'hide'} and _has_code(item, codes, 'sourceQuestionCode', 'targetQuestionCode')
                   and (not directive.target_question_code or not item.get('targetQuestionCode')
                        or str(item.get('targetQuestionCode')).upper() == directive.target_question_code)
                   for item in _source_records(rule_map.get('rules') or [], source_id)) or any(
            _has_code(item, codes, 'ownerQuestionCode')
            for item in _source_records(rule_map.get('optionVisibilityRules') or [], source_id)
        )
    return any(item.get('kind') == kind and _has_code(item, codes, 'sourceQuestionCode', 'targetQuestionCode')
               for item in _source_records(rule_map.get('unresolvedSemantics') or [], source_id))


def missing_rule_map_coverage(blocks: Iterable[Any], rule_map: dict[str, Any]) -> list[dict[str, Any]]:
    """Find directives whose action/condition/reference has no RuleMap peer."""
    return [item.as_dict() for item in extract_program_blocks(blocks) if not _covered(item, rule_map)]
