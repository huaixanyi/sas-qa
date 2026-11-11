import pytest


def test_script_ast_serializes_answer_check_show_node():
    from backend.app.services.sur2.script_language import ScriptExpression, ScriptIf, ScriptShow

    expression = ScriptIf(ScriptExpression('#Q1-V#<18'), (ScriptShow('年龄不能小于 18 岁'),))
    assert expression.render() == 'IF #Q1-V#<18 THEN SHOW 年龄不能小于 18 岁'


def test_expression_nodes_render_count_comparison_and_empty_value():
    from backend.app.services.sur2.script_language import ScriptComparison, ScriptCount, ScriptLiteral, ScriptReference

    assert ScriptComparison(ScriptCount(ScriptReference.question(7)), '>', ScriptLiteral(0)).render() == 'COUNT(#Q7#)>0'
    assert ScriptComparison(ScriptReference.answer_value(7), '=', ScriptLiteral('')).render() == "#Q7-V#=''"


def test_script_reference_renders_documented_answer_forms():
    from backend.app.services.sur2.script_language import ScriptReference

    assert ScriptReference.answer_value(7).render() == '#Q7-V#'
    assert ScriptReference.option_title(7, 2).render() == '#Q7-2#'
    assert ScriptReference.option_input(7, 2).render() == '#Q7-2-V#'
    assert ScriptReference.matrix_row_value(7, 3).render() == '#Q7.3-V#'


@pytest.mark.parametrize('factory,args', [
    ('answer_value', (0,)),
    ('option_title', (1, 0)),
    ('matrix_row_value', (1, 0)),
])
def test_script_reference_rejects_invalid_document_positions(factory, args):
    from backend.app.services.sur2.script_language import ScriptReference, ScriptSyntaxError

    with pytest.raises(ScriptSyntaxError):
        getattr(ScriptReference, factory)(*args)


def test_embedded_script_validator_accepts_title_variables_and_rejects_malformed_references():
    from backend.app.services.sur2.script_language import validate_embedded_scripts, ScriptSyntaxError

    validate_embedded_scripts('您刚才选择的#Q2-V#品牌是？')
    validate_embedded_scripts('您好，@sampleName@')
    with pytest.raises(ScriptSyntaxError):
        validate_embedded_scripts('无效变量 #Q0-V#')
    with pytest.raises(ScriptSyntaxError):
        validate_embedded_scripts('未闭合变量 #Q2-V')


def test_script_ast_serializes_if_set_and_goto_without_raw_script_assembly():
    from backend.app.services.sur2.script_language import ScriptExpression, ScriptIf, ScriptReference, ScriptSet, ScriptGoto

    expression = ScriptIf(
        ScriptExpression('#Q1-1-S#=TRUE'),
        (ScriptSet(ScriptReference(2, attribute='D'), True), ScriptGoto(5)),
        (ScriptSet(ScriptReference(2, attribute='D'), False),),
    )

    assert expression.render() == 'IF #Q1-1-S#=TRUE THEN SET #Q2-D#=TRUE；GOTO #Q5# ELSE SET #Q2-D#=FALSE'
