from backend.app.schemas.questionnaire import Question, QuestionOption, QuestionnaireData, QuestionnaireMetadata
from backend.app.services.answer_piping import attach_text_bindings
from backend.app.services.parser.logic_linker import LogicLinker


def test_llm_path_does_not_add_regex_logic_outside_rulemap():
    questions = [
        Question(id='q1', code='Q1', number=1, type='single_choice', title='Q1 是否同意？',
                 sourceIds=['B1'], options=[QuestionOption(id='o1', code='1', label='跳至Q2', sourceIds=['B1'])]),
        Question(id='q2', code='Q2', number=2, type='text', title='Q2 请说明', sourceIds=['B2']),
    ]
    linked = LogicLinker.link_question_logics(questions, infer_legacy=False)
    assert linked[0].logicRules == []


def test_llm_path_persists_unambiguous_literal_marker_binding_when_rulemap_missed_it():
    data = QuestionnaireData(
        id='d', title='问卷', createdAt='2026-09-23', updatedAt='2026-09-23', totalQuestions=2,
        metadata=QuestionnaireMetadata(originalFileName='x.docx', fileSize='1', parserMode='llm'),
        questions=[
            Question(id='q1', code='Q1', number=1, type='text', title='Q1', sourceIds=['B1']),
            Question(id='q2', code='Q2', number=2, type='text', title='Q2【插入Q1题答案】', sourceIds=['B2']),
        ],
    )
    attach_text_bindings(data)
    assert len(data.questions[1].textBindings) == 1
    assert data.questions[1].textBindings[0].sourceQuestionId == 'Q1'
    assert data.questions[1].textBindings[0].valueType == 'answer'
