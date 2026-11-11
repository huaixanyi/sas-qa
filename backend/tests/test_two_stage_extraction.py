import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from backend.app.services.parser.extraction_contract import (
    TypeClassificationResult,
    question_type_plan_schema,
)
from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult


def block(index, text):
    return TopologyBlock(f'B{index:04d}', 'paragraph', text, f'body/p{index}', index)


def make_topology(blocks):
    text = '\n'.join(item.text for item in blocks)
    return TopologyResult(blocks, text, text, len(text), len(blocks), 0)


def test_type_classification_schema_requires_primary_question_evidence():
    item = question_type_plan_schema()['$defs']['TypeClassificationQuestion']

    assert set(item['required']) >= {'code', 'type', 'sourceIds', 'captureKind'}
    assert item['additionalProperties'] is False


def test_numeric_with_coded_bands_is_a_supported_classifier_capture_kind():
    result = TypeClassificationResult.model_validate({
        'questions': [{
            'code': 'AS2',
            'type': 'single_choice',
            'captureKind': 'numeric_with_coded_band',
            'sourceIds': ['B0012', 'B0014'],
        }],
    })

    assert result.questions[0].captureKind == 'numeric_with_coded_band'


def test_pipeline_classifies_each_semantic_chunk_before_detail_extraction(monkeypatch):
    from backend.app.core.config import settings
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    from backend.app.services.parser.semantic_chunker import SemanticChunker
    import backend.app.services.parser.llm_pipeline as llm_pipeline

    doc = make_topology([block(1, 'Q1. 品牌？（单选）'), block(2, '甲 1'),
                         block(3, 'Q2. 年龄？（填空）')])
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-only')
    monkeypatch.setattr(SemanticChunker, 'MAX_SINGLE_PASS_TOKENS', 0)
    monkeypatch.setattr(SemanticChunker, 'TARGET_CHUNK_TOKENS', 1)
    monkeypatch.setattr(llm_pipeline, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    classifier = AsyncMock(side_effect=[
        {'questions': [{'code': 'Q1', 'type': 'single_choice', 'captureKind': 'simple', 'sourceIds': ['B0001']}]},
        {'questions': [{'code': 'Q2', 'type': 'number_input', 'captureKind': 'simple', 'sourceIds': ['B0003']}]},
    ])
    extractor = AsyncMock(side_effect=[
        {'title': '问卷', 'questions': [{'id': 'Q1', 'code': 'Q1', 'type': 'text', 'title': '品牌？',
            'sourceIds': ['B0001'], 'options': [{'code': '1', 'label': '甲', 'sourceIds': ['B0002']}]}]},
        {'questions': [{'id': 'Q2', 'code': 'Q2', 'type': 'single_choice', 'title': '年龄？',
            'sourceIds': ['B0003']} ]},
    ])
    rule_extractor = AsyncMock(side_effect=[
        {'rules': [{'sourceQuestionCode': 'Q1', 'targetQuestionCode': 'Q2', 'action': 'show',
                    'outcome': None, 'when': {'op': 'eq', 'questionId': 'Q1', 'value': '1', 'children': []},
                    'rawText': 'Q1 选 1 显示 Q2', 'sourceIds': ['B0001']}], 'unresolvedSemantics': []},
        {'rules': [], 'unresolvedSemantics': [{
            'kind': 'loop', 'sourceQuestionCode': 'Q1', 'targetQuestionCode': 'Q2',
            'rawText': 'Q2 按 Q1 选项回圈', 'sourceIds': ['B0003'],
        }]},
    ])
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', classifier)
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', extractor)
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', rule_extractor)

    result = asyncio.run(LLMPipeline.parse(doc, 'sample.docx'))

    assert classifier.await_count == 2
    assert extractor.await_count == 2
    assert rule_extractor.await_count == 2
    assert [question.type for question in result.questions] == ['single_choice', 'number_input']
    assert result.questions[0].logicRules[0].targetQuestionId == 'q-2'
    assert result.unresolvedSemantics[0].kind == 'loop'
    assert result.unresolvedSemantics[0].sourceIds == ['B0003']
    assert any(issue.code == 'UNSUPPORTED_LOOP' and issue.questionId == 'q-1'
               for issue in result.issues)
    assert 'Q2. 年龄' not in extractor.await_args_list[0].kwargs['prompt_content']


def test_choice_type_with_source_backed_options_is_not_saved_empty(monkeypatch):
    from backend.app.core.config import settings
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    import backend.app.services.parser.llm_pipeline as llm_pipeline

    doc = make_topology([block(1, 'AS7. 最近购买哪个品牌？（单选）'), block(2, '海信 1 | 东芝 2')])
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-only')
    monkeypatch.setattr(llm_pipeline, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': [{
        'code': 'AS7', 'type': 'single_choice', 'captureKind': 'simple', 'sourceIds': ['B0001', 'B0002'],
    }]}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(return_value={'questions': [{
        'id': 'AS7', 'code': 'AS7', 'type': 'single_choice', 'title': '最近购买哪个品牌？',
        'sourceIds': ['B0001', 'B0002'], 'options': [],
    }]}))
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'rules': [], 'unresolvedSemantics': [],
    }))

    result = asyncio.run(LLMPipeline.parse(doc, 'brand.docx'))

    assert any(issue.code == 'MISSING_OPTIONS' and issue.questionId == 'q-1'
               for issue in result.issues)


