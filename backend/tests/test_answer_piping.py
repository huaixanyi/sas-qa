import pytest

from backend.app.schemas.questionnaire import Question, QuestionnaireData, QuestionnaireMetadata
from backend.app.services.answer_piping import attach_text_bindings
from backend.app.services.survey_semantics import inspect_questionnaire
from backend.app.services.sur2.sur2_exporter import questionnaire_data_to_sur2_dict, export_sur2_bytes


def survey(source_type='single_choice', binding=None):
    marker = '【插入AS4题答案】'
    return QuestionnaireData(id='piping', title='答案引用', createdAt='', updatedAt='', totalQuestions=3,
        metadata=QuestionnaireMetadata(originalFileName='piping.docx', fileSize='1', parserMode='llm'),
        questions=[Question(id='contact', code='S0', number=1, type='text', title='姓名'),
            Question(id='brand', code='AS4', number=2, type=source_type, title='品牌',
                options=[dict(id='a', code='10', label='甲'),dict(id='b', code='99', label='其他', hasInput=True)]),
            Question(id='follow', code='AS5', number=3, type='text', title=f'对{marker}的评价',
                textBindings=[binding] if binding else [])])


def test_legacy_marker_maps_source_code_to_export_position_without_mutation():
    data = survey()
    before = data.model_dump()
    result = questionnaire_data_to_sur2_dict(data)
    assert result['questions'][2]['title'] == '对#Q2-V#的评价'
    assert data.model_dump() == before


def test_llm_literal_marker_creates_a_missing_variable_binding_and_compiles():
    """A formal marker is sufficient evidence even when RuleMap omitted it."""
    data = survey()
    data.questions[2].title = '您最近购买的（插入 AS4 题答案）品牌是什么型号？'

    attach_text_bindings(data)

    binding = data.questions[2].textBindings[0]
    assert binding.placeholder == '（插入 AS4 题答案）'
    assert binding.sourceQuestionId == 'AS4'
    assert binding.valueType == 'answer'
    assert questionnaire_data_to_sur2_dict(data)['questions'][2]['title'] == '您最近购买的#Q2-V#品牌是什么型号？'


@pytest.mark.parametrize('marker', ['【引用AS4答案】', '[代入 AS4 回答]', '(带入AS4的答案)', '［插入第 AS4 题答案］'])
def test_common_literal_answer_marker_variants_compile(marker):
    data = survey()
    data.questions[2].title = f'对{marker}的评价'

    assert questionnaire_data_to_sur2_dict(data)['questions'][2]['title'] == '对#Q2-V#的评价'


@pytest.mark.parametrize('marker,expected', [
    ('【插入AS4选中的第2项】', '#Q2-2#'),
    ('（引用 AS4 其他项填写内容）', '#Q2-2-V#'),
])
def test_literal_reference_parser_compiles_option_title_and_other_input(marker, expected):
    data = survey()
    data.questions[2].title = f'您刚才的回答：{marker}'

    assert questionnaire_data_to_sur2_dict(data)['questions'][2]['title'] == f'您刚才的回答：{expected}'


def test_literal_reference_parser_compiles_matrix_row_answer():
    from backend.app.schemas.questionnaire import QuestionOption

    data = survey('matrix')
    data.questions[1].rows = [
        QuestionOption(id='r1', code='R1', label='第一行'),
        QuestionOption(id='r3', code='R3', label='第三行'),
    ]
    data.questions[1].columns = [QuestionOption(id='c1', code='1', label='好')]
    data.questions[2].title = '第 3 行回答为【插入AS4第3行答案】'

    assert questionnaire_data_to_sur2_dict(data)['questions'][2]['title'] == '第 3 行回答为#Q2.2-V#'


def test_export_rejects_malformed_embedded_sur2_variable():
    from backend.app.services.sur2.schema_validator import Sur2ValidationError

    data = survey()
    data.questions[2].title = '无效变量 #Q0-V#'

    with pytest.raises(Sur2ValidationError, match='无效 SUR2 答卷对象引用'):
        questionnaire_data_to_sur2_dict(data)


