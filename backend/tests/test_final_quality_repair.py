from backend.tests.test_real_survey_acceptance import realistic_survey


def test_final_quality_repair_only_selects_source_backed_local_structure_defects():
    from backend.app.services.parser.quality_repair import final_repair_candidates

    data = realistic_survey()
    data.questions[1].options = []

    candidates = final_repair_candidates(data)

    assert candidates == [{'questionId': 'q2', 'issueCodes': ['MISSING_OPTIONS'], 'sourceIds': ['B2', 'B7']}]


def test_pipeline_final_quality_gate_repairs_matrix_from_function_calling(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    import backend.app.services.parser.llm_pipeline as llm_pipeline
    from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult

    data = realistic_survey()
    data.questions[2].rows = []
    topology = TopologyResult([
        TopologyBlock('B3', 'table', '品牌评价表，行：海信；列：满意', 'body/t1', 1),
    ], '', '', 10, 0, 1)
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-only')
    monkeypatch.setattr(llm_pipeline, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    repair = AsyncMock(return_value={
        'code': 'M1', 'options': [],
        'rows': [{'id': 'r1', 'code': 'R1', 'label': '海信', 'sourceIds': ['B3']}],
        'columns': [{'id': 'c1', 'code': '1', 'label': '满意', 'sourceIds': ['B3']}],
        'sourceIds': ['B3'], 'rawText': None, 'issues': [],
    })
    monkeypatch.setattr(LLMPipeline, '_repair_question_chunk', repair)

    repaired = asyncio.run(LLMPipeline._auto_repair_final_questionnaire(
        data, topology=topology, file_name='matrix.docx', progress_callback=None,
    ))

    assert repaired == 1
    assert repair.await_count == 1
    assert data.questions[2].rows[0].label == '海信'
