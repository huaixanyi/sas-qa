from backend.tests.test_real_survey_acceptance import realistic_survey


def test_quality_score_penalizes_blocking_and_unresolved_semantics():
    from backend.app.services.parser.quality_score import calculate_quality_score

    score = calculate_quality_score(realistic_survey())

    assert 0 <= score['overall'] < 100
    assert score['unresolvedSemanticCount'] == 3
    assert score['sourceCoverage'] > 0
