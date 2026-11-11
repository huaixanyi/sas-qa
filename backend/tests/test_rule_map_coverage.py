from types import SimpleNamespace


def block(identifier, text):
    return SimpleNamespace(id=identifier, text=text)


def test_rulemap_coverage_detects_unmapped_source_directives():
    from backend.app.services.parser.rule_map_coverage import missing_rule_map_coverage

    missing = missing_rule_map_coverage([
        block('B1', '若 Q1=1，跳至 Q3'),
        block('B2', 'Q4 自动回圈 Q2 选项'),
        block('B3', '（插入Q1题答案）'),
    ], {'rules': [], 'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': []})

    assert {item['kind'] for item in missing} == {'route', 'loop', 'text_binding'}
    assert {item['sourceIds'][0] for item in missing} == {'B1', 'B2', 'B3'}


def test_rulemap_coverage_accepts_mapped_or_explicitly_unresolved_semantics():
    from backend.app.services.parser.rule_map_coverage import missing_rule_map_coverage

    missing = missing_rule_map_coverage([
        block('B1', '若 Q1=1，跳至 Q3'),
        block('B2', 'Q4 自动回圈 Q2 选项'),
        block('B3', '（插入Q1题答案）'),
    ], {
        'rules': [{'action': 'jump_to', 'sourceIds': ['B1']}],
        'textBindings': [{'sourceIds': ['B3']}],
        'optionVisibilityRules': [],
        'unresolvedSemantics': [{'kind': 'loop', 'sourceIds': ['B2']}],
    })

    assert missing == []


def test_rulemap_coverage_rejects_rule_with_wrong_explicit_target():
    from backend.app.services.parser.rule_map_coverage import missing_rule_map_coverage

    missing = missing_rule_map_coverage([block('B1', '【程序：若 Q1=1，跳至 Q3】')], {
        'rules': [{'sourceQuestionCode': 'Q1', 'targetQuestionCode': 'Q4', 'action': 'jump_to',
                   'when': {'op': 'eq', 'questionId': 'Q1', 'value': '1', 'children': []}, 'sourceIds': ['B1']}],
        'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
    })

    assert missing and missing[0]['targetQuestionCode'] == 'Q3'
