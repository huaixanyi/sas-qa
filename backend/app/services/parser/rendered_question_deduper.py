"""Merge a DOCX question heading with its immediately following rendered copy.

Some CATI/CAPI Word templates write a question twice: first as the canonical
heading containing mandatory/programmer notes, then again inside a form/table
where the actual response options are printed.  The two fragments are not two
questions.  This module joins only the narrow, observable pattern so that an
intentional repeated question is never silently removed.
"""

from __future__ import annotations

import copy
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Tuple

from .topology_extractor import TopologyResult


_RESPONSE_TYPES = {'single_choice', 'multiple_choice', 'rating', 'ranking', 'nps', 'matrix'}
_TYPE_SUFFIX = re.compile(
    r'[（(]\s*(?:单选(?:题)?|多选(?:题)?|填空(?:题)?|数值(?:题)?|矩阵(?:题)?|量表(?:题)?|排序(?:题)?|评分(?:题)?)\s*[）)]',
    re.IGNORECASE,
)
_LEADING_RENDER_MARK = re.compile(r'^\s*[□☐☑○●◇◆]\s*')
_LEADING_CODE = re.compile(r'^\s*(?:[A-Za-z]+\s*[-_]?\s*\d+[A-Za-z0-9_-]*)\s*[.．、:：]?\s*')
_TITLE_PUNCTUATION = re.compile(r'[\s，,。.!！?？；;：:、（）()【】\[\]"“”‘’\'`]+')


def _normalise_code(question: Dict[str, Any]) -> str:
    return str(question.get('code') or '').strip().upper()


def _title_fingerprint(value: Any) -> str:
    title = unicodedata.normalize('NFKC', str(value or ''))
    title = _LEADING_RENDER_MARK.sub('', title)
    title = _LEADING_CODE.sub('', title)
    title = _TYPE_SUFFIX.sub('', title)
    return _TITLE_PUNCTUATION.sub('', title).lower()


def _source_positions(topology: TopologyResult) -> Dict[str, int]:
    return {block.id: block.order_index for block in topology.blocks}


def _unique(values: Iterable[Any]) -> List[Any]:
    result: List[Any] = []
    seen = set()
    for value in values:
        marker = str(value)
        if marker and marker not in seen:
            result.append(value)
            seen.add(marker)
    return result


def _has_response_payload(question: Dict[str, Any]) -> bool:
    if str(question.get('type') or '') not in _RESPONSE_TYPES:
        return False
    if question.get('options'):
        return True
    return bool(question.get('rows')) and bool(question.get('columns'))


def _continuation_is_adjacent(primary: Dict[str, Any], duplicate: Dict[str, Any], positions: Dict[str, int]) -> bool:
    primary_positions = [positions[source_id] for source_id in primary.get('sourceIds') or [] if source_id in positions]
    duplicate_positions = [positions[source_id] for source_id in duplicate.get('sourceIds') or [] if source_id in positions]
    if not primary_positions or not duplicate_positions:
        return False
    # A blank paragraph or a table wrapper can sit between the two visual
    # fragments.  Any larger distance is treated as a potentially real repeat.
    return 0 < min(duplicate_positions) - max(primary_positions) <= 3


def _merge_text(primary: Any, duplicate: Any) -> Any:
    left, right = str(primary or '').strip(), str(duplicate or '').strip()
    if not left:
        return duplicate
    if not right or right in left:
        return primary
    if left in right:
        return duplicate
    return left + '\n' + right


def _merge_list(primary: Any, duplicate: Any) -> List[Any]:
    result = copy.deepcopy(primary or [])
    seen = {repr(item) for item in result}
    for item in duplicate or []:
        if repr(item) not in seen:
            result.append(copy.deepcopy(item))
            seen.add(repr(item))
    return result


def _merge_question(primary: Dict[str, Any], duplicate: Dict[str, Any]) -> Dict[str, Any]:
    merged = copy.deepcopy(primary)
    merged['sourceIds'] = _unique([*(primary.get('sourceIds') or []), *(duplicate.get('sourceIds') or [])])
    merged['isRequired'] = bool(primary.get('isRequired')) or bool(duplicate.get('isRequired'))
    for field in ('interviewerInstruction', 'rawText'):
        merged[field] = _merge_text(primary.get(field), duplicate.get(field))
    for field in ('options', 'rows', 'columns', 'logicRules', 'textBindings', 'mutexPairs'):
        merged[field] = _merge_list(primary.get(field), duplicate.get(field))
    for field in ('description', 'matrixType', 'minSelect', 'maxSelect', 'minValue', 'maxValue', 'minScore', 'maxScore'):
        if merged.get(field) is None or merged.get(field) == '':
            if duplicate.get(field) is not None and duplicate.get(field) != '':
                merged[field] = copy.deepcopy(duplicate[field])
    return merged


def merge_rendered_question_duplicates(
    questions: List[Dict[str, Any]], topology: TopologyResult,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return de-duplicated questions and source-linked merge audit events.

    A candidate must be immediately adjacent in the document, have the same
    source code, type and normalised wording, and carry response content that
    the preceding question lacks.  These guards make the transformation safe
    for true repeated/longitudinal questions with the same wording.
    """
    positions = _source_positions(topology)
    result: List[Dict[str, Any]] = []
    events: List[Dict[str, Any]] = []
    index = 0
    while index < len(questions):
        primary = questions[index]
        if index + 1 >= len(questions):
            result.append(primary)
            index += 1
            continue
        duplicate = questions[index + 1]
        same_identity = (
            _normalise_code(primary)
            and _normalise_code(primary) == _normalise_code(duplicate)
            and primary.get('type') == duplicate.get('type')
            and _title_fingerprint(primary.get('title')) == _title_fingerprint(duplicate.get('title'))
        )
        should_merge = (
            same_identity
            and not _has_response_payload(primary)
            and _has_response_payload(duplicate)
            and _continuation_is_adjacent(primary, duplicate, positions)
        )
        if not should_merge:
            result.append(primary)
            index += 1
            continue
        merged = _merge_question(primary, duplicate)
        result.append(merged)
        events.append({
            'primaryId': str(primary.get('id') or ''),
            'duplicateId': str(duplicate.get('id') or ''),
            'code': _normalise_code(primary),
            'sourceIds': merged['sourceIds'],
        })
        index += 2
    return result, events
