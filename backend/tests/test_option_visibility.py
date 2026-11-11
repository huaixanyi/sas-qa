import pytest
from backend.app.schemas.questionnaire import QuestionnaireData, QuestionnaireMetadata, Question, QuestionOption, ConditionExpression
from backend.app.services.survey_flow import evaluate_survey
from backend.app.services.survey_semantics import inspect_questionnaire
from backend.app.services.sur2.sur2_exporter import export_sur2_bytes, questionnaire_data_to_sur2_dict


def survey():
    def condition(codes):
        return dict(op='all',children=[dict(op='eq',questionId='AS7',value='10'),dict(op='in',questionId='AS3',value=codes)])
    return QuestionnaireData(id='v',title='型号',createdAt='',updatedAt='',totalQuestions=4,
        metadata=QuestionnaireMetadata(originalFileName='v.docx',fileSize='1',parserMode='llm'), questions=[
        Question(id='user',code='AS3',number=1,type='single_choice',title='用户',options=[QuestionOption(id=f'u{i}',code=str(i),label=str(i)) for i in range(2,7)]),
        Question(id='brand',code='AS7',number=2,type='single_choice',title='品牌',options=[QuestionOption(id='b',code='10',label='品牌甲'),QuestionOption(id='c',code='20',label='品牌乙')]),
        Question(id='model',code='AS8',number=3,type='single_choice',title='型号', options=[
            QuestionOption(id='old',code='101',label='老型号',visibleWhen=condition(['2','3']),outcome='screenout'),
            QuestionOption(id='new',code='205',label='新型号',visibleWhen=condition(['4','5','6'])),
            QuestionOption(id='none',code='999',label='以上没有')]),
        Question(id='end',number=4,type='text',title='意见')])


def test_combined_visibility_and_changed_answer_invalidates_old_route():
    data=survey()
    first=evaluate_survey(data,{'user':'u2','brand':'b','model':'old'})
    assert first['visibleOptions']['model'] == ['old','none']
    assert first['outcome'] == 'screenout'
    changed=evaluate_survey(data,{'user':'u4','brand':'b','model':'old'})
    assert changed['visibleOptions']['model'] == ['new','none']
    assert changed['answers']['model'] is None
    assert changed['outcome'] is None
    assert changed['active'][-1].id == 'end'
    assert evaluate_survey(data,{})['visibleOptions']['model'] == ['none']


def test_multichoice_removes_only_hidden_options():
    data=survey(); data.questions[2].type='multiple_choice'
    result=evaluate_survey(data,{'user':'4','brand':'10','model':['101','205','999']})
    assert result['answers']['model'] == ['205','999']
    assert result['outcome'] is None


@pytest.mark.parametrize('source',['AS8','end','missing'])
def test_invalid_option_dependency_is_blocked(source):
    data=survey()
    data.questions[2].options[0].visibleWhen=ConditionExpression(op='answered',questionId=source)
    assert any(i.code == 'INVALID_OPTION_VISIBILITY' for i in inspect_questionnaire(data))


def test_missing_catalog_is_not_an_answer_option():
    data=survey();data.questions[2].options[0].label='详见附件型号列表'
    assert any(i.code == 'MISSING_OPTION_CATALOG' for i in inspect_questionnaire(data))


def test_export_compiles_option_positions_initialization_and_clear_selection(tmp_path):
    import xml.etree.ElementTree as ET
    from backend.app.services.sur2.msxml_convert import decode_name
    from backend.tests.test_sur2_export import run_java_validator
    path=tmp_path/'visibility.sur2';path.write_bytes(export_sur2_bytes(survey()))
    root=ET.fromstring(path.read_bytes())
    scripts=[{k:decode_name(v) for k,v in item.attrib.items()} for item in root.find('ScriptVOs')]
    options=[s for s in scripts if s.get('scriptType') == 'Initialize' and '#Q3-1-D#' in s.get('thenExpression','')]
    assert len(options) == 1
    assert '#Q3-1-S#=FALSE' in options[0]['thenExpression']
    assert '#Q3-1-D#=FALSE' in options[0]['elseExpression']
    assert '#Q2-1-S#' in options[0]['ifExpression']
    assert '#Q1-1-S#' in options[0]['ifExpression']
    assert '#Q3-101-' not in str(scripts)
    assert not any('#Q3-3-D#' in s.get('expression','') for s in scripts)
    result=run_java_validator(path)
    assert result.returncode == 0,result.stdout+result.stderr
    assert 'ROUND-TRIP RE-EXPORT & RE-PARSE 100% SUCCESSFUL!' in result.stdout


