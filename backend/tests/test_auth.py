import pytest
import httpx

from backend.app.core.config import settings
from backend.app.main import app


@pytest.mark.asyncio
async def test_current_user_requires_a_valid_login_token():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
        response = await client.get('/api/v1/auth/me')

    assert response.status_code == 401
    assert response.json()['detail'] == '未登录或登录已失效'


@pytest.mark.asyncio
async def test_local_vite_origins_are_allowed_for_login_preflight():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
        response = await client.options('/api/v1/auth/login', headers={
            'Origin': 'http://127.0.0.1:5174',
            'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'content-type',
        })

    assert response.status_code == 200
    assert response.headers['access-control-allow-origin'] == 'http://127.0.0.1:5174'


@pytest.mark.asyncio
async def test_external_origin_is_not_allowed_for_login_preflight():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
        response = await client.options('/api/v1/auth/login', headers={
            'Origin': 'https://untrusted.example',
            'Access-Control-Request-Method': 'POST',
        })

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_login_sets_httponly_token_and_returns_current_user():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
        anonymous = await client.get('/api/v1/records')
        response = await client.post('/api/v1/auth/login', json={
            'username': settings.AUTH_BOOTSTRAP_USERNAME,
            'password': settings.AUTH_BOOTSTRAP_PASSWORD,
        })
        assert response.status_code == 200
        assert response.json()['user']['username'] == settings.AUTH_BOOTSTRAP_USERNAME
        assert response.json()['csrfToken']
        assert 'HttpOnly' in response.headers['set-cookie']
        current = await client.get('/api/v1/auth/me')
        no_csrf = await client.post('/api/v1/records/missing/reparse')
        with_csrf = await client.post(
            '/api/v1/records/missing/reparse',
            headers={'X-CSRF-Token': response.json()['csrfToken']},
        )

    assert anonymous.status_code == 401
    assert current.status_code == 200
    assert current.json()['username'] == settings.AUTH_BOOTSTRAP_USERNAME
    assert current.json()['csrfToken'] == response.json()['csrfToken']
    assert no_csrf.status_code == 403
    assert with_csrf.status_code == 404
