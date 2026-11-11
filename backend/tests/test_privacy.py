def test_redact_sensitive_text_preserves_question_logic_and_masks_personal_data():
    from backend.app.services.parser.privacy import redact_sensitive_text

    redacted = redact_sensitive_text('请记录张三电话 13812345678，邮箱 test@example.com，地址北京市朝阳区建国路88号。Q1=3 结束')

    assert '13812345678' not in redacted
    assert 'test@example.com' not in redacted
    assert 'Q1=3' in redacted
    assert '结束' in redacted
