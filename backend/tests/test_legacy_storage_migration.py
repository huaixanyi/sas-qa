from backend.app.services.legacy_storage_migration import LegacySnapshot, prepare_legacy_import


def test_prepare_legacy_import_maps_owner_by_username_and_keeps_related_rows():
    snapshot = LegacySnapshot(
        usernames_by_owner_id={'legacy-admin': 'admin'},
        records=[{'id': 'rec-1', 'owner_id': 'legacy-admin', 'file_name': 'survey.docx'}],
        questionnaires=[{'id': 'q-1', 'record_id': 'rec-1'}],
        documents=[{'id': 'doc-1', 'record_id': 'rec-1', 'owner_id': 'legacy-admin'}],
    )

    prepared = prepare_legacy_import(
        snapshot,
        target_owners_by_username={'admin': 'mysql-admin'},
        existing_record_ids=set(),
    )

    assert prepared.records == [{'id': 'rec-1', 'owner_id': 'mysql-admin', 'file_name': 'survey.docx'}]
    assert prepared.questionnaires == [{'id': 'q-1', 'record_id': 'rec-1'}]
    assert prepared.documents == [{'id': 'doc-1', 'record_id': 'rec-1', 'owner_id': 'mysql-admin'}]


def test_prepare_legacy_import_skips_existing_and_unmapped_records():
    snapshot = LegacySnapshot(
        usernames_by_owner_id={'legacy-admin': 'admin', 'legacy-other': 'other'},
        records=[
            {'id': 'rec-existing', 'owner_id': 'legacy-admin'},
            {'id': 'rec-unmapped', 'owner_id': 'legacy-other'},
        ],
        questionnaires=[
            {'id': 'q-existing', 'record_id': 'rec-existing'},
            {'id': 'q-unmapped', 'record_id': 'rec-unmapped'},
        ],
        documents=[
            {'id': 'doc-existing', 'record_id': 'rec-existing', 'owner_id': 'legacy-admin'},
            {'id': 'doc-unmapped', 'record_id': 'rec-unmapped', 'owner_id': 'legacy-other'},
        ],
    )

    prepared = prepare_legacy_import(
        snapshot,
        target_owners_by_username={'admin': 'mysql-admin'},
        existing_record_ids={'rec-existing'},
    )

    assert prepared.records == []
    assert prepared.questionnaires == []
    assert prepared.documents == []
