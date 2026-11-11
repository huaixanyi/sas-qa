"""Regression tests for source-faithful survey flow (no network or database)."""
import asyncio
from unittest.mock import AsyncMock

import docx
import pytest

from backend.app.core.config import settings
from backend.app.schemas.questionnaire import QuestionnaireData, Question, LogicRule
from backend.app.services.parser.document_parser import DocumentParser
from backend.app.services.parser.llm_pipeline import LLMPipeline
from backend.app.services.parser.logic_linker import LogicLinker
from backend.app.services.sur2 import export_sur2_bytes, questionnaire_data_to_sur2_dict
from backend.app.services.sur2.schema_validator import Sur2ValidationError


@pytest.fixture
def telephone_doc(tmp_path):
    path = tmp_path / "电访问卷.docx"
    document = docx.Document()
    document.add_paragraph("卷首语：")
    document.add_paragraph("您好，我们正在进行电视用户调查，约需10分钟，您愿意参与吗？")
    document.add_paragraph("愿意……1=>继续，并致谢")
    document.add_paragraph("不方便……2=>那您什么时间方便呢？（记录方便的时间），好的，那到时候再打给您，谢谢。")
    document.add_paragraph("不愿意……3=>结束，并致谢")
    document.add_paragraph("甄别问卷")
    document.add_paragraph("S1 请问您或您的家人在以下行业工作吗？（单选）（依次读出选项）")
    table = document.add_table(rows=2, cols=3)
    for row, values in zip(table.rows, [("广告公司", "1", "终止访问"), ("以上均无", "2", "继续")]):
        for cell, value in zip(row.cells, values):
            cell.text = value
    document.save(path)
    return path


def survey(**changes):
    data = dict(id="test", title="测试", createdAt="2026-09-20", updatedAt="2026-09-20", totalQuestions=1,
                metadata=dict(parserMode='llm', originalFileName='test.docx', fileSize='0'),
                questions=[dict(id="q-1", code="S1", number=1, type="single_choice", title="是否使用？",
                                options=[dict(id="o1", code="1", label="是"), dict(id="o2", code="2", label="否")])])
    data.update(changes)
    return QuestionnaireData(**data)


def test_contact_options_are_not_questions(telephone_doc):
    data = DocumentParser.parse_with_heuristics_only(telephone_doc, telephone_doc.name)
    first = data.questions[0]
    assert "愿意参与吗" in first.title
    assert [(o.code, o.label) for o in first.options] == [("1", "愿意"), ("2", "不方便"), ("3", "不愿意")]
    assert first.role == "contact"
    assert first.options[1].outcome == "callback"
    assert first.options[1].hasInput
    assert "记录方便的时间" in first.options[1].instruction
    assert first.options[2].outcome == "refusal"
    assert data.surveyMode == "cati"
    assert "电视用户调查" in data.welcomeText
    assert data.questions[1].code == "S1"
    assert "依次读出" in data.questions[1].interviewerInstruction
    assert "依次读出" not in data.questions[1].title
    assert first.sourceIds and first.rawText
    assert data.metadata.accuracyScore is None


def test_llm_rules_and_semantics_survive_conversion(telephone_doc, monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-not-a-real-key")
    candidate = dict(title="调查", surveyMode="cati", welcomeText="您好", endText="谢谢", contentBlocks=[], issues=[], questions=[
        dict(id="model-q", code="S1", number=1, type="single_choice", title="是否参与？", role="contact",
             audience="interviewer", interviewerInstruction="不要提示", sourceIds=["B0002"], rawText="是否参与？",
             isHidden=False, isSilentRecord=False, isRequired=False,
             options=[dict(id="o1", code="1", label="愿意"), dict(id="o2", code="2", label="不愿意", outcome="refusal")],
             logicRules=[dict(targetQuestionId="REFUSAL", condition="equals", conditionValue="2", action="terminate", outcome="refusal")])])
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(return_value=candidate))
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
        'rules': [dict(sourceQuestionCode='S1', targetQuestionCode='REFUSAL', action='terminate',
                       outcome='refusal', when=dict(op='eq', questionId='S1', value='2'),
                       rawText='拒访结束', sourceIds=['B0002'])],
    }))
    topology = DocumentParser.get_topology(telephone_doc)
    result = asyncio.run(LLMPipeline.parse(topology, telephone_doc.name))
    assert result.questions[0].logicRules[0].outcome == "refusal"
    assert result.questions[0].interviewerInstruction == "不要提示"
    assert result.questions[0].sourceIds == ["B0002"]
    assert result.welcomeText == "您好"
    assert result.metadata.parserMode == "llm"
    assert result.metadata.accuracyScore is None