def test_invalid_condition_permissive_export_retains_source_and_pending():
    data=survey();data.questions[2].options[0].visibleWhen=ConditionExpression(op='answered',questionId='missing')
    converted=questionnaire_data_to_sur2_dict(data,allow_unresolved=True)
    assert converted['source_document']
    assert converted['unresolved_rules']


def test_export_route_conditions_ignore_stale_hidden_answers():
    converted=questionnaire_data_to_sur2_dict(survey())
    rule=next(r for r in converted['questions'][2]['logic'] if r['kind']=='terminate')
    def evaluate(node,answers):
        if 'constant' in node: return node['constant']
        if 'all' in node: return all(evaluate(c,answers) for c in node['all'])
        if 'any' in node: return any(evaluate(c,answers) for c in node['any'])
        answer=answers.get(node['question_code'])
        if node['operator']=='answered': return answer is not None
        if node['operator']=='not_answered': return answer is None
        selected=answer==node['option_code']
        return selected if node['operator']=='selected' else not selected
    for user in ['2','3','4','5','6',None]:
        for brand in ['10','20',None]:
            answers={'Q1':user,'Q2':brand,'Q3':'101'}
            assert evaluate(rule['when'],answers) == (user in ['2','3'] and brand=='10')


def test_pipeline_keeps_option_conditions_and_remaps_original_ids(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.parser import llm_pipeline
    from backend.tests.test_context_builder import topology,block
    candidate=survey().model_dump()
    condition=candidate['questions'][2]['options'][0]['visibleWhen']
    condition['children'][0]['questionId']='brand'
    monkeypatch.setattr(settings,'OPENAI_API_KEY','mock-only')
    monkeypatch.setattr(llm_pipeline,'AsyncOpenAI',lambda **kwargs:SimpleNamespace(close=AsyncMock()))
    call=AsyncMock(return_value=candidate)
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(llm_pipeline.LLMPipeline,'_extract_chunk',call)
    monkeypatch.setattr(llm_pipeline.LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'rules': [], 'textBindings': [], 'unresolvedSemantics': [],
        'optionVisibilityRules': [dict(ownerQuestionCode='AS8', optionCode='101',
            when=dict(op='all', children=[dict(op='eq', questionId='AS7', value='10'),
                dict(op='in', questionId='AS3', value=['2', '3'])]),
            rawText='品牌与用户类型筛选型号', sourceIds=['B0001'])],
    }))
    result=asyncio.run(llm_pipeline.LLMPipeline.parse(topology([block(1,'题目与型号附表')]),'v.docx'))
    condition=result.questions[2].options[0].visibleWhen
    assert condition.children[0].questionId=='q-2'
    assert condition.children[1].questionId=='q-1'
    assert call.await_count==1
    assert any(r['kind']=='option_display' for r in questionnaire_data_to_sur2_dict(result,allow_unresolved=True)['questions'][2]['logic'])


def test_empty_choices_report_and_matrix_condition_not_accepted():
    data=survey();data.questions[2].options.pop()
    assert any('没有可显示' in e for e in evaluate_survey(data,{})['errors'])
    data.questions[2].type='matrix'
    assert any(i.code=='INVALID_OPTION_VISIBILITY' for i in inspect_questionnaire(data))


def test_option_visibility_in_strict_extraction_schema():
    from backend.app.services.parser.extraction_contract import extraction_schema
    schema=extraction_schema()['$defs']['QuestionOption']
    assert 'visibleWhen' in schema['properties'] and 'visibleWhen' in schema['required']
