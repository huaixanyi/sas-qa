import asyncio


def test_retry_transient_llm_failure_then_returns_value():
    from backend.app.services.parser.llm_retry import retry_llm_call

    attempts = 0

    async def call():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            error = RuntimeError('rate limit')
            error.status_code = 429
            raise error
        return 'ok'

    value, retries = asyncio.run(retry_llm_call(call, max_retries=2, base_delay_seconds=0))

    assert value == 'ok'
    assert retries == 1