def test_fallback_has_provenance(telephone_doc, monkeypatch):
    monkeypatch.setattr(settings, "ENABLE_LLM_PARSER", True)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(LLMPipeline, "parse", AsyncMock(side_effect=RuntimeError("broken")))
    with pytest.raises(RuntimeError, match="broken"):
        asyncio.run(DocumentParser.parse_docx_to_questionnaire(telephone_doc, telephone_doc.name))


def test_no_fabricated_question_for_unrecognized_document(tmp_path):
    path = tmp_path / "notice.docx"
    d = docx.Document()
    d.add_paragraph("这是一份内部项目进度说明，没有调查问题。")
    d.save(path)
    result = DocumentParser.parse_with_heuristics_only(path, path.name)
    assert result.questions == []
    assert any(i.code == "NO_QUESTIONS" for i in result.issues)
    assert any(b.kind == "unclassified" for b in result.contentBlocks)


def test_linker_preserves_outcomes_and_unresolved_targets():
    q = survey().questions[0]
    q.logicRules = [LogicRule(targetQuestionId=t, condition="equals", conditionValue="1", action="jump_to")
                    for t in ("OVERQUOTA", "REFUSAL", "CALLBACK", "Q404")]
    result = LogicLinker.link_question_logics([q])[0]
    assert [r.targetQuestionId for r in result.logicRules] == ["OVERQUOTA", "REFUSAL", "CALLBACK", "Q404"]


def test_export_uses_opening_not_system_subtitle():
    value = survey(subtitle="源自 Word 经系统提取", welcomeText="您好，欢迎参与", endText="谢谢您的回答")
    result = questionnaire_data_to_sur2_dict(value)
    assert result["questionnaire"]["welcome_text"] == "您好，欢迎参与"
    assert result["questionnaire"]["end_text"] == "谢谢您的回答"
    assert result["questions"][0]["source_code"] == "S1"
    xml = export_sur2_bytes(value).decode("utf-16")
    assert "源自 Word" not in xml


def test_unresolved_review_issues_allow_download_and_remain_visible(tmp_path, monkeypatch):
    from backend.app.schemas.questionnaire import ReviewIssue
    from backend.app.api.v1.endpoints.questionnaire import analyze_data
    from backend.app.services.export_service import ExportService
    data = survey()
    data.issues = [ReviewIssue(code='UNSUPPORTED_CARRY_FORWARD', message='自动回圈需人工处理', blocking=True)]
    monkeypatch.setattr(settings, 'EXPORT_DIR', tmp_path)
    analysis = analyze_data(data)
    assert analysis['canExportSur2']
    assert any(i['blocking'] and i['code'] == 'UNSUPPORTED_CARRY_FORWARD' for i in analysis['issues'])
    path = ExportService.export_sur2(data)
    assert 'Questionnaire2VO' in path.read_bytes().decode('utf-16')
    assert data.issues[0].blocking


@pytest.mark.parametrize("question", [
    dict(id="q", number=1, type="single_choice", title="缺少选项"),
    dict(id="q", number=1, type="matrix", title="缺少列", rows=[dict(id="r", code="1", label="服务")]),
])
def test_incomplete_question_blocks_export(question):
    with pytest.raises(Sur2ValidationError):
        export_sur2_bytes(survey(questions=[question]))


@pytest.mark.parametrize("outcome", ["callback", "refusal"])
def test_visit_status_never_becomes_screenout(outcome):
    data = survey()
    data.questions[0].options[1].outcome = outcome
    result = questionnaire_data_to_sur2_dict(data)
    assert result['questions'][0]['logic'][0]['outcome'] == outcome
    assert export_sur2_bytes(data)


