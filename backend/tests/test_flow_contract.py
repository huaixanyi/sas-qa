"""Shared execution and export semantics; no database or live model calls."""
import json
from pathlib import Path
import pytest
from backend.app.schemas.questionnaire import QuestionnaireData, Question, LogicRule, ConditionExpression


def form(questions, **kw):
    return QuestionnaireData(id='flow', title='Flow', createdAt='2026-09-20', updatedAt='2026-09-20',
        totalQuestions=len(questions), metadata=dict(parserMode='llm', originalFileName='flow.docx', fileSize='0'),
        questions=questions, **kw)


def test_compound_schema_and_numeric_branch():
    from backend.app.services.survey_flow import evaluate_survey
    data = form([
        dict(id='age', code='A1', number=1, type='number_input', title='年龄'),
        dict(id='buyer', code='B1', number=2, type='single_choice', title='购买过吗',
             options=[dict(id='yes', code='1', label='是'), dict(id='no', code='2', label='否')],
             logicRules=[dict(targetQuestionId='reason', action='show', when=dict(op='all', children=[
                 dict(op='gte', questionId='A1', value=18), dict(op='eq', questionId='B1', value='1')]))]),
        dict(id='reason', number=3, type='text', title='购买原因')])
    assert [q.id for q in evaluate_survey(data, {'age': 18, 'buyer': 'yes'})['active']] == ['age','buyer','reason']
    assert [q.id for q in evaluate_survey(data, {'age': 17, 'buyer': 'yes'})['active']] == ['age','buyer']
    assert data.questions[1].logicRules[0].when.op == 'all'


def test_matrix_subtype_is_preserved_in_export():
    from backend.app.services.sur2 import export_sur2_bytes
    for subtype, category in [('multiple','MFormQuestion'),('text','BFormQuestion')]:
        data = form([dict(id='m', number=1, title='矩阵', type='matrix', matrixType=subtype,
            rows=[dict(id='r',code='1',label='行')], columns=[dict(id='c',code='1',label='列')])])
        assert category in export_sur2_bytes(data).decode('utf-16')


def test_compound_export_has_numeric_value_and_boolean_grouping():
    import xml.etree.ElementTree as ET
    from backend.app.services.sur2 import export_sur2_bytes
    from backend.app.services.sur2.msxml_convert import decode_name
    data = form([dict(id='a',number=1,type='number_input',title='年龄'),
        dict(id='b',number=2,type='single_choice',title='购买',options=[dict(id='yes',code='7',label='是')],
            logicRules=[dict(action='terminate',targetQuestionId='SCREENOUT',when=dict(op='all',children=[
                dict(op='lt',questionId='a',value=18),dict(op='eq',questionId='b',value='7')]))])])
    root = ET.fromstring(export_sur2_bytes(data))
    expressions = [decode_name(s.attrib['expression']) for s in root.find('ScriptVOs')]
    assert any('#Q1-V#<18' in e and '#Q2-1-S#=TRUE' in e and ' AND ' in e for e in expressions)


def test_not_of_missing_answer_does_not_match():
    from backend.app.services.survey_conditions import evaluate_condition
    from backend.app.schemas.questionnaire import ConditionExpression
    data = form([dict(id='a',number=1,type='number_input',title='年龄')])
    condition = ConditionExpression(op='not',children=[dict(op='gte',questionId='a',value=18)])
    assert evaluate_condition(condition,data.questions,{}) is None
    assert evaluate_condition(condition,data.questions,{'a':17}) is True


def test_forward_dependency_and_same_condition_conflict_are_blocked():
    from backend.app.services.survey_flow import flow_issues
    data = form([dict(id='a',number=1,type='number_input',title='年龄',logicRules=[
        dict(action='terminate',targetQuestionId='SUCCESS',when=dict(op='eq',questionId='b',value=1))]),
        dict(id='b',number=2,type='number_input',title='数量')])
    assert any('后续' in i.message for i in flow_issues(data))
    data.questions[0].logicRules = [LogicRule(action='terminate',targetQuestionId=t,
        when=dict(op='eq',questionId='a',value=1)) for t in ['SUCCESS','SCREENOUT']]
    assert any(i.code=='CONFLICTING_ROUTES' for i in flow_issues(data))


