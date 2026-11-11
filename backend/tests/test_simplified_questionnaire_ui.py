from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'src'


def test_generated_questionnaire_ui_has_no_manual_review_or_visual_editing():
    """The product presents the AI result directly; it has no review workflow."""
    text = '\n'.join(
        path.read_text(encoding='utf-8')
        for path in SRC.rglob('*')
        if path.suffix in {'.vue', '.ts'}
    )

    for forbidden in ('人工复核', '待人工复核', '待复核', '可视化修订', '校验当前草稿', '记录人工复核确认'):
        assert forbidden not in text

    for removed_component in ('SurveyReview.vue', 'SurveyEditor.vue', 'OptionEditor.vue', 'ConditionEditor.vue'):
        assert not (SRC / 'components' / 'questionnaire' / removed_component).exists()
