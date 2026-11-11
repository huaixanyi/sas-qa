def test_rule_capability_registry_marks_only_verified_semantics_compilable():
    from backend.app.services.sur2.rule_capabilities import action_capability, semantic_capability

    assert action_capability('jump_to').status == 'supported'
    assert semantic_capability('loop').status == 'manual'
    assert semantic_capability('quota').status == 'manual'
    assert semantic_capability('unknown_future_semantic').status == 'manual'