def test_capabilities_and_unsaved_draft_analysis():
    import asyncio
    from backend.app.api.v1.endpoints.questionnaire import get_capabilities, analyze_draft
    result = asyncio.run(get_capabilities())
    assert next(c for c in result['capabilities'] if c['key']=='visit_status')['status']=='supported'
    data = form([dict(id='a',number=1,type='text',title='意见')])
    assert asyncio.run(analyze_draft(data))['canExportSur2']


def test_runtime_simulator_renders_prior_answer_into_a_bound_followup_title():
    from backend.app.schemas.questionnaire import Question, QuestionOption, QuestionnaireData, TextBinding
    from backend.app.services.survey_flow import evaluate_survey

    data = QuestionnaireData(
        id='runtime-binding', title='Runtime binding', createdAt='', updatedAt='', totalQuestions=2,
        questions=[
            Question(id='brand', code='AS7', number=1, type='single_choice', title='品牌', options=[
                QuestionOption(id='sony', code='1', label='索尼'),
            ]),
            Question(id='model', code='AS8', number=2, type='text', title='【插入AS7题答案】的型号', textBindings=[
                TextBinding(placeholder='【插入AS7题答案】', sourceQuestionId='brand', valueType='answer'),
            ]),
        ],
    )

    result = evaluate_survey(data, {'brand': '1'})

    assert result['renderedQuestions']['model']['title'] == '索尼的型号'


def test_static_hidden_is_exported_hidden_and_silent_stays_blocked():
    import xml.etree.ElementTree as ET
    from backend.app.services.sur2 import export_sur2_bytes
    from backend.app.services.sur2.schema_validator import Sur2ValidationError
    data = form([dict(id='h',number=1,type='text',title='保留隐藏题',isHidden=True)])
    root = ET.fromstring(export_sur2_bytes(data))
    assert root.find('QuestionSettingVOs/QuestionSettingVO').attrib['showStrategy']=='Hidden'
    data.questions[0].isSilentRecord=True
    with pytest.raises(Sur2ValidationError):
        export_sur2_bytes(data)


def test_required_matrix_text_checks_every_cell():
    import xml.etree.ElementTree as ET
    from backend.app.services.sur2 import export_sur2_bytes
    from backend.app.services.sur2.msxml_convert import decode_name
    data = form([dict(id='m',number=1,type='matrix',matrixType='text',title='逐格填空',isRequired=True,
        rows=[dict(id='r',code='1',label='行')], columns=[dict(id='c',code='1',label='列')])])
    root = ET.fromstring(export_sur2_bytes(data))
    assert any('#Q1.1-1-V#' in decode_name(s.attrib['expression']) for s in root.find('ScriptVOs'))


def test_shared_flow_contract_cases():
    from backend.app.services.survey_flow import evaluate_survey
    fixture = json.loads((Path(__file__).parents[2]/'tests/fixtures/flow-contract.json').read_text(encoding='utf-8'))
    data = form(fixture['questions'])
    for case in fixture['cases']:
        result = evaluate_survey(data,case['answers'])
        assert not result['errors'], case['name']
        assert [q.id for q in result['active']] == case['activeIds'], case['name']
        assert result['outcome'] == case['outcome'], case['name']
        assert set(result['answers']) == set(case['activeIds'])


