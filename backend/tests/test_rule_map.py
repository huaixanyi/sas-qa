import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from backend.app.services.parser.extraction_contract import RuleMapResult
from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult
from backend.app.schemas.questionnaire import QuestionnaireData, Question
from backend.app.services.survey_semantics import inspect_questionnaire


def test_rule_map_preserves_source_backed_route_and_unresolved_loop():
    result = RuleMapResult.model_validate({
        'rules': [{
            'sourceQuestionCode': 'AS6',
            'targetQuestionCode': 'AS8',
            'action': 'jump_to',
            'outcome': None,
            'when': {'op': 'eq', 'questionId': 'AS6', 'value': '1', 'children': []},
            'rawText': '若选择 1，跳至 AS8',
            'sourceIds': ['B0030'],
        }],
        'unresolvedSemantics': [{
            'kind': 'loop',
            'sourceQuestionCode': 'AS5',
            'targetQuestionCode': 'AS4',
            'rawText': 'AS5 自动回圈 AS4 选项',
            'sourceIds': ['B0021'],
        }],
    })

    assert result.rules[0].targetQuestionCode == 'AS8'
    assert result.unresolvedSemantics[0].kind == 'loop'


def test_rule_map_links_answer_binding_and_option_visibility_to_owner_question():
    from backend.app.services.parser.llm_pipeline import LLMPipeline

    detail = {'questions': [{
        'id': 'AS8', 'code': 'AS8', 'type': 'single_choice', 'title': '【插入AS7题答案】的品牌？',
        'options': [{'id': 'as8-1', 'code': '1', 'label': '海信'}], 'sourceIds': ['B0040'],
    }]}
    LLMPipeline._apply_rule_map(detail, {
        'rules': [],
        'textBindings': [{
            'ownerQuestionCode': 'AS8', 'fieldPath': 'title', 'placeholder': '【插入AS7题答案】',
            'sourceQuestionCode': 'AS7', 'valueType': 'answer', 'optionCode': None, 'rowCode': None,
            'rawText': '插入 AS7 答案', 'sourceIds': ['B0040'],
        }],
        'optionVisibilityRules': [{
            'ownerQuestionCode': 'AS8', 'optionCode': '1',
            'when': {'op': 'eq', 'questionId': 'AS7', 'value': '1', 'children': []},
            'rawText': 'AS7=1 时显示海信', 'sourceIds': ['B0041'],
        }],
        'unresolvedSemantics': [],
    })

    assert detail['questions'][0]['textBindings'][0]['sourceQuestionId'] == 'AS7'
    assert detail['questions'][0]['options'][0]['visibleWhen']['questionId'] == 'AS7'


def test_local_repair_runs_only_for_source_backed_missing_choice_options(monkeypatch):
    from backend.app.core.config import settings
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    import backend.app.services.parser.llm_pipeline as llm_pipeline

    blocks = [
        TopologyBlock('B0001', 'paragraph', 'AS4. 品牌？（单选）', 'body/p1', 1),
        TopologyBlock('B0002', 'paragraph', '海信 1；索尼 2', 'body/p2', 2),
    ]
    topology = TopologyResult(blocks, '', '', 20, 2, 0)
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-only')
    monkeypatch.setattr(llm_pipeline, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': [{
        'code': 'AS4', 'type': 'single_choice', 'captureKind': 'simple', 'sourceIds': ['B0001', 'B0002'],
    }]}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(return_value={
        'questions': [{'id': 'AS4', 'code': 'AS4', 'type': 'single_choice', 'title': '品牌？',
                       'sourceIds': ['B0001'], 'options': []}],
        'issues': [{'code': 'MISSING_OPTIONS', 'questionId': 'AS4', 'message': '缺少选项',
                    'sourceIds': ['B0001'], 'blocking': True}],
    }))
    repair = AsyncMock(return_value={
        'code': 'AS4',
        'options': [{'id': 'as4-1', 'code': '1', 'label': '海信', 'sourceIds': ['B0002']}],
        'rows': [], 'columns': [], 'sourceIds': ['B0002'], 'rawText': None, 'issues': [],
    })
    monkeypatch.setattr(LLMPipeline, '_repair_question_chunk', repair)
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'rules': [], 'unresolvedSemantics': [],
    }))

    result = asyncio.run(LLMPipeline.parse(topology, 'brand.docx'))

    assert repair.await_count == 1
    assert result.questions[0].options[0].label == '海信'
    assert not any(issue.code == 'MISSING_OPTIONS' for issue in result.issues)


