from backend.app.services.parser.extraction_contract import SemanticAuditResult
from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult
from backend.tests.test_real_survey_acceptance import realistic_survey


def _topology():
    return TopologyResult([
        TopologyBlock('B1', 'paragraph', 'Q1 不愿意结束', 'body/p1', 1),
        TopologyBlock('B2', 'paragraph', 'AS4 品牌', 'body/p2', 2),
    ], '', '', 8, 2, 0)


def test_audit_patch_rejects_unknown_source_and_rule_reference():
    from backend.app.services.parser.audit_patch_validator import validate_audit_patch

    audit = SemanticAuditResult.model_validate({
        'verdict': 'repair_required',
        'findings': [{'code': 'ROUTE_REVERSED', 'message': 'bad', 'questionCode': 'Q1', 'sourceIds': ['B404'], 'blocking': True}],
        'questionRepairs': [],
        'ruleMapPatch': {
            'replaceQuestionCodes': ['Q1'],
            'rules': [{'sourceQuestionCode': 'Q1', 'targetQuestionCode': 'Q404', 'action': 'jump_to', 'outcome': None,
                       'when': {'op': 'eq', 'questionId': 'Q404', 'value': '1', 'children': []},
                       'rawText': 'x', 'sourceIds': ['B404']}],
            'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
        },
    })

    result = validate_audit_patch(realistic_survey(), _topology(), audit)

    assert result.valid is False
    assert 'UNKNOWN_SOURCE_ID:B404' in result.errors
    assert 'UNKNOWN_QUESTION_CODE:Q404' in result.errors


def test_audit_patch_accepts_source_backed_terminal_rule():
    from backend.app.services.parser.audit_patch_validator import validate_audit_patch

    audit = SemanticAuditResult.model_validate({
        'verdict': 'repair_required', 'findings': [], 'questionRepairs': [],
        'ruleMapPatch': {
            'replaceQuestionCodes': ['Q1'],
            'rules': [{'sourceQuestionCode': 'Q1', 'targetQuestionCode': None, 'action': 'terminate', 'outcome': 'refusal',
                       'when': {'op': 'eq', 'questionId': 'Q1', 'value': '3', 'children': []},
                       'rawText': '拒访结束', 'sourceIds': ['B1']}],
            'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
        },
    })

    assert validate_audit_patch(realistic_survey(), _topology(), audit).valid is True
