from backend.app.services.parser.llm_pipeline import LLMPipeline


def test_local_repair_context_only_contains_relevant_cited_blocks():
    context = (
        'PRIMARY_BLOCKS (extract these blocks only):\n'
        '[B0001] body/p1\nQ1 题干\nSTRUCTURE_JSON: {}\n\n'
        '[B0002] body/p2\n选项表\nSTRUCTURE_JSON: {}\n\n'
        '[B0003] body/p3\n不相关题\nSTRUCTURE_JSON: {}\n\n'
        'READ_ONLY_DEPENDENCIES (reference evidence only; do not extract duplicate questions or contentBlocks; preserve source IDs when used):\n(none)'
    )
    candidate = {'code': 'Q1', 'question': {'sourceIds': ['B0001']}}
    plan = {'questions': [{'code': 'Q1', 'type': 'single_choice', 'sourceIds': ['B0001'],
                            'typeEvidenceSourceIds': [], 'boundaryEvidenceSourceIds': [],
                            'boundaryStartSourceId': None, 'boundaryEndSourceId': None,
                            'captureKind': 'simple', 'confidence': .9, 'rationale': ''}]}
    rules = {'rules': [], 'textBindings': [], 'optionVisibilityRules': [], 'unresolvedSemantics': []}
    filtered = LLMPipeline._repair_context_for_question(context, candidate, plan, rules)
    assert '[B0001]' in filtered
    assert '[B0002]' not in filtered and '[B0003]' not in filtered