def test_pipeline_retries_rulemap_when_source_route_is_unmapped(monkeypatch):
    from backend.app.core.config import settings
    from backend.app.services.parser import llm_pipeline
    from backend.app.services.parser.llm_pipeline import LLMPipeline

    blocks = [
        TopologyBlock('B0001', 'paragraph', '若 Q1=1，则跳至 Q2', 'body/p1', 1),
        TopologyBlock('B0002', 'paragraph', 'Q2 追问', 'body/p2', 2),
    ]
    topology = TopologyResult(blocks, '', '', 20, 2, 0)
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-only')
    monkeypatch.setattr(llm_pipeline, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(return_value={
        'questions': [
            {'id': 'Q1', 'code': 'Q1', 'type': 'single_choice', 'title': '继续？', 'sourceIds': ['B0001'],
             'options': [{'id': 'one', 'code': '1', 'label': '继续', 'sourceIds': ['B0001']}]},
            {'id': 'Q2', 'code': 'Q2', 'type': 'text', 'title': '追问', 'sourceIds': ['B0002']},
        ],
    }))
    rule_extract = AsyncMock(side_effect=[
        {'rules': [], 'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': []},
        {'rules': [{'sourceQuestionCode': 'Q1', 'targetQuestionCode': 'Q2', 'action': 'jump_to',
                    'outcome': None, 'when': {'op': 'eq', 'questionId': 'Q1', 'value': '1', 'children': []},
                    'rawText': '若 Q1=1，则跳至 Q2', 'sourceIds': ['B0001']}],
         'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': []},
    ])
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', rule_extract)

    result = asyncio.run(LLMPipeline.parse(topology, 'route.docx'))

    assert rule_extract.await_count == 2
    assert result.questions[0].logicRules[0].targetQuestionId == result.questions[1].id


def test_persisted_unresolved_semantic_remains_source_linked_export_blocker():
    data = QuestionnaireData(
        id='survey', title='Survey', createdAt='2026-09-23T00:00:00', updatedAt='2026-09-23T00:00:00',
        totalQuestions=1, questions=[Question(id='q-1', code='AS5', number=1, type='text', title='Question')],
        unresolvedSemantics=[{
            'kind': 'loop', 'sourceQuestionCode': 'AS5', 'targetQuestionCode': 'AS4',
            'rawText': 'AS5 按 AS4 自动回圈', 'sourceIds': ['B0021'],
        }],
    )

    issue = next(item for item in inspect_questionnaire(data) if item.code == 'UNSUPPORTED_LOOP')

    assert issue.blocking is True
    assert issue.questionId == 'q-1'
    assert issue.sourceIds == ['B0021']


def test_sur2_keeps_persisted_loop_as_manual_rule_when_unresolved_export_allowed():
    from backend.app.services.sur2.sur2_exporter import questionnaire_data_to_sur2_dict

    data = QuestionnaireData(
        id='survey', title='Survey', createdAt='2026-09-23T00:00:00', updatedAt='2026-09-23T00:00:00',
        totalQuestions=1, questions=[Question(id='q-1', code='AS5', number=1, type='text', title='Question')],
        unresolvedSemantics=[{
            'kind': 'loop', 'sourceQuestionCode': 'AS5', 'targetQuestionCode': 'AS4',
            'rawText': 'AS5 按 AS4 自动回圈', 'sourceIds': ['B0021'],
        }],
    )

    exported = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)

    assert exported['unresolved_rules'][0]['kind'] == 'loop'
    assert exported['unresolved_rules'][0]['sourceIds'] == ['B0021']
