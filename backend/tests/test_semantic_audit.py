import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from backend.app.core.config import settings
from backend.app.schemas.questionnaire import ConditionExpression, RuleMapArtifact
from backend.app.services.parser.extraction_contract import RuleMapResult
from backend.app.services.parser.llm_pipeline import LLMPipeline
from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult
from backend.tests.test_real_survey_acceptance import realistic_survey


def _rule_map():
    return RuleMapResult.model_validate({
        'rules': [
            {'sourceQuestionCode': 'Q1', 'targetQuestionCode': None, 'action': 'terminate', 'outcome': 'callback',
             'when': {'op': 'eq', 'questionId': 'Q1', 'value': '2', 'children': []},
             'rawText': '不方便记录时间后回访结束', 'sourceIds': ['B1']},
            {'sourceQuestionCode': 'Q1', 'targetQuestionCode': None, 'action': 'terminate', 'outcome': 'refusal',
             'when': {'op': 'eq', 'questionId': 'Q1', 'value': '3', 'children': []},
             'rawText': '不愿意结束访问', 'sourceIds': ['B1']},
        ], 'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
    })


def test_semantic_rulemap_patch_replaces_an_owner_without_stale_rules():
    data = realistic_survey()
    mapped = _rule_map()
    data.extractionArtifacts.ruleMap = RuleMapArtifact(
        rules=[item.model_dump() for item in mapped.rules], textBindings=[], optionVisibilityRules=[], unresolvedSemantics=[],
    )
    changed = LLMPipeline._replace_rule_map_owners(data, {
        'replaceQuestionCodes': ['Q1'],
        'rules': [{
            'sourceQuestionCode': 'Q1', 'targetQuestionCode': None, 'action': 'terminate', 'outcome': 'refusal',
            'when': {'op': 'eq', 'questionId': 'Q1', 'value': '3', 'children': []},
            'rawText': '不愿意结束访问', 'sourceIds': ['B1'],
        }], 'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
    })

    assert changed is True
    rules = data.questions[0].logicRules
    assert len(rules) == 1
    assert rules[0].outcome == 'refusal'
    assert rules[0].when.questionId == 'q1'


def test_semantic_audit_confirmed_is_persisted_without_manual_review(monkeypatch):
    import backend.app.services.parser.llm_pipeline as module

    data = realistic_survey()
    topology = TopologyResult([TopologyBlock('B1', 'paragraph', 'Q1=3 拒访结束', 'body/p1', 1)], '', '', 5, 1, 0)
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-key')
    monkeypatch.setattr(module, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    response = SimpleNamespace(usage=SimpleNamespace(prompt_tokens=12, completion_tokens=6, total_tokens=18))
    monkeypatch.setattr(LLMPipeline, '_semantic_audit_call', AsyncMock(return_value=({
        'verdict': 'confirmed', 'findings': [], 'questionRepairs': [],
        'ruleMapPatch': {'replaceQuestionCodes': [], 'rules': [], 'textBindings': [],
                         'optionVisibilityRules': [], 'unresolvedSemantics': []},
    }, response)))

    asyncio.run(LLMPipeline._semantic_audit_and_repair(
        data, topology=topology, file_name='fixture.docx', progress_callback=None,
    ))

    assert data.extractionArtifacts.repairAttempts[-1].status == 'no_change'
    metric = data.extractionArtifacts.pipelineMetrics[-1]
    assert (metric.stage, metric.totalTokens) == ('semantic_audit', 18)


def test_runtime_regression_records_changed_contact_path_without_treating_fix_as_failure():
    from backend.app.services.survey_regression import critical_path_snapshot, compare_critical_paths

    data = realistic_survey()
    before = critical_path_snapshot(data)
    data.questions[0].logicRules = [rule for rule in data.questions[0].logicRules if rule.outcome != 'callback']
    comparison = compare_critical_paths(before, data)

    assert any(item.startswith('Q1=2: callback -> continue') for item in comparison.differences)
    assert comparison.errors == []


def test_semantic_audit_applies_rule_patch_then_verifies(monkeypatch):
    import backend.app.services.parser.llm_pipeline as module

    data = realistic_survey()
    mapped = _rule_map()
    data.extractionArtifacts.ruleMap = RuleMapArtifact(
        rules=[item.model_dump() for item in mapped.rules], textBindings=[], optionVisibilityRules=[], unresolvedSemantics=[],
    )
    topology = TopologyResult([TopologyBlock('B1', 'paragraph', 'Q1=3 不愿意，拒访结束', 'body/p1', 1)], '', '', 5, 1, 0)
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-key')
    monkeypatch.setattr(module, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    response = SimpleNamespace(usage=None)
    repair = {
        'verdict': 'repair_required',
        'findings': [{'code': 'ROUTE_REVERSED', 'message': 'Q1=3 应拒访结束', 'questionCode': 'Q1', 'sourceIds': ['B1'], 'blocking': True}],
        'questionRepairs': [],
        'ruleMapPatch': {
            'replaceQuestionCodes': ['Q1'],
            'rules': [{'sourceQuestionCode': 'Q1', 'targetQuestionCode': None, 'action': 'terminate', 'outcome': 'refusal',
                       'when': {'op': 'eq', 'questionId': 'Q1', 'value': '3', 'children': []},
                       'rawText': '不愿意，拒访结束', 'sourceIds': ['B1']}],
            'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
        },
    }
    confirmed = {'verdict': 'confirmed', 'findings': [], 'questionRepairs': [],
                 'ruleMapPatch': {'replaceQuestionCodes': [], 'rules': [], 'textBindings': [],
                                  'optionVisibilityRules': [], 'unresolvedSemantics': []}}
    call = AsyncMock(side_effect=[(repair, response), (confirmed, response)])
    monkeypatch.setattr(LLMPipeline, '_semantic_audit_call', call)

    asyncio.run(LLMPipeline._semantic_audit_and_repair(
        data, topology=topology, file_name='fixture.docx', progress_callback=None,
    ))

    assert call.await_count == 2, data.extractionArtifacts.repairAttempts[-1].failureReason
    assert data.questions[0].logicRules[0].outcome == 'refusal'
    assert data.extractionArtifacts.repairAttempts[-1].stage == 'semantic_verify'


def test_semantic_audit_rejects_invalid_patch_without_mutating_questionnaire(monkeypatch):
    import backend.app.services.parser.llm_pipeline as module

    data = realistic_survey()
    original_rules = [item.model_dump() for item in data.questions[0].logicRules]
    topology = TopologyResult([TopologyBlock('B1', 'paragraph', 'Q1 不愿意拒访结束', 'body/p1', 1)], '', '', 5, 1, 0)
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-key')
    monkeypatch.setattr(module, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    response = SimpleNamespace(usage=None)
    invalid = {
        'verdict': 'repair_required',
        'findings': [{'code': 'ROUTE_REVERSED', 'message': 'x', 'questionCode': 'Q1', 'sourceIds': ['B404'], 'blocking': True}],
        'questionRepairs': [],
        'ruleMapPatch': {'replaceQuestionCodes': [], 'rules': [], 'textBindings': [],
                         'optionVisibilityRules': [], 'unresolvedSemantics': []},
    }
    monkeypatch.setattr(LLMPipeline, '_semantic_audit_call', AsyncMock(return_value=(invalid, response)))

    asyncio.run(LLMPipeline._semantic_audit_and_repair(
        data, topology=topology, file_name='fixture.docx', progress_callback=None,
    ))

    assert [item.model_dump() for item in data.questions[0].logicRules] == original_rules
    assert data.extractionArtifacts.repairAttempts[-1].status == 'failed'