def test_numeric_with_coded_bands_keeps_codes_as_choice_and_reports_composite_capture(monkeypatch):
    from backend.app.core.config import settings
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    import backend.app.services.parser.llm_pipeline as llm_pipeline

    doc = make_topology([block(1, 'AS2. 您今年周岁是？'), block(2, '18岁以下 1 | 18-20岁 2')])
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-only')
    monkeypatch.setattr(llm_pipeline, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': [{
        'code': 'AS2', 'type': 'single_choice', 'captureKind': 'numeric_with_coded_band',
        'sourceIds': ['B0001', 'B0002'],
    }]}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(return_value={'questions': [{
        'id': 'AS2', 'code': 'AS2', 'type': 'number_input', 'title': '您今年周岁是？',
        'sourceIds': ['B0001'], 'options': [{'code': '1', 'label': '18岁以下', 'sourceIds': ['B0002']}],
    }]}))
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'rules': [], 'unresolvedSemantics': [],
    }))

    result = asyncio.run(LLMPipeline.parse(doc, 'age.docx'))

    assert result.questions[0].type == 'single_choice'
    assert any(issue.code == 'UNSUPPORTED_COMPOSITE_CAPTURE' for issue in result.issues)


def test_pipeline_reports_real_chunk_progress_for_each_llm_phase(monkeypatch):
    from backend.app.core.config import settings
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    from backend.app.services.parser.semantic_chunker import SemanticChunker
    import backend.app.services.parser.llm_pipeline as llm_pipeline

    doc = make_topology([block(1, 'Q1. 品牌？（单选）'), block(2, '甲 1'),
                         block(3, 'Q2. 年龄？（填空）')])
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-only')
    monkeypatch.setattr(SemanticChunker, 'MAX_SINGLE_PASS_TOKENS', 0)
    monkeypatch.setattr(SemanticChunker, 'TARGET_CHUNK_TOKENS', 1)
    monkeypatch.setattr(llm_pipeline, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'rules': [], 'unresolvedSemantics': [],
    }))
    events = []

    asyncio.run(LLMPipeline.parse(doc, 'sample.docx', progress_callback=events.append))

    assert any(event['detailStage'] == 'type_classification'
               and event['completedChunks'] == 1 and event['totalChunks'] == 2
               for event in events)
    assert any(event['detailStage'] == 'content_extraction'
               and event['completedChunks'] == 2 and event['totalChunks'] == 2
               for event in events)
    assert any(event['detailStage'] == 'rule_extraction'
               and event['completedChunks'] == 2 and event['totalChunks'] == 2
               for event in events)
    assert events[-1]['detailStage'] == 'logic_linking'
