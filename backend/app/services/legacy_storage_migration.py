"""Idempotently import records created while the MySQL fallback used SQLite."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class LegacySnapshot:
    usernames_by_owner_id: dict[str, str]
    records: list[dict[str, Any]]
    questionnaires: list[dict[str, Any]]
    documents: list[dict[str, Any]]


@dataclass
class PreparedLegacyImport:
    records: list[dict[str, Any]]
    questionnaires: list[dict[str, Any]]
    documents: list[dict[str, Any]]


def prepare_legacy_import(
    snapshot: LegacySnapshot,
    *,
    target_owners_by_username: dict[str, str],
    existing_record_ids: set[str],
) -> PreparedLegacyImport:
    """Select new records and remap their owner IDs through stable usernames."""
    records: list[dict[str, Any]] = []
    imported_record_ids: set[str] = set()
    owner_ids_by_record_id: dict[str, str] = {}

    for record in snapshot.records:
        record_id = str(record['id'])
        if record_id in existing_record_ids:
            continue
        username = snapshot.usernames_by_owner_id.get(str(record.get('owner_id') or ''))
        target_owner_id = target_owners_by_username.get(username or '')
        if not target_owner_id:
            continue
        copied = dict(record)
        copied['owner_id'] = target_owner_id
        records.append(copied)
        imported_record_ids.add(record_id)
        owner_ids_by_record_id[record_id] = target_owner_id

    questionnaires = [
        dict(questionnaire)
        for questionnaire in snapshot.questionnaires
        if str(questionnaire.get('record_id') or '') in imported_record_ids
    ]
    documents = []
    for document in snapshot.documents:
        record_id = str(document.get('record_id') or '')
        target_owner_id = owner_ids_by_record_id.get(record_id)
        if not target_owner_id:
            continue
        copied = dict(document)
        copied['owner_id'] = target_owner_id
        documents.append(copied)

    return PreparedLegacyImport(records, questionnaires, documents)