@pytest.mark.parametrize('kind,extra,expected', [
    ('answer', {}, '#Q2-V#'),
    ('option_label', {'optionCode':'99'}, '#Q2-2#'),
    ('option_input', {'optionCode':'99'}, '#Q2-2-V#'),
])
def test_binding_uses_positions_not_business_codes(kind, extra, expected):
    data = survey(binding=dict(placeholder='【插入AS4题答案】', sourceQuestionId='brand', valueType=kind, **extra))
    assert questionnaire_data_to_sur2_dict(data)['questions'][2]['title'] == f'对{expected}的评价'


def test_matrix_row_uses_row_position():
    from backend.app.schemas.questionnaire import QuestionOption
    data = survey('matrix', dict(placeholder='【插入AS4题答案】', sourceQuestionId='AS4', valueType='row_answer', rowCode='R10'))
    data.questions[1].rows = [QuestionOption(id='r1',code='R1',label='一'),QuestionOption(id='r2',code='R10',label='二')]
    data.questions[1].columns = [QuestionOption(id='c1',code='5',label='好')]
    assert questionnaire_data_to_sur2_dict(data)['questions'][2]['title'] == '对#Q2.2-V#的评价'


@pytest.mark.parametrize('source,kind,extra,code', [
    ('missing', 'answer', {}, 'INVALID_TEXT_BINDING'),
    ('follow', 'answer', {}, 'INVALID_TEXT_BINDING'),
    ('brand', 'option_input', {'optionCode':'10'}, 'INVALID_TEXT_BINDING'),
    ('brand', 'option_label', {'optionCode':'404'}, 'INVALID_TEXT_BINDING'),
])
def test_invalid_binding_is_blocked_but_permissive_export_preserves_original(source,kind,extra,code):
    data = survey(binding=dict(placeholder='【插入AS4题答案】', sourceQuestionId=source,valueType=kind,**extra))
    assert any(i.code == code for i in inspect_questionnaire(data))
    with pytest.raises(ValueError):
        questionnaire_data_to_sur2_dict(data)
    result = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
    assert result['questions'][2]['title'] == data.questions[2].title
    assert result['source_document']
    assert result['warnings']


def test_multichoice_answer_marker_uses_documented_answer_variable():
    data=survey('multiple_choice')
    assert not any(i.code == 'UNSUPPORTED_TEXT_BINDING' for i in inspect_questionnaire(data))
    result=questionnaire_data_to_sur2_dict(data)
    assert result['questions'][2]['title'] == '对#Q2-V#的评价'


def test_option_label_and_description_are_compiled_together():
    data=survey()
    q=data.questions[2]
    q.description='您选了【插入AS4题答案】'
    q.type='single_choice'
    from backend.app.schemas.questionnaire import QuestionOption
    q.options=[QuestionOption(id='f',code='1',label='继续使用【插入AS4题答案】')]
    result=questionnaire_data_to_sur2_dict(data)['questions'][2]
    assert result['tip'] == '您选了#Q2-V#'
    assert result['options'][0]['label'] == '继续使用#Q2-V#'


def test_ambiguous_source_and_conflicting_bindings_do_not_compile():
    data=survey()
    data.questions[0].code='brand'
    data.questions[2].title='【引用brand答案】'
    assert any(i.code == 'INVALID_TEXT_BINDING' for i in inspect_questionnaire(data))
    data=survey(binding=dict(placeholder='【插入AS4题答案】',sourceQuestionId='brand'))
    duplicate=data.questions[2].textBindings[0].model_copy(update={'sourceQuestionId':'contact'})
    data.questions[2].textBindings.append(duplicate)
    result=questionnaire_data_to_sur2_dict(data,allow_unresolved=True)
    assert result['questions'][2]['title'] == data.questions[2].title