def test_overlapping_routes_and_impossible_show_are_reported():
    from backend.app.services.survey_semantics import inspect_questionnaire
    data = form([dict(id='a',number=1,type='number_input',title='年龄',logicRules=[
        dict(action='terminate',targetQuestionId='SUCCESS',when=dict(op='gte',questionId='a',value=18)),
        dict(action='terminate',targetQuestionId='SCREENOUT',when=dict(op='lt',questionId='a',value=30))])])
    assert any(i.code=='OVERLAPPING_ROUTES' for i in inspect_questionnaire(data))
    data = form([dict(id='a',number=1,type='single_choice',title='单选',options=[dict(id='x',code='1',label='一'),dict(id='y',code='2',label='二')],logicRules=[
        dict(action='show',targetQuestionId='b',when=dict(op='all',children=[dict(op='eq',questionId='a',value='1'),dict(op='eq',questionId='a',value='2')]))]),
        dict(id='b',number=2,type='text',title='永远不会显示')])
    assert any(i.code=='UNREACHABLE_QUESTION' for i in inspect_questionnaire(data))


def test_invalid_bounds_and_matrix_axis_codes_block_export():
    from backend.app.services.survey_semantics import inspect_questionnaire
    data = form([dict(id='a',number=1,type='number_input',title='年龄',minValue=30,maxValue=10)])
    assert any(i.code=='INVALID_BOUNDS' for i in inspect_questionnaire(data))
    data = form([dict(id='m',number=1,type='matrix',title='矩阵',rows=[dict(id='r',code='1',label='一'),dict(id='r2',code='1',label='二')],columns=[dict(id='c',code='1',label='列')])])
    assert any(i.code=='DUPLICATE_AXIS_CODE' for i in inspect_questionnaire(data))


def test_distinct_exclusive_when_outcomes_are_exportable():
    from backend.app.services.sur2 import export_sur2_bytes
    data = form([dict(id='q',number=1,type='single_choice',title='选择',options=[dict(id='a',code='1',label='一'),dict(id='b',code='2',label='二')],logicRules=[
        dict(targetQuestionId='SUCCESS',action='terminate',when=dict(op='eq',questionId='q',value=1)),
        dict(targetQuestionId='SCREENOUT',action='terminate',when=dict(op='eq',questionId='q',value=2))])])
    assert export_sur2_bytes(data)


def test_explicit_unanswered_route_executes_on_optional_empty_step():
    from backend.app.services.survey_flow import evaluate_survey
    data=form([dict(id='a',number=1,type='number_input',title='可跳过',logicRules=[dict(action='terminate',
        targetQuestionId='SCREENOUT',when=dict(op='not_answered',questionId='a'))]),
        dict(id='b',number=2,type='text',title='后续')])
    assert evaluate_survey(data,{})['outcome']=='screenout'


def dependent_survey():
    return form([dict(id='a',number=1,type='single_choice',title='选择',isRequired=True,
        options=[dict(id='one',code='1',label='一'),dict(id='two',code='2',label='二')],
        logicRules=[dict(action='show',targetQuestionId='b',condition='equals',conditionValue='1')]),
        dict(id='b',number=2,type='text',title='隐藏后旧答案失效',logicRules=[dict(action='show',targetQuestionId='c',when=dict(op='answered',questionId='b'))]),
        dict(id='c',number=3,type='text',title='链式显示')])


def test_compiled_chained_display_includes_source_activation_guard():
    from backend.app.services.sur2 import questionnaire_data_to_sur2_dict
    data=dependent_survey()
    raw=questionnaire_data_to_sur2_dict(data)
    display=next(r for r in raw['questions'][2]['logic'] if r['kind']=='display')
    assert 'Q1' in json.dumps(display['when'])  # Not merely the stale Q2 answer.


def test_chained_unreachable_node_is_detected():
    from backend.app.services.survey_semantics import inspect_questionnaire
    data=dependent_survey()
    data.questions[1].logicRules[0].when = ConditionExpression(
        op='all',children=[dict(op='eq',questionId='a',value='2'),dict(op='answered',questionId='b')])
    assert any(i.code=='UNREACHABLE_QUESTION' and i.questionId=='c' for i in inspect_questionnaire(data))


