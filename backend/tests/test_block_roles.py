from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult


def make_topology():
    blocks = [
        TopologyBlock('B0001', 'heading', 'Module alpha', 'body/p1', 1),
        TopologyBlock('B0002', 'paragraph', 'Q1. Choose one option', 'body/p2', 2),
    ]
    return TopologyResult(blocks, '', '', 0, 2, 0)


def test_block_role_section_becomes_content_block_without_text_keyword_rules():
    from backend.app.services.parser.block_roles import content_blocks_from_roles

    blocks = content_blocks_from_roles(make_topology(), [{
        'role': 'section',
        'sourceIds': ['B0001'],
        'evidenceSourceIds': ['B0001'],
        'confidence': 0.98,
        'rationale': 'Structural heading before a group of questions.',
    }])

    assert len(blocks) == 1
    assert blocks[0].kind == 'section'
    assert blocks[0].text == 'Module alpha'
    assert blocks[0].sourceIds == ['B0001']


def test_question_map_excludes_source_block_classified_as_non_question():
    from backend.app.services.parser.llm_pipeline import LLMPipeline

    plan, question_map, issues = LLMPipeline._validate_question_map({
        'questions': [
            {'code': 'HEADER', 'type': 'description', 'sourceIds': ['B0001']},
            {'code': 'Q1', 'type': 'single_choice', 'sourceIds': ['B0002']},
        ],
        'blockRoles': [{
            'role': 'section', 'sourceIds': ['B0001'],
            'evidenceSourceIds': ['B0001'], 'confidence': 0.98,
            'rationale': 'Heading block.',
        }],
    }, make_topology(), {'B0001', 'B0002'})

    assert [item.code for item in question_map] == ['Q1']
    assert [item['code'] for item in plan['questions']] == ['Q1']
    assert any(issue['code'] == 'NON_QUESTION_BLOCK_REJECTED' for issue in issues)


def test_detail_rejects_non_question_block_and_preserves_it_as_content_block():
    from backend.app.services.parser.llm_pipeline import LLMPipeline

    plan = {
        'questions': [{'code': 'Q1', 'type': 'single_choice', 'sourceIds': ['B0002']}],
        'blockRoles': [{
            'role': 'section', 'sourceIds': ['B0001'],
            'evidenceSourceIds': ['B0001'], 'confidence': 0.98,
            'rationale': 'Heading block.',
        }],
    }
    detail = {
        'questions': [
            {'code': 'HEADER', 'type': 'description', 'sourceIds': ['B0001']},
            {'code': 'Q1', 'type': 'single_choice', 'sourceIds': ['B0002']},
        ],
        'contentBlocks': [],
        'issues': [],
    }

    LLMPipeline._apply_block_roles_to_detail(detail, plan, make_topology())

    assert [question['code'] for question in detail['questions']] == ['Q1']
    assert detail['contentBlocks'] == [{
        'id': 'B0001', 'kind': 'section', 'text': 'Module alpha',
        'sourceIds': ['B0001'], 'audience': 'respondent', 'orderIndex': 1,
    }]
    assert any(issue['code'] == 'NON_QUESTION_DETAIL_REJECTED' for issue in detail['issues'])
