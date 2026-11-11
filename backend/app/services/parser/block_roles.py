"""Source-backed non-question block handling.

This module deliberately does not infer a role from a language-specific title.
The LLM role pass supplies the semantic role; local code only validates source
identity, confidence and document order before preserving the original block.
"""

from __future__ import annotations

from typing import Any

from backend.app.schemas.questionnaire import ContentBlock
from .topology_extractor import TopologyResult


NON_QUESTION_ROLES = {'section', 'instruction', 'introduction', 'closing', 'admin', 'unclassified'}
CONTENT_KIND_BY_ROLE = {
    'section': 'section',
    'introduction': 'introduction',
    'closing': 'closing',
    'admin': 'admin',
    'instruction': 'unclassified',
    'unclassified': 'unclassified',
}


def non_question_source_ids(block_roles: list[dict[str, Any]], *, minimum_confidence: float = 0.75) -> set[str]:
    """Return source blocks that the role classifier confidently excludes."""
    return {
        source_id
        for item in block_roles
        if item.get('role') in NON_QUESTION_ROLES
        and float(item.get('confidence') or 0) >= minimum_confidence
        for source_id in item.get('sourceIds') or []
    }


def content_blocks_from_roles(topology: TopologyResult, block_roles: list[dict[str, Any]]) -> list[ContentBlock]:
    """Convert confident role results to ordered source-preserving content blocks."""
    blocks_by_id = {block.id: block for block in topology.blocks}
    result: list[ContentBlock] = []
    seen: set[str] = set()
    for role in block_roles:
        role_name = role.get('role')
        if role_name not in NON_QUESTION_ROLES or float(role.get('confidence') or 0) < 0.75:
            continue
        for source_id in role.get('sourceIds') or []:
            block = blocks_by_id.get(source_id)
            if not block or source_id in seen:
                continue
            seen.add(source_id)
            result.append(ContentBlock(
                id=source_id,
                kind=CONTENT_KIND_BY_ROLE[role_name],
                text=block.text,
                sourceIds=[source_id],
                audience='system' if role_name == 'admin' else 'respondent',
                orderIndex=block.order_index,
            ))
    return sorted(result, key=lambda item: item.orderIndex if item.orderIndex is not None else 0)
