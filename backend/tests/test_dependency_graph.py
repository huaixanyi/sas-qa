from backend.app.schemas.questionnaire import LogicRule, Question, TextBinding
from backend.app.services.parser.dependency_graph import review_dependencies


def test_global_dependency_review_flags_forward_binding_and_backward_jump():
    q1 = Question(id='q-1', number=1, type='text', title='One')
    q2 = Question(id='q-2', number=2, type='text', title='Two', textBindings=[
        TextBinding(placeholder='x', sourceQuestionId='q-2', sourceIds=['B2']),
    ], logicRules=[LogicRule(targetQuestionId='q-1', action='jump_to', sourceIds=['B2'])])

    codes = {issue.code for issue in review_dependencies([q1, q2])}

    assert {'FORWARD_REFERENCE', 'UNSUPPORTED_BACKWARD_JUMP'} <= codes


def test_global_dependency_review_flags_a_cross_reference_cycle():
    q1 = Question(id='q-1', number=1, type='text', title='One', textBindings=[
        TextBinding(placeholder='[Q2]', sourceQuestionId='q-2', sourceIds=['B1']),
    ])
    q2 = Question(id='q-2', number=2, type='text', title='Two', textBindings=[
        TextBinding(placeholder='[Q1]', sourceQuestionId='q-1', sourceIds=['B2']),
    ])

    codes = {issue.code for issue in review_dependencies([q1, q2])}

    assert 'CIRCULAR_DEPENDENCY' in codes


def test_pipeline_links_rulemap_edge_owned_by_another_chunk(monkeypatch):
    """A RuleMap emitted with chunk 2 may be owned by Q1 in chunk 1."""
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    from backend.app.services.parser.semantic_chunker import SemanticChunker
    from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult

    one = TopologyBlock('B1', 'paragraph', 'Q1 是否继续', 'body/p1', 1)
    two = TopologyBlock('B2', 'paragraph', 'Q2 追问', 'body/p2', 2)
    topology = TopologyResult([one, two], '', '', 4, 2, 0)
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test')
    monkeypatch.setattr(SemanticChunker, 'plan_chunks', lambda _: [
        SimpleNamespace(blocks=[one], prefix_skeleton='', index=0),
        SimpleNamespace(blocks=[two], prefix_skeleton='', index=1),
    ])
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(side_effect=[
        {'title': 'x', 'questions': [dict(id='model1', code='Q1', number=1, type='single_choice',
          title='继续？', sourceIds=['B1'], options=[dict(id='o1', code='1', label='是', sourceIds=['B1'])])]},
        {'title': 'x', 'questions': [dict(id='model2', code='Q2', number=2, type='text', title='追问', sourceIds=['B2'])]},
    ]))
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', AsyncMock(side_effect=[
        {'rules': [], 'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': []},
        {'rules': [dict(sourceQuestionCode='Q1', targetQuestionCode='Q2', action='show',
                        when=dict(op='eq', questionId='Q1', value='1'), rawText='Q1=1 显示 Q2', sourceIds=['B2'])],
         'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': []},
    ]))
    data = asyncio.run(LLMPipeline.parse(topology, 'cross-chunk.docx'))
    assert data.questions[0].logicRules[0].targetQuestionId == data.questions[1].id
