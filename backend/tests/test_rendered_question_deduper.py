from backend.app.services.parser.rendered_question_deduper import merge_rendered_question_duplicates
from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult


def topology(*blocks):
    return TopologyResult(list(blocks), '', '', 0, 0, 0)


def block(source_id, order):
    return TopologyBlock(source_id, 'paragraph', source_id, f'body/p{order}', order)


def test_merges_adjacent_rendered_copy_into_incomplete_question():
    questions = [
        {
            'id': 'draft-17', 'code': 'A10', 'type': 'multiple_choice',
            'title': '除食品外，请问您平时购物主要会买哪些东西？（多选）',
            'isRequired': True,
            'interviewerInstruction': '先让用户自主回答。程序员注意：最多选4项。',
            'sourceIds': ['B0112', 'B0113'], 'options': [],
        },
        {
            'id': 'draft-18', 'code': 'A10', 'type': 'multiple_choice',
            'title': '□ A10. 除食品外，请问您平时购物主要会买哪些东西？',
            'isRequired': False,
            'interviewerInstruction': '先让用户自主回答。',
            'sourceIds': ['B0114', 'B0115'],
            'options': [
                {'code': '1', 'label': '服饰鞋帽', 'sourceIds': ['B0115']},
                {'code': '2', 'label': '化妆品', 'sourceIds': ['B0116']},
            ],
        },
    ]

    merged, events = merge_rendered_question_duplicates(
        questions, topology(block('B0112', 1), block('B0113', 2), block('B0114', 3), block('B0115', 4), block('B0116', 5))
    )

    assert len(merged) == 1
    question = merged[0]
    assert question['id'] == 'draft-17'
    assert question['isRequired'] is True
    assert [item['label'] for item in question['options']] == ['服饰鞋帽', '化妆品']
    assert question['sourceIds'] == ['B0112', 'B0113', 'B0114', 'B0115']
    assert '最多选4项' in question['interviewerInstruction']
    assert events == [{'primaryId': 'draft-17', 'duplicateId': 'draft-18', 'code': 'A10',
                       'sourceIds': ['B0112', 'B0113', 'B0114', 'B0115']}]


def test_keeps_repeated_questions_when_both_have_question_content():
    questions = [
        {'id': 'q-1', 'code': 'A1', 'type': 'multiple_choice', 'title': '您购买什么？',
         'sourceIds': ['B1'], 'options': [{'code': '1', 'label': '食品'}]},
        {'id': 'q-2', 'code': 'A1', 'type': 'multiple_choice', 'title': '您购买什么？',
         'sourceIds': ['B2'], 'options': [{'code': '2', 'label': '日用品'}]},
    ]

    merged, events = merge_rendered_question_duplicates(questions, topology(block('B1', 1), block('B2', 2)))

    assert merged == questions
    assert events == []
