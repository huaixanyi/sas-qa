import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult
from backend.app.services.parser.semantic_chunker import SemanticChunker
from backend.app.services.parser.context_builder import build_chunk_context


def block(n, text, raw=None, kind='paragraph'):
    return TopologyBlock(f'B{n:04d}', kind, text, f'body/p{n}', n, raw_data=raw)


def topology(blocks):
    text = '\n'.join(b.text for b in blocks)
    return TopologyResult(blocks, text, text, len(text), len(blocks), 0)


def test_direct_forward_and_reverse_dependencies_without_transitive_expansion(monkeypatch):
    blocks = [block(1, 'Q1. Choose brand; jump to Q3'), block(2, 'brand detail'),
              block(3, 'Q2. unrelated'), block(4, 'Q3. If Q1=1 choose; see Q4'),
              block(5, 'complete option details'), block(6, 'Q4. later question')]
    doc = topology(blocks)
    monkeypatch.setattr(SemanticChunker, 'MAX_SINGLE_PASS_TOKENS', 0)
    monkeypatch.setattr(SemanticChunker, 'TARGET_CHUNK_TOKENS', 1)
    chunks = SemanticChunker.plan_chunks(doc)
    assert len(chunks) == 4
    prompt = build_chunk_context(doc, chunks[0].blocks)
    assert 'PRIMARY_BLOCKS' in prompt and 'READ_ONLY_DEPENDENCIES' in prompt
    assert 'complete option details' in prompt
    assert 'Q2. unrelated' not in prompt and 'Q4. later question' not in prompt
    reverse = build_chunk_context(doc, chunks[-1].blocks)
    assert 'Q3. If Q1=1' in reverse and 'Q1. Choose brand' not in reverse


def test_source_ids_and_partial_codes_do_not_become_dependencies():
    blocks = [block(1, 'Q1. See B0002 and Q20'), block(2, 'Q2. private detail')]
    assert 'private detail' not in build_chunk_context(topology(blocks), [blocks[0]])


def test_shared_tables_and_structural_json():
    raw = {'styleId': 'ListQuestion', 'numbering': {'label': 'Q1.', 'numId': 7}}
    rows = [['Brand', 'Q1-first', 'Q3-next'], ['Acme', '1', '21']]
    cells = [{'row': 0, 'col': 0, 'gridSpan': 2, 'vMerge': 'restart'}]
    blocks = [block(1, 'Q1. Brand?', raw), block(2, 'Q2. unrelated'),
              block(3, 'Q3. Brand again?'), block(4, 'shared table',
                  {'rows': rows, 'cells': cells, 'merges': [[0, 0, 0, 1]]}, 'table')]
    prompt = build_chunk_context(topology(blocks), [blocks[0]])
    assert 'shared table' in prompt and 'Q3. Brand again?' not in prompt
    assert json.dumps(raw['numbering'], separators=(',', ':')) in prompt
    assert '"styleId":"ListQuestion"' in prompt
    assert '"gridSpan":2' in prompt and '"vMerge":"restart"' in prompt
    assert 'Q1-first' in prompt and '"sharedFor":["Q1","Q3"]' in prompt


def test_pipeline_uses_semantic_chunks_with_direct_dependencies(monkeypatch):
    from backend.app.core.config import settings
    from backend.app.services.parser import llm_pipeline
    blocks = [block(1, 'Q1. See Q2', {'styleId': 'Question'}), block(2, 'Q2. target details')]
    doc = topology(blocks)
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'mock-only')
    monkeypatch.setattr(SemanticChunker, 'MAX_SINGLE_PASS_TOKENS', 0)
    monkeypatch.setattr(SemanticChunker, 'TARGET_CHUNK_TOKENS', 1)
    monkeypatch.setattr(llm_pipeline, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    classifier = AsyncMock(return_value={'questions': []})
    extractor = AsyncMock(return_value={'title': 'Survey', 'questions': []})
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_classify_chunk', classifier)
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_extract_chunk', extractor)
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={'rules': [], 'unresolvedSemantics': []}))
    asyncio.run(llm_pipeline.LLMPipeline.parse(doc, 'test.docx'))
    assert classifier.await_count == 2
    assert extractor.await_count == 2
    for request in extractor.await_args_list:
        prompt = request.kwargs['prompt_content']
        assert 'READ_ONLY_DEPENDENCIES' in prompt and 'target details' in prompt
        assert '"styleId":"Question"' in prompt
        assert request.kwargs['total_chunks'] == 2


def test_standard_cells_are_compacted_without_losing_table_semantics():
    raw = {
        'rows': [['Brand', 'Code'], ['Acme', '1']],
        'cells': [{'row': 2, 'column': 1, 'text': 'Acme',
                   'location': 'body/tbl1/r2/c1'}],
        'merges': [{'row': 1, 'column': 1, 'columnSpan': 2, 'rowSpan': 1}],
        'paragraphs': [{'row': 2, 'column': 1, 'text': 'Acme',
                        'numbering': {'label': '1.', 'numId': 7}}],
    }
    item = block(1, 'Original table instructions', raw, 'table')
    prompt = build_chunk_context(topology([item]), [item])
    assert 'Original table instructions' in prompt
    assert '"cells"' not in prompt and 'body/tbl1/r2/c1' not in prompt
    assert '"rows":[["Brand","Code"],["Acme","1"]]' in prompt
    assert '"columnSpan":2' in prompt and '"numId":7' in prompt
    assert '"tableCoordinates":"row/column are 1-based"' in prompt
    assert raw['cells'][0]['location'] == 'body/tbl1/r2/c1'


def test_cells_remain_when_rows_are_absent():
    item = block(1, 'table', {'cells': [{'row': 1, 'column': 1, 'text': 'Acme'}],
                              'merges': []}, 'table')
    assert '"cells"' in build_chunk_context(topology([item]), [item])


def test_table_jump_references_include_target_unit():
    blocks = [block(1, 'Q1. Choose'),
              block(2, 'Yes | 1 | jump to Q3',
                    {'rows': [['Yes', '1', 'jump to Q3']]}, 'table'),
              block(3, 'Q2. unrelated'), block(4, 'Q3. target question')]
    prompt = build_chunk_context(topology(blocks), blocks[:2])
    assert 'Q3. target question' in prompt
    assert 'Q2. unrelated' not in prompt


def test_ancestor_container_geometry_is_included():
    item = block(1, 'Q1. Wrapped question',
                 {'containers': [{'location': 'body/tbl1', 'row': 2, 'column': 1,
                                  'merges': [{'row': 2, 'column': 1, 'columnSpan': 2}]}]})
    prompt = build_chunk_context(topology([item]), [item])
    assert '"containers"' in prompt and '"columnSpan":2' in prompt


def test_shared_table_headers_are_not_edges_but_data_references_are():
    blocks = [block(1, 'Q1. Choose'),
              block(2, 'Q1 Q2 Q3', {'rows': [
                  ['Choice', 'Q1', 'Q2'], ['See Q3', '1', '2']]}, 'table'),
              block(3, 'Q2. header only question'), block(4, 'Q3. referenced in data')]
    prompt = build_chunk_context(topology(blocks), blocks[:2])
    assert 'Q3. referenced in data' in prompt
    assert 'Q2. header only question' not in prompt