def test_export_xml_roundtrip(tmp_path):
    import xml.etree.ElementTree as ET
    from backend.app.services.sur2.msxml_convert import decode_name
    from backend.tests.test_sur2_export import run_java_validator
    path=tmp_path/'piping.sur2'
    path.write_bytes(export_sur2_bytes(survey()))
    root=ET.fromstring(path.read_bytes())
    target=next(q for q in root.find('Question2VOs') if q.get('questionNo') == 'Q3')
    assert decode_name(target.get('title')) == '对#Q2-V#的评价'
    result=run_java_validator(path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'ROUND-TRIP RE-EXPORT & RE-PARSE 100% SUCCESSFUL!' in result.stdout


def test_pipeline_preserves_binding_and_remaps_unique_model_id(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.parser import llm_pipeline
    from backend.tests.test_context_builder import topology, block
    candidate=survey(binding=dict(placeholder='【插入AS4题答案】', sourceQuestionId='brand')).model_dump()
    doc=topology([block(1,'AS4. 品牌'), block(2,'AS5. 对【插入AS4题答案】的评价')])
    monkeypatch.setattr(settings,'OPENAI_API_KEY','mock-only')
    monkeypatch.setattr(llm_pipeline,'AsyncOpenAI',lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    call=AsyncMock(return_value=candidate)
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(llm_pipeline.LLMPipeline,'_extract_chunk',call)
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'rules': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
        'textBindings': [dict(ownerQuestionCode='AS5', fieldPath='title', placeholder='【插入AS4题答案】',
                              sourceQuestionCode='AS4', valueType='answer', rawText='答案带入', sourceIds=['B0001'])],
    }))
    result=asyncio.run(llm_pipeline.LLMPipeline.parse(doc,'piping.docx'))
    assert result.questions[2].textBindings[0].sourceQuestionId == 'q-2'
    assert questionnaire_data_to_sur2_dict(result,allow_unresolved=True)['questions'][2]['title'] == '对#Q2-V#的评价'
    assert call.await_count == 1


def test_pipeline_creates_rulemap_binding_for_literal_marker_missed_by_llm(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.parser import llm_pipeline
    from backend.tests.test_context_builder import topology, block

    candidate = survey().model_dump()
    candidate['questions'][2]['title'] = '对（插入AS4题答案）的评价'
    doc = topology([block(1, 'AS4. 品牌'), block(2, 'AS5. 对（插入AS4题答案）的评价')])
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'mock-only')
    monkeypatch.setattr(llm_pipeline, 'AsyncOpenAI', lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_extract_chunk', AsyncMock(return_value=candidate))
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'rules': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [], 'textBindings': [],
    }))

    result = asyncio.run(llm_pipeline.LLMPipeline.parse(doc, 'piping.docx'))

    assert result.extractionArtifacts.ruleMap.textBindings[0]['sourceQuestionCode'] == 'AS4'
    assert result.extractionArtifacts.ruleMap.textBindings[0]['sourceIds'] == ['B0002']
    assert result.questions[2].textBindings[0].sourceQuestionId == 'q-2'
    assert questionnaire_data_to_sur2_dict(result, allow_unresolved=True)['questions'][2]['title'] == '对#Q2-V#的评价'


def test_literal_marker_semantics_are_preserved_in_synthesized_rulemap():
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    from backend.tests.test_context_builder import topology, block

    bindings = []
    LLMPipeline._synthesize_literal_text_bindings(
        [{
            'code': 'AS8', 'title': '展示【插入AS7选中的第2项】及（引用AS7第3行答案）',
            'sourceIds': ['B0008'], 'options': [], 'rows': [], 'columns': [],
        }],
        bindings,
        topology=topology([block(8, 'AS8. 展示插入内容')]),
        question_map=[],
    )

    assert [(item['valueType'], item['optionCode'], item['rowCode']) for item in bindings] == [
        ('option_label', '2', None), ('row_answer', None, '3'),
    ]