@pytest.mark.parametrize('outcome', ['callback', 'refusal'])
def test_visit_status_executes_while_unresolved_instruction_is_preserved(outcome):
    import json
    import xml.etree.ElementTree as ET
    data = survey()
    data.questions[0].options[1].outcome = outcome
    data.questions[0].options[1].instruction = '请记录时间 -- 谢谢'
    before = data.model_dump_json()
    converted = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
    assert converted['questions'][0]['logic'][0]['outcome'] == outcome
    assert not converted['unresolved_rules']
    xml = export_sur2_bytes(data, allow_unresolved=True)
    root = ET.fromstring(xml, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    comment = next(n.text for n in root if n.tag is ET.Comment)
    evidence = json.loads(comment.split('\n', 1)[1])
    assert evidence['mode'] == 'manual_completion_required'
    assert evidence['questionnaire']['questions'][0]['options'][1]['outcome'] == outcome
    assert evidence['questionnaire']['questions'][0]['options'][1]['instruction'] == '请记录时间 -- 谢谢'
    assert len(root.find('ScriptVOs')) == 1
    assert data.model_dump_json() == before


def test_callback_and_screenout_keep_distinct_routes():
    data = survey()
    data.questions[0].options[1].outcome = 'callback'
    data.questions[0].logicRules = [LogicRule(targetQuestionId='SCREENOUT', condition='equals', conditionValue='1', action='terminate')]
    data.questions.append(Question(id='q-2', number=2, title='后续题', type='text'))
    result = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
    logic = result['questions'][0]['logic']
    assert [r['outcome'] for r in logic] == ['screenout', 'callback']
    assert not result['unresolved_rules']


def test_hidden_fields_are_not_silently_exported_as_visible_questions():
    data = survey()
    data.questions[0].isHidden = True
    data.questions[0].isRequired = True  # Invisible required input has no value provider.
    with pytest.raises(Sur2ValidationError):
        export_sur2_bytes(data)


def test_negated_condition_is_preserved_in_sur2():
    data = survey()
    data.questions[0].logicRules = [LogicRule(targetQuestionId="OVERQUOTA", condition="not_equals", conditionValue="2", action="terminate")]
    result = questionnaire_data_to_sur2_dict(data)
    logic = result["questions"][0]["logic"][0]
    assert logic["outcome"] == "overquota"
    assert logic['when']['all'][0]['operator'] == 'answered'
    assert logic['when']['all'][1]['operator'] == 'not_selected'


def test_description_is_a_real_sur2_description_node():
    data = survey(questions=[dict(id="d", number=1, type="description", title="下面请评价产品", isRequired=False)])
    assert "DescribeQuestion" in export_sur2_bytes(data).decode("utf-16")


def test_validation_endpoint_reports_compiler_errors_without_writing_files():
    from types import SimpleNamespace
    from backend.app.api.v1.endpoints.questionnaire import validate_questionnaire
    data = survey()
    data.questions[0].logicRules = [LogicRule(targetQuestionId='SUCCESS', condition='equals', conditionValue='99', action='terminate')]
    model = SimpleNamespace(data_json=data.model_dump_json())
    db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda: model)))
    current_user = SimpleNamespace(id='test-user')
    result = asyncio.run(validate_questionnaire('test', db, current_user))
    assert not result['canExportSur2']
    assert any('选项' in item['message'] for item in result['issues'])


def test_export_endpoint_returns_actionable_422():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from backend.app.api.v1.endpoints.questionnaire import export_questionnaire
    data = survey()
    data.questions[0].options = []
    model = SimpleNamespace(data_json=data.model_dump_json())
    db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda: model)))
    with pytest.raises(HTTPException) as error:
        asyncio.run(export_questionnaire('test', 'sur2', db, SimpleNamespace(id='test-user')))
    assert error.value.status_code == 422
    assert '选项' in error.value.detail


def test_nonsequential_option_codes_resolve_by_code_not_position():
    import xml.etree.ElementTree as ET
    from backend.app.services.sur2.msxml_convert import decode_name
    raw = dict(title='编码', questions=[dict(code='Q1', type='single_choice', title='选择',
        options=[dict(code='2', label='二'), dict(code='1', label='一')],
        logic=[dict(kind='terminate', outcome='success', when=dict(question_code='Q1', operator='selected', option_code='1'))])])
    root = ET.fromstring(export_sur2_bytes(raw))
    assert any('#Q1-2-S#' in decode_name(s.attrib['expression']) for s in root.find('ScriptVOs'))


def test_condition_prefers_canonical_option_code_over_conflicting_source_code():
    """DOCX display indexes may overlap an adjacent option's original code."""
    from backend.app.services.survey_conditions import option_code
    from backend.app.schemas.questionnaire import QuestionOption
    question = Question(id='q-15', number=15, type='single_choice', title='频率', options=[
        QuestionOption(id='opt-15-1', code='1', sourceCode='2', label='每周1次'),
        QuestionOption(id='opt-15-2', code='2', sourceCode='3', label='每月1-3次'),
        QuestionOption(id='opt-15-3', code='3', sourceCode='4', label='每季度1-2次'),
    ])
    assert option_code(question, '2') == '2'


