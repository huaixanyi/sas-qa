"""Acceptance cases representing the document patterns we must preserve.

This suite is deliberately data-driven: it exercises the linked semantic model
and compiler without pretending that unsupported interview-platform features
are executable.
"""
from backend.app.schemas.questionnaire import (
    ConditionExpression, LogicRule, QuestionnaireData, QuestionnaireMetadata,
    Question, QuestionOption, SourceBlock, TextBinding, UnresolvedSemantic,
)
from backend.app.services.sur2.sur2_exporter import questionnaire_data_to_sur2_dict
from backend.app.services.sur2.capabilities import capabilities
from backend.app.services.survey_flow import evaluate_survey


def _source(index: int) -> SourceBlock:
    return SourceBlock(id=f'B{index}', kind='paragraph', text=f'原文块{index}',
                       location=f'body/p{index}', orderIndex=index)


def realistic_survey() -> QuestionnaireData:
    consent = Question(
        id='q1', code='Q1', number=1, type='single_choice', title='您愿意参加吗？',
        role='contact', sourceIds=['B1'], options=[
            QuestionOption(id='q1-1', code='1', label='愿意', sourceIds=['B1']),
            QuestionOption(id='q1-2', code='2', label='不方便', hasInput=True, sourceIds=['B1']),
            QuestionOption(id='q1-3', code='3', label='不愿意', sourceIds=['B1']),
        ], logicRules=[
            LogicRule(targetQuestionId='CALLBACK', action='terminate', outcome='callback',
                      when=ConditionExpression(op='eq', questionId='q1', value='2'), rawText='记录方便时间后回访', sourceIds=['B1']),
            LogicRule(targetQuestionId='REFUSAL', action='terminate', outcome='refusal',
                      when=ConditionExpression(op='eq', questionId='q1', value='3'), rawText='拒访结束', sourceIds=['B1']),
        ],
    )
    brand = Question(id='q2', code='AS4', number=2, type='single_choice', title='首先想到哪个品牌？',
        sourceIds=['B2', 'B7'], options=[
            QuestionOption(id='b1', code='1', label='海信', sourceIds=['B7']),
            QuestionOption(id='b2', code='2', label='索尼', sourceIds=['B7']),
        ])
    matrix = Question(id='q3', code='M1', number=3, type='matrix', matrixType='single', title='请评价各项',
        sourceIds=['B3'], rows=[QuestionOption(id='r1', code='R1', label='画质', sourceIds=['B3'])],
        columns=[QuestionOption(id='c1', code='1', label='满意', sourceIds=['B3']),
                 QuestionOption(id='c2', code='2', label='不满意', sourceIds=['B3'])])
    model = Question(id='q4', code='AS8', number=4, type='single_choice', title='购买的型号？', sourceIds=['B4'], options=[
        QuestionOption(id='m1', code='101', label='A 型号', sourceIds=['B4'],
            visibleWhen=ConditionExpression(op='eq', questionId='q2', value='1')),
        QuestionOption(id='m2', code='201', label='B 型号', sourceIds=['B4'],
            visibleWhen=ConditionExpression(op='eq', questionId='q2', value='2')),
    ])
    piping = Question(id='q5', code='Q5', number=5, type='text', title='请评价【插入AS4题答案】', sourceIds=['B5'],
        textBindings=[TextBinding(placeholder='【插入AS4题答案】', sourceQuestionId='q2', sourceIds=['B5'])])
    route = LogicRule(targetQuestionId='q5', action='jump_to',
        when=ConditionExpression(op='eq', questionId='q2', value='2'), rawText='索尼直接评价', sourceIds=['B6'])
    brand.logicRules = [route]
    return QuestionnaireData(
        id='acceptance', title='真实问卷验收', createdAt='2026-09-23', updatedAt='2026-09-23', totalQuestions=5,
        surveyMode='cati', metadata=QuestionnaireMetadata(originalFileName='acceptance.docx', fileSize='1', parserMode='llm'),
        questions=[consent, brand, matrix, model, piping], sourceBlocks=[_source(i) for i in range(1, 8)],
        unresolvedSemantics=[
            UnresolvedSemantic(kind='loop', sourceQuestionCode='AS4', targetQuestionCode='AS5', rawText='AS5 自动回圈 AS4', sourceIds=['B7']),
            UnresolvedSemantic(kind='quota', sourceQuestionCode='Q1', rawText='满额终止', sourceIds=['B1']),
            UnresolvedSemantic(kind='carry_forward', sourceQuestionCode='AS4', targetQuestionCode='AS5', rawText='按 AS4 选项带入', sourceIds=['B7']),
        ],
    )


def test_real_survey_patterns_compile_only_verified_semantics():
    converted = questionnaire_data_to_sur2_dict(realistic_survey(), allow_unresolved=True)
    assert converted['questions'][0]['type'] == 'single_choice'  # 电访开场/回访/拒访
    assert [option['code'] for option in converted['questions'][1]['options']] == ['1', '2']  # 品牌共享表
    assert converted['questions'][2]['type'] == 'matrix_single_choice'  # 矩阵
    assert '#Q2-V#' in converted['questions'][4]['title']  # 插入前题答案
    assert any(rule['kind'] == 'jump' for rule in converted['questions'][1]['logic'])  # 跨题跳转
    assert any(rule['kind'] == 'option_display' for rule in converted['questions'][3]['logic'])  # 型号条件
    pending = {item['kind'] for item in converted['unresolved_rules']}
    assert {'loop', 'quota', 'carry_forward'} <= pending
    assert 'L(' not in str(converted['questions'])  # 不伪造 script.pdf 循环脚本


def test_advanced_capabilities_are_individually_manual_until_platform_verified():
    state = {item['key']: item['status'] for item in capabilities()}
    assert {key: state[key] for key in ('loop', 'randomization', 'carry_forward', 'quota')} == {
        'loop': 'manual', 'randomization': 'manual', 'carry_forward': 'manual', 'quota': 'manual',
    }


def test_real_survey_runtime_simulates_routes_and_answer_piping():
    survey = realistic_survey()
    refusal = evaluate_survey(survey, {'q1': '3'})
    assert refusal['outcome'] == 'refusal'
    assert refusal['activeQuestionIds'] == ['q1']

    route_and_pipe = evaluate_survey(survey, {'q1': '1', 'q2': '2'})
    assert route_and_pipe['activeQuestionIds'] == ['q1', 'q2', 'q5']
    assert route_and_pipe['renderedQuestions']['q5']['title'] == '请评价索尼'
