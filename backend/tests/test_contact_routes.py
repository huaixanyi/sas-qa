import xml.etree.ElementTree as ET

from backend.tests.test_survey_fidelity import survey
from backend.app.services.sur2 import questionnaire_data_to_sur2_dict, export_sur2_bytes
from backend.app.services.sur2.msxml_convert import decode_name


def contact_survey():
    return survey(questions=[dict(id='q-1', number=1, role='contact', type='single_choice',
        title='您愿意参加吗？', options=[
            dict(id='o1', code='1', label='愿意', instruction='继续，并致谢', outcome='success'),
            dict(id='o2', code='2', label='不方便', outcome='callback'),
            dict(id='o3', code='3', label='不愿意', outcome='refusal')],
        logicRules=[dict(targetQuestionId='SUCCESS', action='terminate', conditionValue='1', outcome='success'),
                    dict(targetQuestionId='CALLBACK', action='terminate', conditionValue='2', outcome='callback'),
                    dict(targetQuestionId='REFUSAL', action='terminate', conditionValue='3', outcome='refusal')]),
        dict(id='q-2', number=2, type='text', title='后续问题')])


def test_contact_continue_is_not_success_and_both_terminal_states_execute():
    data = contact_survey()
    original = data.model_dump_json()
    result = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
    assert [r['outcome'] for r in result['questions'][0]['logic']] == ['callback', 'refusal']
    assert data.model_dump_json() == original  # export does not mutate saved questionnaire
    root = ET.fromstring(export_sur2_bytes(data, allow_unresolved=True))
    q1 = next(q for q in root.find('Question2VOs') if q.get('questionNo') == 'Q1')
    scripts = [{k: decode_name(v) for k, v in s.attrib.items()} for s in root.find('ScriptVOs')
               if s.get('questionId') == q1.get('id') and s.get('scriptType') == 'JumpProblem']
    assert len(scripts) == 2
    assert not any('#Q1-1-S#' in s['ifExpression'] for s in scripts)
    targets = {o: next(s['thenExpression'] for s in scripts if f'#Q1-{o}-S#' in s['ifExpression']) for o in (2, 3)}
    for option, status in [(2, '54'), (3, '53')]:
        target_code = targets[option].split('#')[1]
        node = next(q for q in root.find('Question2VOs') if q.get('questionNo') == target_code)
        setting = next(s for s in root.find('SentenceSettingVOs') if s.get('questionId') == node.get('id'))
        assert setting.get('sampleStatus') == status
    statuses = {s.get('statusCode'): s for s in root.find('SampleStatusVOS')}
    assert statuses['54'].get('statusProp') == 'Callback'
    assert statuses['53'].get('statusProp') == 'End'


def test_final_success_without_explicit_continue_is_not_removed():
    data = contact_survey()
    data.questions[0].options[0].instruction = '访问完成，结束并致谢'
    result = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
    assert result['questions'][0]['logic'][0]['outcome'] == 'success'


def test_corrected_contact_answers_continue_callback_or_refuse():
    from backend.app.services.parser.contact_repair import repair_contact_continuation
    from backend.app.schemas.questionnaire import QuestionnaireData
    from backend.app.services.survey_flow import evaluate_survey
    raw = contact_survey().model_dump()
    repair_contact_continuation(raw['questions'])
    data = QuestionnaireData(**raw)
    for answer, expected in [('1', None), ('2', 'callback'), ('3', 'refusal')]:
        result = evaluate_survey(data, {'q-1': answer}, 'cati')
        assert result['outcome'] == expected
        assert ('q-2' in [q.id for q in result['active']]) == (answer == '1')


def test_contact_continue_repairs_equivalent_condition_tree_leaf():
    from backend.app.schemas.questionnaire import ConditionExpression
    data = contact_survey()
    data.questions[0].logicRules[0].when = ConditionExpression(op='eq', questionId='q-1', value='1')
    result = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
    assert [r['outcome'] for r in result['questions'][0]['logic']] == ['callback', 'refusal']
