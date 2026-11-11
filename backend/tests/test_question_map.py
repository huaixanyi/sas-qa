from backend.app.services.parser.llm_pipeline import LLMPipeline
from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult


def topology():
    blocks = [
        TopologyBlock('B0001', 'paragraph', 'AS8. 品牌？', 'body/p1', 1),
        TopologyBlock('B0002', 'paragraph', '选项', 'body/p2', 2),
        TopologyBlock('B0003', 'paragraph', 'AS9. 年龄？', 'body/p3', 3),
    ]
    return TopologyResult(blocks, '', '', 20, 3, 0)


def test_question_map_derives_primary_boundaries_and_evidence():
    plan, maps, issues = LLMPipeline._validate_question_map(
        {'questions': [{'code': 'AS8', 'type': 'single_choice', 'captureKind': 'simple',
                        'sourceIds': ['B0001', 'B0002'], 'confidence': 0.94,
                        'rationale': '题干标有单选'}]},
        topology(),
        primary_source_ids={'B0001', 'B0002'},
    )

    assert issues == []
    assert plan['questions'][0]['boundaryStartSourceId'] == 'B0001'
    assert maps[0].boundaryEndSourceId == 'B0002'
    assert maps[0].typeEvidenceSourceIds == ['B0001', 'B0002']


def test_question_map_rejects_boundary_outside_primary_source_set():
    _, maps, issues = LLMPipeline._validate_question_map(
        {'questions': [{'code': 'AS8', 'type': 'single_choice', 'captureKind': 'simple',
                        'sourceIds': ['B0001'], 'boundaryStartSourceId': 'B0001',
                        'boundaryEndSourceId': 'B0003', 'confidence': 0.8, 'rationale': '错误边界'}]},
        topology(),
        primary_source_ids={'B0001', 'B0002'},
    )

    assert issues[0]['code'] == 'INVALID_QUESTION_BOUNDARY'
    assert maps[0].boundaryEndSourceId == 'B0001'
