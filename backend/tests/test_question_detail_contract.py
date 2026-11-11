import pytest
from pydantic import ValidationError

from backend.app.services.parser.question_detail_contract import (
    QUESTION_DETAIL_ADAPTER,
    question_detail_schema,
    validate_detail,
)


def _base(question_type: str):
    return {
        'id': 'q1', 'code': 'Q1', 'number': 1, 'type': question_type,
        'title': '题目', 'description': None, 'isRequired': False,
        'role': 'research', 'audience': 'respondent',
        'interviewerInstruction': None, 'sourceIds': ['B1'], 'rawText': '题目',
        'isHidden': False, 'isSilentRecord': False, 'requiredSource': 'unspecified',
    }


def test_choice_structured_output_rejects_matrix_axes_and_cross_question_logic():
    payload = _base('single_choice') | {
        'options': [{'id': 'o1', 'code': '1', 'sourceCode': None, 'label': '是',
                     'hasInput': False, 'isExclusive': False, 'instruction': None,
                     'sourceIds': ['B1']}],
        'minSelect': None, 'maxSelect': None, 'mutexPairs': None,
        'rows': [],
    }
    with pytest.raises(ValidationError):
        QUESTION_DETAIL_ADAPTER.validate_python(payload)

    schema = question_detail_schema()
    choice = schema['$defs']['ChoiceDetail']['properties']
    assert 'rows' not in choice and 'columns' not in choice
    assert 'logicRules' not in choice and 'textBindings' not in choice


def test_matrix_and_scale_contracts_require_their_type_owned_fields():
    with pytest.raises(ValidationError):
        QUESTION_DETAIL_ADAPTER.validate_python(_base('matrix') | {'matrixType': 'single', 'rows': []})
    with pytest.raises(ValidationError):
        QUESTION_DETAIL_ADAPTER.validate_python(_base('rating') | {'options': []})


def test_runtime_validation_requires_option_axis_sources():
    question = _base('single_choice') | {
        'options': [{'id': 'o1', 'code': '1', 'label': '是', 'sourceIds': []}],
        'minSelect': None, 'maxSelect': None, 'mutexPairs': None,
    }
    assert validate_detail(question) == 'options items must have sourceIds'
