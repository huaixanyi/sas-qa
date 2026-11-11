from docx import Document

from backend.app.schemas.questionnaire import Question, ReviewIssue
from backend.app.services.parser.topology_extractor import TopologyExtractor
from backend.app.services.parser.shared_options import resolve_shared_options


def test_shared_table_uses_each_questions_column(tmp_path):
    doc = Document()
    table = doc.add_table(rows=4, cols=4)
    grid = [['品牌', 'AS4-首提及', 'AS5-无提示', 'AS6-提示后'],
            ['海信', '1', '11', '21'], ['其他，请注明', '96', '96', '96'],
            ['不知道', '99', '99', '']]
    for row, values in zip(table.rows, grid):
        for cell, value in zip(row.cells, values):
            cell.text = value
    path = tmp_path / 'shared.docx'
    doc.save(path)
    topology = TopologyExtractor.extract_from_docx(path)
    assert topology.blocks[0].table_morphology == 'shared_options'
    questions = [Question(id=f'q-{i}', code=f'AS{i}', number=i,
                          title='品牌？', type='single_choice') for i in (4, 5, 6)]
    issues = [ReviewIssue(code='MISSING_OPTIONS', questionId='AS4', message='缺少选项'),
              ReviewIssue(code='UNSUPPORTED_LOOP', questionId='AS5', message='自动回圈未支持')]
    resolve_shared_options(questions, topology, issues)
    assert [[o.code for o in q.options] for q in questions] == [['1', '96', '99'], ['11', '96', '99'], ['21', '96']]
    assert questions[0].options[0].label == '海信'
    assert questions[0].options[1].hasInput
    assert questions[0].options[0].sourceIds == ['B0001']
    assert not issues[0].blocking
    assert issues[1].blocking


def test_no_binding_without_explicit_unique_code():
    from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult
    block = TopologyBlock('B1', 'table', '', 'body/tbl1', 1,
                          raw_data={'rows': [['品牌', 'AS4', 'AS5'], ['海信', '1', '1']]})
    topology = TopologyResult([block], '', '', 0, 0, 1)
    q = Question(id='q1', number=1, title='品牌？', type='single_choice')
    resolve_shared_options([q], topology, [])
    assert not q.options


def test_full_document_merge_resolves_missing_but_keeps_mixed_blocker(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    from backend.app.services.parser.semantic_chunker import SemanticChunker
    from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult

    heading = TopologyBlock('B1', 'paragraph', 'AS4.品牌？', 'body/p1', 1)
    table = TopologyBlock('B2', 'table', '共享品牌表', 'body/tbl1', 2,
        raw_data={'rows': [['品牌', 'AS4-首提及', 'AS5-无提示'], ['海信', '1', '2']]})
    topology = TopologyResult([heading, table], '', '', 20, 1, 1)
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test-only')
    monkeypatch.setattr(SemanticChunker, 'plan_chunks', lambda _: [
        SimpleNamespace(blocks=[heading], prefix_skeleton='', index=0),
        SimpleNamespace(blocks=[table], prefix_skeleton='', index=1)])
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(side_effect=[
        {'questions': [{'id': 'AS4', 'code': 'AS4', 'title': '品牌？',
                        'type': 'single_choice', 'sourceIds': ['B1']}],
         'issues': [
             {'code': 'MISSING_OPTIONS', 'questionId': 'AS4', 'message': '缺少选项'},
             {'code': 'MISSING_OPTIONS', 'questionId': 'AS4',
              'message': '未提供品牌列表；AS5自动回圈AS4题选项'}]},
        {'questions': []}]))
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'rules': [], 'unresolvedSemantics': [],
    }))
    data = asyncio.run(LLMPipeline.parse(topology, 'shared.docx'))
    assert data.questions[0].options[0].label == '海信'
    assert data.issues[0].code == 'SHARED_OPTIONS_RESOLVED'
    assert not data.issues[0].blocking
    assert data.issues[1].blocking
    assert '选项列表不再缺失' in data.issues[1].message
    link = data.extractionArtifacts.questionDetails[0].sharedOptionLinks[0]
    assert link.tableSourceId == 'B2'
    assert link.columnIndex == 1