def test_required_hidden_source_can_be_unanswered_and_reachable():
    from backend.app.services.survey_semantics import inspect_questionnaire
    data=dependent_survey()
    data.questions[1].isRequired=True
    data.questions[1].logicRules[0].when=ConditionExpression(op='not_answered',questionId='b')
    assert not any(i.code=='UNREACHABLE_QUESTION' and i.questionId=='c' for i in inspect_questionnaire(data))


def test_llm_preserves_compound_matrix_and_auxiliary_sources(tmp_path, monkeypatch):
    import asyncio, docx
    from unittest.mock import AsyncMock
    from backend.app.core.config import settings
    from backend.app.services.parser.document_parser import DocumentParser
    from backend.app.services.parser.llm_pipeline import LLMPipeline
    d=docx.Document(); d.add_paragraph('A1 年龄'); d.add_paragraph('M1 请逐格填写'); d.sections[0].header.paragraphs[0].text='项目编号 TEST'
    path=tmp_path/'source.docx'; d.save(path)
    candidate=dict(title='提取',questions=[dict(id='model-a',code='A1',number=1,type='number_input',title='年龄',sourceIds=['B0001'],
        logicRules=[dict(action='show',targetQuestionId='M1',when=dict(op='gte',questionId='A1',value=18))]),
        dict(id='model-m',code='M1',number=2,type='matrix',matrixType='text',title='逐格填写',sourceIds=['B0002'],
            rows=[dict(id='r',code='R',label='行')],columns=[dict(id='c',code='C',label='列')])])
    monkeypatch.setattr(settings,'OPENAI_API_KEY','mock')
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(return_value=candidate))
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
        'rules': [dict(sourceQuestionCode='A1', targetQuestionCode='M1', action='show',
            when=dict(op='gte', questionId='A1', value=18), rawText='18岁显示矩阵', sourceIds=['B0001'])],
    }))
    data=asyncio.run(LLMPipeline.parse(DocumentParser.get_topology(path),path.name))
    assert data.questions[1].matrixType=='text'
    assert data.questions[0].logicRules[0].when.questionId==data.questions[0].id
    assert any(b.story=='header' and '项目编号' in b.text for b in data.sourceBlocks)
    assert all('项目编号' not in q.title for q in data.questions)


def test_new_mappings_survive_java_roundtrip(tmp_path):
    from backend.tests.test_sur2_export import run_java_validator
    from backend.app.services.sur2 import export_sur2_bytes
    import xml.etree.ElementTree as ET
    data=form([dict(id='a',number=1,type='number_input',title='金额',minValue=0.5,maxValue=10.5),
        dict(id='m',number=2,type='matrix',matrixType='multiple',title='多选矩阵',isRequired=True,minSelect=1,maxSelect=2,
            rows=[dict(id='r',code='R',label='行')],columns=[dict(id='a',code='A',label='一'),dict(id='b',code='B',label='二')]),
        dict(id='t',number=3,type='matrix',matrixType='text',title='填空矩阵',isRequired=True,
            rows=[dict(id='r',code='R',label='行')],columns=[dict(id='a',code='A',label='列')]),
        dict(id='h',number=4,type='text',title='隐藏题',isHidden=True)])
    raw=export_sur2_bytes(data)
    root=ET.fromstring(raw)
    assert root.find('ItemValidateVOs/ItemValidateVO').attrib['validateType']=='Decimal'
    path=tmp_path/'new-mappings.sur2'; path.write_bytes(raw)
    result=run_java_validator(path)
    assert result.returncode==0, result.stderr
    assert 'ROUND-TRIP RE-EXPORT & RE-PARSE 100% SUCCESSFUL!' in result.stdout