def test_negated_range_is_not_converted_to_positive_includes():
    q = survey().questions[0]
    q.logicRules = [LogicRule(targetQuestionId='SUCCESS', condition='not_equals', conditionValue='1-3', action='terminate')]
    rule = LogicLinker.link_question_logics([q])[0].logicRules[0]
    assert rule.condition == 'not_equals'
    assert rule.conditionValue == ['1', '2', '3']


def test_llm_code_reference_takes_precedence_over_model_id(telephone_doc, monkeypatch):
    monkeypatch.setattr(settings, 'OPENAI_API_KEY', 'test')
    candidate = dict(title='survey', questions=[
        dict(id='Q1', code='S1', number=1, title='first', type='single_choice', options=[dict(id='o',code='1',label='yes')],
             logicRules=[dict(targetQuestionId='Q1', condition='equals',conditionValue='1',action='jump_to')]),
        dict(id='Q2', code='Q1', number=2, title='second', type='text'),
    ])
    monkeypatch.setattr(LLMPipeline, '_classify_chunk', AsyncMock(return_value={'questions': []}))
    monkeypatch.setattr(LLMPipeline, '_extract_chunk', AsyncMock(return_value=candidate))
    monkeypatch.setattr(LLMPipeline, '_extract_rule_map_chunk', AsyncMock(return_value={
        'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': [],
        'rules': [dict(sourceQuestionCode='S1', targetQuestionCode='Q1', action='jump_to',
                       when=dict(op='eq', questionId='S1', value='1'), rawText='跳至Q1', sourceIds=['B0002'])],
    }))
    data = asyncio.run(LLMPipeline.parse(DocumentParser.get_topology(telephone_doc), telephone_doc.name))
    assert data.questions[0].logicRules[0].targetQuestionId == data.questions[1].id


def test_invalid_llm_json_is_not_reported_as_empty_success():
    with pytest.raises(ValueError):
        LLMPipeline._clean_and_parse_json('{"questions": [')


def test_explicit_quota_outcome_is_not_overridden_by_text_inference():
    q = survey().questions[0]
    q.options[0].label = '配额已满'
    q.options[0].outcome = 'overquota'
    q.logicRules = [LogicRule(targetQuestionId='OVERQUOTA', condition='equals', conditionValue='1', action='terminate', outcome='overquota')]
    assert len(LogicLinker.link_question_logics([q])[0].logicRules) == 1


def test_text_comparison_literal_is_not_split():
    q = Question(id='q', number=1, type='text', title='城市', logicRules=[
        LogicRule(targetQuestionId='SUCCESS', condition='equals', conditionValue='New York', action='terminate')])
    assert LogicLinker.link_question_logics([q])[0].logicRules[0].conditionValue == 'New York'


def test_unmapped_opening_and_matrix_instruction_cannot_silently_disappear():
    from backend.app.services.survey_semantics import inspect_questionnaire
    data = survey(contentBlocks=[dict(id='intro', kind='introduction', text='开场原文')])
    assert any(i.code == 'UNMAPPED_CONTENT' for i in inspect_questionnaire(data))
    matrix = survey(questions=[dict(id='m', number=1, type='matrix', title='矩阵',
        rows=[dict(id='r',code='1',label='行',instruction='不要读出')], columns=[dict(id='c',code='1',label='好')])])
    with pytest.raises(Sur2ValidationError):
        export_sur2_bytes(matrix)


def test_missing_provenance_requires_reparse():
    with pytest.raises(Sur2ValidationError, match='历史问卷'):
        export_sur2_bytes(survey(metadata=None))


def test_numeric_rule_compares_answer_value_not_option_position():
    import xml.etree.ElementTree as ET
    from backend.app.services.sur2.msxml_convert import decode_name
    data = survey(questions=[dict(id='age', number=1, type='number_input', title='年龄', logicRules=[
        dict(targetQuestionId='SCREENOUT', condition='equals', conditionValue='17', action='terminate')])])
    root = ET.fromstring(export_sur2_bytes(data))
    expressions = [decode_name(s.attrib['expression']) for s in root.find('ScriptVOs')]
    assert any('#Q1-V#=17' in expression for expression in expressions)
    data.questions[0].logicRules[0].conditionValue = '17 OR TRUE'
    with pytest.raises(Sur2ValidationError, match='数值'):
        export_sur2_bytes(data)
