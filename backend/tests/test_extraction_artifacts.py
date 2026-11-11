from backend.app.schemas.questionnaire import QuestionnaireData


def base_questionnaire():
    return {
        'id': 'survey-1', 'title': 'Survey',
        'createdAt': '2026-09-23T00:00:00', 'updatedAt': '2026-09-23T00:00:00',
        'totalQuestions': 0, 'questions': [],
    }


def test_questionnaire_round_trips_question_map_with_evidence():
    data = QuestionnaireData.model_validate({
        **base_questionnaire(),
        'extractionArtifacts': {
            'questionMap': [{
                'code': 'AS8', 'type': 'single_choice', 'captureKind': 'simple',
                'boundaryStartSourceId': 'B0040', 'boundaryEndSourceId': 'B0042',
                'typeEvidenceSourceIds': ['B0040'], 'boundaryEvidenceSourceIds': ['B0040', 'B0042'],
                'confidence': 0.94, 'rationale': '题干明确标有单选',
            }],
            'questionDetails': [], 'ruleMap': {'rules': [], 'textBindings': [], 'unresolvedSemantics': []},
        },
    })

    assert data.extractionArtifacts.questionMap[0].boundaryEndSourceId == 'B0042'
    assert data.model_dump()['extractionArtifacts']['questionMap'][0]['confidence'] == 0.94


def test_legacy_questionnaire_defaults_artifacts_to_empty():
    data = QuestionnaireData.model_validate(base_questionnaire())

    assert data.extractionArtifacts.questionMap == []
    assert data.extractionArtifacts.ruleMap.unresolvedSemantics == []