def test_heuristic_matrix_retains_real_axes_without_default_ten_point_scale():
    from backend.app.services.parser.topology_extractor import TopologyResult, TopologyBlock
    from backend.app.services.parser.heuristics_engine import HeuristicsEngine
    rows=[['项目','0分','1分','2分'],['外观设计','','',''],['使用体验','','','']]
    topology=TopologyResult(blocks=[TopologyBlock('B0001','paragraph','Q1 请逐行评价（多选）','body/p1',1),
        TopologyBlock('B0002','table','项目 0分 1分 2分 外观设计 使用体验','body/tbl1',2,
            raw_data={'rows':rows,'options':[],'morphology':'matrix_rating'},table_morphology='matrix_rating')],markdown_text='',full_raw_text='',word_count=30,paragraph_count=1,table_count=1)
    data=HeuristicsEngine.parse(topology,'matrix.docx','0')
    q=data.questions[0]
    assert q.type=='matrix' and q.matrixType=='multiple'
    assert [r.label for r in q.rows]==['外观设计','使用体验']
    assert [c.code for c in q.columns]==['0','1','2']
    assert q.maxScore is None


def test_source_cell_coordinates_survive_persisted_schema(tmp_path):
    import docx
    from backend.app.services.parser.document_parser import DocumentParser
    d=docx.Document(); d.add_paragraph('Q1 请选择'); t=d.add_table(rows=2,cols=2)
    for row,values in zip(t.rows,[('甲','1'),('乙','2')]):
        for cell,text in zip(row.cells,values): cell.text=text
    p=tmp_path/'cells.docx'; d.save(p)
    data=DocumentParser.parse_with_heuristics_only(p,p.name)
    saved=QuestionnaireData.model_validate_json(data.model_dump_json())
    table=next(b for b in saved.sourceBlocks if b.kind=='table')
    assert table.cells[0].location=='body/tbl1/r1/c1'
    assert table.cells[0].text=='甲'


def test_analyze_and_simulate_http_do_not_require_database():
    import asyncio, httpx
    from types import SimpleNamespace
    from backend.app.main import app
    from backend.app.api.v1.dependencies.auth import get_current_user
    fixture=json.loads((Path(__file__).parents[2]/'tests/fixtures/flow-contract.json').read_text(encoding='utf-8'))
    data=form(fixture['questions'])
    async def current_user():
        return SimpleNamespace(id='test-user', username='test-user', is_active=True)
    async def run():
        app.dependency_overrides[get_current_user] = current_user
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
                response=await client.get('/api/v1/questionnaire/capabilities')
                assert response.status_code==200 and response.json()['verificationScope']
                response=await client.post('/api/v1/questionnaire/analyze',json=data.model_dump())
                assert response.status_code==200 and response.json()['canExportSur2']
                response=await client.post('/api/v1/questionnaire/simulate',json={'questionnaire':data.model_dump(),'answers':{'age':17,'buy':'yes'}})
                assert response.status_code==200 and response.json()['outcome']=='screenout'
        finally:
            app.dependency_overrides.pop(get_current_user, None)
    asyncio.run(run())
def test_many_sequential_screenouts_do_not_expand_reachability_exponentially():
    import json
    from backend.app.schemas.questionnaire import Question, QuestionOption, LogicRule
    from backend.app.services.sur2.flow_adapter import append_business_flow
    raw = []
    converted = []
    for i in range(1, 31):
        q = Question(id=f'q-{i}', code=f'S{i}', number=i, title='筛选', type='single_choice',
            options=[QuestionOption(id=f'o-{i}-1', code='1', label='继续'),
                     QuestionOption(id=f'o-{i}-2', code='2', label='终止')],
            logicRules=[LogicRule(targetQuestionId='SCREENOUT', action='terminate', conditionValue='2')])
        raw.append(q.model_dump())
        converted.append(dict(code=f'Q{i}', logic=[]))
    append_business_flow(raw, converted)
    assert len(json.dumps(converted[-1]['logic'])) < 20000