def test_source_coverage_includes_binding_evidence():
    from backend.app.services.survey_semantics import attach_source_coverage
    from backend.tests.test_context_builder import topology, block
    data=survey(binding=dict(placeholder='【插入AS4题答案】',sourceQuestionId='AS4',sourceIds=['B0002']))
    for q in data.questions:
        q.sourceIds=['B0001']
    result=attach_source_coverage(data,topology([block(1,'题目'),block(2,'插入规则')]))
    assert not any(b.kind == 'unclassified' for b in result.contentBlocks)


def test_nested_dynamic_labels_are_not_compiled():
    data=survey()
    data.questions[1].options[0].label='【插入S0答案】'
    assert any(i.code == 'UNSUPPORTED_TEXT_BINDING' for i in inspect_questionnaire(data))
    result=questionnaire_data_to_sur2_dict(data,allow_unresolved=True)
    assert result['questions'][2]['title'] == data.questions[2].title


def test_overlapping_markers_and_removed_marker_require_revision():
    from backend.app.schemas.questionnaire import TextBinding
    data=survey(binding=dict(placeholder='【插入AS4题答案】',sourceQuestionId='AS4'))
    data.questions[2].textBindings.append(TextBinding(placeholder='AS4', sourceQuestionId='S0'))
    result=questionnaire_data_to_sur2_dict(data,allow_unresolved=True)
    assert result['questions'][2]['title'] == data.questions[2].title
    assert len([i for i in result['warnings'] if i['code'] == 'INVALID_TEXT_BINDING']) == 2
    data.questions[2].title='不含占位符'
    assert any(i.code == 'INVALID_TEXT_BINDING' for i in inspect_questionnaire(data))


def test_forward_reference_and_plain_dictionary_validation():
    data=survey()
    data.questions[0].title='【插入AS4答案】'
    assert any(i.code == 'INVALID_TEXT_BINDING' and i.questionId == 'contact' for i in inspect_questionnaire(data))
    raw={'title':data.title,'questions':[q.model_dump() for q in data.questions]}
    with pytest.raises(ValueError):
        questionnaire_data_to_sur2_dict(raw)
    assert questionnaire_data_to_sur2_dict(raw,allow_unresolved=True)['warnings']


def test_schema_exposes_bindings_and_strict_optional_fields():
    from backend.app.services.parser.extraction_contract import extraction_schema
    schema=extraction_schema()['$defs']
    assert 'textBindings' in schema['Question']['required']
    assert set(schema['TextBinding']['required']) == set(schema['TextBinding']['properties'])
    assert schema['TextBinding']['additionalProperties'] is False


@pytest.mark.parametrize('ids,reference', [(['AS4','brand','follow'],'AS4'), (['q-1','q-1','follow'],'q-1')])
def test_pipeline_does_not_turn_ambiguous_original_ids_into_valid_generated_ids(monkeypatch,ids,reference):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.parser import llm_pipeline
    from backend.tests.test_context_builder import topology, block
    candidate=survey(binding=dict(placeholder='【插入AS4题答案】',sourceQuestionId=reference)).model_dump()
    for q,qid in zip(candidate['questions'],ids):
        q['id']=qid
    monkeypatch.setattr(settings,'OPENAI_API_KEY','mock-only')
    monkeypatch.setattr(llm_pipeline,'AsyncOpenAI',lambda **kwargs: SimpleNamespace(close=AsyncMock()))
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(llm_pipeline.LLMPipeline,'_extract_chunk',AsyncMock(return_value=candidate))
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'rules': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
        'textBindings': [dict(ownerQuestionCode='AS5', fieldPath='title', placeholder='【插入AS4题答案】',
                              sourceQuestionCode=reference, valueType='answer', rawText='答案带入', sourceIds=['B0001'])],
    }))
    result=asyncio.run(llm_pipeline.LLMPipeline.parse(topology([block(1,'题目')]),'piping.docx'))
    assert any(i.code == 'INVALID_TEXT_BINDING' for i in inspect_questionnaire(result))
    converted=questionnaire_data_to_sur2_dict(result,allow_unresolved=True)
    assert converted['questions'][2]['title'] == candidate['questions'][2]['title']
